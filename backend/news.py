"""Lightweight Google News RSS headline fetcher (last 2 days, max 2 titles/ticker, no body)."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote_plus

import feedparser
import requests

from config import HTTP_HEADERS

logger = logging.getLogger(__name__)


def _fetch_single_ticker_news(ticker: str, name: str, max_items: int = 2) -> list[str]:
    query = quote_plus(f"{ticker} {name} when:2d")
    url = f"https://news.google.com/rss/search?q={query}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    try:
        resp = requests.get(url, headers=HTTP_HEADERS, timeout=10)
        resp.raise_for_status()
        feed = feedparser.parse(resp.text)
        titles: list[str] = []
        for entry in feed.entries:
            raw_title = str(entry.get("title", "")).strip()
            if not raw_title:
                continue
            # Strip trailing media suffix " - 媒體" to save tokens
            clean_title = raw_title.rsplit(" - ", 1)[0].strip()
            if clean_title and clean_title not in titles:
                titles.append(clean_title[:80])
            if len(titles) >= max_items:
                break
        return titles
    except Exception as exc:
        logger.debug("News RSS failed for %s %s: %s", ticker, name, exc)
        return []


def fetch_news_for_picks(
    picks: list[dict[str, str]], max_items: int = 2
) -> dict[str, list[str]]:
    """Concurrently fetch up to `max_items` recent headlines for each selected ticker."""
    results: dict[str, list[str]] = {p["ticker"]: [] for p in picks}
    if not picks:
        return results

    with ThreadPoolExecutor(max_workers=6) as pool:
        future_map = {
            pool.submit(_fetch_single_ticker_news, p["ticker"], p["name"], max_items): p["ticker"]
            for p in picks
        }
        for fut in as_completed(future_map):
            ticker = future_map[fut]
            try:
                results[ticker] = fut.result()
            except Exception:
                results[ticker] = []

    total_titles = sum(len(v) for v in results.values())
    logger.info("Fetched %d news headlines across %d tickers.", total_titles, len(picks))
    return results
