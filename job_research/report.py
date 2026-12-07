"""Write the final shortlist as a readable Markdown report plus a JSON copy."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .models import JobBrief


def write_reports(briefs: list[JobBrief], total_found: int, out_dir: str | Path) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")

    md_path = out / f"jobs_{stamp}.md"
    json_path = out / f"jobs_{stamp}.json"
    md_path.write_text(render_markdown(briefs, total_found))
    json_path.write_text(json.dumps([b.model_dump() for b in briefs], indent=2))
    return {"markdown": md_path, "json": json_path}


def render_markdown(briefs: list[JobBrief], total_found: int) -> str:
    lines = [
        f"# Job shortlist, {datetime.now():%B %d, %Y}",
        "",
        f"Screened **{total_found}** listings; **{len(briefs)}** made the shortlist.",
        "",
    ]
    for i, b in enumerate(briefs, 1):
        j, v, p = b.job, b.verdict, b.prep
        lines += [
            f"## {i}. {j.title} at {j.company} (fit {v.score}/100)",
            "",
            f"{j.location or 'Location not stated'} · source: {j.source}"
            + (f" · [view listing]({j.url})" if j.url else ""),
            "",
            "**Why it fits:** " + "; ".join(v.reasons),
            "",
        ]
        if v.concerns:
            lines += ["**Watch out for:** " + "; ".join(v.concerns), ""]
        lines += [f"**Your pitch:** {p.pitch}", "", "**Talking points**", ""]
        lines += [f"- {t}" for t in p.talking_points]
        lines += ["", "**Questions they may ask**", ""] + [f"- {q}" for q in p.likely_questions]
        lines += ["", "**Questions to ask them**", ""] + [f"- {q}" for q in p.questions_to_ask]
        if p.gaps_to_address:
            lines += ["", "**Gaps and how to frame them**", ""] + [f"- {g}" for g in p.gaps_to_address]
        lines += ["", "---", ""]
    return "\n".join(lines)
