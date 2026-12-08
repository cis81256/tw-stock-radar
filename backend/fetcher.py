"""Market data fetcher: TWSE RWD MI_INDEX (real-time EOD) + T86 + Yahoo Finance OHLCV."""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

import requests
import urllib3

from config import HTTP_HEADERS, now_tw

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
logger = logging.getLogger(__name__)

TICKER_RE = re.compile(r"^[1-9]\d{3}$")

# Lazy optional yfinance import (works on GitHub Actions Linux; falls back to Yahoo HTTP API if blocked on Windows)
try:
    import yfinance as yf  # type: ignore

    HAS_YFINANCE = True
except Exception as _yf_exc:
    yf = None  # type: ignore
    HAS_YFINANCE = False
    logger.info("yfinance unavailable locally (%s); using Yahoo Finance HTTP API.", _yf_exc)


def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).replace(",", "").replace("+", "").replace("X", "").strip()
    if not s or s in ("--", "-", "N/A", "除權", "除息", "除權息"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _to_int(val: Any) -> int:
    f = _to_float(val)
    return int(round(f)) if f is not None else 0


def _get_json(url: str, timeout: int = 20) -> Any:
    resp = requests.get(url, headers=HTTP_HEADERS, timeout=timeout, verify=False)
    resp.raise_for_status()
    return resp.json()


def fetch_yahoo_chart_bars(symbol: str, range_str: str = "45d") -> list[dict[str, Any]]:
    """Fetch daily OHLCV bars for a single Yahoo Finance symbol via v8 chart JSON API."""
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol)}"
        f"?range={range_str}&interval=1d"
    )
    try:
        resp = requests.get(url, headers=HTTP_HEADERS, timeout=15)
        resp.raise_for_status()
        payload = resp.json()
        res_list = (payload.get("chart") or {}).get("result") or []
        if not res_list:
            return []
        res = res_list[0]
        timestamps = res.get("timestamp") or []
        quote_list = (res.get("indicators") or {}).get("quote") or [{}]
        q = quote_list[0] if quote_list else {}
        opens = q.get("open") or []
        highs = q.get("high") or []
        lows = q.get("low") or []
        closes = q.get("close") or []
        vols = q.get("volume") or []

        bars: list[dict[str, Any]] = []
        for i, ts in enumerate(timestamps):
            o = opens[i] if i < len(opens) else None
            h = highs[i] if i < len(highs) else None
            l = lows[i] if i < len(lows) else None
            c = closes[i] if i < len(closes) else None
            v = vols[i] if i < len(vols) else 0
            if None in (o, h, l, c):
                continue
            bar_date = datetime.fromtimestamp(ts, tz=timezone(timedelta(hours=8))).date()
            bars.append(
                {
                    "date": bar_date,
                    "open": float(o),
                    "high": float(h),
                    "low": float(l),
                    "close": float(c),
                    "volume": float(v or 0),
                }
            )
        return bars
    except Exception as exc:
        logger.debug("Yahoo chart API failed for %s: %s", symbol, exc)
        return []


def fetch_day_trade_whitelist() -> set[str]:
    """Fetch TWSE eligible day-trading stock codes (4-digit ordinary stocks)."""
    whitelist: set[str] = set()

    # Source 1: TWSE RWD TWTB4U (most up-to-date)
    today = now_tw().date()
    for offset in range(6):
        d = today - timedelta(days=offset)
        if d.weekday() >= 5:
            continue
        date_str = d.strftime("%Y%m%d")
        url = f"https://www.twse.com.tw/rwd/zh/dayTrading/TWTB4U?date={date_str}&response=json"
        try:
            payload = _get_json(url)
            if payload.get("stat") == "OK":
                tables = payload.get("tables") or []
                rows = payload.get("data") or []
                if not rows and tables:
                    for tbl in tables:
                        if tbl.get("data"):
                            rows = tbl["data"]
                            break
                for r in rows:
                    if r and TICKER_RE.match(str(r[0]).strip()):
                        whitelist.add(str(r[0]).strip())
                if whitelist:
                    logger.info(
                        "Loaded %d tickers from TWSE RWD TWTB4U (%s).",
                        len(whitelist),
                        date_str,
                    )
                    return whitelist
        except Exception as exc:
            logger.debug("TWSE RWD TWTB4U (%s) failed: %s", date_str, exc)

    # Source 2: TWSE OpenAPI TWTB4U fallback
    try:
        data = _get_json("https://openapi.twse.com.tw/v1/exchangeReport/TWTB4U")
        if isinstance(data, list):
            for row in data:
                code = str(row.get("Code", "")).strip()
                if TICKER_RE.match(code):
                    whitelist.add(code)
        if whitelist:
            logger.info("Loaded %d tickers from TWSE OpenAPI TWTB4U.", len(whitelist))
            return whitelist
    except Exception as exc:
        logger.warning("TWSE OpenAPI TWTB4U failed: %s", exc)

    logger.warning("Could not load TWSE day-trade whitelist; falling back to all 4-digit stocks.")
    return whitelist


