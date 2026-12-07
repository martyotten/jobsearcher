"""Adzuna: https://developer.adzuna.com/

Needs ADZUNA_APP_ID and ADZUNA_APP_KEY (free sign-up).
ADZUNA_COUNTRY picks the country site: us, gb, ca, au, de, ... (default us).
Adzuna's descriptions are short snippets; the refiner still works with them.
"""

from __future__ import annotations

import os

import requests

from ..models import JobListing


def search_adzuna(query: str, location: str = "", max_days_old: int = 7) -> list[JobListing]:
    app_id, app_key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not (app_id and app_key):
        return []

    country = os.environ.get("ADZUNA_COUNTRY", "us")
    params = {
        "app_id": app_id,
        "app_key": app_key,
        "what": query,
        "results_per_page": 25,
        "max_days_old": max_days_old,
    }
    # Adzuna wants a place name here; "Remote" isn't a place, so leave it out.
    if location and location.lower() != "remote":
        params["where"] = location

    resp = requests.get(f"https://api.adzuna.com/v1/api/jobs/{country}/search/1", params=params, timeout=30)
    resp.raise_for_status()

    return [
        JobListing(
            id=f"adzuna:{item.get('id')}",
            source="adzuna",
            title=item.get("title") or "",
            company=(item.get("company") or {}).get("display_name", ""),
            location=(item.get("location") or {}).get("display_name", ""),
            salary_min=item.get("salary_min"),
            salary_max=item.get("salary_max"),
            url=item.get("redirect_url") or "",
            posted_at=item.get("created") or "",
            description=item.get("description") or "",
        )
        for item in resp.json().get("results", [])
    ]
