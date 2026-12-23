# Ausschreibung-Agent: a German public tender agent

> Work in progress. Built in public, one milestone at a time.

An agent that helps a small German IT company decide which public tenders (Ausschreibungen) to bid on, and prepares the bid. A person approves every important step. It never submits anything.

This is a learning and portfolio project, not legal advice. Always check the original notice before you bid.

## Status

| Milestone | What | Status |
| --- | --- | --- |
| 1 | Tender data from two official portals, cleaned and stored | done |
| 2 | Matching tenders to a company profile | done (labels by AI, see below) |
| 3 | Reading German tender documents, with page and quote | |
| 4 | Workflow that pauses for human decisions | |
| 5 | Go or no-go advice and a bid draft | |
| 6 | MCP server and tracing | |
| 7 | Evals, Docker, demo | |

## Try it

You need Python 3.11 or newer. No API key.

```bash
pip install -r requirements.txt
python -m tender_agent.load              # load tenders from both portals
python -m tender_agent.show              # list the open ones, next deadline first
python -m tender_agent.show --search cloud
python -m tender_agent.match             # the 10 best matches for the company profile
```

Without internet, use the small sample: `python -m tender_agent.load --sample`. Run the tests with `pytest`.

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
- Some buyers leave out the value or the document link. We show `?` and do not guess.