def fetch_daily_quotes() -> dict[str, dict[str, Any]]:
    """Fetch latest daily OHLCV for all TWSE listed stocks (RWD MI_INDEX primary for real-time EOD)."""
    quotes: dict[str, dict[str, Any]] = {}

    # Source 1 (PRIMARY): TWSE RWD MI_INDEX (updates right after market close; OpenAPI can lag 1 day!)
    today = now_tw().date()
    for offset in range(7):
        d = today - timedelta(days=offset)
        if d.weekday() >= 5:
            continue
        date_str = d.strftime("%Y%m%d")
        iso_date = d.isoformat()
        url = (
            f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX"
            f"?date={date_str}&type=ALLBUT0999&response=json"
        )
        try:
            payload = _get_json(url)
            if payload.get("stat") != "OK":
                continue
            for tbl in payload.get("tables", []):
                fields = tbl.get("fields", [])
                if "證券代號" in fields and "收盤價" in fields:
                    idx_code = fields.index("證券代號")
                    idx_name = fields.index("證券名稱")
                    idx_vol = fields.index("成交股數")
                    idx_val = fields.index("成交金額") if "成交金額" in fields else -1
                    idx_open = fields.index("開盤價")
                    idx_high = fields.index("最高價")
                    idx_low = fields.index("最低價")
                    idx_close = fields.index("收盤價")
                    idx_sign = fields.index("漲跌(+/-)") if "漲跌(+/-)" in fields else -1
                    idx_diff = fields.index("漲跌價差") if "漲跌價差" in fields else -1
                    for r in tbl.get("data", []):
                        code = str(r[idx_code]).strip()
                        if not TICKER_RE.match(code):
                            continue
                        close = _to_float(r[idx_close])
                        open_p = _to_float(r[idx_open])
                        high = _to_float(r[idx_high])
                        low = _to_float(r[idx_low])
                        vol_shares = _to_int(r[idx_vol])
                        if not close or not open_p or not high or not low or vol_shares <= 0:
                            continue
                        trade_val = (
                            _to_int(r[idx_val])
                            if idx_val >= 0
                            else int(round(vol_shares * close))
                        )
                        diff = _to_float(r[idx_diff]) if idx_diff >= 0 else 0.0
                        diff = diff or 0.0
                        if idx_sign >= 0 and "-" in str(r[idx_sign]):
                            diff = -abs(diff)
                        prev_close = close - diff if (close - diff) > 0 else open_p
                        quotes[code] = {
                            "ticker": code,
                            "name": str(r[idx_name]).strip(),
                            "quote_date": iso_date,
                            "open": open_p,
                            "high": high,
                            "low": low,
                            "close": close,
                            "prev_close": prev_close,
                            "change": diff,
                            "change_pct": round((diff / prev_close) * 100, 2) if prev_close else 0.0,
                            "volume_shares": vol_shares,
                            "volume_lots": round(vol_shares / 1000.0, 1),
                            "trade_value_ntd": trade_val,
                            "turnover_yi": round(trade_val / 100_000_000.0, 2),
                            "amplitude_pct": round(((high - low) / prev_close) * 100, 2) if prev_close else 0.0,
                        }
                    if quotes:
                        logger.info(
                            "Loaded %d daily quotes from TWSE MI_INDEX (%s).",
                            len(quotes),
                            date_str,
                        )
                        return quotes
        except Exception as exc:
            logger.debug("TWSE MI_INDEX (%s) failed: %s", date_str, exc)

    # Source 2 (FALLBACK): TWSE OpenAPI STOCK_DAY_ALL
    try:
        data = _get_json("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL")
        if isinstance(data, list) and data:
            for row in data:
                code = str(row.get("Code", "")).strip()
                if not TICKER_RE.match(code):
                    continue
                close = _to_float(row.get("ClosingPrice"))
                open_p = _to_float(row.get("OpeningPrice"))
                high = _to_float(row.get("HighestPrice"))
                low = _to_float(row.get("LowestPrice"))
                vol_shares = _to_int(row.get("TradeVolume"))
                trade_val = _to_int(row.get("TradeValue")) or int(round(vol_shares * (close or 0)))
                change = _to_float(row.get("Change")) or 0.0
                if not close or not open_p or not high or not low or vol_shares <= 0:
                    continue
                prev_close = close - change if (close - change) > 0 else open_p
                quotes[code] = {
                    "ticker": code,
                    "name": str(row.get("Name", code)).strip(),
                    "quote_date": today.isoformat(),
                    "open": open_p,
                    "high": high,
                    "low": low,
                    "close": close,
                    "prev_close": prev_close,
                    "change": change,
                    "change_pct": round((change / prev_close) * 100, 2) if prev_close else 0.0,
                    "volume_shares": vol_shares,
                    "volume_lots": round(vol_shares / 1000.0, 1),
                    "trade_value_ntd": trade_val,
                    "turnover_yi": round(trade_val / 100_000_000.0, 2),
                    "amplitude_pct": round(((high - low) / prev_close) * 100, 2) if prev_close else 0.0,
                }
            if quotes:
                logger.info("Loaded %d daily quotes from TWSE OpenAPI fallback.", len(quotes))
                return quotes
    except Exception as exc:
        logger.warning("TWSE OpenAPI STOCK_DAY_ALL fallback failed: %s", exc)

    return quotes


