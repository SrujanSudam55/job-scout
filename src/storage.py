from __future__ import annotations

import hashlib
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from typing import Iterable, List, Optional, Tuple

from .models import CompanySource, JobPosting


# ----------------------------
# Helpers
# ----------------------------

def _utcnow_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


def _bool_to_int(value: bool) -> int:
    return 1 if value else 0


def _int_to_bool(value: Optional[int]) -> Optional[bool]:
    if value is None:
        return None
    return bool(value)


def _safe_strip(s: Optional[str]) -> str:
    return (s or "").strip()


def _job_fallback_hash(job: JobPosting) -> str:
    """
    Fallback dedupe key used when job_url is missing/unreliable.
    Hash is based on stable attributes + first 500 chars of description.
    """
    company = _safe_strip(job.source_company).lower()
    title = _safe_strip(job.job_title).lower()
    loc = _safe_strip(job.job_location_text).lower()
    desc = _safe_strip(job.description_text)[:500].lower()

    raw = "||".join([company, title, loc, desc])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _normalize_csv_tags(value: str) -> str:
    """
    Stores tags as a canonical comma-separated string (sorted, lower-trimmed).
    """
    parts = [p.strip() for p in (value or "").split(",") if p.strip()]
    # Keep original casing? For now normalize to trimmed only but sort case-insensitively
    parts_sorted = sorted(set(parts), key=lambda x: x.lower())
    return ",".join(parts_sorted)


def _list_to_csv(values: List[str]) -> str:
    return ",".join([v.strip() for v in values if v and v.strip()])


def _csv_to_list(value: str) -> List[str]:
    if not value:
        return []
    return [v.strip() for v in value.split(",") if v.strip()]


# ----------------------------
# Database
# ----------------------------

