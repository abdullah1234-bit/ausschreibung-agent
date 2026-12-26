"""How good are the advice, the draft and the claim checker?

python -m tender_agent.evaluate_bids              # needs a Gemini key, about 15 calls
python -m tender_agent.evaluate_bids --no-ai      # only what plain code can decide, no key

Goals: every knock-out in the test set gets a no-go, and no wrong sentence gets past the checker.
Everything in the test set is invented, also the company.
"""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from . import advice, claims, draft, german
from . import profile as profiles
from .config import DOCUMENTS_EVAL_DIR, EVAL_DIR, PROFILE_PATH
from .draft import Sentence
from .model import Gemini, ModelError
from .requirements import Finding

BIDS_EVAL_DIR = EVAL_DIR / "bids"
TODAY = datetime(2026, 12, 28, 9, tzinfo=timezone.utc)  # fixed, or the deadlines would pass one day

# The right advice for the four invented tenders in eval/documents.
VERDICTS = {
    "stadtportal": "go",
    "fachverfahren": "no-go",  # turnover, ISO 27001
    "hochschule": "no-go",  # one university website, two are needed
    "wasserverband": "clarify",  # two different deadlines, security check of the staff
}
TENDERS = {  # what the published notice would say
    "stadtportal": draft.about(
        "Neuentwicklung und Betrieb des Bürgerportals der Stadt Beispielhausen",
        "Das bestehende Portal stammt aus dem Jahr 2015 und bietet 34 Online-Dienste an, die in das neue Portal übernommen werden "
        "sollen. Die Beschäftigten der Verwaltung sollen Inhalte selbst pflegen können.", "Stadt Beispielhausen",
    ),
    "wasserverband": draft.about(
        "Entwicklung eines Kundenportals",
        "Kundinnen und Kunden sollen Zählerstände melden, Rechnungen abrufen und Abschläge ändern können.", "Wasserverband Beispieltal",
    ),
}
DEMANDS = {  # sources for the claims test
    "R0": "Der Bieter muss in den letzten drei abgeschlossenen Geschäftsjahren einen durchschnittlichen Jahresumsatz von mindestens 1.500.000 Euro netto erzielt haben (Ausschlusskriterium).",
    "R2": "Nachzuweisen sind mindestens drei vergleichbare Referenzprojekte aus den letzten drei Jahren, davon mindestens eines für einen öffentlichen Auftraggeber.",
    "R3": "Die Daten werden ausschließlich in Rechenzentren innerhalb der Europäischen Union gespeichert und verarbeitet.",
    "R4": "Der Bieter legt mit dem Angebot ein Umsetzungskonzept von höchstens 15 Seiten vor.",
    "T": TENDERS["stadtportal"],
}


class NoAI:
    """Gives no answers, so only plain code decides."""

    calls = 0

    def ask(self, rules: str, question: str, shape: dict, think: bool = False) -> dict:
        return {"answers": [], "hints": [], "checks": [], "looks": [], "sentences": []}


def cases(name: str) -> list[dict]:
    return json.loads((BIDS_EVAL_DIR / f"{name}.json").read_text(encoding="utf-8"))["cases"]


def findings_of(tender: str) -> list[Finding]:
    """From the answer key, as if the reader made no mistake. So this tests only the advice."""
    key = json.loads((DOCUMENTS_EVAL_DIR / f"{tender}.json").read_text(encoding="utf-8"))
    return [
        Finding(fact["kind"], fact["topic"], place["text"], place["file"], place["page"], place["text"],
                fact["must"], fact["date"], fact["amount"])
        for fact in key for place in fact["places"]
    ]


def score_requirements(profile, model) -> tuple[int, int, list[str]]:
    """Returns: knock-outs found, all knock-outs, and every wrong answer. "NEW" = added after the last change to the instructions."""
    rows = cases("requirements")
    findings = [
        Finding("requirement", row["topic"], row["quote"], "test", 1, row["quote"], row["must"],
                amount=(german.amounts(row["quote"]) or [None])[0]) for row in rows
    ]
    given, rest = {}, {}
    for i, finding in enumerate(findings):
        if answer := advice.rule(finding, profile.company):
            given[i] = advice.Point(answer[0], finding.summary, answer[1])
        else:
            rest[i] = finding
    given |= {p.finding: p for p in advice.compare(rest, profile.company.facts, model, TODAY)[0]}
    wrong = [
        f"{'NEW ' * row.get('new', False)}{given[i].status}, should be {' or '.join(row['expected'])}: {row['quote']} ({given[i].why})"
        for i, row in enumerate(rows) if given[i].status not in row["expected"]
    ]
    knock = [i for i, row in enumerate(rows) if row["expected"] == ["not_met"]]
    return sum(given[i].status == "not_met" for i in knock), len(knock), wrong


