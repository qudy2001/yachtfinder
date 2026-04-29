from __future__ import annotations

import argparse
import logging
import os
import sqlite3
from datetime import date, datetime
from typing import Iterable, Dict, Any, List, Optional, Tuple

import requests

from pipeline.storage import DB_PATH

LISTINGS_COLUMNS = [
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

LISTING_RUNS_COLUMNS = [
    "run_id",
    "run_date",
    "run_timestamp",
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
    "dropped",
    "drop_reason",
]

DEFAULT_TABLE_LISTINGS = "listings"
DEFAULT_TABLE_LISTING_RUNS = "listing_runs"
DEFAULT_BATCH_SIZE = 200


class NocoDBError(RuntimeError):
    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class NocoDBClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        source_id: Optional[str] = None,
        timeout: int = 30,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.source_id = source_id
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "xc-token": token,
                "Content-Type": "application/json",
            }
        )

    def request(self, method: str, path: str, **kwargs) -> Any:
        url = f"{self.base_url}{path}"
        params = dict(kwargs.pop("params", {}) or {})
        if self.source_id and "source_id" not in params:
            params["source_id"] = self.source_id
        if params:
            kwargs["params"] = params
        kwargs.setdefault("timeout", self.timeout)
        resp = self.session.request(method, url, **kwargs)
        if not resp.ok:
            message = resp.text.strip() or resp.reason
            raise NocoDBError(
                f"NocoDB {method} {path} failed: {message}",
                status_code=resp.status_code,
            )
        if resp.status_code == 204:
            return None
        content_type = resp.headers.get("Content-Type", "")
        if "application/json" in content_type:
            return resp.json()
        if resp.text:
            return resp.text
        return None


def _get_env(name: str) -> Optional[str]:
    value = os.getenv(name, "").strip()
    return value or None


def _get_bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _get_int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if not value:
        return default
    try:
        parsed = int(value.strip())
    except ValueError:
        return default
    return parsed if parsed > 0 else default


def should_sync() -> bool:
    return bool(_get_env("YF_NOCO_URL") and _get_env("YF_NOCO_TOKEN") and _get_env("YF_NOCO_BASE_ID"))


def _format_timestamp(value: datetime | str) -> str:
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    return str(value)


def _build_listing_rows(listings: Iterable, run_date: date) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    run_date_text = run_date.isoformat() if isinstance(run_date, date) else str(run_date)
    for listing in listings:
        data = listing.to_dict()
        rows.append(
            {
                "run_date": run_date_text,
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
            }
        )
    return rows


