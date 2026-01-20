from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional

from ..models import CompanySource, JobPosting


@dataclass
class ScraperResult:
    success: bool
    jobs: List[JobPosting]
    error_message: Optional[str] = None


class BaseScraper(ABC):
    @abstractmethod
    def scrape(self, company: CompanySource) -> ScraperResult:
        raise NotImplementedError
