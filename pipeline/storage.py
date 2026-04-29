from __future__ import annotations

import csv
import json
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, List, Dict, Any

from pipeline.config import BASE_DIR
from pipeline.models import Listing

DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
DROPPED_DIR = DATA_DIR / "dropped"
DB_PATH = DATA_DIR / "yacht_prices.db"
CSV_PATH = DATA_DIR / "yacht_prices.csv"

REPORTS_DIR = BASE_DIR / "reports"
REPORTS_DATA_DIR = REPORTS_DIR / "data"
REPORTS_HISTORY_DIR = REPORTS_DIR / "history"
REPORTS_RUNS_DIR = REPORTS_DIR / "runs"

CSV_FIELDS = [
    "run_date",
    "source_id",
    "listing_id",
    "name",
    "model",
    "year",
    "price",
    "currency",
    "price_gbp",
    "location",
    "url",
    "image_url",
    "first_seen_date",
    "retrieved_at",
    "source_timestamp",
]


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    DROPPED_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_RUNS_DIR.mkdir(parents=True, exist_ok=True)


def save_raw(run_date: date, source_id: str, payload: str) -> Path:
    ensure_dirs()
    date_dir = RAW_DIR / run_date.isoformat()
    date_dir.mkdir(parents=True, exist_ok=True)
    raw_path = date_dir / f"{source_id}.txt"
    raw_path.write_text(payload, encoding="utf-8")
    return raw_path


def write_csv(listings: Iterable[Listing], run_date: date) -> Path:
    ensure_dirs()
    write_header = not CSV_PATH.exists()
    if not write_header:
        with CSV_PATH.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            existing_header = next(reader, [])
        if existing_header and existing_header != CSV_FIELDS:
            rows = []
            with CSV_PATH.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle, fieldnames=existing_header)
                for row in reader:
                    if row == dict(zip(existing_header, existing_header)):
                        continue
                    rows.append(row)
            with CSV_PATH.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
                writer.writeheader()
                for row in rows:
                    writer.writerow({field: row.get(field) for field in CSV_FIELDS})
    with CSV_PATH.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        if write_header:
            writer.writeheader()
        for listing in listings:
            row = listing.to_dict()
            row["run_date"] = run_date.isoformat()
            writer.writerow({field: row.get(field) for field in CSV_FIELDS})
    return CSV_PATH


