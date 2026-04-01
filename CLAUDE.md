# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A scheduled Python pipeline that scrapes odds from Mexican sportsbooks (starting with Caliente.mx), validates them, and stores snapshots in Google BigQuery. Runs daily via GCP Cloud Scheduler → Cloud Run Job.

## Commands

```bash
# Install dependencies
uv pip install -r requirements.txt
uv run playwright install chromium

# Initialize BigQuery tables (idempotent, requires GCP_PROJECT_ID in .env)
uv run python3 scripts/init_bq.py

# Run the full pipeline
uv run python3 main.py

# Run tests
uv run pytest tests/
```

## Architecture

**Pipeline flow** (all in a single Cloud Run Job):

```
main.py (Orchestrator)
  → stealth/context_factory.py   # Creates Playwright BrowserContext (proxy, UA, stealth patches)
  → adapters/caliente.py         # Scrapes Caliente.mx event pages; returns List[RawRecord], List[str errors]
  → quality/validator.py         # Applies rules R1-R7; returns valid + quarantined records
  → verifier/schedule_check.py   # Compares scraped event count vs BALLDONTLIE/MLB-StatsAPI
  → loader/bigquery.py           # Inserts into odds.raw_snapshots and odds.quarantine
  → notifier/email_service.py    # Sends SUCCESS / WARNING / ERROR email report
```

**Key contracts:**
- `adapters/base.py` defines `RawRecord` (13-field dataclass) and `BaseAdapter` ABC — every new sportsbook adapter must implement `scrape(context) -> tuple[list[RawRecord], list[str]]`.
- All fields scraped verbatim use `*_raw` suffix (e.g. `event_name_raw`, `selection_raw`). Normalization happens downstream in BigQuery.
- Adapters use per-event try/except so a single event failure doesn't abort the snapshot.

**BigQuery tables** (dataset `odds`):
- `raw_snapshots` — partitioned by `scraped_at` date, clustered by `sportsbook`, `sport`
- `quarantine` — rejected records with `rejection_reason`

## Configuration

`.env` must define: `GCP_PROJECT_ID`, `BQ_DATASET_ID`, SMTP credentials, proxy settings. See `.env` for the template.

`config/` YAML files (`sportsbooks.yaml`, `sports.yaml`, `thresholds.yaml`) are defined architecturally but currently hardcoded in MVP code.

## Adding a New Sportsbook Adapter

1. Create `adapters/<name>.py` implementing `BaseAdapter.scrape(context)`.
2. Return `list[RawRecord]` using the dataclass from `adapters/base.py`.
3. Register the adapter in `main.py`'s adapter loop.

## Key Docs

- `docs/ARCHITECTURE.md` — architectural decisions (D1-D5), component contracts, data model, anti-blocking strategy
- `docs/PRD.md` — user stories, non-functional requirements, roadmap
- `docs/investigación_caliente.md` — Caliente.mx DOM research (SSR, selector patterns, URL structure)
- `GEMINI.md` — quick project context reference
