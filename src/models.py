from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, date
from typing import Optional, List, Dict, Any


# ----------------------------
# Source Registry (Excel row)
# ----------------------------

@dataclass(frozen=True)
class CompanySource:
    company_name: str
    career_url: str
    industries: List[str]
    markets: List[str]
    ats_type: str  # "greenhouse" | "lever" | "generic" | "unknown"
    active: bool
    notes: Optional[str] = None


# ----------------------------
# Role Profile (YAML config)
# ----------------------------

@dataclass(frozen=True)
class RoleProfile:
    role_name: str
    target_markets: List[str]
    target_industries: List[str]
    jd_examples: List[str]  # 3-5 examples recommended
    cv_text: Optional[str] = None
    cv_file: Optional[str] = None  # path to CV file


# ----------------------------
# Normalized Job Posting
# ----------------------------

@dataclass
class JobPosting:
    source_company: str
    source_career_url: str
    job_title: str
    job_location_text: str
    job_url: str
    description_text: str
    scraped_at: datetime

    posted_date: Optional[date] = None
    remote_type: str = "unknown"  # "remote" | "hybrid" | "on-site" | "unknown"
    country: Optional[str] = None
    markets: List[str] = field(default_factory=list)
    industries: List[str] = field(default_factory=list)

    # Storage-only fields (filled by storage layer, not required from scrapers)
    first_seen_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    is_active: Optional[bool] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convenience for exporters/logging."""
        return {
            "source_company": self.source_company,
            "source_career_url": self.source_career_url,
            "job_title": self.job_title,
            "job_location_text": self.job_location_text,
            "job_url": self.job_url,
            "description_text": self.description_text,
            "scraped_at": self.scraped_at.isoformat(),

            "posted_date": self.posted_date.isoformat() if self.posted_date else None,
            "remote_type": self.remote_type,
            "country": self.country,
            "markets": self.markets,
            "industries": self.industries,

            "first_seen_at": self.first_seen_at.isoformat() if self.first_seen_at else None,
            "last_seen_at": self.last_seen_at.isoformat() if self.last_seen_at else None,
            "is_active": self.is_active,
        }


# ----------------------------
# Scrape Result (per company)
# ----------------------------

@dataclass
class ScrapeResult:
    company: CompanySource
    success: bool
    jobs: List[JobPosting] = field(default_factory=list)
    error_message: Optional[str] = None
    scraped_at: datetime = field(default_factory=datetime.utcnow)
