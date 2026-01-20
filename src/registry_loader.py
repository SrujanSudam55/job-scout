from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import pandas as pd

from .models import CompanySource


REQUIRED_COLUMNS = [
    "company_name",
    "career_url",
    "industries",
    "markets",
    "ats_type",
    "active",
]


def _split_tags(value: str) -> List[str]:
    if value is None:
        return []
    parts = [p.strip() for p in str(value).split(",")]
    return [p for p in parts if p]


def _parse_active(value: str) -> bool:
    v = str(value).strip().lower()
    return v in {"yes", "y", "true", "1"}


def load_company_sources_from_excel(excel_path: str) -> List[CompanySource]:
    df = pd.read_excel(excel_path)

    # Validate schema
    cols = {c.strip(): c for c in df.columns}
    missing = [c for c in REQUIRED_COLUMNS if c not in cols]
    if missing:
        raise ValueError(
            f"Missing required columns in {excel_path}: {missing}. "
            f"Found columns: {list(df.columns)}"
        )

    # Normalize column names (strip)
    df = df.rename(columns={original: original.strip() for original in df.columns})

    sources: List[CompanySource] = []

    for idx, row in df.iterrows():
        company_name = str(row["company_name"]).strip()
        career_url = str(row["career_url"]).strip()

        if not company_name or company_name.lower() == "nan":
            continue
        if not career_url or career_url.lower() == "nan":
            continue

        industries = _split_tags(row["industries"])
        markets = _split_tags(row["markets"])
        ats_type = str(row["ats_type"]).strip().lower()
        active = _parse_active(row["active"])

        notes = None
        if "notes" in df.columns:
            notes_val = row.get("notes")
            if notes_val is not None and str(notes_val).strip().lower() != "nan":
                notes = str(notes_val).strip()

        sources.append(
            CompanySource(
                company_name=company_name,
                career_url=career_url,
                industries=industries,
                markets=markets,
                ats_type=ats_type or "unknown",
                active=active,
                notes=notes,
            )
        )

    return sources