def _build_run_rows(
    listings: Iterable,
    dropped: Iterable[Dict[str, Any]],
    run_id: str,
    run_date: date,
    run_timestamp: datetime,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    run_date_text = run_date.isoformat() if isinstance(run_date, date) else str(run_date)
    timestamp = _format_timestamp(run_timestamp)
    for listing in listings:
        data = listing.to_dict()
        rows.append(
            {
                "run_id": run_id,
                "run_date": run_date_text,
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
                "run_date": run_date_text,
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
    return rows


def _stream_sqlite_rows(
    table: str, columns: List[str], batch_size: int
) -> Iterable[List[Dict[str, Any]]]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(
            f"SELECT {', '.join(columns)} FROM {table}"
        )
        while True:
            batch = cursor.fetchmany(batch_size)
            if not batch:
                break
            yield [{col: row[col] for col in columns} for row in batch]


def _extract_tables(payload: Any) -> List[Dict[str, Any]]:
    tables: List[Dict[str, Any]] = []

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            if "tables" in node and isinstance(node["tables"], list):
                for item in node["tables"]:
                    if isinstance(item, dict):
                        tables.append(item)
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(payload)
    return tables


def _table_identity(table: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    table_id = table.get("id") or table.get("table_id") or table.get("tableId")
    name = table.get("title") or table.get("name") or table.get("table_name")
    if table_id is not None:
        table_id = str(table_id)
    if name is not None:
        name = str(name)
    return table_id, name


def _resolve_table_id(
    client: NocoDBClient,
    base_id: str,
    table_name: str,
    env_table_id: Optional[str],
) -> str:
    if env_table_id:
        return env_table_id
    endpoints = [
        f"/api/v2/meta/bases/{base_id}/tables",
        f"/api/v2/meta/bases/{base_id}/info",
        f"/api/v1/db/meta/projects/{base_id}",
    ]
    last_error: Optional[str] = None
    tables: List[Dict[str, Any]] = []
    for endpoint in endpoints:
        try:
            payload = client.request("GET", endpoint)
            tables = _extract_tables(payload)
            if tables:
                break
        except NocoDBError as exc:
            last_error = str(exc)
            continue
    if not tables:
        detail = last_error or "No table metadata returned"
        raise NocoDBError(
            f"Unable to resolve table '{table_name}'. {detail}. "
            "Set YF_NOCO_TABLE_LISTINGS_ID and YF_NOCO_TABLE_LISTING_RUNS_ID."
        )
    wanted = table_name.strip().lower()
    for table in tables:
        table_id, name = _table_identity(table)
        if not table_id or not name:
            continue
        if name.strip().lower() == wanted:
            return table_id
    raise NocoDBError(
        f"Table '{table_name}' not found in base metadata. "
        "Set YF_NOCO_TABLE_LISTINGS_ID and YF_NOCO_TABLE_LISTING_RUNS_ID."
    )


def _extract_records(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("list", "records", "data", "items"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def _extract_columns(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("list", "columns", "data", "items"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def _normalize_key(value: Optional[str]) -> str:
    if not value:
        return ""
    return "".join(ch for ch in str(value).strip().lower() if ch.isalnum())


def _build_column_map(columns: List[Dict[str, Any]]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for column in columns:
        title = column.get("title") or column.get("name") or column.get("column_name")
        column_name = column.get("column_name") or column.get("columnName")
        send_key = title or column_name
        if not send_key:
            continue
        for candidate in (title, column_name):
            normalized = _normalize_key(candidate)
            if normalized and normalized not in mapping:
                mapping[normalized] = send_key
    return mapping


def _apply_column_map(
    record: Dict[str, Any],
    column_map: Optional[Dict[str, str]],
) -> Dict[str, Any]:
    if not column_map:
        return record
    mapped: Dict[str, Any] = {}
    for key, value in record.items():
        normalized = _normalize_key(key)
        target = column_map.get(normalized)
        if target:
            mapped[target] = value
    return mapped


def _resolve_column_map(client: NocoDBClient, table_id: str) -> Optional[Dict[str, str]]:
    endpoints = [
        f"/api/v2/meta/tables/{table_id}/columns",
        f"/api/v2/meta/tables/{table_id}",
        f"/api/v2/tables/{table_id}/columns",
        f"/api/v1/db/meta/tables/{table_id}/columns",
        f"/api/v1/db/meta/tables/{table_id}",
    ]
    for endpoint in endpoints:
        try:
            payload = client.request("GET", endpoint)
        except NocoDBError:
            continue
        columns = _extract_columns(payload)
        if columns:
            return _build_column_map(columns)
    return None


def _extract_columns(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("list", "columns", "data", "items"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def _normalize_key(value: Optional[str]) -> str:
    if not value:
        return ""
    return "".join(ch for ch in str(value).strip().lower() if ch.isalnum())


def _build_column_map(columns: List[Dict[str, Any]]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for column in columns:
        title = column.get("title") or column.get("name") or column.get("column_name")
        column_name = column.get("column_name") or column.get("columnName")
        send_key = title or column_name
        if not send_key:
            continue
        for candidate in (title, column_name):
            normalized = _normalize_key(candidate)
            if normalized and normalized not in mapping:
                mapping[normalized] = send_key
    return mapping


def _apply_column_map(
    record: Dict[str, Any],
    column_map: Optional[Dict[str, str]],
) -> Dict[str, Any]:
    if not column_map:
        return record
    mapped: Dict[str, Any] = {}
    for key, value in record.items():
        normalized = _normalize_key(key)
        target = column_map.get(normalized)
        if target:
            mapped[target] = value
    return mapped


def _record_id(record: Dict[str, Any]) -> Optional[str]:
    for key in ("Id", "id", "ID"):
        value = record.get(key)
        if value is not None:
            return str(value)
    return None


def _fetch_record_ids(
    client: NocoDBClient,
    table_id: str,
    batch_size: int,
) -> List[str]:
    ids: List[str] = []
    offset = 0
    while True:
        payload = client.request(
            "GET",
            f"/api/v2/tables/{table_id}/records",
            params={"limit": batch_size, "offset": offset},
        )
        records = _extract_records(payload)
        if not records:
            break
        for record in records:
            record_id = _record_id(record)
            if record_id:
                ids.append(record_id)
        offset += batch_size
    return ids


def _delete_records(
    client: NocoDBClient,
    table_id: str,
    record_ids: List[str],
    batch_size: int,
) -> None:
    if not record_ids:
        return
    for i in range(0, len(record_ids), batch_size):
        batch = record_ids[i : i + batch_size]
        payload = {"ids": batch}
        try:
            client.request(
                "DELETE",
                f"/api/v2/tables/{table_id}/records",
                json=payload,
            )
        except NocoDBError as exc:
            if exc.status_code not in {400, 404, 405, 422}:
                raise
            for record_id in batch:
                client.request(
                    "DELETE",
                    f"/api/v2/tables/{table_id}/records/{record_id}",
                )


def _insert_records(
    client: NocoDBClient,
    table_id: str,
    records: List[Dict[str, Any]],
    ignore_duplicates: bool,
    batch_size: int,
) -> None:
    if not records:
        return
    column_map = _resolve_column_map(client, table_id)
    for i in range(0, len(records), batch_size):
        batch = records[i : i + batch_size]
        mapped = [_apply_column_map(item, column_map) for item in batch]
        payload = {"records": mapped}
        params = {"ignoreDuplicate": "true"} if ignore_duplicates else {}
        try:
            client.request(
                "POST",
                f"/api/v2/tables/{table_id}/records",
                params=params,
                json=payload,
            )
        except NocoDBError as exc:
            if not params or exc.status_code not in {400, 404, 405, 422}:
                raise
            client.request(
                "POST",
                f"/api/v2/tables/{table_id}/records",
                json=payload,
            )


def sync_nocodb_for_run(
    listings: Iterable,
    dropped: Iterable[Dict[str, Any]],
    run_id: str,
    run_date: date,
    run_timestamp: datetime,
) -> bool:
    base_url = _get_env("YF_NOCO_URL")
    token = _get_env("YF_NOCO_TOKEN")
    base_id = _get_env("YF_NOCO_BASE_ID")
    if not (base_url and token and base_id):
        return False
    client = NocoDBClient(base_url, token, source_id=_get_env("YF_NOCO_SOURCE_ID"))
    listings_table = _get_env("YF_NOCO_TABLE_LISTINGS") or DEFAULT_TABLE_LISTINGS
    runs_table = _get_env("YF_NOCO_TABLE_LISTING_RUNS") or DEFAULT_TABLE_LISTING_RUNS
    listings_table_id = _resolve_table_id(
        client, base_id, listings_table, _get_env("YF_NOCO_TABLE_LISTINGS_ID")
    )
    runs_table_id = _resolve_table_id(
        client, base_id, runs_table, _get_env("YF_NOCO_TABLE_LISTING_RUNS_ID")
    )
    ignore_duplicates = _get_bool_env("YF_NOCO_IGNORE_DUPLICATES", default=True)
    batch_size = _get_int_env("YF_NOCO_BATCH_SIZE", DEFAULT_BATCH_SIZE)

    listing_rows = _build_listing_rows(listings, run_date)
    _insert_records(client, listings_table_id, listing_rows, ignore_duplicates, batch_size)
    run_rows = _build_run_rows(listings, dropped, run_id, run_date, run_timestamp)
    _insert_records(client, runs_table_id, run_rows, ignore_duplicates, batch_size)
    return True


def sync_from_sqlite(truncate: bool = False) -> None:
    base_url = _get_env("YF_NOCO_URL")
    token = _get_env("YF_NOCO_TOKEN")
    base_id = _get_env("YF_NOCO_BASE_ID")
    if not (base_url and token and base_id):
        raise RuntimeError("YF_NOCO_URL, YF_NOCO_TOKEN, and YF_NOCO_BASE_ID are required.")
    client = NocoDBClient(base_url, token, source_id=_get_env("YF_NOCO_SOURCE_ID"))
    listings_table = _get_env("YF_NOCO_TABLE_LISTINGS") or DEFAULT_TABLE_LISTINGS
    runs_table = _get_env("YF_NOCO_TABLE_LISTING_RUNS") or DEFAULT_TABLE_LISTING_RUNS
    listings_table_id = _resolve_table_id(
        client, base_id, listings_table, _get_env("YF_NOCO_TABLE_LISTINGS_ID")
    )
    runs_table_id = _resolve_table_id(
        client, base_id, runs_table, _get_env("YF_NOCO_TABLE_LISTING_RUNS_ID")
    )
    ignore_duplicates = _get_bool_env("YF_NOCO_IGNORE_DUPLICATES", default=True)
    batch_size = _get_int_env("YF_NOCO_BATCH_SIZE", DEFAULT_BATCH_SIZE)

    if truncate:
        listing_ids = _fetch_record_ids(client, listings_table_id, batch_size)
        _delete_records(client, listings_table_id, listing_ids, batch_size)
        run_ids = _fetch_record_ids(client, runs_table_id, batch_size)
        _delete_records(client, runs_table_id, run_ids, batch_size)

    for batch in _stream_sqlite_rows("listings", LISTINGS_COLUMNS, batch_size):
        _insert_records(client, listings_table_id, batch, ignore_duplicates, batch_size)

    for batch in _stream_sqlite_rows("listing_runs", LISTING_RUNS_COLUMNS, batch_size):
        _insert_records(client, runs_table_id, batch, ignore_duplicates, batch_size)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sync SQLite data into NocoDB")
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Delete existing NocoDB records before backfill.",
    )
    return parser.parse_args()


def run_cli() -> int:
    args = parse_args()
    try:
        sync_from_sqlite(truncate=args.truncate)
    except Exception as exc:  # pylint: disable=broad-except
        logging.exception("NocoDB sync failed: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    raise SystemExit(run_cli())
