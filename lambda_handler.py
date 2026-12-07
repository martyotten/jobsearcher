"""
AWS Lambda entry point (for later; not needed to run locally).

When you're ready to move to AWS, this lets a scheduled EventBridge rule run
the same pipeline daily. Lambda can only write to /tmp, so the report is
written there and then uploaded to S3 if REPORT_BUCKET is set.
See "Moving to AWS later" in the README.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from job_research.pipeline import load_settings, run_pipeline

logging.getLogger().setLevel(logging.INFO)

CONFIG = Path(__file__).parent / "config" / "profile.yaml"


def handler(event, context):
    settings = load_settings(os.environ.get("PROFILE_PATH", CONFIG))
    briefs, paths = run_pipeline(settings, out_dir="/tmp/reports")

    bucket = os.environ.get("REPORT_BUCKET")
    if bucket:
        import boto3  # included in the Lambda Python runtime

        s3 = boto3.client("s3")
        for path in paths.values():
            s3.upload_file(str(path), bucket, f"reports/{path.name}")

    return {"shortlisted": len(briefs), "reports": [p.name for p in paths.values()]}
