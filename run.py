"""
Run the job research pipeline from your terminal.

    python run.py                 # real search using your API keys
    python run.py --sample        # demo: skip job APIs, use sample_data/jobs.json
    python run.py --config my.yaml --out reports/
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from dotenv import load_dotenv

from job_research.pipeline import load_settings, run_pipeline

HERE = Path(__file__).parent


def main() -> None:
    parser = argparse.ArgumentParser(description="Find, filter and prep for jobs with Claude.")
    parser.add_argument("--config", default=HERE / "config" / "profile.yaml", help="Profile YAML file")
    parser.add_argument("--out", default=HERE / "reports", help="Folder for the reports")
    parser.add_argument("--sample", action="store_true", help="Use sample listings instead of job APIs")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show debug logs")
    args = parser.parse_args()

    load_dotenv(HERE / ".env")  # reads API keys from .env if present
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
    # The HTTP libraries are chatty at INFO; keep the log about our agents.
    for noisy in ("httpx", "urllib3", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    settings = load_settings(args.config)
    log = logging.getLogger("run")
    log.info("Profile: %s from %s", settings.profile.name, args.config)
    log.info("Target titles: %s", ", ".join(settings.profile.target_titles))
    sample = HERE / "sample_data" / "jobs.json" if args.sample else None
    briefs, paths = run_pipeline(settings, out_dir=args.out, sample_jobs=sample)

    print(f"\nDone: {len(briefs)} shortlisted jobs.")
    print(f"Report: {paths['markdown']}  (each run writes a new file; older ones stay in the folder)")


if __name__ == "__main__":
    main()
