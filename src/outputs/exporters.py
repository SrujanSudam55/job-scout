from __future__ import annotations

import os
from dataclasses import asdict
from datetime import datetime
from typing import List

import pandas as pd

from ..matching.ranker import RankedJob


def _safe_filename(text: str) -> str:
    text = "".join(c if c.isalnum() or c in (" ", "-", "_") else "_" for c in text)
    text = "_".join(text.split())
    return text[:80] if len(text) > 80 else text


def export_ranked_jobs_csv(
    outputs_dir: str,
    role_name: str,
    ranked: List[RankedJob],
    top_n: int = 20,
) -> dict:
    """
    Writes two CSVs:
    - top N
    - full list

    Returns paths.
    """
    os.makedirs(outputs_dir, exist_ok=True)

    date_str = datetime.now().strftime("%Y-%m-%d")
    role_slug = _safe_filename(role_name.lower())

    top_path = os.path.join(outputs_dir, f"{date_str}_{role_slug}_top{top_n}.csv")
    all_path = os.path.join(outputs_dir, f"{date_str}_{role_slug}_all.csv")

    def to_row(r: RankedJob) -> dict:
        j = r.job
        return {
            "score": round(r.score, 6),
            "reason": r.reason,
            "job_title": j.job_title,
            "company": j.source_company,
            "location": j.job_location_text,
            "job_url": j.job_url,
            "source_career_url": j.source_career_url,
            "markets": ", ".join(j.markets or []),
            "industries": ", ".join(j.industries or []),
            "first_seen_at": j.first_seen_at.isoformat(timespec="seconds") if j.first_seen_at else "",
            "last_seen_at": j.last_seen_at.isoformat(timespec="seconds") if j.last_seen_at else "",
        }

    df_all = pd.DataFrame([to_row(r) for r in ranked])
    df_top = df_all.head(top_n)

    df_top.to_csv(top_path, index=False, encoding="utf-8")
    df_all.to_csv(all_path, index=False, encoding="utf-8")

    return {"top_csv": top_path, "all_csv": all_path}
