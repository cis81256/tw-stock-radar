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

# Primary Gemini model (fast, ultra-low-cost Flash Lite) with fallbacks
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
GEMINI_FALLBACK_MODEL: str = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-4-hydrogen").strip()

# 4 Price Bands (every 100 TWD up to 400 TWD) with liquidity thresholds:
# (band_key, min_price_exclusive_or_inclusive, max_price, min_lots, min_turnover_ntd)
PRICE_BANDS: list[dict[str, float | str]] = [
    {
        "key": "UNDER_100",
        "label": "100元以下",
        "min_price": 15.0,
        "max_price": 100.0,  # 15 < close < 100
        "min_lots": 5000,
        "min_turnover_ntd": 100_000_000,  # >= 1億
    },
    {
        "key": "RANGE_100_200",
        "label": "100-200元",
        "min_price": 100.0,
        "max_price": 200.0,  # 100 <= close < 200
        "min_lots": 2000,
        "min_turnover_ntd": 200_000_000,  # >= 2億
    },
    {
        "key": "RANGE_200_300",
        "label": "200-300元",
        "min_price": 200.0,
        "max_price": 300.0,  # 200 <= close < 300
        "min_lots": 1200,
        "min_turnover_ntd": 250_000_000,  # >= 2.5億
    },
    {
        "key": "RANGE_300_400",
        "label": "300-400元",
        "min_price": 300.0,
        "max_price": 400.01,  # 300 <= close <= 400
        "min_lots": 800,
        "min_turnover_ntd": 250_000_000,  # >= 2.5億
    },
]

MIN_AMPLITUDE_PCT = 2.5
MIN_VOLUME_RATIO = 1.4
PICKS_PER_PRICE_BAND = 5  # 4 bands x up to 5 = up to 20 high-conviction picks total
MIN_PICKS_PER_BAND_FALLBACK = 3

# Realistic intraday day-trade risk/reward bounds (calibrated from Dec 9-14 backtest)
MIN_SL_PCT = 0.015  # 1.5%
MAX_SL_PCT = 0.025  # 2.5%
MAX_TP_PCT = 0.045  # 4.5%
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
