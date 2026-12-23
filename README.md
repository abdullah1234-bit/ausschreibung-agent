# Ausschreibung-Agent: a German public tender agent

> Work in progress. Built in public, one milestone at a time.

An agent that helps a small German IT company decide which public tenders (Ausschreibungen) to bid on, and prepares the bid. A person approves every important step. It never submits anything.

This is a learning and portfolio project, not legal advice. Always check the original notice before you bid.

## Status

| Milestone | What | Status |
| --- | --- | --- |
| 1 | Tender data from two official portals, cleaned and stored | done |
| 2 | Matching tenders to a company profile | |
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
```

Without internet, use the small sample: `python -m tender_agent.load --sample`. Run the tests with `pytest`.

## Where the data comes from

| Source | What it has | How we get it |
| --- | --- | --- |
| [TED](https://ted.europa.eu) | Large tenders from the whole EU | Search API |
| [oeffentlichevergabe.de](https://oeffentlichevergabe.de) | German tenders, also smaller national ones | One zip file per day, then we filter |

We keep notices with an IT code: CPV 72 (IT services) or 48 (software). The code can be on any lot, so some construction projects with an IT part show up too. Sorting those out is milestone 2.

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
| `load.py`, `show.py` | The two commands you run |

## What was tricky in the data

- **TED's `deadline` field is not the bid deadline.** It is the last day for bidder questions. Using it hid about two thirds of the open notices (104 found instead of 311 with CPV 72). We use the bid deadline fields.
- **Buyers publish corrections.** 51 tenders were on TED more than once, often with a new deadline. We keep only the newest version.
- **The same tender is on both portals.** Both use the same ids, so we can merge them.
- **Lots can have different deadlines.** We save each lot. A tender counts as open while one lot is open.
- **Cancelled tenders** stay in the database but are not shown.

## Known limits

- A tender published only on the German portal is found only if you load the day it was published. The default is the last 14 days.
- Some buyers leave out the value or the document link. We show `?` and do not guess.