def fetch_institutional_flow() -> dict[str, dict[str, float]]:
    """Fetch TWSE T86 institutional investor net buy/sell (in lots = shares/1000)."""
    flow: dict[str, dict[str, float]] = {}
    today = now_tw().date()

    for offset in range(7):
        d = today - timedelta(days=offset)
        if d.weekday() >= 5:
            continue
        date_str = d.strftime("%Y%m%d")
        url = (
            f"https://www.twse.com.tw/rwd/zh/fund/T86"
            f"?date={date_str}&selectType=ALLBUT0999&response=json"
        )
        try:
            payload = _get_json(url)
            if payload.get("stat") != "OK" or not payload.get("data"):
                continue
            fields = payload.get("fields", [])
            idx_code = 0
            idx_foreign = next(
                (i for i, f in enumerate(fields) if "外陸資買賣超股數" in f),
                4,
            )
            idx_trust = next(
                (i for i, f in enumerate(fields) if "投信買賣超股數" in f),
                10,
            )
            idx_total = next(
                (i for i, f in enumerate(fields) if "三大法人買賣超股數" in f),
                len(fields) - 1,
            )
            for row in payload["data"]:
                code = str(row[idx_code]).strip()
                if not TICKER_RE.match(code):
                    continue
                foreign_shares = _to_int(row[idx_foreign]) if idx_foreign < len(row) else 0
                trust_shares = _to_int(row[idx_trust]) if idx_trust < len(row) else 0
                total_shares = _to_int(row[idx_total]) if idx_total < len(row) else 0
                flow[code] = {
                    "foreign_lots": round(foreign_shares / 1000.0, 1),
                    "trust_lots": round(trust_shares / 1000.0, 1),
                    "total_inst_lots": round(total_shares / 1000.0, 1),
                }
            if flow:
                logger.info("Loaded T86 institutional flow for %d tickers (%s).", len(flow), date_str)
                return flow
        except Exception as exc:
            logger.debug("TWSE T86 (%s) failed: %s", date_str, exc)

    logger.warning("Could not load TWSE T86 institutional flow.")
    return flow


