"""
AGENT 3: THE TALKING-POINTS COACH

Job: for each shortlisted job, write prep notes you can use in a cover note,
a recruiter call or an interview: a short pitch, talking points that tie your
resume to the job, likely questions, questions to ask, and gaps to address.

This step runs once per job with the full description, so it gets a higher
effort level: it's the output you'll actually read.
"""

from __future__ import annotations

import logging

from ..llm import ask_claude
from ..models import JobBrief, Profile, ScoredJob, TalkingPoints

log = logging.getLogger(__name__)

SYSTEM = """You are an interview coach preparing a candidate for one specific job.

Ground everything in the candidate's actual resume: never invent experience,
numbers or skills they don't have. Where the job asks for something the resume
doesn't show, put it under gaps_to_address with an honest way to frame it.
Write talking points as concrete statements the candidate could say out loud,
naming the relevant project or result from their resume. Keep each item to one
or two sentences."""


def run_talking_points(profile: Profile, shortlist: list[ScoredJob]) -> list[JobBrief]:
    briefs = []
    for i, item in enumerate(shortlist, 1):
        job = item.job
        log.info("Talking points %d/%d: %s at %s", i, len(shortlist), job.title, job.company)
        prompt = (
            f"<resume>\n{profile.resume}\n</resume>\n\n"
            f"<job>\nTitle: {job.title}\nCompany: {job.company}\nLocation: {job.location}\n\n"
            f"{job.description[:12000]}\n</job>\n\n"
            f"<screening_notes>\nFit score: {item.verdict.score}\n"
            f"Strengths: {'; '.join(item.verdict.reasons)}\n"
            f"Concerns: {'; '.join(item.verdict.concerns)}\n</screening_notes>"
        )
        prep = ask_claude(system=SYSTEM, prompt=prompt, output=TalkingPoints, effort="high")
        briefs.append(JobBrief(job=job, verdict=item.verdict, prep=prep))
    return briefs
