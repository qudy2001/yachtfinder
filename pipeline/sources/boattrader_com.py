from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Iterable, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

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
    return f"{base_url}/boats/make-{make}/model-{model_slug}/"


def _next_page_url(base_url: str, html: str) -> Optional[str]:
    soup = BeautifulSoup(html, "html.parser")
    link = soup.find("link", rel="next")
    if link and link.get("href"):
        return urljoin(base_url, link.get("href"))
    link = soup.find("a", rel="next")
    if link and link.get("href"):
        return urljoin(base_url, link.get("href"))
    link = soup.find("a", attrs={"aria-label": re.compile(r"next", re.I)})
    if link and link.get("href"):
        return urljoin(base_url, link.get("href"))
    link = soup.select_one("a.next")
    if link and link.get("href"):
        return urljoin(base_url, link.get("href"))
    return None


def _extract_text(node) -> str:
    if not node:
        return ""
    return node.get_text(" ", strip=True)


def _parse_price(text: str) -> Tuple[Optional[float], Optional[str]]:
    if not text:
        return None, None
    lowered = text.lower()
    if "request a price" in lowered or "request price" in lowered:
        return None, None
    if "price on application" in lowered:
        return None, None
    if "contact seller" in lowered or "call for price" in lowered:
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


def _parse_year(text: str) -> Optional[int]:
    if not text:
        return None
    match = re.search(r"(19|20)\\d{2}", text)
    if match:
        return int(match.group(0))
    return None


def _normalize_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _matches_model(model: str, title: Optional[str], url: Optional[str]) -> bool:
    if not model:
        return True
    model_key = _normalize_key(model)
    if not model_key:
        return True
    hay = _normalize_key(title or "") + _normalize_key(url or "")
    return model_key in hay


def _parse_location(text: str) -> Optional[str]:
    if not text:
        return None
    if "|" in text:
        return text.split("|", 1)[0].strip() or None
    return text.strip() or None


def _first_value(payload: dict, keys: List[str]):
    for key in keys:
        value = payload.get(key)
        if value is not None and value != "":
            return value
    return None


