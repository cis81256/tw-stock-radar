"""0-Token technical & institutional screener calibrated from live backtest data:
- 4 price bands up to 400 TWD: UNDER_100, RANGE_100_200, RANGE_200_300, RANGE_300_400
- Realistic intraday TP (2.5%-4.5%) & SL (1.5%-2.5%) with R:R >= 1.5
- Anti-chase LONG filter (bias_5d < 4.5%, RSI 50-70, change_pct 0.5%-6.5%, MA5 >= MA10)
- Up to 5 high-conviction picks per band (max 20 total)
"""

from __future__ import annotations

import logging
import math
from typing import Any

from config import (
    MAX_SL_PCT,
    MAX_TP_PCT,
    MIN_AMPLITUDE_PCT,
    MIN_PICKS_PER_BAND_FALLBACK,
    MIN_RR_RATIO,
    MIN_SL_PCT,
    MIN_VOLUME_RATIO,
    PICKS_PER_PRICE_BAND,
    PRICE_BANDS,
    round_tw_tick,
)

logger = logging.getLogger(__name__)

BAND_MAP: dict[str, dict[str, float | str]] = {str(b["key"]): b for b in PRICE_BANDS}
BAND_ORDER: list[str] = ["RANGE_300_400", "RANGE_200_300", "RANGE_100_200", "UNDER_100"]


def classify_price_band(price: float) -> str | None:
    """Return price band identifier (every 100 TWD up to 400 TWD) or None if outside range."""
    if price <= 15.0 or price > 400.0:
        return None
    if price < 100.0:
        return "UNDER_100"
    if price < 200.0:
        return "RANGE_100_200"
    if price < 300.0:
        return "RANGE_200_300"
    return "RANGE_300_400"


def passes_liquidity(q: dict[str, Any], band: str) -> bool:
    """Check volume & turnover liquidity thresholds for the price band."""
    cfg = BAND_MAP.get(band)
    if not cfg:
        return False
    vol_lots = float(q["volume_lots"])
    val_ntd = float(q.get("trade_value_ntd", 0))
    return vol_lots >= float(cfg["min_lots"]) and val_ntd >= float(cfg["min_turnover_ntd"])


def _compute_rsi(closes: list[float], period: int = 6) -> float | None:
    if len(closes) < period + 1:
        return None
    deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(d, 0.0) for d in deltas]
    losses = [max(-d, 0.0) for d in deltas]

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    alpha = 1.0 / period
    for g, l in zip(gains[period:], losses[period:]):
        avg_gain = alpha * g + (1.0 - alpha) * avg_gain
        avg_loss = alpha * l + (1.0 - alpha) * avg_loss

    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def _compute_atr(bars: list[dict[str, Any]], period: int = 14) -> float | None:
    if len(bars) < period + 1:
        return None
    trs: list[float] = []
    for i in range(1, len(bars)):
        h = float(bars[i]["high"])
        l = float(bars[i]["low"])
        pc = float(bars[i - 1]["close"])
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if len(trs) < period:
        return None
    atr = sum(trs[-period:]) / period
    return round(atr, 2) if atr > 0 else None


