from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from typing import Optional


def setup_logger(logs_dir: str, name: str = "job_scout") -> logging.Logger:
    """
    Simple, predictable logging:
    - writes to console
    - writes to logs/app.log
    - rotates file to avoid infinite growth
    """
    os.makedirs(logs_dir, exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    # Avoid duplicate handlers if called multiple times
    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(formatter)
    logger.addHandler(ch)

    # File handler
    file_path = os.path.join(logs_dir, "app.log")
    fh = RotatingFileHandler(file_path, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    fh.setLevel(logging.INFO)
    fh.setFormatter(formatter)
    logger.addHandler(fh)

    return logger


def log_scrape_failure(logs_dir: str, company_name: str, career_url: str, error: str) -> None:
    """
    Separate failure log for quick debugging.
    """
    os.makedirs(logs_dir, exist_ok=True)
    path = os.path.join(logs_dir, "scrape_failures.log")

    line = f"{company_name} | {career_url} | {error}\n"
    with open(path, "a", encoding="utf-8") as f:
        f.write(line)
