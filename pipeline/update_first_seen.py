from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Optional

from pipeline.storage import (
    CSV_FIELDS,
    CSV_PATH,
    DB_PATH,
    DROPPED_DIR,
    REPORTS_DATA_DIR,
    REPORTS_HISTORY_DIR,
    REPORTS_DIR,
    _init_db,
    _init_runs_db,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Update first_seen_date for a listing")
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--listing-id", required=True)
    parser.add_argument("--first-seen-date", required=True)
    parser.add_argument("--report-date")
    parser.add_argument("--run-id")
    return parser.parse_args()


def _validate_date(value: str) -> str:
    date.fromisoformat(value)
    return value


def update_db(source_id: str, listing_id: str, first_seen: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        _init_db(conn)
        conn.execute(
            """
            UPDATE listings
            SET first_seen_date = ?
            WHERE source_id = ? AND listing_id = ?
            """,
            (first_seen, source_id, listing_id),
        )
        conn.commit()


def update_runs_db(source_id: str, listing_id: str, first_seen: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        _init_runs_db(conn)
        conn.execute(
            """
            UPDATE listing_runs
            SET first_seen_date = ?
            WHERE source_id = ? AND listing_id = ?
            """,
            (first_seen, source_id, listing_id),
        )
        conn.commit()


def update_csv(source_id: str, listing_id: str, first_seen: str) -> None:
    if not CSV_PATH.exists():
        return
    with CSV_PATH.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        header = reader.fieldnames or []

    if not header:
        return

    if "first_seen_date" not in header:
        header = CSV_FIELDS

    updated = False
    for row in rows:
        if row.get("source_id") == source_id and row.get("listing_id") == listing_id:
            row["first_seen_date"] = first_seen
            updated = True

    if not updated:
        return

    with CSV_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field) for field in header})


def _update_report_file(path: Path, source_id: str, listing_id: str, first_seen: str) -> bool:
    if not path.exists():
        return False
    payload = json.loads(path.read_text(encoding="utf-8"))
    updated = False
    for item in payload.get("listings", []):
        if item.get("source_id") == source_id and item.get("listing_id") == listing_id:
            item["first_seen_date"] = first_seen
            updated = True
    for item in payload.get("dropped", []):
        if item.get("source_id") == source_id and item.get("listing_id") == listing_id:
            item["first_seen_date"] = first_seen
            updated = True
    if updated:
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return updated


def update_reports(
    report_date: Optional[str],
    run_id: Optional[str],
    source_id: str,
    listing_id: str,
    first_seen: str,
) -> None:
    if not report_date:
        report_date = None
    data_path = REPORTS_DATA_DIR / f"{report_date}.json"
    history_path = REPORTS_HISTORY_DIR / f"{report_date}.json"
    latest_path = REPORTS_DIR / "yacht_price_report.json"
    if report_date:
        _update_report_file(data_path, source_id, listing_id, first_seen)
        _update_report_file(history_path, source_id, listing_id, first_seen)
        if latest_path.exists():
            payload = json.loads(latest_path.read_text(encoding="utf-8"))
            if payload.get("date") == report_date:
                _update_report_file(latest_path, source_id, listing_id, first_seen)

    if run_id:
        runs_dir = REPORTS_DIR / "runs"
        run_path = runs_dir / f"{run_id}.json"
        _update_report_file(run_path, source_id, listing_id, first_seen)

    dropped_path = DROPPED_DIR / f"{report_date}.json"
    if dropped_path.exists():
        dropped = json.loads(dropped_path.read_text(encoding="utf-8"))
        changed = False
        for item in dropped:
            if item.get("source_id") == source_id and item.get("listing_id") == listing_id:
                item["first_seen_date"] = first_seen
                changed = True
        if changed:
            dropped_path.write_text(json.dumps(dropped, indent=2), encoding="utf-8")


def main() -> int:
    args = parse_args()
    first_seen = _validate_date(args.first_seen_date)
    update_db(args.source_id, args.listing_id, first_seen)
    update_runs_db(args.source_id, args.listing_id, first_seen)
    update_csv(args.source_id, args.listing_id, first_seen)
    update_reports(
        args.report_date, args.run_id, args.source_id, args.listing_id, first_seen
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
