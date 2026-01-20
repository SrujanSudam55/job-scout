from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ...models import CompanySource, JobPosting
from ...utils.http import HttpClient
from ..base import BaseScraper, ScraperResult


class StripeJobsScraper(BaseScraper):
    """
    Scrapes Stripe's jobs search listing page.
    Extracts rows: title, team/function, location, and detail URL.

    Notes:
    - Stripe's page structure can change. This is best-effort.
    - Phase 1: description_text remains empty. We'll add detail-page fetch later.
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

        # Stripe listing shows clickable titles as <a> elements.
        # We'll find anchors that look like job detail links.
        anchors = soup.find_all("a", href=True)

        jobs: List[JobPosting] = []
        seen = set()

        for a in anchors:
            href = a.get("href") or ""
            text = a.get_text(" ", strip=True)

            if not text:
                continue

            # Stripe job detail links commonly include "/jobs/listing/" or similar
            # Keep it flexible but avoid obvious nav links
            href_l = href.lower()
            if "jobs" not in href_l:
                continue
            if any(x in href_l for x in ["#", "mailto:", "twitter.com", "linkedin.com"]):
                continue

            url = urljoin(company.career_url, href)

            # De-dupe by URL
            if url in seen:
                continue
            seen.add(url)

            # Try to extract location and function from the same row.
            # The page shows a 3-column row; the <a> is usually inside that row.
            location = ""
            function = ""

            row = a.find_parent(["div", "li", "tr"])
            if row:
                # Collect nearby text in the row; then try to pick location-like pieces.
                row_texts = [t.strip() for t in row.get_text("\n", strip=True).split("\n") if t.strip()]

                # Heuristic: first is often title, others are function + location
                # We already have title = text, so take next items.
                extras = [t for t in row_texts if t != text]
                if extras:
                    function = extras[0] if len(extras) >= 1 else ""
                    location = extras[1] if len(extras) >= 2 else ""

            # Store function inside description_text for now (so ranking can use it)
            # Better than losing it entirely.
            desc_stub = ""
            if function:
                desc_stub = f"Function: {function}"

            jobs.append(
                JobPosting(
                    source_company=company.company_name,
                    source_career_url=company.career_url,
                    job_title=text,
                    job_location_text=location,
                    job_url=url,
                    description_text=desc_stub,
                    scraped_at=datetime.utcnow(),
                    markets=list(company.markets),
                    industries=list(company.industries),
                )
            )

        return jobs
