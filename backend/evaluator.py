"""0-Token backtest evaluator for tracking D+1 ~ D+3 performance in Supabase."""

from __future__ import annotations

import logging
from datetime import date

from supabase import Client

from config import now_tw
from fetcher import fetch_historical_ohlcv

logger = logging.getLogger(__name__)


def evaluate_tracking_picks(sb: Client) -> int:
    """Evaluate all TRACKING rows in daily_picks and update D1~D3 & TP/SL status."""
    resp = (
        sb.table("daily_picks")
        .select(
            "id, target_trade_date, ticker, direction, ref_price, "
            "take_profit_price, stop_loss_price, days_tracked, "
            "hit_take_profit, hit_stop_loss"
        )
        .eq("status", "TRACKING")
        .execute()
    )
    rows = resp.data or []
    if not rows:
        logger.info("No TRACKING picks to evaluate.")
        return 0

    today = now_tw().date()
    eligible = [r for r in rows if date.fromisoformat(r["target_trade_date"]) <= today]
    if not eligible:
        logger.info("All %d TRACKING picks are for future dates.", len(rows))
        return 0

    unique_tickers = sorted({r["ticker"] for r in eligible})
    hist_map = fetch_historical_ohlcv(unique_tickers, period="1mo")

    updated = 0
    for row in eligible:
        ticker = row["ticker"]
        bars = hist_map.get(ticker)
        if not bars:
            continue

        target_dt = date.fromisoformat(row["target_trade_date"])
        post_bars = [b for b in bars if b["date"] >= target_dt][:3]
        if not post_bars:
            continue

        ref_price = float(row["ref_price"])
        tp = float(row["take_profit_price"])
        sl = float(row["stop_loss_price"])
        direction = (row.get("direction") or "LONG").upper()

        hit_tp = bool(row.get("hit_take_profit", False))
        hit_sl = bool(row.get("hit_stop_loss", False))
        returns: list[float] = []

        for bar in post_bars:
            high = float(bar["high"])
            low = float(bar["low"])
            close = float(bar["close"])

            if direction == "SHORT":
                ret = round(((ref_price - close) / ref_price) * 100.0, 2)
                if low <= tp:
                    hit_tp = True
                if high >= sl:
                    hit_sl = True
            else:
                ret = round(((close - ref_price) / ref_price) * 100.0, 2)
                if high >= tp:
                    hit_tp = True
                if low <= sl:
                    hit_sl = True
            returns.append(ret)

        days_tracked = len(returns)
        update_payload: dict[str, object] = {
            "days_tracked": days_tracked,
            "hit_take_profit": hit_tp,
            "hit_stop_loss": hit_sl,
            "status": "COMPLETED" if days_tracked >= 3 else "TRACKING",
        }
        if days_tracked >= 1:
            update_payload["d1_return_pct"] = returns[0]
        if days_tracked >= 2:
            update_payload["d2_return_pct"] = returns[1]
        if days_tracked >= 3:
            update_payload["d3_return_pct"] = returns[2]

        sb.table("daily_picks").update(update_payload).eq("id", row["id"]).execute()
        updated += 1

    logger.info("Evaluated and updated %d TRACKING picks.", updated)
    return updated
