"""
The pipeline: runs the three agents in order and writes a report.

This is a "workflow" style multi-agent system: plain Python decides the order
(search -> refine -> prep) and passes each agent's output to the next. Each
agent is a focused Claude call with its own instructions. That makes it easy
to debug: you can inspect, save or replace the data between any two steps.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .agents import run_refiner, run_searcher, run_talking_points
from .models import JobBrief, JobListing, Profile
from .report import write_reports

log = logging.getLogger(__name__)


@dataclass
class Settings:
    """Everything in config/profile.yaml."""

    profile: Profile
    greenhouse_boards: list[str] = field(default_factory=list)
    lever_companies: list[str] = field(default_factory=list)
    max_queries: int = 3
    max_age_days: int = 14
    min_score: int = 70
    max_shortlist: int = 10


def load_settings(path: str | Path) -> Settings:
    data = yaml.safe_load(Path(path).read_text())
    companies = data.get("companies") or {}
    search = data.get("search") or {}
    return Settings(
        profile=Profile(**data["profile"]),
        greenhouse_boards=companies.get("greenhouse") or [],
        lever_companies=companies.get("lever") or [],
        max_queries=search.get("max_queries", 3),
        max_age_days=search.get("max_age_days", 14),
        min_score=search.get("min_score", 70),
        max_shortlist=search.get("max_shortlist", 10),
    )


def run_pipeline(
    settings: Settings,
    out_dir: str | Path = "reports",
    sample_jobs: Path | None = None,
) -> tuple[list[JobBrief], dict[str, Path]]:
    profile = settings.profile

    # ---- Agent 1: search ------------------------------------------------- #
    if sample_jobs:
        # Demo mode: skip the job APIs and use a saved list of listings.
        jobs = [JobListing(**j) for j in json.loads(Path(sample_jobs).read_text())]
        log.info("Loaded %d sample listings from %s", len(jobs), sample_jobs)
    else:
        jobs = run_searcher(
            profile,
            settings.greenhouse_boards,
            settings.lever_companies,
            max_queries=settings.max_queries,
            max_age_days=settings.max_age_days,
        )
    if not jobs:
        log.warning("No listings found. Check your API keys and company lists in the config.")

    # ---- Agent 2: refine ------------------------------------------------- #
    shortlist = run_refiner(
        profile, jobs, min_score=settings.min_score, max_shortlist=settings.max_shortlist
    ) if jobs else []

    # ---- Agent 3: talking points ----------------------------------------- #
    briefs = run_talking_points(profile, shortlist)

    paths = write_reports(briefs, total_found=len(jobs), out_dir=out_dir)
    return briefs, paths
