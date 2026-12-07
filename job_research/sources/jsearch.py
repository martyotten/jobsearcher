"""JSearch (via RapidAPI): https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch

Needs RAPIDAPI_KEY. The free tier allows a limited number of requests a month,
so the searcher sends only a few queries per run.
"""

from __future__ import annotations

import os

import requests

from ..models import JobListing

URL = "https://jsearch.p.rapidapi.com/search"


def search_jsearch(query: str, location: str = "", date_posted: str = "week") -> list[JobListing]:
    key = os.environ.get("RAPIDAPI_KEY")
    if not key:
        return []

    if location.lower() == "remote":
        full_query = f"{query} remote"
    elif location:
        full_query = f"{query} in {location}"
    else:
        full_query = query
    resp = requests.get(
        URL,
        headers={"X-RapidAPI-Key": key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"},
        params={"query": full_query, "page": 1, "num_pages": 1, "date_posted": date_posted},
        timeout=30,
    )
    resp.raise_for_status()

    jobs = []
    for item in resp.json().get("data", []):
        place = ", ".join(p for p in (item.get("job_city"), item.get("job_state"), item.get("job_country")) if p)
        jobs.append(
            JobListing(
                id=f"jsearch:{item.get('job_id')}",
                source=f"jsearch/{item.get('job_publisher') or 'unknown'}",
                title=item.get("job_title") or "",
                company=item.get("employer_name") or "",
                location=place,
                remote=item.get("job_is_remote"),
                salary_min=item.get("job_min_salary"),
                salary_max=item.get("job_max_salary"),
                url=item.get("job_apply_link") or "",
                posted_at=item.get("job_posted_at_datetime_utc") or "",
                description=item.get("job_description") or "",
            )
        )
    return jobs
