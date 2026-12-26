# Ausschreibung-Agent: a German public tender agent

> Work in progress. Built in public, one milestone at a time.

An agent that helps a small German IT company decide which public tenders (Ausschreibungen) to bid on, and prepares the bid. A person approves every important step. It never submits anything.

This is a learning and portfolio project, not legal advice. Always check the original notice before you bid.

## Status

| Milestone | What | Status |
| --- | --- | --- |
| 1 | Tender data from two official portals, cleaned and stored | done |
| 2 | Matching tenders to a company profile | done (labels by AI, see below) |
| 3 | Reading German tender documents, with page and quote | done (test made by AI, see below) |
| 4 | Workflow that pauses for human decisions | done |
| 5 | Go or no-go advice and a bid draft | |
| 6 | MCP server and tracing | |
| 7 | Evals, Docker, demo | |

## Try it

You need Python 3.11 or newer. Only reading documents needs an API key.

```bash
pip install -r requirements.txt
python -m tender_agent.load              # load tenders from both portals
python -m tender_agent.show              # list the open ones, next deadline first
python -m tender_agent.show --search cloud
python -m tender_agent.match             # the 10 best matches for the company profile
```

Without internet, use the small sample: `python -m tender_agent.load --sample`. Run the tests with `pytest`.

### Read the documents of a tender

This part uses Google's AI model Gemini. Get a free key from [Google AI Studio](https://aistudio.google.com/apikey). Then make a file named `.env` in the project folder with this one line. Git ignores the file, so your key stays on your computer.

```
GEMINI_API_KEY=your-key
```

Try it with an invented tender:

```bash
python -m tender_agent.read eval/documents/stadtportal
```

For a real tender, open the "Documents" link that `show` prints, download the files by hand and put them in a folder such as `data/documents/my-tender`. Git ignores `data` too. Then run the same command with that folder. The text of the PDFs is sent to Google, so use only public documents.

### Work on a tender, step by step

This command puts the parts together. It stops and waits whenever a decision is yours.

```bash
python -m tender_agent.run          # start, or continue where you stopped
python -m tender_agent.run --list   # all your runs and what they wait for
python -m tender_agent.run --new    # work on another tender
```

1. It shows the best matches. **You pick one** by its number.
2. It shows the link to the documents. You download them and type the folder.
3. It reads them and lists dates, requirements and papers. **You decide:** `go`, `no-go` or `again` (read the documents again). You can add a reason, for example `no-go turnover too low`.

Press Enter without an answer to stop. You can close the window, restart the computer and continue days later. Steps 1 and 2 work without an API key.

## Where the data comes from

