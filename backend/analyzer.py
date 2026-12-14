"""Single-call Gemini Structured Output analyzer for post-market & pre-market sessions."""

from __future__ import annotations

import json
import logging
from typing import Any

from google import genai
from pydantic import BaseModel, Field

from config import (
    GEMINI_API_KEY,
    GEMINI_FALLBACK_MODEL,
    GEMINI_MODEL,
    MAX_SL_PCT,
    MAX_TP_PCT,
    MIN_RR_RATIO,
    round_tw_tick,
)

logger = logging.getLogger(__name__)


class PickAnalysis(BaseModel):
    ticker: str = Field(description="4-digit Taiwan stock code, e.g. '2330'")
    entry_timing: str = Field(
        description="Concrete intraday entry timing cue in Traditional Chinese, strictly <= 30 chars"
    )
    entry_zone: str = Field(
        description="Compact entry price zone string, e.g. '102.5-104.0'"
    )
    take_profit_price: float = Field(description="Calibrated take-profit price")
    stop_loss_price: float = Field(description="Calibrated stop-loss price")
    ai_summary: str = Field(
        description="Concise catalyst & technical rationale in Traditional Chinese, strictly <= 50 chars"
    )


class BatchAnalysisResult(BaseModel):
    market_context: str = Field(
        description="One-sentence market tone summary in Traditional Chinese (<= 60 chars)"
    )
    picks: list[PickAnalysis] = Field(
        description="Analysis entries matching every input ticker"
    )


def _call_gemini_structured(prompt: str) -> BatchAnalysisResult:
    """Invoke Gemini Interactions API once with strict JSON Schema structured output."""
    if not GEMINI_API_KEY:
        raise RuntimeError("Missing GEMINI_API_KEY in environment.")

    client = genai.Client(api_key=GEMINI_API_KEY)
    schema = BatchAnalysisResult.model_json_schema()

    models_to_try = [GEMINI_MODEL]
    for fallback in (GEMINI_FALLBACK_MODEL, "gemini-3.1-flash-lite"):
        if fallback and fallback not in models_to_try:
            models_to_try.append(fallback)

    last_err: Exception | None = None
    for model_name in models_to_try:
        try:
            logger.info("Calling Gemini Interactions API (model=%s)...", model_name)
            interaction = client.interactions.create(
                model=model_name,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema,
                },
                store=False,
            )
            text = interaction.output_text
            if not text:
                raise ValueError(f"Empty output_text from model {model_name}")
            usage = getattr(interaction, "usage", None)
            if usage:
                logger.info("Gemini usage (%s): %s", model_name, usage)
            return BatchAnalysisResult.model_validate_json(text)
        except Exception as exc:
            logger.warning("Gemini model %s failed: %s", model_name, exc)
            last_err = exc

    raise RuntimeError(f"All Gemini models failed: {last_err}")


def _validate_levels(
    direction: str,
    ref_price: float,
    tp: float,
    sl: float,
    fallback_tp: float,
    fallback_sl: float,
) -> tuple[float, float]:
    """Ensure TP/SL respect direction, realistic intraday bounds (<=5% TP, <=3% SL), and R:R >= 1.5."""
    tp_r = round_tw_tick(tp, "up" if direction == "LONG" else "down")
    sl_r = round_tw_tick(sl, "down" if direction == "LONG" else "up")

    if direction == "LONG":
        if tp_r <= ref_price or sl_r >= ref_price:
            return fallback_tp, fallback_sl
        tp_dist = (tp_r - ref_price) / ref_price
        sl_dist = (ref_price - sl_r) / ref_price
        rr = (tp_r - ref_price) / max(ref_price - sl_r, 0.01)
        if rr < MIN_RR_RATIO - 0.05 or tp_dist > MAX_TP_PCT + 0.006 or sl_dist > MAX_SL_PCT + 0.005:
            return fallback_tp, fallback_sl
    else:
        if tp_r >= ref_price or sl_r <= ref_price:
            return fallback_tp, fallback_sl
        tp_dist = (ref_price - tp_r) / ref_price
        sl_dist = (sl_r - ref_price) / ref_price
        rr = (ref_price - tp_r) / max(sl_r - ref_price, 0.01)
        if rr < MIN_RR_RATIO - 0.05 or tp_dist > MAX_TP_PCT + 0.006 or sl_dist > MAX_SL_PCT + 0.005:
            return fallback_tp, fallback_sl

    return tp_r, sl_r


