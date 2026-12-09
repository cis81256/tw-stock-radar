"""Main CLI entry point for tw-stock-radar dual-session backend."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

# Ensure sibling imports work whether invoked as `python backend/main.py` or `python -m backend.main`
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from analyzer import analyze_post_market, analyze_pre_market  # noqa: E402
from config import (  # noqa: E402
    current_or_next_trading_date,
    get_supabase_client,
    next_trading_date,
    now_tw,
)
from evaluator import evaluate_tracking_picks  # noqa: E402
from fetcher import (  # noqa: E402
    fetch_daily_quotes,
    fetch_day_trade_whitelist,
    fetch_historical_ohlcv,
    fetch_institutional_flow,
    fetch_us_overnight_context,
)
from news import fetch_news_items_for_picks  # noqa: E402
from screener import prefilter_candidates, screen_stocks  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("tw-stock-radar")


def run_post_market() -> None:
    """15:30 post-market flow: evaluate past picks -> screen -> news -> single LLM call -> upsert."""
    sb = get_supabase_client()

    # Step 1: 0-Token backtest evaluation of open TRACKING rows
    logger.info("=== [1/5] Evaluating existing TRACKING picks ===")
    evaluate_tracking_picks(sb)

    # Step 2: Fetch TWSE whitelist, daily quotes (MI_INDEX real-time EOD), institutional flow, and K-bars
    logger.info("=== [2/5] Fetching TWSE market data ===")
    whitelist = fetch_day_trade_whitelist()
    quotes = fetch_daily_quotes()
    if not quotes:
        raise RuntimeError("No daily quotes fetched from TWSE.")
    inst_flow = fetch_institutional_flow()

    candidates = prefilter_candidates(quotes, whitelist, inst_flow)
    if not candidates:
        raise RuntimeError("No pre-filtered candidates found.")
    hist_map = fetch_historical_ohlcv(candidates, period="45d")

    # Step 3: 0-Token dual-direction price-band screening (10 UNDER_100 + 10 RANGE_100_140)
    logger.info("=== [3/5] Running 0-token LONG/SHORT price-band screener ===")
    screened = screen_stocks(quotes, inst_flow, hist_map)
    if not screened:
        logger.warning("Screener returned 0 picks; skipping LLM call.")
        return

    # Step 4: Fetch Google News RSS titles + URLs (max 2 per ticker, no body)
    logger.info("=== [4/5] Fetching Google News RSS headlines ===")
    news_items_map = fetch_news_items_for_picks(screened, max_items=2)
    news_map = {t: [it["title"] for it in items] for t, items in news_items_map.items()}

    # Step 5: Single Gemini Structured Output call & replace-upsert to Supabase
    logger.info("=== [5/5] Calling Gemini Structured Output & writing to Supabase ===")
    market_context, ai_map = analyze_post_market(screened, news_map)
    now_dt = now_tw()
    # Derive target_trade_date from actual TWSE quote_date so delayed CI runs never skip a trading day
    raw_quote_date = next(
        (item["metrics"].get("quote_date") for item in screened if item["metrics"].get("quote_date")),
        None,
    )
    base_date = date.fromisoformat(raw_quote_date) if raw_quote_date else now_dt.date()
    target_date = next_trading_date(base_date).isoformat()
    updated_iso = now_dt.isoformat()

    rows = []
    for item in screened:
        t = item["ticker"]
        ai = ai_map.get(t)
        ref = item["ref_price"]
        tp = ai["take_profit_price"] if ai else item["base_tp"]
        sl = ai["stop_loss_price"] if ai else item["base_sl"]
        entry_zone = (
            ai["entry_zone"]
            if ai and ai.get("entry_zone")
            else f"{round(ref * 0.995, 2)}-{round(ref * 1.005, 2)}"
        )
        entry_timing = (
            ai["entry_timing"]
            if ai and ai.get("entry_timing")
            else ("回測5MA不破進場" if item["direction"] == "LONG" else "反彈不過高轉弱空")
        )
        ai_summary = (
            ai["ai_summary"]
            if ai and ai.get("ai_summary")
            else f"量比{item['metrics']['vol_ratio']}x，成交值{item['metrics']['turnover_yi']}億"
        )

        metrics_with_news = dict(item["metrics"])
        metrics_with_news["news_items"] = news_items_map.get(t, [])

        rows.append(
            {
                "target_trade_date": target_date,
                "session": "1530_POST",
                "ticker": t,
                "name": item["name"],
                "direction": item["direction"],
                "ref_price": ref,
                "entry_timing": entry_timing,
                "entry_zone": entry_zone,
                "take_profit_price": tp,
                "stop_loss_price": sl,
                "metrics_json": metrics_with_news,
                "news_titles": news_map.get(t, []),
                "ai_summary": ai_summary,
                "market_context": market_context,
                "status": "TRACKING",
                "created_at": updated_iso,
            }
        )

    # Remove stale rows for the same (target_trade_date, 1530_POST) before inserting fresh batch
    sb.table("daily_picks").delete().eq("target_trade_date", target_date).eq(
        "session", "1530_POST"
    ).execute()

    sb.table("daily_picks").upsert(
        rows, on_conflict="target_trade_date,session,ticker"
    ).execute()
    logger.info(
        "Successfully wrote %d fresh picks for %s (1530_POST) at %s.",
        len(rows),
        target_date,
        updated_iso,
    )


def run_pre_market() -> None:
    """08:10 pre-market flow: load latest 1530_POST picks -> US indices & news -> calibrate -> upsert."""
    sb = get_supabase_client()
    now_dt = now_tw()
    target_date = current_or_next_trading_date(now_dt.date()).isoformat()
    updated_iso = now_dt.isoformat()

    logger.info("=== [1/4] Loading latest 1530_POST picks ===")
    resp = (
        sb.table("daily_picks")
        .select("*")
        .eq("session", "1530_POST")
        .eq("target_trade_date", target_date)
        .execute()
    )
    post_picks = resp.data or []

    if not post_picks:
        latest = (
            sb.table("daily_picks")
            .select("target_trade_date")
            .eq("session", "1530_POST")
            .order("target_trade_date", desc=True)
            .limit(1)
            .execute()
        )
        if not latest.data:
            logger.warning("No 1530_POST picks found in Supabase; aborting pre_market.")
            return
        latest_date = latest.data[0]["target_trade_date"]
        logger.info("Using latest available 1530_POST batch from %s.", latest_date)
        post_picks = (
            sb.table("daily_picks")
            .select("*")
            .eq("session", "1530_POST")
            .eq("target_trade_date", latest_date)
            .execute()
            .data
            or []
        )
        target_date = latest_date

    logger.info("=== [2/4] Fetching US overnight market (^SOX, ^IXIC, TSM) ===")
    us_context = fetch_us_overnight_context()
    logger.info("US overnight context: %s", us_context)

    logger.info("=== [3/4] Fetching overnight Google News RSS ===")
    news_items_map = fetch_news_items_for_picks(
        [{"ticker": r["ticker"], "name": r["name"]} for r in post_picks], max_items=2
    )
    news_map = {t: [it["title"] for it in items] for t, items in news_items_map.items()}

    logger.info("=== [4/4] Calibrating via single Gemini call & upserting 0810_PRE ===")
    market_context, ai_map = analyze_pre_market(post_picks, us_context, news_map)

    rows = []
    for r in post_picks:
        t = r["ticker"]
        ai = ai_map.get(t)
        metrics = dict(r.get("metrics_json") or {})
        metrics["us_overnight"] = us_context
        if news_items_map.get(t):
            metrics["news_items"] = news_items_map[t]

        rows.append(
            {
                "target_trade_date": target_date,
                "session": "0810_PRE",
                "ticker": t,
                "name": r["name"],
                "direction": r["direction"],
                "ref_price": float(r["ref_price"]),
                "entry_timing": ai["entry_timing"] if ai else r["entry_timing"],
                "entry_zone": ai["entry_zone"] if ai else r.get("entry_zone"),
                "take_profit_price": (
                    ai["take_profit_price"] if ai else float(r["take_profit_price"])
                ),
                "stop_loss_price": (
                    ai["stop_loss_price"] if ai else float(r["stop_loss_price"])
                ),
                "metrics_json": metrics,
                "news_titles": news_map.get(t) or r.get("news_titles") or [],
                "ai_summary": ai["ai_summary"] if ai else r.get("ai_summary"),
                "market_context": market_context,
                "status": "TRACKING",
                "created_at": updated_iso,
            }
        )

    sb.table("daily_picks").delete().eq("target_trade_date", target_date).eq(
        "session", "0810_PRE"
    ).execute()

    sb.table("daily_picks").upsert(
        rows, on_conflict="target_trade_date,session,ticker"
    ).execute()
    logger.info(
        "Successfully wrote %d calibrated picks for %s (0810_PRE) at %s.",
        len(rows),
        target_date,
        updated_iso,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="tw-stock-radar dual-session runner")
    parser.add_argument(
        "--mode",
        choices=["post_market", "pre_market"],
        required=True,
        help="Execution mode: post_market (15:30) or pre_market (08:10)",
    )
    args = parser.parse_args()

    if args.mode == "post_market":
        run_post_market()
    else:
        run_pre_market()


if __name__ == "__main__":
    main()
