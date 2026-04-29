from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Iterable, List, Optional, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from pipeline.models import Listing
from pipeline.sources.base import BaseSource

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/123.0.0.0 Safari/537.36"
)

MODEL_OVERRIDES = {
    "axopar 38": ("axopar", "38-cross-cabin"),
}

MAX_PAGES_PER_MODEL = 8


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower())
    return cleaned.strip("-")


def _build_search_url(base_url: str, model: str) -> str:
    model_key = model.strip().lower()
    if model_key in MODEL_OVERRIDES:
        make, model_slug = MODEL_OVERRIDES[model_key]
    else:
        parts = _slugify(model_key).split("-")
        make = parts[0] if parts else model_key
        model_slug = "-".join(parts[1:]) if len(parts) > 1 else make
    return f"{base_url}/boats-for-sale/?make={make}&model={model_slug}"


def _next_page_url(base_url: str, html: str) -> Optional[str]:
    soup = BeautifulSoup(html, "html.parser")
    link = soup.find("link", rel="next")
    if not link:
        return None
    href = link.get("href")
    if not href:
        return None
    return urljoin(base_url, href)


def _extract_text(node) -> str:
    if not node:
        return ""
    return node.get_text(" ", strip=True)


def _parse_price(text: str) -> Tuple[Optional[float], Optional[str]]:
    if not text:
        return None, None
    lowered = text.lower()
    if "request price" in lowered or "price on application" in lowered:
        return None, None

    currency = None
    value = text.replace(",", "").strip()

    if value.startswith("US$"):
        currency = "USD"
        value = value[3:].strip()
    elif value.startswith("C$"):
        currency = "CAD"
        value = value[2:].strip()
    elif value.startswith("£"):
        currency = "GBP"
        value = value[1:].strip()
    elif value.startswith("€"):
        currency = "EUR"
        value = value[1:].strip()
    elif value.startswith("$"):
        currency = "USD"
        value = value[1:].strip()

    match = re.search(r"[0-9]+(?:\\.[0-9]+)?", value)
    if not match:
        return None, currency
    return float(match.group(0)), currency


class BoatsComSource(BaseSource):
    def fetch(self, models: List[str]) -> str:
        payload = {"pages": []}
        if not models:
            return json.dumps(payload)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=USER_AGENT,
                locale="en-GB",
            )
            page = context.new_page()

            for model in models:
                url = _build_search_url(self.config.base_url, model)
                current_url = url
                pages_seen = 0

                while current_url and pages_seen < MAX_PAGES_PER_MODEL:
                    try:
                        page.goto(current_url, wait_until="domcontentloaded", timeout=60000)
                        page.wait_for_timeout(4000)
                        html = page.content()
                        payload["pages"].append(
                            {"model": model, "url": current_url, "html": html}
                        )
                        next_url = _next_page_url(self.config.base_url, html)
                        if not next_url or next_url == current_url:
                            break
                        current_url = next_url
                        pages_seen += 1
                    except PlaywrightTimeoutError:
                        logging.warning(
                            "boats.com timeout for %s at %s", model, current_url
                        )
                        break
                    except Exception as exc:  # pylint: disable=broad-except
                        logging.exception("boats.com fetch failed for %s: %s", model, exc)
                        break

            browser.close()

        return json.dumps(payload)

    def parse(self, raw: str, models: List[str]) -> Iterable[Listing]:
        if not raw:
            return []
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            logging.warning("boats.com raw payload is not valid JSON")
            return []

        listings = []
        for page_data in payload.get("pages", []):
            model = page_data.get("model") or ""
            html = page_data.get("html") or ""
            if not html:
                continue

            soup = BeautifulSoup(html, "html.parser")
            for item in soup.select("li[data-listing-id]"):
                listing_id = item.get("data-listing-id")
                link = item.select_one("a[href]")
                href = link.get("href") if link else None
                url = urljoin(self.config.base_url, href) if href else None

                title = _extract_text(item.select_one("h2"))
                location = _extract_text(item.select_one(".country"))
                year_text = _extract_text(item.select_one(".year"))
                year = int(year_text) if year_text.isdigit() else None
                price_text = _extract_text(item.select_one(".price"))
                price, currency = _parse_price(price_text)
                img = item.select_one("img")
                image_url = None
                if img:
                    image_url = img.get("data-src") or img.get("src")

                if not listing_id and url:
                    match = re.search(r"(\\d+)", url)
                    listing_id = match.group(1) if match else url

                if not url:
                    continue

                listings.append(
                    Listing(
                        source_id=self.config.source_id,
                        listing_id=str(listing_id),
                        name=title or model,
                        model=model or title,
                        year=year,
                        price=price,
                        currency=currency,
                        price_gbp=None,
                        location=location or None,
                        url=url,
                        image_url=image_url,
                        first_seen_date=None,
                        retrieved_at=datetime.now(timezone.utc),
                        source_timestamp=None,
                    )
                )

        return listings