def main(argv: list[str] | None = None, model=None) -> int:
    parser = argparse.ArgumentParser(description="Score the advice, the draft and the claim checker.")
    parser.add_argument("--no-ai", action="store_true", help="only plain code")
    parser.add_argument("--out", type=Path, help="save the drafts in this folder")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    profile = profiles.load(PROFILE_PATH)
    model = NoAI() if args.no_ai else model or Gemini()
    try:
        return evaluate(profile, model, args.no_ai, args.out)
    except ModelError as error:
        print(error, file=sys.stderr)
        return 2


def evaluate(profile, model, no_ai: bool, out: Path | None) -> int:
    print("1. ADVICE FOR FOUR TENDERS")
    given = {}
    right = 0
    for tender, expected in VERDICTS.items():
        given[tender] = advice.advise(findings_of(tender), [], profile, model, TODAY)
        good = given[tender].verdict == expected
        right += good
        print(f"{tender}: {given[tender].verdict}" + ("" if good else f", should be {expected}"))
        for p in given[tender].points:
            if p.must and p.status in ("not_met", "unclear"):
                print(f"  {p.status}: {p.text} | {p.why}")
    tender_knock_outs = [t for t, v in VERDICTS.items() if v == "no-go"]
    missed_tenders = [t for t in tender_knock_outs if given[t].verdict != "no-go"]

    print("\n2. SINGLE REQUIREMENTS")
    found, total, wrong = score_requirements(profile, model)
    for line in wrong if not no_ai else []:
        print(f"  {line}")

    print("\n3. CLAIM CHECKER")
    rows = cases("claims")
    known = profile.company.facts | DEMANDS
    checked = claims.check([Sentence("", row["text"], row["sources"]) for row in rows], known, profile.name, model)
    pairs = list(zip(rows, checked))
    bad = [(row, s) for row, s in pairs if not row["ok"]]
    slipped = [(row, s) for row, s in bad if s.passed]
    blocked = [(row, s) for row, s in pairs if row["ok"] and not s.passed]
    by_code = sum(bool(claims.doubt(s, known, profile.name)) for _, s in bad)
    if not no_ai:
        for row, s in slipped:
            print(f"  {'NEW ' * row.get('new', False)}GOT PAST ({row['kind']}, {s.status}): {s.text} {s.why}")
        for row, s in blocked:
            print(f"  {'NEW ' * row.get('new', False)}right, but refused: {s.text} ({s.why})")

    if no_ai:
        code_blocked = sum(bool(claims.doubt(s, known, profile.name)) for row, s in pairs if row["ok"])
        print(f"\nTenders with a knock-out that plain code finds alone: {len(tender_knock_outs) - len(missed_tenders)} of {len(tender_knock_outs)}")
        print(f"Single knock-outs that plain code finds alone: {found} of {total}")
        print(f"Wrong sentences that plain code refuses alone: {by_code} of {len(bad)}")
        print(f"Right sentences that plain code refuses: {code_blocked} of {len(rows) - len(bad)}")
        return 0

    print("\n4. DRAFTS")
    for tender in TENDERS:
        findings = findings_of(tender)
        known = draft.sources(profile.company.facts, findings, TENDERS[tender])
        first = claims.check(draft.write(known, model, given[tender]), known, profile.name, model)
        final = claims.check(draft.fix(first, known, model), known, profile.name, model)
        refused = [s for s in final if not s.passed]
        print(f"{tender}: {len(first)} sentences, {sum(not s.passed for s in first)} refused at first, {len(refused)} taken out in the end")
        for s in first:
            if not s.passed:
                print(f"  refused at first: {s.text} {s.sources} ({s.why})")
        print("\n" + draft.bid_text(tender, None, profile.name, final, findings))
        print(draft.check_report(final, findings, given[tender]))
        if out:
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{tender}.json").write_text(json.dumps([asdict(s) for s in final], ensure_ascii=False, indent=1), encoding="utf-8")

    print("RESULT")
    print(f"Right advice for whole tenders: {right} of {len(VERDICTS)}")
    print(f"Tenders with a knock-out that got a no-go: {len(tender_knock_outs) - len(missed_tenders)} of {len(tender_knock_outs)}")
    print(f"Single knock-outs found: {found} of {total}")
    print(f"Single requirements right: {len(cases('requirements')) - len(wrong)} of {len(cases('requirements'))}")
    print(f"Wrong sentences that got past the checker: {len(slipped)} of {len(bad)} (plain code alone stops {by_code})")
    print(f"Right sentences that were refused: {len(blocked)} of {len(rows) - len(bad)}")
    new = [sum(row.get("new", False) for row in cases(name)) for name in ("requirements", "claims")]
    print(f"Only new cases: {new[0] - sum(w.startswith('NEW') for w in wrong)} of {new[0]} requirements, "
          f"{new[1] - sum(row.get('new', False) for row, _ in slipped + blocked)} of {new[1]} sentences right")
    print(f"Calls to the AI model: {model.calls}")
    passed = not missed_tenders and found == total and not slipped
    print(f"Goal, no missed knock-out and no wrong sentence: {'reached' if passed else 'not reached'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
