# Job Scout (Phase 1 – Local)

Job Scout is a local tool that checks a curated list of company career pages daily, extracts job postings, ranks them per role profile (using example job descriptions and a CV), and produces a clean daily list of the most relevant roles with links and reasons.

Phase 1 is intentionally local, single-user, and reliability-focused. The goal is to validate relevance and daily usefulness before adding UI, accounts, or hosting.

---

## Goals (Phase 1)

- Run locally on a schedule (daily).
- Use a manually maintained Excel sheet as the company source registry.
- Scrape company career pages and common ATS platforms only.
- Store job history to avoid duplicates across days.
- Rank jobs per role using:
  - example job descriptions (3–5 per role)
  - a CV for prioritisation
- Output a clean daily “Top 20” list with links and match reasons.

### Explicit non-goals

- No multi-user support.
- No hosted deployment.
- No scraping LinkedIn or job boards.
- No complex UI (config files are sufficient).

---

## High-level flow

1. Load company source registry from Excel.
2. For each active company:
   - Fetch career page (static or browser fallback).
   - Extract job postings.
   - Normalize into a standard job schema.
   - Store new or updated jobs in local SQLite.
3. For each role profile:
   - Pull jobs added since the last run.
   - Filter by market and industry.
   - Rank by relevance using role examples and CV.
   - Generate daily outputs:
     - Top 20 jobs
     - Full ranked list

---

## Project structure

job-scout/
├─ data/
│ ├─ sources.xlsx # Company source registry
│ ├─ role_profiles/
│ │ ├─ role_1.yaml
│ │ └─ role_2.yaml
│ ├─ outputs/
│ │ ├─ 2026-01-18_role_1_top20.csv
│ │ └─ 2026-01-18_role_1_all.csv
├─ db/
│ └─ job_scout.sqlite # Local SQLite database
├─ logs/
│ ├─ app.log
│ └─ scrape_failures.log
├─ src/
│ ├─ main.py # Entry point
│ ├─ config.py # Paths and constants
│ ├─ models.py # Data models and schema
│ ├─ registry_loader.py # Excel ingestion
│ ├─ storage.py # SQLite logic and dedupe
│ ├─ scrape/
│ │ ├─ base.py # Scraper interface
│ │ └─ adapters/
│ │ ├─ greenhouse.py
│ │ ├─ lever.py
│ │ ├─ generic_html.py
│ │ └─ browser_fallback.py
│ ├─ matching/
│ │ ├─ preprocess.py # Text cleaning
│ │ └─ ranker.py # Scoring and explanations
│ ├─ outputs/
│ │ └─ exporters.py # CSV / HTML outputs
│ └─ utils/
│ ├─ http.py # Retries and rate limiting
│ └─ logging.py
├─ tests/
│ ├─ test_registry_loader.py
│ ├─ test_dedupe.py
│ └─ test_ranking.py
├─ requirements.txt
└─ README.md


---

## Data inputs

### Company source registry (Excel)

File: `data/sources.xlsx`

Required columns:
- `company_name`
- `career_url`
- `industries` (comma-separated)
- `markets` (comma-separated)
- `ats_type` (greenhouse | lever | generic | unknown)
- `active` (yes/no)

Optional:
- `notes`

This Excel file is the single source of truth for what is scraped.

---

### Role profiles (YAML)

Location: `data/role_profiles/`

Each file represents one target role.

Example:

