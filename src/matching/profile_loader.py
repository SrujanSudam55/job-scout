from __future__ import annotations

import os
from typing import List, Optional

import yaml

from ..models import RoleProfile


def _read_text_file(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def load_role_profiles(role_profiles_dir: str) -> List[RoleProfile]:
    """
    Loads all .yaml/.yml files in data/role_profiles into RoleProfile objects.

    Phase 1 rules:
    - cv_text can be embedded directly in YAML
    - cv_file is supported only for .txt files (PDF/DOCX later)
    """
    profiles: List[RoleProfile] = []

    if not os.path.isdir(role_profiles_dir):
        return profiles

    for fname in os.listdir(role_profiles_dir):
        if not fname.lower().endswith((".yaml", ".yml")):
            continue

        path = os.path.join(role_profiles_dir, fname)
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        role_name = str(data.get("role_name") or "").strip()
        if not role_name:
            continue

        target_markets = data.get("target_markets") or []
        target_industries = data.get("target_industries") or []
        jd_examples = data.get("jd_examples") or []

        cv_text = data.get("cv_text")
        cv_file = data.get("cv_file")

        # If cv_file is provided and cv_text is not, read plain text file (Phase 1)
        if (not cv_text) and cv_file:
            cv_path = str(cv_file).strip()
            if not os.path.isabs(cv_path):
                # Relative to repo root is fine; also handle relative to role profile folder
                cv_path_alt = os.path.join(role_profiles_dir, cv_path)
                cv_path = cv_path_alt

            if os.path.exists(cv_path) and cv_path.lower().endswith(".txt"):
                cv_text = _read_text_file(cv_path)

        profiles.append(
            RoleProfile(
                role_name=role_name,
                target_markets=[str(x).strip() for x in target_markets if str(x).strip()],
                target_industries=[str(x).strip() for x in target_industries if str(x).strip()],
                jd_examples=[str(x).strip() for x in jd_examples if str(x).strip()],
                cv_text=str(cv_text).strip() if isinstance(cv_text, str) and cv_text.strip() else None,
                cv_file=str(cv_file).strip() if isinstance(cv_file, str) and str(cv_file).strip() else None,
            )
        )

    return profiles