class Storage:
    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_db(self) -> None:
        with self._conn() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")

            # Companies from registry
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS companies (
                    company_id     INTEGER PRIMARY KEY AUTOINCREMENT,
                    company_name   TEXT NOT NULL,
                    career_url     TEXT NOT NULL,
                    industries     TEXT NOT NULL,
                    markets        TEXT NOT NULL,
                    ats_type       TEXT NOT NULL,
                    active         INTEGER NOT NULL,
                    notes          TEXT,
                    created_at     TEXT NOT NULL,
                    updated_at     TEXT NOT NULL,
                    UNIQUE(company_name, career_url)
                );
                """
            )

            # Jobs (normalized)
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_company     TEXT NOT NULL,
                    source_career_url  TEXT NOT NULL,
                    job_title          TEXT NOT NULL,
                    job_location_text  TEXT NOT NULL,
                    job_url            TEXT,
                    fallback_hash      TEXT NOT NULL,
                    description_text   TEXT NOT NULL,

                    posted_date        TEXT,
                    remote_type        TEXT,
                    country            TEXT,
                    markets            TEXT,
                    industries         TEXT,

                    scraped_at         TEXT NOT NULL,

                    first_seen_at      TEXT NOT NULL,
                    last_seen_at       TEXT NOT NULL,
                    is_active          INTEGER NOT NULL,

                    UNIQUE(job_url),
                    UNIQUE(fallback_hash)
                );
                """
            )

            # Run tracking
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS job_runs (
                    run_id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_started_at TEXT NOT NULL,
                    run_finished_at TEXT,
                    status        TEXT NOT NULL,
                    notes         TEXT
                );
                """
            )

            # Useful indexes
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_last_seen ON jobs(last_seen_at);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_is_active ON jobs(is_active);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_scraped_at ON jobs(scraped_at);")

    # ----------------------------
    # Run tracking
    # ----------------------------

    def start_run(self) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO job_runs (run_started_at, status)
                VALUES (?, ?);
                """,
                (_utcnow_iso(), "running"),
            )
            return int(cur.lastrowid)

    def finish_run(self, run_id: int, status: str = "success", notes: Optional[str] = None) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE job_runs
                SET run_finished_at = ?, status = ?, notes = ?
                WHERE run_id = ?;
                """,
                (_utcnow_iso(), status, notes, run_id),
            )

    def get_last_successful_run_finished_at(self) -> Optional[str]:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT run_finished_at
                FROM job_runs
                WHERE status = 'success' AND run_finished_at IS NOT NULL
                ORDER BY run_finished_at DESC
                LIMIT 1;
                """
            ).fetchone()
            return row["run_finished_at"] if row else None

    # ----------------------------
    # Companies (registry)
    # ----------------------------

    def upsert_companies(self, companies: Iterable[CompanySource]) -> None:
        now = _utcnow_iso()
        with self._conn() as conn:
            for c in companies:
                conn.execute(
                    """
                    INSERT INTO companies (
                        company_name, career_url, industries, markets, ats_type,
                        active, notes, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(company_name, career_url) DO UPDATE SET
                        industries = excluded.industries,
                        markets = excluded.markets,
                        ats_type = excluded.ats_type,
                        active = excluded.active,
                        notes = excluded.notes,
                        updated_at = excluded.updated_at;
                    """,
                    (
                        c.company_name.strip(),
                        c.career_url.strip(),
                        _list_to_csv(c.industries),
                        _list_to_csv(c.markets),
                        c.ats_type.strip(),
                        _bool_to_int(c.active),
                        c.notes,
                        now,
                        now,
                    ),
                )

    def get_active_companies(self) -> List[sqlite3.Row]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM companies
                WHERE active = 1
                ORDER BY company_name ASC;
                """
            ).fetchall()
            return list(rows)

    # ----------------------------
    # Jobs
    # ----------------------------

    def upsert_jobs_for_company(
        self,
        company: CompanySource,
        jobs: Iterable[JobPosting],
        scraped_at_iso: Optional[str] = None,
    ) -> Tuple[int, int]:
        """
        Upsert jobs and update lifecycle fields.

        Returns: (inserted_count, updated_count)
        """
        inserted = 0
        updated = 0

        now = scraped_at_iso or _utcnow_iso()

        with self._conn() as conn:
            seen_keys: List[Tuple[Optional[str], str]] = []

            for job in jobs:
                job.source_company = company.company_name
                job.source_career_url = company.career_url
                job.scraped_at = datetime.fromisoformat(now)

                # Attach tags derived from registry
                job.industries = list(company.industries)
                job.markets = list(company.markets)

                job_url = _safe_strip(job.job_url) or None
                fallback_hash = _job_fallback_hash(job)

                seen_keys.append((job_url, fallback_hash))

                # Check existence by job_url first, else by fallback_hash
                existing = None
                if job_url:
                    existing = conn.execute(
                        "SELECT job_id FROM jobs WHERE job_url = ?;",
                        (job_url,),
                    ).fetchone()

                if not existing:
                    existing = conn.execute(
                        "SELECT job_id FROM jobs WHERE fallback_hash = ?;",
                        (fallback_hash,),
                    ).fetchone()

                if existing:
                    # Update job content + lifecycle
                    conn.execute(
                        """
                        UPDATE jobs
                        SET
                            source_company = ?,
                            source_career_url = ?,
                            job_title = ?,
                            job_location_text = ?,
                            job_url = COALESCE(?, job_url),
                            fallback_hash = ?,
                            description_text = ?,

                            posted_date = ?,
                            remote_type = ?,
                            country = ?,
                            markets = ?,
                            industries = ?,

                            scraped_at = ?,
                            last_seen_at = ?,
                            is_active = 1
                        WHERE job_id = ?;
                        """,
                        (
                            company.company_name,
                            company.career_url,
                            job.job_title,
                            job.job_location_text,
                            job_url,
                            fallback_hash,
                            job.description_text,

                            job.posted_date.isoformat() if job.posted_date else None,
                            job.remote_type,
                            job.country,
                            _list_to_csv(job.markets),
                            _list_to_csv(job.industries),

                            now,
                            now,
                            int(existing["job_id"]),
                        ),
                    )
                    updated += 1
                else:
                    # Insert new job
                    conn.execute(
                        """
                        INSERT INTO jobs (
                            source_company, source_career_url, job_title, job_location_text,
                            job_url, fallback_hash, description_text,
                            posted_date, remote_type, country, markets, industries,
                            scraped_at, first_seen_at, last_seen_at, is_active
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1);
                        """,
                        (
                            company.company_name,
                            company.career_url,
                            job.job_title,
                            job.job_location_text,
                            job_url,
                            fallback_hash,
                            job.description_text,

                            job.posted_date.isoformat() if job.posted_date else None,
                            job.remote_type,
                            job.country,
                            _list_to_csv(job.markets),
                            _list_to_csv(job.industries),

                            now,
                            now,
                            now,
                        ),
                    )
                    inserted += 1

            # Mark jobs from this company as inactive if they were not seen in this scrape.
            # This is best-effort and assumes "jobs" includes the full current listing.
            # If a scraper only fetches partial pages, do not call this or set a flag later.
            conn.execute(
                """
                UPDATE jobs
                SET is_active = 0
                WHERE source_company = ?
                  AND source_career_url = ?
                  AND last_seen_at < ?;
                """,
                (company.company_name, company.career_url, now),
            )

        return inserted, updated

    def get_jobs_new_since(self, since_iso: Optional[str]) -> List[sqlite3.Row]:
        """
        Returns jobs first seen after 'since_iso'.
        If since_iso is None, returns all jobs (Phase 1 convenience).
        """
        with self._conn() as conn:
            if not since_iso:
                rows = conn.execute(
                    """
                    SELECT *
                    FROM jobs
                    WHERE is_active = 1
                    ORDER BY first_seen_at DESC;
                    """
                ).fetchall()
                return list(rows)

            rows = conn.execute(
                """
                SELECT *
                FROM jobs
                WHERE is_active = 1
                  AND first_seen_at > ?
                ORDER BY first_seen_at DESC;
                """,
                (since_iso,),
            ).fetchall()
            return list(rows)
        
    def get_active_jobs(self) -> List[sqlite3.Row]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM jobs
                WHERE is_active = 1
                ORDER BY last_seen_at DESC;
                """
            ).fetchall()
            return list(rows)

    def row_to_jobposting(self, row: sqlite3.Row) -> JobPosting:
        """
        Convert DB row back into JobPosting for ranking/export.
        """
        job = JobPosting(
            source_company=row["source_company"],
            source_career_url=row["source_career_url"],
            job_title=row["job_title"],
            job_location_text=row["job_location_text"],
            job_url=row["job_url"] or "",
            description_text=row["description_text"],
            scraped_at=datetime.fromisoformat(row["scraped_at"]),
        )

        job.posted_date = None  # keep simple for now
        job.remote_type = row["remote_type"] or "unknown"
        job.country = row["country"]
        job.markets = _csv_to_list(row["markets"])
        job.industries = _csv_to_list(row["industries"])

        job.first_seen_at = datetime.fromisoformat(row["first_seen_at"])
        job.last_seen_at = datetime.fromisoformat(row["last_seen_at"])
        job.is_active = _int_to_bool(row["is_active"])

        return job
