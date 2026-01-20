from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Paths:
    project_root: str
    data_dir: str
    sources_excel: str
    role_profiles_dir: str
    outputs_dir: str
    db_path: str
    logs_dir: str


def get_paths() -> Paths:
    """
    Central place for paths. Keeps main.py clean and makes Phase 2 migration easier.
    """
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    data_dir = os.path.join(project_root, "data")
    sources_excel = os.path.join(data_dir, "sources.xlsx")
    role_profiles_dir = os.path.join(data_dir, "role_profiles")
    outputs_dir = os.path.join(data_dir, "outputs")

    db_path = os.path.join(project_root, "db", "job_scout.sqlite")
    logs_dir = os.path.join(project_root, "logs")

    # Ensure folders exist
    os.makedirs(outputs_dir, exist_ok=True)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    os.makedirs(logs_dir, exist_ok=True)

    return Paths(
        project_root=project_root,
        data_dir=data_dir,
        sources_excel=sources_excel,
        role_profiles_dir=role_profiles_dir,
        outputs_dir=outputs_dir,
        db_path=db_path,
        logs_dir=logs_dir,
    )
