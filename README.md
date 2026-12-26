# Ausschreibung-Agent: a German public tender agent

An agent that helps a small German IT company decide which public tenders (Ausschreibungen) to bid on, and prepares the bid. A person approves every important step. It never submits anything.

This is a learning and portfolio project, not legal advice. Always check the original notice before you bid.

![The demo page: the agent advises to bid and shows why](docs/demo.png)

It finds open tenders in two official portals, reads the German PDFs, lists every requirement with page and quote, advises go or no-go, and drafts the bid in German. It pauses four times for your decision, and it checks every sentence of the draft against its sources.

## Try the demo

**[Open the live demo](https://ausschreibung-agent-s2eeygtpjlztdqopyuhyli.streamlit.app/)** in your browser. If nobody used it for a while, it sleeps: click the button to wake it up and wait a minute.

Or run it on your own computer. You need [Docker](https://docs.docker.com/get-started/get-docker/). It must be running. Then this one command starts the demo page:

```bash
docker run --rm -p 127.0.0.1:8501:8501 $(docker build -q https://github.com/abdullah1234-bit/ausschreibung-agent.git)
```

The first start takes a few minutes. When you see "You can now view your Streamlit app", open <http://localhost:8501>. Press Ctrl+C to stop. On Windows, use PowerShell. If you have downloaded the project, `docker compose up` in its folder does the same.

**The demo is a replay.** The real program runs, but the answers of the AI were saved once with the real Gemini. So you need no key, and nothing is sent. All four tenders, the buyers and the company are invented. To work with real tenders, see [Use the real agent](#use-the-real-agent).

## Scores

| What was tested | Result |
| --- | --- |
| Good matches that are in the top 10 | 6 of 7 |
| Facts found in the tender documents, with the right quote and page | 54 of 55 (first run: 52) |
| Tenders with the right advice | 4 of 4 |
| Single knock-outs found | 20 of 20 |
| Wrong sentences that got past the checker | 0 of 49 |
| Right sentences that were refused too | 7 of 31 |

**Read these numbers with care.** An AI (Claude) wrote the test cases, the right answers and the program. The agent was improved on these same cases, so the numbers are a bit too kind, and real tenders are messier. The matching test uses 30 real tenders, the other tests use invented ones. Each number is explained below: [matching](#how-matching-works), [reading](#how-reading-documents-works), [advice](#how-the-advice-works) and [bid draft](#how-the-bid-draft-works).

## Status

| Milestone | What | Status |
| --- | --- | --- |
| 1 | Tender data from two official portals, cleaned and stored | done |
| 2 | Matching tenders to a company profile | done (labels by AI, see below) |
| 3 | Reading German tender documents, with page and quote | done (test made by AI, see below) |
| 4 | Workflow that pauses for human decisions | done |
| 5 | Go or no-go advice and a German bid draft, every sentence checked | done (test made by AI, see below) |
| 6 | Use it from Claude Desktop (MCP server), see every AI call (tracing) | done |
| 7 | Demo page, Docker | done |

## Use the real agent

You need Python 3.11 or newer. Reading documents, the advice and the bid draft need an API key. With Docker instead of Python, see [below](#with-docker).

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
3. It reads them, lists dates, requirements and papers, and compares them with your company. Then it gives advice: go, clarify first, or no-go, with reasons. **You decide:** `go`, `no-go` or `again` (read the documents again). You can add a reason, for example `no-go turnover too low`.
4. After `go` it writes a bid draft in German and checks every sentence. **You decide:** `approve`, `change` and what to change, or `drop`.

After `approve` you find two files in `data/bids/run-1`: the draft, and a report that shows the proof for each sentence. Prices, signature and attachments are yours to add. Nothing is sent to anyone.

The bid can only say what stands under `[company]` in [`profile.toml`](profile.toml). Something is missing in the draft? Add it there first, then type `change` and what you want. The company data is sent to Google too.

No real tender at hand? Try everything with invented ones. They have their own database:

```bash
python -m synth.demo
python -m tender_agent.run --db data/demo/tenders.db --runs data/demo/runs.db
```

Type `3` (the Bürgerportal), then `eval/documents/stadtportal` as the folder.

Press Enter without an answer to stop. You can close the window, restart the computer and continue days later. Steps 1 and 2 work without an API key.

### With Docker

Download the project and open a terminal in its folder. Put `docker compose run --rm agent` in front of every command from above:

```bash
docker compose run --rm agent python -m tender_agent.load
docker compose run --rm agent python -m tender_agent.run
```

Your `.env`, `profile.toml` and the `data` folder stay on your computer, outside of the image. The container sees only the `data` folder, so put the PDFs in a folder such as `data/documents/my-tender`, and type it with `/`. On Linux, add `--user "$(id -u)"` after `--rm` if you get "unable to open database file".

### Use it from Claude Desktop

You can ask Claude things like "Which open tenders fit my company?" and Claude looks them up in your own database. These steps are for Windows and take about 10 minutes.

1. **Get the project.** On the GitHub page click the green **Code** button, then **Download ZIP**. Right-click the ZIP file and choose **Extract All**. If you already have the project, get the newest version.
2. **Open PowerShell in the project folder.** Open the folder that contains `README.md` in the Explorer. Click into the address bar at the top, type `powershell` and press Enter.
3. **Install and load tenders.** Type these lines one after the other, and wait until each is finished:

   ```powershell
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   .venv\Scripts\python -m tender_agent.load
   ```

4. **Quit Claude Desktop completely.** Closing the window is not enough: right-click the Claude icon next to the clock (maybe behind the small arrow) and choose **Quit**.
5. **Connect it.**

   ```powershell
   .venv\Scripts\python -m tender_agent.connect
   ```

6. **Start Claude Desktop** and ask: *Which open tenders fit my company best? Use tender-agent.* Claude asks if it may use the tool. Allow it.

Claude gets three tools. All of them only look things up:

| Tool | What it does |
| --- | --- |
| `search_tenders` | Finds open tenders, best fit first, or by words such as "Cloud Köln" |
| `get_tender` | Shows everything about one tender: deadline, value, lots, links |
| `list_requirements` | Reads the PDFs of one tender and lists requirements with quote and page. Needs the Gemini key, see above |

For `list_requirements`, put the PDFs of a tender in a new folder inside `data\documents` and tell Claude the name of the folder. To try it without a real tender, say `stadtportal`, which is an invented one.

Does it not work?

- In Claude Desktop, open **Settings**, then **Developer**. `tender-agent` must be in the list, and an error is shown there.
- You moved or renamed the project folder? Do steps 4 to 6 again.
- To disconnect, quit Claude and run `.venv\Scripts\python -m tender_agent.connect --remove`.

What Claude looks up becomes part of your chat, so it is sent to Anthropic. Other MCP apps work too. `connect.py` shows the command they need.

### See every AI call

Why did the agent say that? [Langfuse](https://langfuse.com) can show you, on one page for each run: every question to Gemini, every answer, the time and the tokens. It is optional and off by default.

1. Create a free account at [cloud.langfuse.com](https://cloud.langfuse.com) (this is the EU server) and make a project.
2. In the project settings, open **API Keys** and create a new key. You get a public and a secret one.
3. Add them to your `.env` file, next to the Gemini key:

   ```
   LANGFUSE_PUBLIC_KEY=pk-lf-...
   LANGFUSE_SECRET_KEY=sk-lf-...
   ```

4. Use the agent as before, for example `python -m tender_agent.run`. Then open **Tracing** in Langfuse and click on the run.

With these keys, the texts of the tender documents and your company data are also sent to Langfuse. If Claude Desktop is running, restart it after you change `.env`.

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
| `advice.py` | Go, clarify first or no-go, with reasons |
| `draft.py` | Write the bid in German, and correct refused sentences |
| `claims.py` | Check every sentence of the bid |
| `server.py` | The three tools for Claude Desktop (MCP) |
| `connect.py` | Adds the project to the settings of Claude Desktop |
| `tracing.py` | Records every AI call in Langfuse |
| `evaluate_documents.py` | Score the reading against the answer key |
| `evaluate_bids.py` | Score the advice and the claim checker |
| `synth/` | Make the invented test PDFs, and the tenders and saved answers of the demo |
| `app.py` | The demo page (Streamlit) |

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

## How the advice works

**Hard rules first, AI second, and code makes the final call.**

1. **Plain code checks the knock-outs**: deadline over, turnover too low, ISO certificate missing, too few people. If one fails, the advice is no-go and the AI is not asked.
2. **The AI compares the rest** with the company facts, for example "three similar projects in the last three years". It must name the facts it used, and code checks that they exist and counts the references again.
3. **Code makes the advice** from the list: one failed must = no-go. One open question = clarify first. Otherwise go.

Missing information is never a yes. No fact, no answer from the AI, an unreadable file or two different deadlines all lead to "clarify first".

## How the bid draft works

Three parts with separate instructions check each other:

- The **writer** writes sentence by sentence and must name its sources: a company fact, a requirement, or the published notice.
- The **checker** never sees who wrote a sentence or why. First, plain code checks that the sources exist and that every number, date, amount and name such as "ISO 27001" is in them. Then an AI cuts the sentence into parts and copies the proof for each part, and code checks that this proof really is in the source. At last the AI gets the opposite job: find what is wrong with the approved sentences.
- Refused sentences go **back to the writer once**, with the reason. What fails again is taken out and listed in the report.

A demand of the buyer is never proof. "Wir haben 1,5 Mio. Euro Umsatz" does not pass just because the tender asks for 1.5 million. Promises such as "we will hand in a concept" are listed on their own, because a bid is binding. Greeting, title and list of papers are written by code.

### How we test it

`eval/bids` holds 47 single requirements and 80 sentences with the right answers, for example "Unser Jahresumsatz liegt bei mindestens 1.500.000 Euro" with only the buyer's demand as a source. The advice is also tested on the four invented tenders.

```bash
python -m tender_agent.evaluate_bids           # with AI, needs the key, about 25 to 30 calls
python -m tender_agent.evaluate_bids --no-ai   # only what plain code can decide
```

The goals: every knock-out is found, and no wrong sentence gets past the checker. Final run on 26 December 2026 with `gemini-3.5-flash-lite`:

| Test | Plain code alone | With AI |
| --- | --- | --- |
| Right advice for the four tenders | not tested alone | **4 of 4** |
| Single knock-outs found | 6 of 20 | **20 of 20** |
| Single requirements right | not tested alone | 45 of 47 |
| Wrong sentences that got past the checker | 37 of 49 | **0 of 49** |
| Right sentences that were refused | 0 of 31 | 7 of 31 |

The two wrong requirements were rated "unclear" instead of "to do", so nothing was wrongly called fulfilled.

What the earlier runs taught us:

- In the first run, the answers of the AI could not be matched to the requirements. All became "clarify first", none became a wrong go. We now match by number.
- The checker let sentences through where only the relation was wrong: "betreiben" (operate) where the source says "entwickelt" (developed), or "since 2012" taken from the year the company was founded. Up to 3 wrong sentences passed in a run, until the second look was added. In the two runs since then it was 0 of 49.
- The price of that is strictness: about one in five right sentences is refused too. We accept it. A missing sentence is listed in the report and you can add it. A false claim in a bid can get you excluded.

Read these scores with care:

- **An AI (Claude) wrote the company, the test cases, the right answers and the program**, so the test is not independent.
- We changed the instructions after seeing mistakes on these cases. We added new cases after most changes, but 0 of 49 is still a bit too kind.
- We changed the right answer of three cases during the work: two polite sentences without a source are now refused on purpose, and for "registered in the Handelsregister" we now accept "fulfilled", because a GmbH always is.
- Outside the test set, things still slip through. In the last whole run, the draft answered "three references from the last three years" with all four references, but one of them is a little older. The checker did not object.
- The AI does not answer exactly the same way every time. **Read every sentence before you sign.**

## How the workflow works

```
match ─► pick ─► documents ─► read ─► advise ─► decide ─► write ─► check ─► approve ─► save
         waits   waits                          waits      ▲       ▲ │       waits
                   ▲──────────────────"again"───┘          │       └ fix      │
                                                           └────"change"──────┘
```

It is built with [LangGraph](https://docs.langchain.com/oss/python/langgraph/interrupts). Each step is a function. After every step, LangGraph saves the state of the run in `data/runs.db`. That is called a checkpoint, and it is why a run can wait for days.

What we took care of:

- **A step that waits does nothing else.** When you answer, LangGraph starts that step again from its first line. If the AI calls were in the same step, every answer would pay for them again. A test checks this.
- **A wrong answer is never a decision.** Only a clear `go`, `no-go` or `approve` counts. "Approve, but ..." is asked again.
- **Old proof does not count.** If you change `profile.toml` while a draft waits, `approve` checks the sentences with changed facts again first.
- **A crash loses nothing.** If the internet or the AI fails while reading, your answers are kept and only that step runs again.
- **The world moves on while a run waits.** Before each question the program looks at the tender in the database again. It warns you if the buyer cancelled it, corrected it or moved the deadline, or if the deadline is over. Run `python -m tender_agent.load` first to get the newest notices.

The tests stop and continue a run at every pause, once also in a completely new process.

## How the connection to Claude works

[MCP](https://modelcontextprotocol.io) is a standard way to give AI apps tools. Claude Desktop starts `server.py` in the background, asks which tools it has, and calls them when they help to answer you. There are now two AIs with different jobs: Claude talks to you, and Gemini reads the PDFs, with the same checks as before.

What we took care of:

- **The tools can't change anything.** There is no tool to decide go or no-go, write a bid or send something. Those decisions stay in `python -m tender_agent.run`, where a person types them.
- **Only two folders can be read**: `data/documents` and the invented examples. Otherwise a sentence hidden in a tender could talk Claude into sending your private PDFs to Google.
- **Mistakes come back as clear messages**, so Claude can tell you what to do, for example that the Gemini key is missing.
- **Your Claude settings are safe.** `connect.py` adds one entry, keeps a copy of the old file, and stops if it does not understand the file.

We tested the tools with Claude Code, another MCP app: on 26 December 2026 it found a fitting tender among 411 open ones and explained it. The tests also start the real program and talk to it.

## How the tracing works

A run can wait for days and continue in a new process. So each run gets its own id when it starts, and every later step uses it. That keeps the whole run on one page in Langfuse. Answers from our own cache are marked as "saved answer", because they cost nothing. If Langfuse can't be reached, you see a message and the agent goes on.

## How the demo works

The page `app.py` runs the same workflow as the command line. Only two things are different: the AI answers come from the folder `demo_answers`, and the date is always 26 December 2026, the day they were saved. Reading the PDFs, checking the quotes, the hard rules and the pauses happen live.

- **Why a replay?** Google's terms ask for the paid service if you offer an app to users in Europe. A replay also costs nothing and always works.
- **What you can't do:** ask for a change of the draft, or use your own documents. Both need new AI answers.
- **Nothing is polished.** You see the drafts as the AI wrote them. One says "Sie suchen den Wasserverband Beispieltal" (you are looking for the water company), which is nonsense. The checker compares facts with sources, so it lets such a sentence through.
- **It can't get out of date without a warning.** A saved answer fits only to exactly the same question. If someone changes an instruction, the company or a document, a test fails. `python -m synth.record` then saves new answers. On a pull request, the label `record-demo` does it with the real Gemini (37 calls) and prints the answers in the log.

Without Docker: `pip install -r requirements.txt`, then `streamlit run app.py`.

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
- The advice is only as good as the list of requirements. If the reader missed one, the advice misses it too.
- The claim checker compares with `profile.toml`. If something wrong stands there, the bid will say it.
- The draft is a plain start: it answers the requirements but does not write concepts, and it does not know prices.
- A tender with lots is handled as one. Partners (Bietergemeinschaft) and subcontractors are not considered.
- Claude Desktop sees only what is in your database. Run `python -m tender_agent.load` from time to time to get new tenders.
- Claude writes its own summary of what the tools return. Check important things in the documents.
- Some buyers leave out the value or the document link. We show `?` and do not guess.
