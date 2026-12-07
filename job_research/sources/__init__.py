"""
Job sources. Each module exposes one function that returns list[JobListing].

We use official APIs and public job-board feeds instead of scraping sites like
LinkedIn or Indeed, whose terms forbid scraping and which block bots.

  jsearch     RapidAPI aggregator that covers LinkedIn, Indeed, Glassdoor, ZipRecruiter...
  adzuna      Adzuna's free job search API
  greenhouse  Public job boards of companies that hire through Greenhouse
  lever       Public job boards of companies that hire through Lever

A source whose API key is missing is skipped, so you can start with just one.
"""

import html
import re

from .adzuna import search_adzuna
from .greenhouse import fetch_greenhouse
from .jsearch import search_jsearch
from .lever import fetch_lever

__all__ = ["search_jsearch", "search_adzuna", "fetch_greenhouse", "fetch_lever", "strip_html"]


def strip_html(text: str) -> str:
    """Turn an HTML job description into plain text (good enough for Claude)."""
    text = html.unescape(text or "")
    text = re.sub(r"<(br|/p|/li|/h\d)[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()
