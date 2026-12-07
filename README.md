# Job Research Agents

A three-agent pipeline, built on the Claude API, that finds job listings,
narrows them to the ones that really fit you, and writes interview prep for
each one.

```
 config/profile.yaml
        │
        ▼
┌───────────────┐   ~100s of    ┌───────────────┐   top 5-10   ┌──────────────────┐
│ 1. SEARCHER   │ ── listings ─►│ 2. REFINER    │ ── jobs ───► │ 3. TALKING POINTS│ ──► reports/jobs_<date>.md
│ plans queries,│               │ scores each   │              │ pitch, questions,│
│ calls job APIs│               │ job 0-100     │              │ gaps to address  │
└───────────────┘               └───────────────┘              └──────────────────┘
```

It runs on your computer first. It's structured so it can later run on AWS
Lambda on a daily schedule (see [Moving to AWS later](#moving-to-aws-later)).

## How it works

Each "agent" is a focused call to Claude with its own instructions (a system
prompt) and a fixed answer format (a Pydantic model). Plain Python runs them in
order and passes each one's output to the next. This style is called a
*workflow*: the code decides the steps, and Claude does the thinking inside
each step. It's the easiest kind of multi-agent system to understand and debug.

| Step | File | What Claude does | Effort |
|---|---|---|---|
| 1. Searcher | `job_research/agents/searcher.py` | Turns your profile into search strings and a title keyword filter. Python then calls the job APIs, drops stale or off-topic titles, and merges duplicates. | low |
| 2. Refiner | `job_research/agents/refiner.py` | Reads listings in batches of 15 and scores each against your titles, location, salary floor, must-haves and deal-breakers. Jobs scoring 70+ make the shortlist. | medium |
| 3. Talking points | `job_research/agents/talking_points.py` | For each shortlisted job: a short pitch, talking points tied to your resume, likely questions, questions to ask, and honest framing for gaps. | high |

Other files worth knowing:

- `job_research/llm.py` is the single place that calls Claude. It uses
  **structured outputs** (`output_format=` a Pydantic model), so answers always
  come back as validated objects, never free text you have to parse.
- `job_research/models.py` defines the data passed between agents.
- `job_research/sources/` has one small module per job source.
- `job_research/pipeline.py` wires the three agents together.

### Where the jobs come from

LinkedIn and Indeed forbid scraping and actively block bots, so this project
uses APIs instead:

| Source | Covers | Key needed? |
|---|---|---|
| [JSearch](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) (RapidAPI) | Aggregates LinkedIn, Indeed, Glassdoor, ZipRecruiter and more | Yes, free tier available |
| [Adzuna](https://developer.adzuna.com/) | Adzuna's own large job index | Yes, free |
| [Greenhouse](https://developers.greenhouse.io/job-board.html) | Any company hiring through Greenhouse | No |
| [Lever](https://github.com/lever/postings-api) | Any company hiring through Lever | No |

A source with no key is simply skipped, so you can start with only one.

## Setup

### 1. Install Python 3.12 (or anything 3.10+)

The Claude SDK needs **Python 3.10 or newer**. Check yours with:

```bash
python3 --version
```

**On a Mac**, the built-in `python3` is usually 3.9, which is too old: pip will
fail with `No matching distribution found for anthropic>=2.17.0`. Fix it by
installing a newer Python, either:

- the macOS installer from [python.org/downloads](https://www.python.org/downloads/)
  (after installing, open a **new** Terminal window), or
- Homebrew: `brew install python@3.12`

Then confirm `python3.12 --version` works.

### 2. Create a virtual environment and install

```bash
git clone https://github.com/martyotten/jobsearcher.git
cd jobsearcher

python3.12 -m venv .venv         # use the new Python, not plain python3
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python --version                 # should now say 3.12.x
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env             # then fill in the keys below
```

If you already made a `.venv` with the old Python, delete it first:
`deactivate; rm -rf .venv`, then run the steps above again.

### 3. Get your keys

1. **Claude.** Easiest: install the `ant` CLI and run `ant auth login`, which
   signs you in through your browser (this is a Claude Console account,
   separate from claude.ai). The code picks it up automatically. Or create an
   API key at [platform.claude.com](https://platform.claude.com/) under
   *API Keys* and put it in `.env` as `ANTHROPIC_API_KEY`.
   If you run this from Claude Code and it warns that its own `/login` is
   expiring, run `/login` first, so Claude Code doesn't switch to this
   Console sign-in.
2. **JSearch.** Sign up at [RapidAPI](https://rapidapi.com/), open the
   [JSearch page](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch),
   subscribe to the free Basic plan, and copy the `X-RapidAPI-Key` shown in the
   code samples into `.env` as `RAPIDAPI_KEY`.
3. **Adzuna.** Register at [developer.adzuna.com](https://developer.adzuna.com/),
   then copy your Application ID and Key into `ADZUNA_APP_ID` and
   `ADZUNA_APP_KEY`. Set `ADZUNA_COUNTRY` (`us`, `gb`, `ca`...) if you're not in the US.
4. **Greenhouse / Lever.** No keys. Add the companies you care about to
   `config/profile.yaml`.

### 4. Fill in your profile

Edit `config/profile.yaml`. It holds your target titles, seniority,
locations, salary floor, must-haves, deal-breakers and a resume summary. The
searcher plans from it, the refiner judges every listing against it, and the
talking-points coach draws on the resume. The better this file, the better the
shortlist.

Two settings give you direct control when results drift:

- `search_queries`: exact search strings to use instead of Claude's plan.
- `exclude_title_keywords`: words that drop a listing by its title
  (matched as whole words, so `cto` never matches "Director").

Executive roles at a particular company are often posted only on its own
careers site, so list target companies under `companies:` too.

## Run it

```bash
# 1. Try it first with the bundled sample listings (needs only Claude access).
#    They're made-up executive and non-executive roles, to show the filtering:
python run.py --sample

# 2. The real thing, using your job API keys:
python run.py
```

The report lands in `reports/jobs_<date>_<time>.md` (plus a `.json` copy).

Run the offline tests (no keys, no cost) with `pytest`.

### What it costs

Every run makes roughly 1 + (listings ÷ 15) + (shortlist size) Claude calls.
A typical run of ~100 listings and a 10-job shortlist is about 18 calls on
Claude Opus 5.5. To spend less, lower `max_shortlist`, raise `min_score`, or
set `CLAUDE_MODEL=claude-sonnet-5-5` in `.env`.

## Ideas for next steps

- **Remember what you've seen.** Save job ids between runs and skip ones
  already scored, so daily runs only pay for new listings.
- **Email the report** to yourself (Amazon SES on AWS, or SMTP locally).
- **Add a cover-letter agent** as step 4 for jobs you mark as "applying".

## Moving to AWS later

`lambda_handler.py` runs the same pipeline inside AWS Lambda and uploads the
report to S3. The rough plan when you're ready:

1. Package the code and `requirements.txt` as a Lambda (Python 3.12 runtime),
   with a timeout of 15 minutes and 512 MB memory.
2. Store keys in AWS Secrets Manager or Lambda environment variables.
3. Set `REPORT_BUCKET` to an S3 bucket the function can write to.
4. Add an **EventBridge Scheduler** schedule, e.g. `cron(0 8 * * ? *)` with time zone `America/Chicago` for 8 AM
   Central every day.

This step isn't built yet; ask and it can be added (for example with AWS SAM).