def analyze_post_market(
    screened: list[dict[str, Any]], news_map: dict[str, list[str]]
) -> tuple[str, dict[str, dict[str, Any]]]:
    """Single LLM call for 15:30 post-market initial picks."""
    compact_payload = []
    for item in screened:
        m = item["metrics"]
        compact_payload.append(
            {
                "t": item["ticker"],
                "n": item["name"],
                "dir": item["direction"],
                "c": item["ref_price"],
                "chg%": m["change_pct"],
                "vr": m["vol_ratio"],
                "rsi6": m["rsi6"],
                "atr": m["atr14"],
                "r1": m["r1"],
                "s1": m["s1"],
                "f%": m["foreign_ratio_pct"],
                "it%": m["trust_ratio_pct"],
                "tp0": item["base_tp"],
                "sl0": item["base_sl"],
                "news": news_map.get(item["ticker"], []),
            }
        )

    prompt = (
        "你是台股短線當沖交易員。請根據以下壓縮 JSON（已由程式算好 ATR 與 Pivot 基準 tp0/sl0），"
        "針對每檔標的產出明日當沖作戰計畫（嚴格繁體中文）：\n"
        "1. entry_timing：30字內具體進場時機（例：開盤回測5MA不破進場、開高跌破開盤價轉弱空）。\n"
        "2. entry_zone：進場價位區間（例：102.5-104.0）。\n"
        "3. take_profit_price / stop_loss_price：可微調 tp0/sl0，但 LONG 必須 TP>c>SL、SHORT 必須 SL>c>TP，且盈虧比 >= 1.5。\n"
        "4. ai_summary：50字內結合量能、法人與新聞的精簡理由。\n"
        "5. market_context：60字內今日盤面多空結構摘要。\n"
        f"資料：{json.dumps(compact_payload, ensure_ascii=False, separators=(',', ':'))}"
    )

    res = _call_gemini_structured(prompt)
    by_ticker: dict[str, dict[str, Any]] = {}
    pick_lookup = {x["ticker"]: x for x in screened}

    for p in res.picks:
        src = pick_lookup.get(p.ticker)
        if not src:
            continue
        tp, sl = _validate_levels(
            src["direction"],
            src["ref_price"],
            p.take_profit_price,
            p.stop_loss_price,
            src["base_tp"],
            src["base_sl"],
        )
        by_ticker[p.ticker] = {
            "entry_timing": p.entry_timing.strip()[:30],
            "entry_zone": p.entry_zone.strip()[:30],
            "take_profit_price": tp,
            "stop_loss_price": sl,
            "ai_summary": p.ai_summary.strip()[:50],
        }

    return res.market_context.strip()[:120], by_ticker


def analyze_pre_market(
    post_picks: list[dict[str, Any]],
    us_context: dict[str, Any],
    news_map: dict[str, list[str]],
) -> tuple[str, dict[str, dict[str, Any]]]:
    """Single LLM call for 08:10 pre-market calibration using US overnight & fresh news."""
    compact_picks = []
    for row in post_picks:
        compact_picks.append(
            {
                "t": row["ticker"],
                "n": row["name"],
                "dir": row["direction"],
                "c": float(row["ref_price"]),
                "tp0": float(row["take_profit_price"]),
                "sl0": float(row["stop_loss_price"]),
                "ez0": row.get("entry_zone") or "",
                "et0": row.get("entry_timing") or "",
                "news": news_map.get(row["ticker"], row.get("news_titles") or []),
            }
        )

    payload = {"us": us_context, "picks": compact_picks}
    prompt = (
        "你是台股早盤當沖策略師。請結合美股隔夜表現（SOX費半、IXIC那指、TSM台積電ADR）與隔夜新聞，"
        "校準昨日盤後初選名單的今日 09:00 開盤點位與進場時機（嚴格繁體中文）：\n"
        "1. entry_timing：30字內開盤實戰節奏（需考量跳空開高/開低應對）。\n"
        "2. entry_zone：校準後進場區間（例：103.0-104.5）。\n"
        "3. take_profit_price / stop_loss_price：維持 LONG TP>c>SL、SHORT SL>c>TP 且盈虧比 >= 1.5。\n"
        "4. ai_summary：50字內盤前校準重點與風險提示。\n"
        "5. market_context：60字內美股隔夜影響與台股開盤氣氛判讀。\n"
        f"資料：{json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}"
    )

    res = _call_gemini_structured(prompt)
    by_ticker: dict[str, dict[str, Any]] = {}
    pick_lookup = {x["ticker"]: x for x in post_picks}

    for p in res.picks:
        src = pick_lookup.get(p.ticker)
        if not src:
            continue
        tp, sl = _validate_levels(
            src["direction"],
            float(src["ref_price"]),
            p.take_profit_price,
            p.stop_loss_price,
            float(src["take_profit_price"]),
            float(src["stop_loss_price"]),
        )
        by_ticker[p.ticker] = {
            "entry_timing": p.entry_timing.strip()[:30],
            "entry_zone": p.entry_zone.strip()[:30],
            "take_profit_price": tp,
            "stop_loss_price": sl,
            "ai_summary": p.ai_summary.strip()[:50],
        }

    return res.market_context.strip()[:120], by_ticker
