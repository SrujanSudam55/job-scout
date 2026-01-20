from __future__ import annotations

import time
from typing import Optional

import requests


class HttpClient:
    """
    Minimal HTTP client with:
    - timeout defaults
    - basic retries
    - basic backoff
    - a safe User-Agent
    """

    def __init__(
        self,
        timeout_seconds: int = 20,
        max_retries: int = 2,
        backoff_seconds: float = 1.0,
        user_agent: str = "Mozilla/5.0 (compatible; JobScout/1.0; +local)",
    ):
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.user_agent = user_agent

    def get_text(self, url: str) -> str:
        headers = {"User-Agent": self.user_agent}

        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = requests.get(url, headers=headers, timeout=self.timeout_seconds)
                resp.raise_for_status()
                return resp.text
            except Exception as e:
                last_err = e
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * (attempt + 1))
                else:
                    raise last_err
        raise last_err  # for type checkers
