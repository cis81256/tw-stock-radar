"""0-Token technical & institutional screener with price-band liquidity buckets:
- UNDER_100 (15 < price < 100): >= 5,000 lots & >= 1億 turnover -> top 10 picks
- RANGE_100_140 (100 <= price <= 140): >= 2,000 lots & >= 2億 turnover -> top 10 picks
"""

from __future__ import annotations

import logging
import math
from typing import Any

from config import (
    MIN_AMPLITUDE_PCT,
    MIN_RR_RATIO,
    MIN_VOLUME_RATIO,
    PICKS_PER_PRICE_BAND,
    RANGE_100_140_MAX_PRICE,
    RANGE_100_140_MIN_PRICE,
    RANGE_100_140_MIN_TURNOVER_NTD,
    RANGE_100_140_MIN_VOLUME_LOTS,
    UNDER_100_MAX_PRICE,
    UNDER_100_MIN_PRICE,
    UNDER_100_MIN_TURNOVER_NTD,
    UNDER_100_MIN_VOLUME_LOTS,
    round_tw_tick,
)

logger = logging.getLogger(__name__)


def classify_price_band(price: float) -> str | None:
    """Return price band identifier or None if outside target day-trade zones."""
    if UNDER_100_MIN_PRICE < price < UNDER_100_MAX_PRICE:
        return "UNDER_100"
    if RANGE_100_140_MIN_PRICE <= price <= RANGE_100_140_MAX_PRICE:
        return "RANGE_100_140"
    return None


def passes_liquidity(q: dict[str, Any], band: str) -> bool:
    """Check research-backed volume & turnover liquidity thresholds for the price band."""
    vol_lots = float(q["volume_lots"])
    val_ntd = float(q.get("trade_value_ntd", 0))
    if band == "UNDER_100":
        return vol_lots >= UNDER_100_MIN_VOLUME_LOTS and val_ntd >= UNDER_100_MIN_TURNOVER_NTD
    if band == "RANGE_100_140":
        return vol_lots >= RANGE_100_140_MIN_VOLUME_LOTS and val_ntd >= RANGE_100_140_MIN_TURNOVER_NTD
    return False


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
    """Compute base Take-Profit & Stop-Loss using ATR(14) + Pivot(R1/S1) with R:R >= 1.5."""
    min_risk = ref_price * 0.012
    max_risk = ref_price * 0.04

    if direction == "LONG":
        raw_sl = max(s1, ref_price - atr14) if s1 < ref_price else ref_price - atr14
        sl = min(ref_price - min_risk, max(ref_price - max_risk, raw_sl))
        sl = round_tw_tick(sl, "down")
        if sl >= ref_price:
            sl = round_tw_tick(ref_price * 0.985, "down")
        risk = ref_price - sl
        raw_tp = max(r1, ref_price + 1.5 * atr14, ref_price + MIN_RR_RATIO * risk)
        tp = round_tw_tick(raw_tp, "up")
        while (tp - ref_price) / max(risk, 0.01) < MIN_RR_RATIO:
            tp = round_tw_tick(tp + 0.05, "up")
        rr = round((tp - ref_price) / max(risk, 0.01), 2)
    else:
        raw_sl = min(r1, ref_price + atr14) if r1 > ref_price else ref_price + atr14
        sl = max(ref_price + min_risk, min(ref_price + max_risk, raw_sl))
        sl = round_tw_tick(sl, "up")
        if sl <= ref_price:
            sl = round_tw_tick(ref_price * 1.015, "up")
        risk = sl - ref_price
        raw_tp = min(s1, ref_price - 1.5 * atr14, ref_price - MIN_RR_RATIO * risk)
        tp = round_tw_tick(max(raw_tp, ref_price * 0.9), "down")
        while (ref_price - tp) / max(risk, 0.01) < MIN_RR_RATIO:
            tp = round_tw_tick(tp - 0.05, "down")
        rr = round((ref_price - tp) / max(risk, 0.01), 2)

    return tp, sl, rr


