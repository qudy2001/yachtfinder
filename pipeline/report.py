from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, date
from statistics import median
from typing import Dict, List, Optional

from pipeline.models import Listing
from pipeline.storage import (
    REPORTS_DIR,
    REPORTS_DATA_DIR,
    REPORTS_HISTORY_DIR,
    REPORTS_RUNS_DIR,
    ensure_dirs,
)


def _price_stats(values: List[float]) -> Dict[str, Optional[float]]:
    if not values:
        return {"min": None, "max": None, "median": None}
    return {
        "min": round(min(values), 2),
        "max": round(max(values), 2),
        "median": round(median(values), 2),
    }


def build_report(
    run_date: date,
    listings: List[Listing],
    failures: List[Dict[str, str]],
    dropped: List[Dict],
    run_id: str,
    run_timestamp: datetime,
) -> Dict:
    counts_by_source = Counter([item.source_id for item in listings])
    counts_by_model = Counter([item.model for item in listings if item.model])

    prices_by_model: Dict[str, List[float]] = defaultdict(list)
    prices_by_source: Dict[str, List[float]] = defaultdict(list)
    for item in listings:
        if item.price_gbp is None:
            continue
        if item.model:
            prices_by_model[item.model].append(item.price_gbp)
        prices_by_source[item.source_id].append(item.price_gbp)

    dropped_count = len(dropped)
    dropped_by_source = Counter([item.get("source_id") for item in dropped])
    dropped_by_reason = Counter([item.get("drop_reason") for item in dropped])

    summary = {
        "counts_by_source": dict(counts_by_source),
        "counts_by_model": dict(counts_by_model),
        "price_stats_by_model": {k: _price_stats(v) for k, v in prices_by_model.items()},
        "price_stats_by_source": {k: _price_stats(v) for k, v in prices_by_source.items()},
        "dropped_count": dropped_count,
        "dropped_by_source": dict(dropped_by_source),
        "dropped_by_reason": dict(dropped_by_reason),
    }

    timestamp = run_timestamp.isoformat().replace("+00:00", "Z")
    return {
        "run_id": run_id,
        "run_timestamp": timestamp,
        "date": run_date.isoformat(),
        "generated_at": timestamp,
        "summary": summary,
        "listings": [item.to_dict() for item in listings],
        "dropped": dropped,
        "failures": failures,
    }


def write_report_files(report: Dict) -> Dict[str, str]:
    ensure_dirs()
    run_date = report["date"]
    run_id = report.get("run_id")

    latest_json = REPORTS_DIR / "yacht_price_report.json"
    latest_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    history_json = REPORTS_HISTORY_DIR / f"{run_date}.json"
    history_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    data_json = REPORTS_DATA_DIR / f"{run_date}.json"
    data_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    run_json = None
    if run_id:
        run_json = REPORTS_RUNS_DIR / f"{run_id}.json"
        run_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    markdown = render_markdown(report)
    latest_md = REPORTS_DIR / "yacht_price_report.md"
    latest_md.write_text(markdown, encoding="utf-8")

    return {
        "latest_json": str(latest_json),
        "history_json": str(history_json),
        "data_json": str(data_json),
        "run_json": str(run_json) if run_json else "",
        "latest_md": str(latest_md),
    }


def render_markdown(report: Dict) -> str:
    summary = report["summary"]
    lines = [
        "# Yacht Finder Daily Report",
        "",
        f"Date: {report['date']}",
        f"Generated at: {report['generated_at']}",
        "",
        "## Counts by Source",
    ]
    for source, count in summary.get("counts_by_source", {}).items():
        lines.append(f"- {source}: {count}")

    lines.extend(["", "## Counts by Model"])
    for model, count in summary.get("counts_by_model", {}).items():
        lines.append(f"- {model}: {count}")

    lines.extend(["", "## Price Stats by Model (GBP)"])
    for model, stats in summary.get("price_stats_by_model", {}).items():
        lines.append(
            f"- {model}: min {stats['min']}, max {stats['max']}, median {stats['median']}"
        )

    lines.extend(["", "## Dropped Listings"])
    dropped_count = summary.get("dropped_count", 0)
    lines.append(f"- Total: {dropped_count}")
    for source, count in summary.get("dropped_by_source", {}).items():
        lines.append(f"- {source}: {count}")

    lines.extend(["", "## Failures"])
    if not report.get("failures"):
        lines.append("- None")
    else:
        for failure in report["failures"]:
            lines.append(f"- {failure.get('source_id')}: {failure.get('error')}")

    return "\n".join(lines)
