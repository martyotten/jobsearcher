"""Greenhouse public job boards: https://developers.greenhouse.io/job-board.html

No key needed. List company "board tokens" in config/profile.yaml under
companies.greenhouse. The token is the last part of the company's careers URL,
e.g. https://boards.greenhouse.io/airbnb  ->  "airbnb".
"""

from __future__ import annotations

import requests

from ..models import JobListing


def fetch_greenhouse(board_token: str) -> list[JobListing]:
    from . import strip_html  # local import avoids a circular import

    resp = requests.get(
        f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs",
        params={"content": "true"},  # include the full description
        timeout=30,
    )
    resp.raise_for_status()

    return [
        JobListing(
            id=f"greenhouse:{board_token}:{item.get('id')}",
            source="greenhouse",
            title=item.get("title") or "",
            company=item.get("company_name") or board_token,
            location=(item.get("location") or {}).get("name", ""),
            url=item.get("absolute_url") or "",
            posted_at=item.get("updated_at") or "",
            description=strip_html(item.get("content") or ""),
        )
        for item in resp.json().get("jobs", [])
    ]