def fetch_historical_ohlcv(
    tickers: list[str], period: str = "45d"
) -> dict[str, list[dict[str, Any]]]:
    """Download historical daily OHLCV bars for TW tickers (yfinance with pure-HTTP fallback)."""
    if not tickers:
        return {}
    result: dict[str, list[dict[str, Any]]] = {}

    if HAS_YFINANCE and yf is not None:
        yf_symbols = [f"{t}.TW" for t in tickers]
        chunk_size = 60
        for i in range(0, len(yf_symbols), chunk_size):
            chunk = yf_symbols[i : i + chunk_size]
            try:
                df = yf.download(
                    tickers=chunk,
                    period=period,
                    interval="1d",
                    group_by="ticker",
                    auto_adjust=False,
                    threads=True,
                    progress=False,
                )
                if df is None or df.empty:
                    continue
                for sym in chunk:
                    code = sym.replace(".TW", "")
                    if len(chunk) == 1:
                        sub = df.copy()
                        if hasattr(sub.columns, "levels"):
                            sub.columns = sub.columns.get_level_values(0)
                    else:
                        if sym not in set(df.columns.get_level_values(0)):
                            continue
                        sub = df[sym]
                    sub = sub.dropna(subset=["Close", "High", "Low", "Open"])
                    bars = [
                        {
                            "date": idx.date() if hasattr(idx, "date") else date.fromisoformat(str(idx)[:10]),
                            "open": float(r["Open"]),
                            "high": float(r["High"]),
                            "low": float(r["Low"]),
                            "close": float(r["Close"]),
                            "volume": float(r.get("Volume", 0) or 0),
                        }
                        for idx, r in sub.iterrows()
                    ]
                    if bars:
                        result[code] = bars
            except Exception as exc:
                logger.warning("yfinance chunk %d failed: %s", i, exc)

    missing = [t for t in tickers if t not in result]
    if missing:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futs = {
                pool.submit(fetch_yahoo_chart_bars, f"{t}.TW", period): t
                for t in missing
            }
            for fut in as_completed(futs):
                code = futs[fut]
                try:
                    bars = fut.result()
                    if bars:
                        result[code] = bars
                except Exception:
                    pass

    logger.info("Downloaded historical OHLCV for %d / %d candidates.", len(result), len(tickers))
    return result


def fetch_us_overnight_context() -> dict[str, Any]:
    """Fetch overnight US market performance (^SOX, ^IXIC, TSM) for pre-market calibration."""
    symbols = {"SOX": "^SOX", "IXIC": "^IXIC", "TSM": "TSM"}
    summary: dict[str, Any] = {}

    for label, sym in symbols.items():
        bars: list[dict[str, Any]] = []
        if HAS_YFINANCE and yf is not None:
            try:
                df = yf.download(
                    tickers=sym,
                    period="5d",
                    interval="1d",
                    auto_adjust=False,
                    progress=False,
                )
                if df is not None and not df.empty:
                    if hasattr(df.columns, "levels"):
                        df.columns = df.columns.get_level_values(0)
                    df = df.dropna(subset=["Close"])
                    for idx, r in df.iterrows():
                        bars.append(
                            {
                                "date": idx.date() if hasattr(idx, "date") else date.fromisoformat(str(idx)[:10]),
                                "close": float(r["Close"]),
                            }
                        )
            except Exception as exc:
                logger.debug("yfinance US symbol %s failed: %s", sym, exc)

        if len(bars) < 2:
            bars = fetch_yahoo_chart_bars(sym, "10d")

        if len(bars) >= 2:
            last_close = float(bars[-1]["close"])
            prev_close = float(bars[-2]["close"])
            chg_pct = round(((last_close - prev_close) / prev_close) * 100.0, 2)
            summary[label] = {
                "symbol": sym,
                "date": bars[-1]["date"].isoformat(),
                "close": round(last_close, 2),
                "change_pct": chg_pct,
            }

    return summary
