from __future__ import annotations

import argparse
import logging
import re
from datetime import date, datetime, timezone
from typing import List, Dict, Tuple

from pipeline.config import load_models
from pipeline.currency import CurrencyConverter
from pipeline.report import build_report, write_report_files
from pipeline.sources import get_sources
from pipeline.storage import (
    assign_first_seen,
    save_raw,
    write_csv,
    write_db,
    write_dropped,
    write_run_db,
)


def _normalize_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _matches_any_model(model: str, listing_text: str) -> bool:
    model_key = _normalize_key(model)
    if not model_key:
        return True
    return model_key in _normalize_key(listing_text)


def _filter_listings_by_models(
    listings, models: List[str]
) -> Tuple[List, List[Dict]]:
    if not models:
        return list(listings), []

    kept = []
    dropped = []
    for item in listings:
        name = item.name or ""
        url = item.url or ""
        if name.strip():
            haystack = f"{name} {url}"
        else:
            haystack = f"{item.model or ''} {url}"
        if any(_matches_any_model(model, haystack) for model in models):
            kept.append(item)
        else:
            dropped.append(
                {
                    **item.to_dict(),
                    "drop_reason": "model_mismatch",
                    "expected_models": models,
                }
            )
    return kept, dropped


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Yacht Finder daily pipeline")
    parser.add_argument("--date", help="Run date in YYYY-MM-DD format")
    parser.add_argument("--models", help="Comma-separated list of boat models")
    return parser.parse_args()


def resolve_models(arg_models: str | None) -> List[str]:
    if arg_models:
        return [m.strip() for m in arg_models.split(",") if m.strip()]
    return load_models()


def run() -> int:
    args = parse_args()
    run_date = date.fromisoformat(args.date) if args.date else date.today()
    run_timestamp = datetime.now(timezone.utc)
    run_id = run_timestamp.strftime("%Y%m%dT%H%M%S%fZ")
    models = resolve_models(args.models)

    logging.info("Starting pipeline for %s", run_date)
    if not models:
        logging.warning("No models configured. Exiting.")
        return 1

    converter = CurrencyConverter()
    listings = []
    failures = []
    dropped_listings: List[Dict] = []

    for source in get_sources():
        logging.info("Fetching source %s", source.config.source_id)
        try:
            raw = source.fetch(models)
            save_raw(run_date, source.config.source_id, raw or "")
            parsed = list(source.parse(raw, models))
            assign_first_seen(parsed, run_date)
            now = datetime.now(timezone.utc)
            for item in parsed:
                if not item.retrieved_at:
                    item.retrieved_at = now
                if item.price is not None and item.currency:
                    item.price_gbp = converter.convert(item.price, item.currency, run_date)
            kept, dropped = _filter_listings_by_models(parsed, models)
            listings.extend(kept)
            dropped_listings.extend(dropped)
        except Exception as exc:  # pylint: disable=broad-except
            logging.exception("Source failed: %s", source.config.source_id)
            failures.append({"source_id": source.config.source_id, "error": str(exc)})

    write_csv(listings, run_date)
    write_db(listings, run_date)
    write_run_db(listings, dropped_listings, run_id, run_date, run_timestamp)
    try:
        from pipeline.sync_nocodb import should_sync, sync_nocodb_for_run

        if should_sync():
            sync_nocodb_for_run(
                listings, dropped_listings, run_id, run_date, run_timestamp
            )
    except Exception as exc:  # pylint: disable=broad-except
        logging.exception("NocoDB sync failed: %s", exc)

    report = build_report(run_date, listings, failures, dropped_listings, run_id, run_timestamp)
    outputs = write_report_files(report)
    write_dropped(dropped_listings, run_date)

    logging.info("Report written: %s", outputs.get("latest_md"))
    logging.info("Run complete with %d listings", len(listings))
    return 0


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    raise SystemExit(run())
