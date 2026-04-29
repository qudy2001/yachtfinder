# Yacht Finder Spec

Date: 2026-02-22
Status: Draft

## Summary
Yacht Finder will fetch the latest yacht prices from multiple online data sources daily via web scraping, normalize and store the results locally, and generate a continuously updated aggregate report. The system will be implemented in Python for data collection and a React app for viewing reports.

## Goals
- Fetch current yacht price data from configured online sources once per day via web scraping.
- Normalize and store raw and cleaned price records locally for traceability.
- Convert all prices to GBP and store both original and converted values.
- Aggregate results into a single report that is updated after each daily run.
- Provide a clear, repeatable execution path for manual runs and automation.
- Make it easy to add, remove, or adjust data sources and boat models.

## Non-Goals
- Real-time or intraday price updates.
- Complex forecasting or predictive analytics in the initial release.
- Full-text search or interactive UI for the first iteration.

## Users
- Single user (project owner) who needs a daily consolidated view of pricing.

## Data Sources
Initial sources (provided by user, web scraping only, no credentials or rate limits assumed):
- `boats.com`
- `yachtworld.co.uk`
- `boattrader.com`
- `boatsandoutboards.co.uk`

Each source is a web page. The system must support per-source configuration for:
- Base URL or endpoint.
- Request headers and user agent.
- Parsing rules or adapter choice.

## Assumptions
- No credentials are required and no explicit rate limits are enforced.
- Daily refresh is sufficient for the intended report cadence.
- Each source returns a unique listing identifier or enough data to derive one.

## Requirements
- The system must run a daily job on the local machine that fetches prices for all configured sources.
- The system must scrape data for the initial boat models only: `AXOPAR 38`, `PRINCESS V40`, `NORDHAVN 51`.
- The system must allow additional boat models to be added without code changes.
- The system must store raw responses locally for auditability.
- The system must normalize core fields into a common schema.
- The system must convert all prices to GBP and store original currency and amount.
- The system must generate an updated aggregate report after each successful run.
- The system must tolerate partial failures and still update the report with available data.

## Data Model
The normalized record should capture at minimum:
- `source_id`.
- `listing_id`.
- `name`.
- `price`.
- `currency`.
- `price_gbp`.
- `location`.
- `url`.
- `image_url`.
- `model`.
- `year`.
- `retrieved_at`.
- `source_timestamp`, when available.

## Storage
Recommended storage layout:
- `data/raw/` for raw source payloads, organized by date and source.
- `data/yacht_prices.csv` for normalized daily exports (append per run).
- `data/yacht_prices.db` as a local SQLite database for normalized records.
- `reports/` for generated reports and historical snapshots.
- `reports/data/YYYY-MM-DD.json` as the per-run JSON payload derived from CSV for the React app.

### NocoDB Sync (Optional)
When `YF_NOCO_URL`, `YF_NOCO_TOKEN`, and `YF_NOCO_BASE_ID` are set, the pipeline will sync listings and listing runs into NocoDB after each run.
- Environment variables:
  - `YF_NOCO_URL`: Base URL for NocoDB (for example, `http://localhost:8080`).
  - `YF_NOCO_TOKEN`: NocoDB API token.
  - `YF_NOCO_BASE_ID`: Base ID containing the `listings` and `listing_runs` tables.
  - `YF_NOCO_SOURCE_ID`: Optional source ID for external data sources.
  - `YF_NOCO_TABLE_LISTINGS`: Optional table name override (defaults to `listings`).
  - `YF_NOCO_TABLE_LISTING_RUNS`: Optional table name override (defaults to `listing_runs`).
  - `YF_NOCO_TABLE_LISTINGS_ID`: Optional explicit table ID for `listings`.
  - `YF_NOCO_TABLE_LISTING_RUNS_ID`: Optional explicit table ID for `listing_runs`.
  - `YF_NOCO_IGNORE_DUPLICATES`: Optional (`true`/`false`, default `true`) to try ignoring duplicates on insert.
  - `YF_NOCO_BATCH_SIZE`: Optional batch size for API calls (default `200`).
- One-time backfill and cleanup:
  - `python -m pipeline.sync_nocodb --truncate`
  - This deletes existing rows in `listings` and `listing_runs` in NocoDB and re-imports from `data/yacht_prices.db`.

## Aggregation and Report
The report should be updated after each run and include:
- Overall summary of counts by source.
- Price range and median by model and year, if available.
- Top listings by price and notable changes from previous day.
- Data quality notes, including missing fields and failed sources.

Recommended output formats:
- `reports/yacht_price_report.md` as the human-readable summary.
- `reports/yacht_price_report.json` as a machine-readable snapshot.
- `reports/history/YYYY-MM-DD.json` as a daily archive.

## Report Data JSON Schema
Per-run JSON payload stored at `reports/data/YYYY-MM-DD.json`:
- `date`: `YYYY-MM-DD`.
- `generated_at`: ISO-8601 timestamp in UTC.
- `summary`:
  - `counts_by_source`: map of source -> count.
  - `counts_by_model`: map of model -> count.
  - `price_stats_by_model`: map of model -> `{ min, max, median }` (GBP).
  - `price_stats_by_source`: map of source -> `{ min, max, median }` (GBP).
- `listings`: array of listing records with the normalized fields plus `price_gbp`.
- `failures`: array of `{ source_id, error }` for failed sources.

## Scheduling and Execution
- Primary schedule: daily at 16:00 local time on the local machine.
- Manual execution: a CLI command or script that triggers fetch and report generation.
- Idempotency: re-running the same date should not duplicate records.

## Error Handling
- Retry transient network failures with exponential backoff.
- Mark source failures in the report without failing the entire run.
- Log all failures with enough context to reproduce.

## Observability
- Structured logs for each fetch cycle, source, and report generation step.
- Basic metrics: duration, records ingested, failures, and missing fields.

## Security
- Store any future credentials outside the repository using environment variables or a secrets manager.
- Respect source terms of service.

## Testing
- Unit tests for source parsers and normalization rules.
- Unit tests for currency conversion logic.
- Integration tests for end-to-end daily runs with mocked sources.
- Snapshot tests for report formatting stability.

## Milestones
- Milestone 1: Source configuration format defined and parser scaffolding.
- Milestone 2: Daily fetch pipeline with CSV + SQLite storage and idempotency.
- Milestone 3: Report generation and history archives.
- Milestone 4: React report viewer and model management UI.
- Milestone 5: Hardening, tests, and documentation.

## Report Viewer (React App)
The React app will provide a report viewer with the following behavior:
- A left sidebar listing available report dates, newest at the top.
- Clicking a date loads that report into the main view.
- The layout should be visually distinct and engaging (not a default template).
- A model management control allows adding new boat models (persisted to a local config file used by the scraper).
The React app will read report data from a lightweight local Node server that serves per-run JSON files stored in `reports/data/`.

## Open Questions
- None.