def _compute_base_levels(
    direction: str, ref_price: float, atr14: float, r1: float, s1: float
) -> tuple[float, float, float]:
    """Compute realistic intraday TP (2.5%-4.5%) & SL (1.5%-2.5%) using ATR(14) + Pivot with R:R >= 1.5."""
    min_risk = ref_price * MIN_SL_PCT
    max_risk = ref_price * MAX_SL_PCT
    max_reward = ref_price * MAX_TP_PCT

    if direction == "LONG":
        atr_sl = ref_price - 0.55 * atr14
        raw_sl = max(s1, atr_sl) if s1 < ref_price else atr_sl
        sl = min(ref_price - min_risk, max(ref_price - max_risk, raw_sl))
        sl = round_tw_tick(sl, "down")
        if sl >= ref_price:
            sl = round_tw_tick(ref_price * (1.0 - MIN_SL_PCT), "down")
        risk = ref_price - sl

        atr_tp = ref_price + 0.9 * atr14
        pivot_tp = r1 if r1 > ref_price else atr_tp
        raw_tp = min(ref_price + max_reward, max(ref_price + MIN_RR_RATIO * risk, min(atr_tp, pivot_tp)))
        raw_tp = max(raw_tp, ref_price + MIN_RR_RATIO * risk)
        tp = round_tw_tick(raw_tp, "up")
        while (tp - ref_price) / max(risk, 0.01) < MIN_RR_RATIO:
            tp = round_tw_tick(tp + 0.05, "up")
        rr = round((tp - ref_price) / max(risk, 0.01), 2)
    else:
        atr_sl = ref_price + 0.55 * atr14
        raw_sl = min(r1, atr_sl) if r1 > ref_price else atr_sl
        sl = max(ref_price + min_risk, min(ref_price + max_risk, raw_sl))
        sl = round_tw_tick(sl, "up")
        if sl <= ref_price:
            sl = round_tw_tick(ref_price * (1.0 + MIN_SL_PCT), "up")
        risk = sl - ref_price

        atr_tp = ref_price - 0.9 * atr14
        pivot_tp = s1 if s1 < ref_price else atr_tp
        raw_tp = max(ref_price - max_reward, min(ref_price - MIN_RR_RATIO * risk, max(atr_tp, pivot_tp)))
        raw_tp = min(raw_tp, ref_price - MIN_RR_RATIO * risk)
        tp = round_tw_tick(max(raw_tp, ref_price * 0.92), "down")
        while (ref_price - tp) / max(risk, 0.01) < MIN_RR_RATIO:
            tp = round_tw_tick(tp - 0.05, "down")
        rr = round((ref_price - tp) / max(risk, 0.01), 2)

    return tp, sl, rr


def prefilter_candidates(
    quotes: dict[str, dict[str, Any]],
    whitelist: set[str],
    inst_flow: dict[str, dict[str, float]],
) -> list[str]:
    """Fast first-pass filter by 4 price bands (<=400), liquidity, and intraday amplitude."""
    per_band: dict[str, list[str]] = {b: [] for b in BAND_ORDER}

    for code, q in quotes.items():
        if whitelist and code not in whitelist:
            continue
        band = classify_price_band(float(q["close"]))
        if not band or not passes_liquidity(q, band):
            continue
        if float(q["amplitude_pct"]) < 1.8:
            continue
        per_band[band].append(code)

    candidates: list[str] = []
    caps = {
        "UNDER_100": 70,
        "RANGE_100_200": 50,
        "RANGE_200_300": 35,
        "RANGE_300_400": 25,
    }
    for b in BAND_ORDER:
        per_band[b].sort(key=lambda c: quotes[c]["trade_value_ntd"], reverse=True)
        candidates.extend(per_band[b][: caps[b]])

    logger.info(
        "Pre-filtered liquid candidates: 300-400=%d, 200-300=%d, 100-200=%d, <100=%d (downloading %d).",
        len(per_band["RANGE_300_400"]),
        len(per_band["RANGE_200_300"]),
        len(per_band["RANGE_100_200"]),
        len(per_band["UNDER_100"]),
        len(candidates),
    )
    return candidates


