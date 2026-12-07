"""
Offline tests: Claude and the job APIs are replaced with fakes, so these run
for free with no keys.  Run with:  pytest
"""

from pathlib import Path

import pytest

from job_research import pipeline
from job_research.agents import refiner, searcher, talking_points
from job_research.models import (
    JobListing,
    JobVerdict,
    RefinerResult,
    SearchPlan,
    TalkingPoints,
)

ROOT = Path(__file__).parent.parent


def fake_ask_claude(*, system, prompt, output, **kwargs):
    """Stands in for llm.ask_claude and returns a canned answer per agent."""
    if output is SearchPlan:
        return SearchPlan(
            queries=["backend engineer"], title_keywords=["backend", "software engineer"], exclude_keywords=[]
        )
    if output is RefinerResult:
        # Score every sample job: id 1 and 6 high, the rest low.
        verdicts = []
        for n in range(1, 7):
            job_id = f"sample:{n}"
            if f'"{job_id}"' in prompt:
                good = n in (1, 6)
                verdicts.append(
                    JobVerdict(
                        job_id=job_id,
                        score=90 if good else 30,
                        verdict="shortlist" if good else "skip",
                        reasons=["fits"],
                        concerns=[],
                    )
                )
        verdicts.append(JobVerdict(job_id="made-up", score=99, verdict="shortlist", reasons=[], concerns=[]))
        return RefinerResult(verdicts=verdicts)
    if output is TalkingPoints:
        return TalkingPoints(
            pitch="I build reliable Python services on AWS.",
            talking_points=["Rebuilt the order pipeline on AWS."],
            likely_questions=["Tell me about a scaling problem."],
            questions_to_ask=["What does success look like in 90 days?"],
            gaps_to_address=[],
        )
    raise AssertionError(f"unexpected output type {output}")


@pytest.fixture(autouse=True)
def no_real_claude(monkeypatch):
    for module in (searcher, refiner, talking_points):
        monkeypatch.setattr(module, "ask_claude", fake_ask_claude)


def test_sample_run_end_to_end(tmp_path):
    settings = pipeline.load_settings(ROOT / "config" / "profile.yaml")
    briefs, paths = pipeline.run_pipeline(settings, out_dir=tmp_path, sample_jobs=ROOT / "sample_data" / "jobs.json")

    assert [b.job.id for b in briefs] == ["sample:1", "sample:6"]  # made-up id ignored
    report = paths["markdown"].read_text()
    assert "Northwind Health Partners" in report and "Screened **6** listings" in report


def test_searcher_filters_and_dedupes(monkeypatch):
    def fake_jsearch(query, location, **kwargs):
        return [
            JobListing(id="jsearch:1", source="jsearch", title="Backend Engineer", company="Acme", description="short"),
            JobListing(id="adz:9", source="adzuna", title="Backend Engineer", company="ACME", description="much longer text"),
            JobListing(id="jsearch:2", source="jsearch", title="Sales Manager", company="Acme"),
            JobListing(id="jsearch:3", source="jsearch", title="Backend Engineer", company="Old Co", posted_at="2020-01-01T00:00:00Z"),
        ]

    monkeypatch.setattr(searcher, "search_jsearch", fake_jsearch)
    monkeypatch.setattr(searcher, "search_adzuna", lambda q, l, **kw: [])
    settings = pipeline.load_settings(ROOT / "config" / "profile.yaml")
    settings.profile.locations = []
    settings.profile.remote_ok = False

    jobs = searcher.run_searcher(settings.profile, [], [])
    assert [j.id for j in jobs] == ["adz:9"]  # sales dropped, stale dropped, duplicate merged


def test_title_match_is_whole_word():
    jobs = [
        JobListing(id="a", source="t", title="Director of Marketing", company="x"),
        JobListing(id="b", source="t", title="CTO", company="x"),
        JobListing(id="c", source="t", title="VP, Information Technology", company="x"),
        JobListing(id="d", source="t", title="IT Business Analyst", company="x"),
    ]
    kept = searcher._filter_titles(jobs, ["cto", "vp", "information technology"], ["analyst"])
    assert [j.id for j in kept] == ["b", "c"]  # "cto" must not match "DireCTOr"
