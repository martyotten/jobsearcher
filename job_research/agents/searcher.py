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
from datetime import datetime, timedelta, timezone

from ..llm import ask_claude
from ..models import JobListing, Profile, SearchPlan
from ..sources import fetch_greenhouse, fetch_lever, search_adzuna, search_jsearch

log = logging.getLogger(__name__)

SYSTEM = """You are a job-search specialist. Given a candidate profile, plan searches
for job boards.

- queries: 2-4 concise search strings a recruiter would type into a job board.
  Cover the target titles and close variants (seniority levels, common synonyms).
  Do not include locations; those are added separately.
- title_keywords: 5-15 lowercase words or short phrases. A listing is kept only if
  its title contains at least one of them, so make them broad enough not to lose
  good matches (e.g. "data engineer", "analytics engineer", "etl")."""


def plan_searches(profile: Profile) -> SearchPlan:
    prompt = (
        f"Target titles: {', '.join(profile.target_titles)}\n"
        f"Must-haves: {', '.join(profile.must_haves) or 'none'}\n"
        f"Resume summary:\n{profile.resume[:3000]}"
    )
    # A simple planning task, so low effort keeps it fast and cheap.
    return ask_claude(system=SYSTEM, prompt=prompt, output=SearchPlan, effort="low", max_tokens=4000)


def run_searcher(
    profile: Profile,
    greenhouse_boards: list[str],
    lever_companies: list[str],
    max_queries: int = 3,
    max_age_days: int = 14,
) -> list[JobListing]:
    plan = plan_searches(profile)
    log.info("Search plan: queries=%s keywords=%s", plan.queries, plan.title_keywords)

    locations = profile.locations or [""]
    if profile.remote_ok and "remote" not in [l.lower() for l in locations]:
        locations = [*locations, "Remote"]

    found: list[JobListing] = []

    # 1) Aggregator APIs: one request per (query, location) pair.
    for query in plan.queries[:max_queries]:
        for location in locations:
            for name, search in (("JSearch", search_jsearch), ("Adzuna", search_adzuna)):
                try:
                    found += search(query, location)
                except Exception as exc:  # one failing source shouldn't stop the run
                    log.warning("%s failed for %r in %r: %s", name, query, location, exc)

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
    jobs = _dedupe(_filter_titles(_filter_age(found, max_age_days), plan.title_keywords))
    log.info("%d listings left after title filter and de-duplication", len(jobs))
    return jobs


def _filter_titles(jobs: list[JobListing], keywords: list[str]) -> list[JobListing]:
    if not keywords:
        return jobs
    kws = [k.lower() for k in keywords]
    return [j for j in jobs if any(k in j.title.lower() for k in kws)]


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
