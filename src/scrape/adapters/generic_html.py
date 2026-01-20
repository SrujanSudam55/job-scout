from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from ...models import CompanySource, JobPosting
from ...utils.http import HttpClient
from ..base import BaseScraper, ScraperResult


JOB_HINTS = [
    "job",
    "jobs",
    "career",
    "careers",
    "position",
    "positions",
    "opening",
    "openings",
    "apply",
    "vacancy",
    "vacancies",
    "requisition",
]


class GenericHtmlScraper(BaseScraper):
    """
    Best-effort scraper for simple/static career pages.

    Strategy:
    - fetch HTML
    - collect all <a href="">
    - keep links that look like job detail links
    - infer title from link text, else from nearby context
    """

    def __init__(self, http: Optional[HttpClient] = None):
        self.http = http or HttpClient()

    def scrape(self, company: CompanySource) -> ScraperResult:
        try:
            html = self.http.get_text(company.career_url)
            jobs = self._extract_jobs(company, html)
            return ScraperResult(success=True, jobs=jobs)
        except Exception as e:
            return ScraperResult(success=False, jobs=[], error_message=str(e))

    def _extract_jobs(self, company: CompanySource, html: str) -> List[JobPosting]:
        soup = BeautifulSoup(html, "lxml")

        anchors = soup.find_all("a", href=True)
        candidates = []

        base = company.career_url

        for a in anchors:
            href = a.get("href")
            if not href:
                continue

            full_url = urljoin(base, href)
            if not self._is_http_url(full_url):
                continue

            # Domain guard (reduces social/share/third-party junk)
            if not self._same_domain(base, full_url):
                continue

            # Filter out obvious junk
            if self._looks_like_non_job_link(full_url):
                continue

            # Prefer job detail pages over listing/search pages
            if not self._looks_like_job_detail(full_url):
                continue


            text = " ".join(a.get_text(" ", strip=True).split())
            if not text:
                # sometimes job title is nested; fallback is empty
                text = ""

            score = self._job_link_score(full_url, text)
            if score <= 0:
                continue

            candidates.append((score, text, full_url))

        # Sort by score descending, then de-dup by URL
        candidates.sort(key=lambda x: x[0], reverse=True)
        seen = set()
        jobs: List[JobPosting] = []

        for _, title_text, url in candidates:
            if url in seen:
                continue
            seen.add(url)

            title = title_text if title_text else self._infer_title_from_url(url)
            if not title:
                # Avoid totally empty titles; still keep but mark placeholder
                title = "Unknown role"

            jobs.append(
                JobPosting(
                    source_company=company.company_name,
                    source_career_url=company.career_url,
                    job_title=title,
                    job_location_text="",
                    job_url=url,
                    description_text="",  # Phase 1: filled later for better sources
                    scraped_at=datetime.utcnow(),
                    markets=list(company.markets),
                    industries=list(company.industries),
                )
            )

        return jobs

    def _job_link_score(self, url: str, text: str) -> int:
        url_l = url.lower()
        text_l = (text or "").lower()

        score = 0
        for hint in JOB_HINTS:
            if hint in url_l:
                score += 2
            if hint in text_l:
                score += 1

        # Prefer longer, more specific titles
        if len(text.strip()) >= 10:
            score += 1

        # Penalize top nav items
        if text_l in {"careers", "career", "jobs", "job", "apply"}:
            score -= 2

        return score

    def _looks_like_non_job_link(self, url: str) -> bool:
        url_l = url.lower()
        bad = [
            "mailto:",
            "tel:",
            "javascript:",
            "#",
            "/privacy",
            "/terms",
            "/cookie",
            "/cookies",
            "facebook.com",
            "twitter.com",
            "linkedin.com",
            "instagram.com",
            "youtube.com",
        ]
        return any(b in url_l for b in bad)

    def _infer_title_from_url(self, url: str) -> str:
        path = urlparse(url).path.strip("/")
        if not path:
            return ""
        last = path.split("/")[-1]
        last = last.replace("-", " ").replace("_", " ").strip()
        # If last segment is numeric or too short, ignore
        if last.isnumeric() or len(last) < 4:
            return ""
        return last.title()

    def _is_http_url(self, url: str) -> bool:
        p = urlparse(url)
        return p.scheme in {"http", "https"}
    
    def _same_domain(self, base_url: str, candidate_url: str) -> bool:
        try:
            base_host = urlparse(base_url).netloc.lower()
            cand_host = urlparse(candidate_url).netloc.lower()
            if not base_host or not cand_host:
                return True
            return base_host == cand_host
        except Exception:
            return True
        
    def _looks_like_job_detail(self, url: str) -> bool:
        """
        Heuristic to avoid obvious listing/search pages.
        """
        u = url.lower()
        bad_parts = [
            "/search",
            "search?",
            "query=",
            "filter=",
            "category",
            "departments",
            "teams",
            "locations",
            "/all",
            "/list",
            "/results",
            "/?page=",
            "page=",
        ]
        if any(p in u for p in bad_parts):
            return False

        # Prefer URLs with an ID-like segment or longer slug
        path = urlparse(url).path.strip("/")
        if not path:
            return False
        segments = [s for s in path.split("/") if s]
        if len(segments) >= 2:
            return True

        # Single segment can still be a detail page if it's long enough
        last = segments[-1] if segments else ""
        return len(last) >= 12