def screen_stocks(
    quotes: dict[str, dict[str, Any]],
    inst_flow: dict[str, dict[str, float]],
    hist_map: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Run calibrated 0-token LONG & SHORT screening across 4 price bands up to 400 TWD."""
    pools: dict[str, dict[str, list[dict[str, Any]]]] = {
        b: {"strict": [], "moderate": [], "quality": []} for b in BAND_ORDER
    }

    for code, bars in hist_map.items():
        q = quotes.get(code)
        if not q or len(bars) < 15:
            continue

        ref_price = float(q["close"])
        band = classify_price_band(ref_price)
        if not band or not passes_liquidity(q, band):
            continue

        closes = [float(b["close"]) for b in bars]
        vols = [float(b["volume"]) for b in bars]

        open_p = float(q["open"])
        high_p = float(q["high"])
        low_p = float(q["low"])
        chg_pct = float(q["change_pct"])
        vol_lots = float(q["volume_lots"])
        turnover_yi = float(q.get("turnover_yi", 0.0))
        amp_pct = float(q["amplitude_pct"])

        ma5 = sum(closes[-5:]) / 5.0
        ma10 = sum(closes[-10:]) / 10.0
        if ma5 <= 0 or ma10 <= 0:
            continue

        bias_5d = round(((ref_price - ma5) / ma5) * 100.0, 2)
        rsi6 = _compute_rsi(closes, 6)
        atr14 = _compute_atr(bars, 14)
        if rsi6 is None or atr14 is None:
            continue

        prev5_slice = vols[-6:-1] if len(vols) >= 6 else vols
        prev5_vol = sum(prev5_slice) / len(prev5_slice) if prev5_slice else 0.0
        if prev5_vol <= 0:
            continue
        today_vol_shares = float(q["volume_shares"])
        vol_ratio = round(today_vol_shares / prev5_vol, 2)

        flow = inst_flow.get(code, {"foreign_lots": 0.0, "trust_lots": 0.0, "total_inst_lots": 0.0})
        foreign_ratio = round((flow["foreign_lots"] / vol_lots) * 100.0, 2)
        trust_ratio = round((flow["trust_lots"] / vol_lots) * 100.0, 2)

        day_range = high_p - low_p
        close_pos = round((ref_price - low_p) / day_range, 3) if day_range > 0 else 0.5
        black_k_body_pct = round(((open_p - ref_price) / open_p) * 100.0, 2) if open_p > 0 else 0.0
        upper_shadow_pct = (
            round(((high_p - max(open_p, ref_price)) / ref_price) * 100.0, 2)
            if ref_price > 0
            else 0.0
        )

        pivot = (high_p + low_p + ref_price) / 3.0
        r1 = round(2.0 * pivot - low_p, 2)
        s1 = round(2.0 * pivot - high_p, 2)

        def build_item(direction: str, tier: str) -> dict[str, Any]:
            tp, sl, rr = _compute_base_levels(direction, ref_price, atr14, r1, s1)
            inst_strength = (
                max(foreign_ratio, trust_ratio * 1.3)
                if direction == "LONG"
                else abs(min(foreign_ratio, trust_ratio * 1.3))
            )
            liq_bonus = math.log10(max(turnover_yi, 0.5) + 1.0) * 1.1
            score = round(vol_ratio * 1.3 + inst_strength * 0.4 + amp_pct * 0.2 + liq_bonus, 3)
            return {
                "ticker": code,
                "name": q["name"],
                "direction": direction,
                "price_band": band,
                "ref_price": round(ref_price, 2),
                "base_tp": tp,
                "base_sl": sl,
                "score": score,
                "metrics": {
                    "price_band": band,
                    "quote_date": q.get("quote_date"),
                    "close": round(ref_price, 2),
                    "change_pct": chg_pct,
                    "volume_lots": int(round(vol_lots)),
                    "turnover_yi": turnover_yi,
                    "vol_ratio": vol_ratio,
                    "amplitude_pct": amp_pct,
                    "ma5": round(ma5, 2),
                    "ma10": round(ma10, 2),
                    "bias_5d_pct": bias_5d,
                    "rsi6": rsi6,
                    "atr14": atr14,
                    "pivot": round(pivot, 2),
                    "r1": r1,
                    "s1": s1,
                    "rr_ratio": rr,
                    "close_pos": close_pos,
                    "black_k_pct": black_k_body_pct,
                    "upper_shadow_pct": upper_shadow_pct,
                    "foreign_lots": int(round(flow["foreign_lots"])),
                    "trust_lots": int(round(flow["trust_lots"])),
                    "foreign_ratio_pct": foreign_ratio,
                    "trust_ratio_pct": trust_ratio,
                    "tier": tier,
                },
            }

        # Tier 1: Strict signal (anti-chase LONG + high-conviction SHORT)
        if amp_pct >= MIN_AMPLITUDE_PCT and vol_ratio >= MIN_VOLUME_RATIO:
            is_strict_long = (
                ref_price > ma5
                and ma5 >= ma10 * 0.995
                and 0.0 < bias_5d <= 4.5
                and 0.5 <= chg_pct <= 6.5
                and 50.0 <= rsi6 <= 70.0
                and close_pos >= 0.62
                and (foreign_ratio >= 2.0 or trust_ratio >= 1.5)
            )
            is_strict_short = (
                (ref_price < ma5 or ref_price < ma10)
                and (black_k_body_pct >= 1.8 or upper_shadow_pct >= 2.2)
                and rsi6 < 55.0
                and chg_pct > -8.5  # avoid already limit-down stocks
                and (foreign_ratio <= -2.5 or trust_ratio <= -1.5)
            )
            if is_strict_long:
                pools[band]["strict"].append(build_item("LONG", "strict"))
                continue
            if is_strict_short:
                pools[band]["strict"].append(build_item("SHORT", "strict"))
                continue

        # Tier 2: Moderate signal (aligned institutional + technical trend, non-exhausted)
        if amp_pct >= 2.2 and vol_ratio >= 1.15:
            if (
                ref_price > ma5
                and 0.0 < bias_5d <= 5.5
                and -0.5 <= chg_pct <= 7.0
                and 48.0 <= rsi6 <= 74.0
                and close_pos >= 0.55
                and (foreign_ratio >= 1.2 or trust_ratio >= 0.8)
            ):
                pools[band]["moderate"].append(build_item("LONG", "moderate"))
                continue
            if (
                (ref_price < ma5 or ref_price < ma10)
                and (black_k_body_pct >= 1.0 or upper_shadow_pct >= 1.5)
                and rsi6 < 58.0
                and chg_pct > -8.5
                and (foreign_ratio <= -1.2 or trust_ratio <= -0.8)
            ):
                pools[band]["moderate"].append(build_item("SHORT", "moderate"))
                continue

        # Tier 3: Quality institutional-aligned fallback (only used to ensure >= 3 picks per band)
        if amp_pct >= 2.0 and (abs(foreign_ratio) >= 1.0 or abs(trust_ratio) >= 0.8):
            if ref_price >= ma5 and bias_5d <= 6.0 and (foreign_ratio >= 1.0 or trust_ratio >= 0.8):
                pools[band]["quality"].append(build_item("LONG", "quality"))
            elif ref_price <= ma5 and (foreign_ratio <= -1.0 or trust_ratio <= -0.8):
                pools[band]["quality"].append(build_item("SHORT", "quality"))

    selected: list[dict[str, Any]] = []
    for band in BAND_ORDER:
        band_picks: list[dict[str, Any]] = []
        seen: set[str] = set()

        # First fill from strict + moderate up to PICKS_PER_PRICE_BAND (5)
        for tier_name in ("strict", "moderate"):
            candidates = sorted(pools[band][tier_name], key=lambda x: x["score"], reverse=True)
            for item in candidates:
                if item["ticker"] in seen:
                    continue
                band_picks.append(item)
                seen.add(item["ticker"])
                if len(band_picks) >= PICKS_PER_PRICE_BAND:
                    break
            if len(band_picks) >= PICKS_PER_PRICE_BAND:
                break

        # Only dip into quality fallback if band has < MIN_PICKS_PER_BAND_FALLBACK (3)
        if len(band_picks) < MIN_PICKS_PER_BAND_FALLBACK:
            quality_sorted = sorted(pools[band]["quality"], key=lambda x: x["score"], reverse=True)
            for item in quality_sorted:
                if item["ticker"] in seen:
                    continue
                band_picks.append(item)
                seen.add(item["ticker"])
                if len(band_picks) >= MIN_PICKS_PER_BAND_FALLBACK:
                    break

        logger.info(
            "Band %s selected %d picks (strict=%d, moderate=%d, quality=%d).",
            band,
            len(band_picks),
            len(pools[band]["strict"]),
            len(pools[band]["moderate"]),
            len(pools[band]["quality"]),
        )
        selected.extend(band_picks)

    logger.info("Total screened picks across 4 price bands (<=400): %d.", len(selected))
    return selected
