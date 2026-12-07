"""Lever public postings: https://github.com/lever/postings-api

No key needed. List company slugs in config/profile.yaml under companies.lever.
The slug is the part after jobs.lever.co/, e.g. https://jobs.lever.co/spotify -> "spotify".
"""

from __future__ import annotations

from datetime import datetime, timezone

import requests

from ..models import JobListing


def fetch_lever(company: str) -> list[JobListing]:
    resp = requests.get(f"https://api.lever.co/v0/postings/{company}", params={"mode": "json"}, timeout=30)
    resp.raise_for_status()

    jobs = []
    for item in resp.json():
        created_ms = item.get("createdAt")
        posted = datetime.fromtimestamp(created_ms / 1000, tz=timezone.utc).isoformat() if created_ms else ""
        cats = item.get("categories") or {}
        jobs.append(
            JobListing(
                id=f"lever:{company}:{item.get('id')}",
                source="lever",
                title=item.get("text") or "",
                company=company,
                location=cats.get("location") or "",
                remote=(item.get("workplaceType") == "remote") if item.get("workplaceType") else None,
                url=item.get("hostedUrl") or "",
                posted_at=posted,
                description=item.get("descriptionPlain") or "",
            )
        )
    return jobs