```yaml
role_name: "Data & AI Engagement Manager"
target_markets:
  - Malta
  - Remote - Europe
target_industries:
  - Financial Services
  - Tech
jd_examples:
  - |
    Example job description text 1...
  - |
    Example job description text 2...
cv_file: "data/cv/role_1_cv.pdf"

---

## Job Schema (Normalized Output)

Every scraper adapter must output job postings in the same normalized format.
This schema is enforced at the boundary between scraping and storage.

### Required fields

| Field name            | Type      | Description |
|----------------------|-----------|-------------|
| source_company       | string    | Company name from the source registry |
| source_career_url    | string    | Career page URL used as the source |
| job_title            | string    | Job title text |
| job_location_text    | string    | Raw location text as shown on the page |
| job_url              | string    | Direct link to job details or application |
| description_text     | string    | Full job description text |
| scraped_at           | datetime  | Timestamp when the job was scraped |

### Optional fields

| Field name     | Type     | Description |
|---------------|----------|-------------|
| posted_date   | date     | Job posting date, if available |
| remote_type   | string   | remote \| hybrid \| on-site \| unknown |
| country       | string   | Parsed country (best effort) |
| markets       | string[] | Derived market tags |
| industries    | string[] | Derived industry tags |

---

## Dedupe Rules

Each job must be deduplicated across runs.

### Primary key
- `job_url`

### Fallback key
Used only when `job_url` is missing or unreliable.

Hash of:
- source_company
- job_title
- job_location_text
- first 500 characters of description_text

---

## Job Lifecycle Fields (Storage Only)

These fields are maintained in the database and are not required from scrapers.

| Field name      | Type      | Description |
|----------------|-----------|-------------|
| first_seen_at  | datetime  | When the job was first observed |
| last_seen_at   | datetime  | Last run where the job was still present |
| is_active      | boolean   | Whether the job is currently listed |

---

## Schema Guarantees

- All downstream systems (ranking, exports, email) rely on this schema.
- Scrapers must not bypass normalization.
- Any schema change requires updating:
  - storage
  - ranking logic
  - outputs


## Company Source Registry (Excel)

The company source registry is the single source of truth for what gets scraped.

File location:
- `data/sources.xlsx`

Each row represents one company career source.

### Required columns

| Column name   | Type   | Description |
|--------------|--------|-------------|
| company_name | string | Canonical company name |
| career_url  | string | Career or jobs landing page URL |
| industries  | string | Comma-separated industry tags |
| markets     | string | Comma-separated market or country tags |
| ats_type    | string | greenhouse \| lever \| generic \| unknown |
| active      | string | yes / no |

### Optional columns

| Column name | Type   | Description |
|------------|--------|-------------|
| notes      | string | Manual notes or exceptions |

### Registry rules

- Only rows with `active = yes` are scraped.
- Tags drive filtering and ranking, not scraping.
- `ats_type` determines which scraper adapter is used.
- This file is expected to be manually maintained.

---

## Scraping Architecture

Scraping is modular, isolated, and stateless.

Each scraper adapter:
- Handles exactly one career source at a time
- Does not store data
- Returns normalized job objects only

### Scraper interface

Each adapter must implement:

- Input: one company record from the registry
- Output: list of normalized job objects
- Metadata:
  - success or failure
  - error message (if failed)
  - job count

### Adapter types

- ATS adapters (preferred)
  - Greenhouse
  - Lever
  - Others added incrementally
- Generic HTML adapter
- Browser fallback (Playwright) for JS-heavy pages

### Fallback logic

1. Attempt static scrape
2. If content is empty or incomplete:
   - Retry using browser fallback
3. If still failing:
   - Log failure
   - Continue to next company

### Scraping rules

- Global and per-domain rate limits enforced
- Transient failures retried with backoff
- Hard failures logged and skipped
- One company failure must not stop the run

---

## Local Storage Design (SQLite)

SQLite is used for local persistence and deduplication.

Database file:
- `db/job_scout.sqlite`

### Storage responsibilities

- Store normalized job postings
- Prevent duplicate alerts across runs
- Track when jobs appear and disappear
- Support incremental processing (“new since last run”)

### Core tables (logical)

- companies
- jobs
- job_runs
- role_runs

SQLite is treated as a service boundary.
All reads and writes go through the storage module.

---

## Role Profiles

Role profiles define what a user is looking for.

They are configuration, not UI.

Location:
- `data/role_profiles/`

Each role profile includes:
- Role name
- Target markets
- Target industries
- Example job descriptions (3–5)
- CV text or file reference

### Role profile rules

- Role profiles are independent
- One job can match multiple role profiles
- Ranking is always role-specific

---

## Ranking and Matching Logic

Ranking is the core value of the system.

Scraping quality matters less than relevance quality.

### Inputs

- Role profile
- Candidate jobs (new since last run)
- CV text (optional but recommended)

### Ranking steps

1. Hard filters
   - Market match
   - Industry match

2. Relevance scoring
   - Similarity to example job descriptions
   - Similarity to CV text

3. Score aggregation
   - Weighted combination into a final score

4. Explainability
   - Extract key matched skills or phrases
   - Generate short “why this matched” text

### Ranking outputs

- Ranked job list
- Final score per job
- Human-readable match explanation

Ranking logic must be deterministic and repeatable.

---

## Outputs

Outputs are generated per role profile, per run.

Location:
- `data/outputs/`

### Required outputs

- Top 20 jobs (CSV)
- Full ranked list (CSV)

Each output includes:
- Job title
- Company
- Location
- Job link
- Match reason
- Score (optional)

Outputs are treated as artifacts, not state.

---

## Execution Flow

The daily run follows a fixed sequence:

1. Load company registry
2. Scrape all active companies
3. Normalize and store jobs
4. For each role profile:
   - Fetch new jobs
   - Rank and filter
   - Generate outputs
5. Log summary and failures

Failures at any step must not stop the run.

---

## Scheduling

Phase 1 runs locally.

Execution options:
- Manual execution
- OS scheduler (cron or Task Scheduler)

Command:
```bash
python -m src.main

