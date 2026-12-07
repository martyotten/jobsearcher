"""
AGENT 1: THE SEARCHER

Job: turn your profile into searches, run them against every configured job
source, and hand back one de-duplicated list of listings.

Claude's part is small but useful: it reads your profile and writes good
search strings (synonyms, adjacent titles) plus a keyword list we use to throw
out obviously irrelevant titles before paying for Claude to read them.
The actual fetching is plain Python, because calling an API doesn't need AI.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from ..llm import ask_claude
from ..models import JobListing, Profile, SearchPlan
from ..sources import fetch_greenhouse, fetch_lever, search_adzuna, search_jsearch

log = logging.getLogger(__name__)

SYSTEM = """You are a recruiter and job-search specialist. Given a
candidate profile, plan searches for job boards that find roles at the
candidate's level, in their field.

- queries: 3-5 concise search strings a recruiter would type into a job board.
  Match the candidate's seniority exactly: for an executive, search executive
  titles (e.g. "Chief Information Officer", "VP Information Technology"), never
  the titles of the people they would manage. Cover the target titles and close
  variants. Do not include locations; those are added separately.
- title_keywords: 8-20 lowercase words or short phrases. A listing is kept only
  if its title contains at least one of them as whole words. Include common
  abbreviations and variants (e.g. "cio", "chief information officer",
  "vice president", "vp", "svp", "head of").
- exclude_keywords: 5-15 lowercase words or short phrases that mark a title as
  the wrong level or field for this candidate (e.g. for an executive: "intern",
  "junior", "analyst", "specialist", "coordinator", "administrator", "developer").
  Be careful not to exclude words that appear in good titles."""


def plan_searches(profile: Profile) -> SearchPlan:
    prompt = (
        f"Target titles: {', '.join(profile.target_titles)}\n"
        f"Seniority: {profile.seniority or 'not stated'}\n"
        f"Preferred industries: {', '.join(profile.industries) or 'any'}\n"
        f"Must-haves: {', '.join(profile.must_haves) or 'none'}\n"
        f"Resume summary:\n{profile.resume[:4000]}"
    )
    # A simple planning task, so low effort keeps it fast and cheap.
    plan = ask_claude(system=SYSTEM, prompt=prompt, output=SearchPlan, effort="low", max_tokens=4000)

    # Your own settings in profile.yaml win over Claude's plan.
    if profile.search_queries:
        plan.queries = list(profile.search_queries)
    plan.exclude_keywords = [*plan.exclude_keywords, *profile.exclude_title_keywords]
    return plan


def run_searcher(
    profile: Profile,
    greenhouse_boards: list[str],
    lever_companies: list[str],
    max_queries: int = 4,
    max_age_days: int = 30,
) -> list[JobListing]:
    plan = plan_searches(profile)
    log.info("Search plan: queries=%s", plan.queries)
    log.info("Keep titles with: %s", plan.title_keywords)
    log.info("Drop titles with: %s", plan.exclude_keywords)

    locations = profile.locations or [""]
    if profile.remote_ok and "remote" not in [l.lower() for l in locations]:
        locations = [*locations, "Remote"]

    # JSearch only knows a few date windows; pick the one that covers max_age_days.
    date_posted = "week" if max_age_days <= 7 else "month" if max_age_days <= 31 else "all"

    found: list[JobListing] = []

    # 1) Aggregator APIs: one request per (query, location) pair.
    for query in plan.queries[:max_queries]:
        for location in locations:
            try:
                found += search_jsearch(query, location, date_posted=date_posted)
            except Exception as exc:  # one failing source shouldn't stop the run
                log.warning("JSearch failed for %r in %r: %s", query, location, exc)
            try:
                found += search_adzuna(query, location, max_days_old=max_age_days)
            except Exception as exc:
                log.warning("Adzuna failed for %r in %r: %s", query, location, exc)

    # 2) Company boards: fetch everything, we filter by title below.
    for board in greenhouse_boards:
        try:
            found += fetch_greenhouse(board)
        except Exception as exc:
            log.warning("Greenhouse board %r failed: %s", board, exc)
    for company in lever_companies:
        try:
            found += fetch_lever(company)
        except Exception as exc:
            log.warning("Lever company %r failed: %s", company, exc)

    log.info("Fetched %d raw listings", len(found))
    jobs = _filter_age(found, max_age_days)
    jobs = _filter_titles(jobs, plan.title_keywords, plan.exclude_keywords)
    jobs = _dedupe(jobs)
    log.info("%d listings left after title filter and de-duplication", len(jobs))
    return jobs


def _has_phrase(title: str, phrase: str) -> bool:
    """Whole-word match, so "cto" matches "CTO" but not "Director"."""
    return re.search(rf"\b{re.escape(phrase.lower())}\b", title.lower()) is not None


def _filter_titles(jobs: list[JobListing], keywords: list[str], exclude: list[str] = ()) -> list[JobListing]:
    kept = []
    for job in jobs:
        if keywords and not any(_has_phrase(job.title, k) for k in keywords):
            continue
        if any(_has_phrase(job.title, x) for x in exclude):
            continue
        kept.append(job)
    return kept


def _filter_age(jobs: list[JobListing], max_age_days: int) -> list[JobListing]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    kept = []
    for job in jobs:
        try:
            posted = datetime.fromisoformat(job.posted_at.replace("Z", "+00:00"))
            if posted.tzinfo is None:
                posted = posted.replace(tzinfo=timezone.utc)
            if posted < cutoff:
                continue
        except ValueError:
            pass  # unknown date: keep it
        kept.append(job)
    return kept


def _dedupe(jobs: list[JobListing]) -> list[JobListing]:
    """The same job often appears on several boards. Keep the copy with the
    longest description."""
    best: dict[tuple[str, str], JobListing] = {}
    for job in jobs:
        key = (job.title.lower().strip(), job.company.lower().strip())
        if key not in best or len(job.description) > len(best[key].description):
            best[key] = job
    return list(best.values())