| Source | What it has | How we get it |
| --- | --- | --- |
| [TED](https://ted.europa.eu) | Large tenders from the whole EU | Search API |
| [oeffentlichevergabe.de](https://oeffentlichevergabe.de) | German tenders, also smaller national ones | One zip file per day, then we filter |

We keep notices with an IT code: CPV 72 (IT services) or 48 (software). The code can be on any lot, so some construction projects with an IT part show up too. The matching step removes them.

A test run on 23 December 2026 loaded 453 notices from TED and 14 days from the German portal. After merging, that was 418 tenders, 387 of them still open. Five of the open ones were only on the German portal.

## How it works

```
TED API ──────────► ted.py ────┐
                               ├─► Tender (one shape) ─► store.py ─► data/tenders.db
German portal zip ► portal.py ─┘
```

| File | Job |
| --- | --- |
| `ted.py`, `portal.py` | Get the data and turn it into a `Tender` |
| `clean.py` | Fix dates, amounts, links and text |
| `store.py` | Save to SQLite, without doubles |
| `profile.py` | Read the company profile |
| `match.py` | Filter and rank the tenders |
| `evaluate.py` | Score the ranking against answers from a person |
| `load.py`, `show.py` | Fill the database, list what is in it |
| `documents.py` | Read PDFs page by page, cut long ones into parts |
| `model.py` | Ask Gemini, save its answers |
| `requirements.py` | Find requirements, dates and papers, and check every quote |
| `german.py` | Read German dates and amounts |
| `read.py` | The command that shows the result |
| `workflow.py` | The steps and pauses of one run (LangGraph) |
| `run.py` | The command that asks you and shows the answers |
| `evaluate_documents.py` | Score the reading against the answer key |
| `synth/` | Make the invented test PDFs |

## How matching works

No AI here. Plain code is free, fast, gives the same answer every time, and can say why.

The company is described in [`profile.toml`](profile.toml). It is invented: a 25-person IT firm in Köln. Change the file to describe your own.

1. **Filters** remove tenders the company can't bid on: main CPV code, region, less than 14 days left, or too big. Missing data never removes a tender.
2. **Ranking** gives points for words: 3 for what the company does best, 1 for good signs, minus 3 for things it does not do. A word in the title counts double. The output lists the words it found.

On 23 December 2026, 116 of 387 open tenders passed the filters.

### How we test it

`eval/tenders.json` holds 30 real tenders. They are the ranking's own top 10, plus 8 from the middle, 6 from the end and 6 that the filters removed. Each one is labelled good, unsure or not good in `eval/labels.json`. The goal: at least 80% of the good matches that fit into the top 10 are there.

```bash
python -m tender_agent.evaluate
```

Result on 23 December 2026: **6 of the 7 good matches are in the top 10** (86%). Sorting by deadline alone finds 3 of 7.

Read this score with care:

- **The labels were made by an AI (Claude), the same one that wrote the ranking.** It had already seen the ranking, so this is not an independent test. A second person's labels would be a fairer one.
- It is a small test: 30 tenders and only 7 good ones.
- The ranking's own top 10 is in the set on purpose, so the score says more about wrong tenders in the top 10 than about good ones we missed.

## How reading documents works

German tender documents are long, and one missed sentence can get a bid excluded. **The AI finds, plain code checks.**

1. **Read** every PDF and remember the page of each text. Files and pages we can't read are listed in a warning.
2. **Cut** long documents into parts of 6 to 8 pages. AI models miss more when they get everything at once. One tender never needs more than 10 calls.
3. **Find.** For each requirement, date or paper to hand in, the AI must copy the exact sentence and name its page.
4. **Check.** Code looks for that sentence on that page, and for the date and amount inside the sentence. If something does not fit, the finding goes to "CHECK BY HAND".
5. **Compare.** If two documents name different deadlines, you get a warning.

This check proves that the sentence is real. It does not prove that the AI understood it, or that it found everything.

### How we test it

`eval/documents` holds four invented tenders: 10 PDFs with 35 pages. We wrote them, so we know all 55 right answers. They contain traps: things that are *not* required, contract dates, optional points, two different deadlines, one requirement hidden behind 9 pages of functions, and a sentence that tells the AI to report nothing.

```bash
python -m tender_agent.evaluate_documents              # with AI, needs the key
python -m tender_agent.evaluate_documents --baseline   # word search, no key
```

The goal is to find at least 90% of the 55 facts, each with the right quote on the right page.

| Method | Found | Extra findings |
| --- | --- | --- |
| Word search (`muss`, `Frist`, `Nachweis` ...) | 32 of 55 (58%) | 26 |
| Gemini Flash-Lite, first run | 52 of 55 (95%) | 28 |
| Gemini Flash-Lite, after two fixes | **54 of 55 (98%)** | 2 |

Measured on 23 December 2026 with `gemini-3.5-flash-lite` and 12 calls. In the last run every quote was on its page, and every date and amount was right. The missed fact: no grounds for exclusion under §§ 123 and 124 GWB.

The two fixes after the first run:

- The code rejected three correct findings, because the AI had written the date or amount a little differently than the document. Now we compare the meaning.
- The AI listed 26 normal software functions as knock-out criteria, because one real one stood between them. The instructions are now clearer.

Read this score with care:

- **An AI (Claude) wrote the test documents, the answer key and the reader**, so the test is not independent.
- We fixed the reader after seeing its mistakes on these same documents, so 98% is a bit too kind. The first run, 95%, is the fairer number.
- The AI does not answer exactly the same way every time. Real tender documents are messier.

## How the workflow works

```
match ─► pick ─► documents ─► read ─► decide ─► end
         waits   waits         ▲       waits
                   ▲───────────┴─ nothing to read, or "again"
```

It is built with [LangGraph](https://docs.langchain.com/oss/python/langgraph/interrupts). Each step is a function. After every step, LangGraph saves the state of the run in `data/runs.db`. That is called a checkpoint, and it is why a run can wait for days.

What we took care of:

- **A step that waits does nothing else.** When you answer, LangGraph starts that step again from its first line. If the AI calls were in the same step, every answer would pay for them again. A test checks this.
- **A wrong answer is never a decision.** Only a clear `go` or `no-go` counts. Anything else is asked again.
- **A crash loses nothing.** If the internet or the AI fails while reading, your answers are kept and only that step runs again.
- **The world moves on while a run waits.** Before each question the program looks at the tender in the database again. It warns you if the buyer cancelled it, corrected it or moved the deadline, or if the deadline is over. Run `python -m tender_agent.load` first to get the newest notices.

The tests stop and continue a run at every pause, once also in a completely new process.

## What was tricky in the data

- **TED's `deadline` field is not the bid deadline.** It is the last day for bidder questions. Using it hid about two thirds of the open notices (104 found instead of 311 with CPV 72). We use the bid deadline fields.
- **Buyers publish corrections.** 51 tenders were on TED more than once, often with a new deadline. We keep only the newest version.
- **The same tender is on both portals.** Both use the same ids, so we can merge them.
- **Lots can have different deadlines.** We save each lot. A tender counts as open while one lot is open.
- **Cancelled tenders** stay in the database but are not shown.

- **Almost every TED notice lists `DEU` next to the exact region.** We ignore it when there is a better code. If `DEU` is all there is, the tender counts as "anywhere in Germany".
- **German glues words together.** We search inside words, so `portal` finds "Bürgerportal". Words of up to 5 letters must stand alone, or "API" would match "Kapital".

## Known limits

- Matching only knows the words in the profile. It can't tell "develop software" from "buy finished software" when both use the same words.
- A tender with several lots gets one score for all of them.
- A tender published only on the German portal is found only if you load the day it was published. The default is the last 14 days.
- Scanned pages and Word or Excel files are not read. The output names them, so you can look yourself.
- A finished run can't be reopened. Start a new one with `--new`.
- The list of matches is made when a run starts. For a fresh list, start a new run.
- The workflow lists the facts but gives no advice yet, and `go` does not write a bid yet. Both come with milestone 5.
- The reader handles one tender folder at a time and does not know the company profile yet. That comes with milestone 5.
- Some buyers leave out the value or the document link. We show `?` and do not guess.