def _normalize_url(base_url: str, url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    if url.startswith("http://") or url.startswith("https://"):
        return url
    return urljoin(base_url, url)


def _pick_image(nodes) -> Optional[str]:
    for img in nodes or []:
        candidate = img.get("data-src") or img.get("src")
        if not candidate:
            continue
        if candidate.startswith("data:"):
            continue
        return candidate
    return None


def _extract_listing_id(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    path = urlparse(url).path
    match = re.search(r"-(\d+)(?:/|$)", path)
    if match:
        return match.group(1)
    match = re.search(r"(\d+)", path)
    if match:
        return match.group(1)
    return None


def _extract_json_ld_entries(raw_texts: List[str]) -> List[dict]:
    entries: List[dict] = []
    for raw in raw_texts or []:
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, list):
            entries.extend([item for item in parsed if isinstance(item, dict)])
        elif isinstance(parsed, dict):
            entries.append(parsed)
    return entries


def _iter_json_ld_items(obj):
    if isinstance(obj, dict):
        if "itemListElement" in obj:
            yield from _iter_json_ld_items(obj["itemListElement"])
        if obj.get("@type") == "ListItem":
            item = obj.get("item") or obj
            if isinstance(item, dict):
                yield item
        for value in obj.values():
            yield from _iter_json_ld_items(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _iter_json_ld_items(value)


def _listing_from_json_ld(
    item: dict, base_url: str, model: str, source_id: str
) -> Optional[Listing]:
    name = item.get("name") or item.get("title")
    url = _normalize_url(base_url, item.get("url"))

    offers = item.get("offers") or {}
    if isinstance(offers, list) and offers:
        offers = offers[0]
    if not isinstance(offers, dict):
        offers = {}
    price = offers.get("price")
    currency = offers.get("priceCurrency") or offers.get("currency")
    if isinstance(price, str):
        parsed_price, parsed_currency = _parse_price(price)
        price = parsed_price
        currency = parsed_currency or currency

    image = item.get("image") or item.get("imageUrl")
    if isinstance(image, list) and image:
        image = image[0]

    if not url or not name:
        return None
    if not _matches_model(model, name, url):
        return None

    year = _parse_year(name)
    listing_id = _extract_listing_id(url) or url

    return Listing(
        source_id=source_id,
        listing_id=str(listing_id),
        name=name,
        model=model or name,
        year=year,
        price=price if isinstance(price, (int, float)) else None,
        currency=currency,
        price_gbp=None,
        location=None,
        url=url,
        image_url=image if isinstance(image, str) else None,
        first_seen_date=None,
        retrieved_at=datetime.now(timezone.utc),
        source_timestamp=None,
    )


def _iter_state_candidates(obj):
    if isinstance(obj, dict):
        keys = set(obj.keys())
        url_keys = {
            "url",
            "detailUrl",
            "seoUrl",
            "listingUrl",
            "canonicalUrl",
            "href",
        }
        title_keys = {
            "title",
            "name",
            "displayName",
            "headline",
            "modelName",
        }
        if keys.intersection(url_keys) and keys.intersection(title_keys):
            yield obj
        for value in obj.values():
            yield from _iter_state_candidates(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _iter_state_candidates(value)


def _listing_from_state(
    entry: dict, base_url: str, model: str, source_id: str
) -> Optional[Listing]:
    url = _normalize_url(
        base_url,
        _first_value(
            entry,
            [
                "url",
                "detailUrl",
                "seoUrl",
                "listingUrl",
                "canonicalUrl",
                "href",
            ],
        ),
    )
    name = _first_value(
        entry,
        [
            "title",
            "name",
            "displayName",
            "headline",
            "modelName",
        ],
    )
    if not url or not name:
        return None
    if not _matches_model(model, str(name), url):
        return None

    price = _first_value(
        entry,
        ["price", "priceAmount", "askingPrice", "amount", "priceUsd"],
    )
    currency = _first_value(
        entry,
        ["currency", "currencyCode", "priceCurrency"],
    )
    if isinstance(price, str):
        parsed_price, parsed_currency = _parse_price(price)
        price = parsed_price
        currency = parsed_currency or currency
    elif isinstance(price, (int, float)):
        price = float(price)
    else:
        price = None

    image = _first_value(
        entry,
        [
            "image",
            "imageUrl",
            "primaryImageUrl",
            "mainImageUrl",
            "thumbnailUrl",
        ],
    )
    if isinstance(image, list) and image:
        image = image[0]

    city = _first_value(entry, ["city", "locationCity"])
    state = _first_value(entry, ["state", "region", "locationState"])
    postal = _first_value(entry, ["postalCode", "zip", "zipCode"])
    location_parts = [part for part in [city, state] if part]
    location = ", ".join(location_parts)
    if postal:
        location = f"{location} {postal}" if location else str(postal)

    listing_id = _first_value(
        entry,
        ["listingId", "boatId", "listing_id", "id"],
    )
    if not listing_id:
        listing_id = _extract_listing_id(url) or url

    year = _parse_year(str(name))

    return Listing(
        source_id=source_id,
        listing_id=str(listing_id),
        name=str(name),
        model=model or str(name),
        year=year,
        price=price,
        currency=currency,
        price_gbp=None,
        location=location or None,
        url=url,
        image_url=image if isinstance(image, str) else None,
        first_seen_date=None,
        retrieved_at=datetime.now(timezone.utc),
        source_timestamp=None,
    )


class BoattraderComSource(BaseSource):
    def fetch(self, models: List[str]) -> str:
        payload = {"pages": []}
        if not models:
            return json.dumps(payload)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=USER_AGENT,
                locale="en-US",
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
                        extracted = page.evaluate(
                            """() => {
                                const keys = [
                                    "__NEXT_DATA__",
                                    "__PRELOADED_STATE__",
                                    "__APOLLO_STATE__",
                                    "__INITIAL_STATE__",
                                    "__NUXT__",
                                    "__STATE__",
                                ];
                                const state = {};
                                for (const key of keys) {
                                    const value = window[key];
                                    if (!value) continue;
                                    try {
                                        state[key] = JSON.stringify(value);
                                    } catch (err) {
                                        state[key] = null;
                                    }
                                }
                                const ldJson = Array.from(
                                    document.querySelectorAll('script[type=\"application/ld+json\"]')
                                )
                                    .map((node) => node.textContent)
                                    .filter(Boolean);
                                return { state, ldJson };
                            }"""
                        )
                        payload["pages"].append(
                            {
                                "model": model,
                                "url": current_url,
                                "html": html,
                                "state": extracted.get("state") if extracted else None,
                                "ld_json": extracted.get("ldJson") if extracted else None,
                            }
                        )
                        next_url = _next_page_url(self.config.base_url, html)
                        if not next_url or next_url == current_url:
                            break
                        current_url = next_url
                        pages_seen += 1
                    except PlaywrightTimeoutError:
                        logging.warning(
                            "boattrader.com timeout for %s at %s", model, current_url
                        )
                        break
                    except Exception as exc:  # pylint: disable=broad-except
                        logging.exception(
                            "boattrader.com fetch failed for %s: %s", model, exc
                        )
                        break

            browser.close()

        return json.dumps(payload)

    def parse(self, raw: str, models: List[str]) -> Iterable[Listing]:
        if not raw:
            return []
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            logging.warning("boattrader.com raw payload is not valid JSON")
            return []

        listings: List[Listing] = []
        seen = set()

        for page_data in payload.get("pages", []):
            model = page_data.get("model") or ""
            html = page_data.get("html") or ""
            state = page_data.get("state") or {}
            ld_json_raw = page_data.get("ld_json") or []

            if not html:
                html = ""

            if html:
                soup = BeautifulSoup(html, "html.parser")
                for card in soup.select("[data-listing-id]"):
                    listing_id = (
                        card.get("data-listing-id")
                        or card.get("data-reporting-click-product-id")
                    )
                    link = card.select_one("a[href][data-reporting-click-product-id]")
                    if not link:
                        link = card.select_one("a[href]")
                    href = link.get("href") if link else None
                    url = _normalize_url(self.config.base_url, href)

                    title_node = card.select_one('[data-e2e="listingName"]')
                    if not title_node and listing_id:
                        title_node = card.find(id=f"listing-title-{listing_id}")
                    if not title_node:
                        title_node = card.select_one("h2")
                    title = _extract_text(title_node) or _extract_text(link)

                    price_node = card.select_one('[data-e2e="listingPrice"]')
                    price_text = _extract_text(price_node)
                    if not price_text:
                        price_text = _extract_text(
                            card.find(attrs={"aria-label": re.compile("price", re.I)})
                        )
                    price, currency = _parse_price(price_text)

                    location_node = card.select_one(
                        '[data-e2e="listingSellerContent"]'
                    )
                    if not location_node and listing_id:
                        location_node = card.find(id=f"listing-location-{listing_id}")
                    location = _parse_location(_extract_text(location_node))

                    image_url = _pick_image(card.select("img"))
                    year = _parse_year(title)

                    if not listing_id:
                        listing_id = _extract_listing_id(url) or url

                    if not listing_id or not url:
                        continue
                    if not _matches_model(model, title, url):
                        continue
                    if listing_id in seen:
                        continue
                    seen.add(listing_id)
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

            for entry in _extract_json_ld_entries(ld_json_raw):
                for item in _iter_json_ld_items(entry):
                    listing = _listing_from_json_ld(
                        item, self.config.base_url, model, self.config.source_id
                    )
                    if not listing:
                        continue
                    if listing.listing_id in seen:
                        continue
                    seen.add(listing.listing_id)
                    listings.append(listing)

            for state_key, state_json in (state or {}).items():
                if not state_json:
                    continue
                try:
                    parsed_state = json.loads(state_json)
                except json.JSONDecodeError:
                    logging.debug(
                        "boattrader.com state %s could not be parsed", state_key
                    )
                    continue
                for entry in _iter_state_candidates(parsed_state):
                    listing = _listing_from_state(
                        entry, self.config.base_url, model, self.config.source_id
                    )
                    if not listing:
                        continue
                    if listing.listing_id in seen:
                        continue
                    seen.add(listing.listing_id)
                    listings.append(listing)

        return listings
