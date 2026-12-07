"""
AGENT 2: THE REFINER

Job: read every listing the searcher found and judge it against your profile
(titles, location, salary floor, must-haves, deal-breakers, resume). It gives
each job a 0-100 score and a verdict, and we keep the best ones.

Listings are sent in batches so one request never gets too large, and each
description is trimmed because the first few thousand characters carry the
signal (title, requirements, pay) while the rest is mostly boilerplate.
"""

from __future__ import annotations

import json
import logging

from ..llm import ask_claude
from ..models import JobListing, Profile, RefinerResult, ScoredJob

log = logging.getLogger(__name__)

SYSTEM = """You are a sharp, honest career advisor screening job
listings for one candidate. Judge each listing against the candidate's profile
and resume.

Check these first; failing any one means "skip" (score under 50):
- Level: the role must match the candidate's seniority. A role the candidate
  would have managed several levels down (e.g. a manager or individual
  contributor role for a VP/C-level candidate) is a skip, however good the
  company or the keywords.
- Field: the role must be in the candidate's functional area (for example
  technology leadership), not just mention it in passing.
- Location: on-site or hybrid outside the candidate's locations is a skip
  unless the listing allows remote work and the candidate is open to remote.
- Deal-breakers and pay clearly below the floor.

Then score the rest:
- 80-100 shortlist: right level and field, scope and responsibilities that match
  what the resume shows the candidate has done, must-haves met.
- 50-79 maybe: right level, but a notable gap or unknown (industry, scope, pay).

Be strict: a shortlist the candidate can trust is worth more than a long one.
Missing information (e.g. no salary listed) is a concern, not a reason to skip.
Return exactly one verdict per listing, using the listing's id as job_id."""


def run_refiner(
    profile: Profile,
    jobs: list[JobListing],
    batch_size: int = 15,
    min_score: int = 70,
    max_shortlist: int = 10,
) -> list[ScoredJob]:
    by_id = {job.id: job for job in jobs}
    scored: list[ScoredJob] = []

    for start in range(0, len(jobs), batch_size):
        batch = jobs[start : start + batch_size]
        log.info("Refiner: scoring jobs %d-%d of %d", start + 1, start + len(batch), len(jobs))
        result = ask_claude(
            system=SYSTEM,
            prompt=_build_prompt(profile, batch),
            output=RefinerResult,
            effort="medium",
        )
        for verdict in result.verdicts:
            if verdict.job_id in by_id:  # ignore any id Claude made up
                scored.append(ScoredJob(job=by_id[verdict.job_id], verdict=verdict))

    scored.sort(key=lambda s: s.verdict.score, reverse=True)
    shortlist = [s for s in scored if s.verdict.score >= min_score and s.verdict.verdict != "skip"]
    log.info("Refiner: %d of %d jobs made the shortlist", len(shortlist), len(jobs))
    return shortlist[:max_shortlist]


def _build_prompt(profile: Profile, batch: list[JobListing]) -> str:
    listings = [
        {
            "id": j.id,
            "title": j.title,
            "company": j.company,
            "location": j.location,
            "remote": j.remote,
            "salary": _salary(j),
            "description": j.description[:3500],
        }
        for j in batch
    ]
    return (
        "<profile>\n"
        f"{profile.model_dump_json(indent=2)}\n"
        "</profile>\n\n"
        "<listings>\n"
        f"{json.dumps(listings, indent=2)}\n"
        "</listings>"
    )


def _salary(job: JobListing) -> str:
    if job.salary_min or job.salary_max:
        return f"{job.salary_min or '?'} - {job.salary_max or '?'}"
    return "not stated"
