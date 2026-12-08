"""Configuration & Supabase client helpers for tw-stock-radar."""

from __future__ import annotations

import math
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from supabase import Client, create_client

# Load root .env if present (local dev); GitHub Actions injects env vars directly.
ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

TW_TZ = timezone(timedelta(hours=8))

SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_SERVICE_KEY: str = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()

# Primary Gemini model (fast, ultra-low-cost Flash Lite) with Hydrogen fallback
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
GEMINI_FALLBACK_MODEL: str = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-4-hydrogen").strip()

# Research-backed Taiwan day-trading liquidity & price-band thresholds:
# - Under 100 TWD: >= 5,000 lots AND >= 100M NTD (1億) daily turnover
# - 100~140 TWD:   >= 2,000 lots AND >= 200M NTD (2億) daily turnover
UNDER_100_MIN_PRICE = 15.0
UNDER_100_MAX_PRICE = 100.0
UNDER_100_MIN_VOLUME_LOTS = 5000
UNDER_100_MIN_TURNOVER_NTD = 100_000_000

RANGE_100_140_MIN_PRICE = 100.0
RANGE_100_140_MAX_PRICE = 140.0
RANGE_100_140_MIN_VOLUME_LOTS = 2000
RANGE_100_140_MIN_TURNOVER_NTD = 200_000_000

MIN_AMPLITUDE_PCT = 2.5
MIN_VOLUME_RATIO = 1.5
PICKS_PER_PRICE_BAND = 10
MIN_RR_RATIO = 1.5

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
}


def now_tw() -> datetime:
    """Return current datetime in Asia/Taipei (UTC+8)."""
    return datetime.now(TW_TZ)


def next_trading_date(ref_date: date | None = None) -> date:
    """Return the next weekday (Mon-Fri) after ref_date."""
    d = (ref_date or now_tw().date()) + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def current_or_next_trading_date(ref_date: date | None = None) -> date:
    """Return ref_date if weekday, otherwise next Monday."""
    d = ref_date or now_tw().date()
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def round_tw_tick(price: float, direction: str = "nearest") -> float:
    """Round a price to the official TWSE tick size."""
    if price <= 0:
        return 0.0
    if price < 10:
        tick = 0.01
    elif price < 50:
        tick = 0.05
    elif price < 100:
        tick = 0.1
    elif price < 500:
        tick = 0.5
    elif price < 1000:
        tick = 1.0
    else:
        tick = 5.0

    steps = price / tick
    if direction == "up":
        val = math.ceil(steps - 1e-9) * tick
    elif direction == "down":
        val = math.floor(steps + 1e-9) * tick
    else:
        val = round(steps) * tick
    return round(val, 2)


def get_supabase_client() -> Client:
    """Create a Supabase service-role client for backend writes."""
    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        raise RuntimeError(
            "Missing SUPABASE_URL or SUPABASE_SERVICE_KEY in environment."
        )
    return create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
