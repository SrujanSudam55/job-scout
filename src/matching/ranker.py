from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..models import JobPosting, RoleProfile


_WORD_RE = re.compile(r"[A-Za-z0-9\+\#\.\-]{2,}")


def _tokenize(text: str) -> List[str]:
    return [t.lower() for t in _WORD_RE.findall(text or "")]


def _normalize_text(text: str) -> str:
    # Keep it simple for now: lowercase, collapse whitespace
    return " ".join(_tokenize(text))


def _overlap_keywords(a: str, b: str, top_n: int = 6) -> List[str]:
    """
    Returns up to top_n shared tokens between a and b.
    """
    a_set = set(_tokenize(a))
    b_set = set(_tokenize(b))
    shared = sorted(a_set.intersection(b_set))
    # Prefer longer tokens (often more meaningful)
    shared.sort(key=len, reverse=True)
    return shared[:top_n]


def _tag_match(job_tags: List[str], targets: List[str]) -> bool:
    if not targets:
        return True
    job_set = {t.strip().lower() for t in job_tags if t and t.strip()}
    tgt_set = {t.strip().lower() for t in targets if t and t.strip()}
    return bool(job_set.intersection(tgt_set))


@dataclass
class RankedJob:
    job: JobPosting
    score: float
    reason: str


class RoleRanker:
    """
    V1 ranker:
    - hard filters by market + industry tags (derived from registry)
    - TF-IDF similarity between job text and role text
    - adds simple keyword overlap explanation

    Note: generic scraper currently doesn't pull job descriptions.
    For now we score primarily using title + URL + whatever text exists.
    This improves automatically once we scrape descriptions.
    """

    def rank(self, role: RoleProfile, jobs: List[JobPosting]) -> List[RankedJob]:
        filtered = self._filter(role, jobs)
        if not filtered:
            return []

        role_text = self._build_role_text(role)

        # Build job texts
        job_texts = [self._build_job_text(j) for j in filtered]

        # TF-IDF scoring
        vectorizer = TfidfVectorizer(min_df=1, max_df=0.9)
        matrix = vectorizer.fit_transform([role_text] + job_texts)
        role_vec = matrix[0:1]
        job_vecs = matrix[1:]

        sims = cosine_similarity(role_vec, job_vecs).flatten()

        ranked: List[RankedJob] = []
        for job, sim in zip(filtered, sims):
            reason = self._build_reason(role, job)
            ranked.append(RankedJob(job=job, score=float(sim), reason=reason))

        ranked.sort(key=lambda r: r.score, reverse=True)
        return ranked

    def _filter(self, role: RoleProfile, jobs: List[JobPosting]) -> List[JobPosting]:
        out: List[JobPosting] = []
        for j in jobs:
            if not _tag_match(j.markets, role.target_markets):
                continue
            if not _tag_match(j.industries, role.target_industries):
                continue
            out.append(j)
        return out

    def _build_role_text(self, role: RoleProfile) -> str:
        parts: List[str] = []
        parts.append(role.role_name or "")
        parts.extend(role.jd_examples or [])
        if role.cv_text:
            parts.append(role.cv_text)
        return _normalize_text("\n".join(parts))

    def _build_job_text(self, job: JobPosting) -> str:
        parts: List[str] = []
        parts.append(job.job_title or "")
        parts.append(job.job_location_text or "")
        parts.append(job.job_url or "")
        # Description may be empty in Phase 1 generic scraping, but include anyway
        parts.append(job.description_text or "")
        return _normalize_text("\n".join(parts))

    def _build_reason(self, role: RoleProfile, job: JobPosting) -> str:
        role_blob = " ".join([role.role_name] + (role.jd_examples or []) + ([role.cv_text] if role.cv_text else []))
        job_blob = " ".join([job.job_title, job.job_url, job.description_text])

        hits = _overlap_keywords(role_blob, job_blob, top_n=6)
        if hits:
            return "Matched on: " + ", ".join(hits)
        return "Matched based on overall similarity"
