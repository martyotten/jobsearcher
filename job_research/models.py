"""
Data shapes that flow through the pipeline.

    Profile  ──►  Searcher  ──►  list[JobListing]
                                     │
                                     ▼
                  Refiner   ──►  list[ScoredJob]   (the shortlist)
                                     │
                                     ▼
              Talking points ──►  list[JobBrief]   (shortlist + prep notes)

We use Pydantic models for two reasons:
  1. They validate data coming back from job APIs and from Claude.
  2. The Claude SDK can turn a Pydantic model into a JSON schema and force
     Claude's answer to match it ("structured outputs"), so we never have to
     hand-parse free text.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- #
# Your profile (loaded from config/profile.yaml)
# --------------------------------------------------------------------------- #
class Profile(BaseModel):
    name: str = "Your Name"
    target_titles: list[str]
    # e.g. "Executive (VP / C-level)" or "Senior individual contributor".
    # The refiner skips roles clearly above or below this level.
    seniority: str = ""
    industries: list[str] = Field(default_factory=list)  # preferred, not required
    locations: list[str] = Field(default_factory=list)
    remote_ok: bool = True
    salary_floor: int | None = None
    must_haves: list[str] = Field(default_factory=list)
    nice_to_haves: list[str] = Field(default_factory=list)
    deal_breakers: list[str] = Field(default_factory=list)
    resume: str = ""
    # Optional manual control over the searcher. Leave empty to let Claude plan.
    search_queries: list[str] = Field(default_factory=list)
    exclude_title_keywords: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Agent 1 output: a raw job listing, normalized across every job source
# --------------------------------------------------------------------------- #
class JobListing(BaseModel):
    id: str                      # "<source>:<source's own id>", unique across sources
    source: str                  # jsearch | adzuna | greenhouse | lever | sample
    title: str
    company: str
    location: str = ""
    remote: bool | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    url: str = ""
    posted_at: str = ""
    description: str = ""


# Claude's answer when the searcher asks it to plan searches.
class SearchPlan(BaseModel):
    queries: list[str] = Field(description="Job-board search strings, e.g. 'senior data engineer'")
    title_keywords: list[str] = Field(
        description="Lowercase words or phrases; a listing whose title contains none of them is dropped"
    )
    exclude_keywords: list[str] = Field(
        description="Lowercase words or phrases; a listing whose title contains any of them is dropped"
    )


# --------------------------------------------------------------------------- #
# Agent 2 output: Claude's verdict on one listing
# --------------------------------------------------------------------------- #
class JobVerdict(BaseModel):
    job_id: str
    score: int = Field(description="0-100 fit score against the profile")
    verdict: Literal["shortlist", "maybe", "skip"]
    reasons: list[str] = Field(description="Why it fits, 1-3 short bullets")
    concerns: list[str] = Field(description="Gaps or red flags, 0-3 short bullets")


class RefinerResult(BaseModel):
    verdicts: list[JobVerdict]


class ScoredJob(BaseModel):
    job: JobListing
    verdict: JobVerdict


# --------------------------------------------------------------------------- #
# Agent 3 output: interview / outreach prep for one shortlisted job
# --------------------------------------------------------------------------- #
class TalkingPoints(BaseModel):
    pitch: str = Field(description="A 2-3 sentence 'why me for this role' pitch in first person")
    talking_points: list[str] = Field(description="3-5 points linking the resume to the job's needs")
    likely_questions: list[str] = Field(description="3-5 questions the interviewer will probably ask")
    questions_to_ask: list[str] = Field(description="3 smart questions to ask them")
    gaps_to_address: list[str] = Field(description="Weak spots and how to frame them honestly")


class JobBrief(BaseModel):
    job: JobListing
    verdict: JobVerdict
    prep: TalkingPoints