def _init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_date TEXT NOT NULL,
            source_id TEXT NOT NULL,
            listing_id TEXT NOT NULL,
            name TEXT,
            model TEXT,
            year INTEGER,
            price REAL,
            currency TEXT,
            price_gbp REAL,
            location TEXT,
            url TEXT,
            image_url TEXT,
            first_seen_date TEXT,
            retrieved_at TEXT,
            source_timestamp TEXT,
            UNIQUE (run_date, source_id, listing_id)
        )
        """
    )
    columns = {
        row[1] for row in conn.execute("PRAGMA table_info(listings)").fetchall()
    }
    if "first_seen_date" not in columns:
        conn.execute("ALTER TABLE listings ADD COLUMN first_seen_date TEXT")
    conn.execute(
        """
        UPDATE listings
        SET first_seen_date = (
            SELECT MIN(run_date)
            FROM listings AS other
            WHERE other.source_id = listings.source_id
              AND other.listing_id = listings.listing_id
        )
        WHERE first_seen_date IS NULL
        """
    )
    conn.commit()


def _init_runs_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS listing_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            run_date TEXT NOT NULL,
            run_timestamp TEXT NOT NULL,
            source_id TEXT NOT NULL,
            listing_id TEXT NOT NULL,
            name TEXT,
            model TEXT,
            year INTEGER,
            price REAL,
            currency TEXT,
            price_gbp REAL,
            location TEXT,
            url TEXT,
            image_url TEXT,
            first_seen_date TEXT,
            retrieved_at TEXT,
            source_timestamp TEXT,
            dropped INTEGER NOT NULL DEFAULT 0,
            drop_reason TEXT,
            UNIQUE (run_id, source_id, listing_id)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_listing_runs_run_id ON listing_runs (run_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_listing_runs_listing ON listing_runs (source_id, listing_id)"
    )
    conn.commit()


def write_db(listings: Iterable[Listing], run_date: date) -> Path:
    ensure_dirs()
    with sqlite3.connect(DB_PATH) as conn:
        _init_db(conn)
        rows = []
        for listing in listings:
            row = listing.to_dict()
            row["run_date"] = run_date.isoformat()
            rows.append(row)
        if rows:
            conn.executemany(
                """
                INSERT OR IGNORE INTO listings (
                    run_date, source_id, listing_id, name, model, year, price, currency,
                    price_gbp, location, url, image_url, first_seen_date, retrieved_at, source_timestamp
                ) VALUES (
                    :run_date, :source_id, :listing_id, :name, :model, :year, :price, :currency,
                    :price_gbp, :location, :url, :image_url, :first_seen_date, :retrieved_at, :source_timestamp
                )
                """,
                rows,
            )
            conn.commit()
    return DB_PATH


def write_run_db(
    listings: Iterable[Listing],
    dropped: Iterable[Dict[str, Any]],
    run_id: str,
    run_date: date,
    run_timestamp: datetime,
) -> Path:
    ensure_dirs()
    timestamp = (
        run_timestamp.isoformat().replace("+00:00", "Z")
        if isinstance(run_timestamp, datetime)
        else str(run_timestamp)
    )
    rows: List[Dict[str, Any]] = []
    for listing in listings:
        data = listing.to_dict()
        rows.append(
            {
                "run_id": run_id,
                "run_date": run_date.isoformat(),
                "run_timestamp": timestamp,
                "source_id": data.get("source_id"),
                "listing_id": data.get("listing_id"),
                "name": data.get("name"),
                "model": data.get("model"),
                "year": data.get("year"),
                "price": data.get("price"),
                "currency": data.get("currency"),
                "price_gbp": data.get("price_gbp"),
                "location": data.get("location"),
                "url": data.get("url"),
                "image_url": data.get("image_url"),
                "first_seen_date": data.get("first_seen_date"),
                "retrieved_at": data.get("retrieved_at"),
                "source_timestamp": data.get("source_timestamp"),
                "dropped": 0,
                "drop_reason": None,
            }
        )
    for item in dropped:
        data = dict(item)
        rows.append(
            {
                "run_id": run_id,
                "run_date": run_date.isoformat(),
                "run_timestamp": timestamp,
                "source_id": data.get("source_id"),
                "listing_id": data.get("listing_id"),
                "name": data.get("name"),
                "model": data.get("model"),
                "year": data.get("year"),
                "price": data.get("price"),
                "currency": data.get("currency"),
                "price_gbp": data.get("price_gbp"),
                "location": data.get("location"),
                "url": data.get("url"),
                "image_url": data.get("image_url"),
                "first_seen_date": data.get("first_seen_date"),
                "retrieved_at": data.get("retrieved_at"),
                "source_timestamp": data.get("source_timestamp"),
                "dropped": 1,
                "drop_reason": data.get("drop_reason"),
            }
        )
    if not rows:
        return DB_PATH
    with sqlite3.connect(DB_PATH) as conn:
        _init_runs_db(conn)
        conn.executemany(
            """
            INSERT OR IGNORE INTO listing_runs (
                run_id, run_date, run_timestamp, source_id, listing_id, name, model, year,
                price, currency, price_gbp, location, url, image_url, first_seen_date,
                retrieved_at, source_timestamp, dropped, drop_reason
            ) VALUES (
                :run_id, :run_date, :run_timestamp, :source_id, :listing_id, :name, :model, :year,
                :price, :currency, :price_gbp, :location, :url, :image_url, :first_seen_date,
                :retrieved_at, :source_timestamp, :dropped, :drop_reason
            )
            """,
            rows,
        )
        conn.commit()
    return DB_PATH


def write_dropped(dropped: Iterable[Dict[str, Any]], run_date: date) -> Path:
    ensure_dirs()
    path = DROPPED_DIR / f"{run_date.isoformat()}.json"
    payload = list(dropped)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def assign_first_seen(listings: Iterable[Listing], run_date: date) -> None:
    items = list(listings)
    if not items:
        return
    ensure_dirs()
    with sqlite3.connect(DB_PATH) as conn:
        _init_db(conn)
        by_source: Dict[str, List[str]] = {}
        for item in items:
            if not item.listing_id:
                continue
            by_source.setdefault(item.source_id, []).append(item.listing_id)

        existing: Dict[tuple, str] = {}
        for source_id, ids in by_source.items():
            unique_ids = list(dict.fromkeys(ids))
            if not unique_ids:
                continue
            chunk_size = 900
            for i in range(0, len(unique_ids), chunk_size):
                chunk = unique_ids[i : i + chunk_size]
                placeholders = ",".join(["?"] * len(chunk))
                query = (
                    "SELECT listing_id, MIN(COALESCE(first_seen_date, run_date)) "
                    f"FROM listings WHERE source_id = ? AND listing_id IN ({placeholders}) "
                    "GROUP BY listing_id"
                )
                rows = conn.execute(query, [source_id, *chunk]).fetchall()
                for listing_id, first_seen in rows:
                    if first_seen:
                        existing[(source_id, str(listing_id))] = str(first_seen)

    default_date = run_date.isoformat()
    for item in items:
        if item.first_seen_date:
            continue
        item.first_seen_date = existing.get((item.source_id, str(item.listing_id)), default_date)