def prefilter_candidates(
    quotes: dict[str, dict[str, Any]],
    whitelist: set[str],
    inst_flow: dict[str, dict[str, float]],
) -> list[str]:
    """Fast first-pass filter by price band, liquidity (volume + turnover), and amplitude."""
    under_100: list[str] = []
    range_100_140: list[str] = []

    for code, q in quotes.items():
        if whitelist and code not in whitelist:
            continue
        band = classify_price_band(float(q["close"]))
        if not band:
            continue
        if not passes_liquidity(q, band):
            continue
        if float(q["amplitude_pct"]) < 1.8:
            continue
        if band == "UNDER_100":
            under_100.append(code)
        else:
            range_100_140.append(code)

    # Cap download list to most liquid candidates if unusually huge
    under_100.sort(key=lambda c: quotes[c]["trade_value_ntd"], reverse=True)
    range_100_140.sort(key=lambda c: quotes[c]["trade_value_ntd"], reverse=True)
    candidates = under_100[:100] + range_100_140[:60]

    logger.info(
        "Pre-filtered liquid candidates: UNDER_100=%d, RANGE_100_140=%d (downloading %d).",
        len(under_100),
        len(range_100_140),
        len(candidates),
    )
    return candidates


def screen_stocks(
    quotes: dict[str, dict[str, Any]],
    inst_flow: dict[str, dict[str, float]],
    hist_map: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Run 0-token LONG & SHORT screening and pick up to 10 UNDER_100 + 10 RANGE_100_140."""
    # Per-band tiered pools: tier1 (strict), tier2 (moderate), tier3 (high-liquidity momentum fallback)
    pools: dict[str, dict[str, list[dict[str, Any]]]] = {
        "UNDER_100": {"strict": [], "moderate": [], "liquid": []},
        "RANGE_100_140": {"strict": [], "moderate": [], "liquid": []},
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
                max(foreign_ratio, trust_ratio)
                if direction == "LONG"
                else abs(min(foreign_ratio, trust_ratio))
            )
            liq_bonus = math.log10(max(turnover_yi, 0.5) + 1.0) * 1.2
            score = round(vol_ratio * 1.4 + inst_strength * 0.35 + amp_pct * 0.25 + liq_bonus, 3)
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
                    "change_pct": q["change_pct"],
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

        # Tier 1: Strict signal
        if amp_pct > MIN_AMPLITUDE_PCT and vol_ratio > MIN_VOLUME_RATIO:
            is_strict_long = (
                ref_price > ma5
                and bias_5d < 7.0
                and 55.0 <= rsi6 <= 78.0
                and close_pos >= 0.70
                and (foreign_ratio > 3.0 or trust_ratio > 3.0)
            )
            is_strict_short = (
                (ref_price < ma5 or ref_price < ma10)
                and (black_k_body_pct > 2.0 or upper_shadow_pct > 2.5)
                and rsi6 < 55.0
                and (foreign_ratio < -3.0 or trust_ratio < -3.0)
            )
            if is_strict_long:
                pools[band]["strict"].append(build_item("LONG", "strict"))
                continue
            if is_strict_short:
                pools[band]["strict"].append(build_item("SHORT", "strict"))
                continue

        # Tier 2: Moderate signal (still high liquidity & clear technical/inst alignment)
        if amp_pct >= 2.2 and vol_ratio >= 1.15:
            if (
                ref_price > ma5
                and bias_5d < 8.5
                and 50.0 <= rsi6 <= 82.0
                and close_pos >= 0.58
                and (foreign_ratio > 1.0 or trust_ratio > 1.0)
            ):
                pools[band]["moderate"].append(build_item("LONG", "moderate"))
                continue
            if (
                (ref_price < ma5 or ref_price < ma10)
                and (black_k_body_pct > 1.0 or upper_shadow_pct > 1.5)
                and rsi6 < 58.0
                and (foreign_ratio < -1.0 or trust_ratio < -1.0)
            ):
                pools[band]["moderate"].append(build_item("SHORT", "moderate"))
                continue

        # Tier 3: High-liquidity active day-trade fallback (ensures 10 picks per band if available)
        if amp_pct >= 2.0:
            if ref_price >= ma5 and close_pos >= 0.5:
                pools[band]["liquid"].append(build_item("LONG", "liquid"))
            else:
                pools[band]["liquid"].append(build_item("SHORT", "liquid"))

    selected: list[dict[str, Any]] = []
    for band in ("RANGE_100_140", "UNDER_100"):
        band_picks: list[dict[str, Any]] = []
        seen: set[str] = set()
        for tier_name in ("strict", "moderate", "liquid"):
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
        logger.info(
            "Band %s selected %d picks (strict=%d, moderate=%d, liquid=%d).",
            band,
            len(band_picks),
            len(pools[band]["strict"]),
            len(pools[band]["moderate"]),
            len(pools[band]["liquid"]),
        )
        selected.extend(band_picks)

    logger.info("Total screened picks across both price bands: %d.", len(selected))
    return selected
