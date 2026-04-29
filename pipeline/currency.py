from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path
from typing import Dict, Optional

import requests

from pipeline.config import BASE_DIR

FX_CACHE_FILE = BASE_DIR / "data" / "fx_rates.json"
FX_API_URL = "https://api.frankfurter.app/latest"


class CurrencyConverter:
    def __init__(self, cache_path: Path = FX_CACHE_FILE, api_url: str = FX_API_URL) -> None:
        self.cache_path = cache_path
        self.api_url = api_url
        self._cache = self._load_cache()

    def _load_cache(self) -> Dict[str, Dict[str, float]]:
        if not self.cache_path.exists():
            return {}
        try:
            return json.loads(self.cache_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            logging.warning("FX cache is corrupted, starting fresh")
            return {}

    def _save_cache(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(self._cache, indent=2), encoding="utf-8")

    def get_rate(self, currency: str, on_date: date) -> Optional[float]:
        currency = currency.upper()
        if currency == "GBP":
            return 1.0

        date_key = on_date.isoformat()
        cached = self._cache.get(date_key, {}).get(currency)
        if cached:
            return cached

        try:
            response = requests.get(
                self.api_url,
                params={"from": currency, "to": "GBP"},
                timeout=15,
            )
            response.raise_for_status()
            payload = response.json()
            rate = payload.get("rates", {}).get("GBP")
            if rate is None:
                logging.warning("FX API missing GBP rate for %s", currency)
                return None
            self._cache.setdefault(date_key, {})[currency] = float(rate)
            self._save_cache()
            return float(rate)
        except requests.RequestException as exc:
            logging.warning("FX API request failed for %s: %s", currency, exc)
            return cached

    def convert(self, amount: float, currency: str, on_date: date) -> Optional[float]:
        rate = self.get_rate(currency, on_date)
        if rate is None:
            return None
        return round(float(amount) * rate, 2)
