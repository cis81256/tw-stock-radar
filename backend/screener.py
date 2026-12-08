"""0-Token technical & institutional screener for LONG & SHORT Taiwan day-trade picks."""

from __future__ import annotations

import logging
from typing import Any

from config import (
    MAX_PICKS_PER_DIRECTION,
    MIN_AMPLITUDE_PCT,
    MIN_PRICE,
    MIN_RR_RATIO,
    MIN_TOTAL_PICKS,
    MIN_VOLUME_LOTS,
    MIN_VOLUME_RATIO,
    round_tw_tick,
)

logger = logging.getLogger(__name__)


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
    """Fast first-pass filter before downloading historical K-bars."""
    candidates: list[str] = []
    for code, q in quotes.items():
        if whitelist and code not in whitelist:
            continue
        if q["volume_lots"] <= MIN_VOLUME_LOTS:
            continue
        if q["close"] <= MIN_PRICE:
            continue
        if q["amplitude_pct"] <= MIN_AMPLITUDE_PCT:
            continue
        if inst_flow:
            flow = inst_flow.get(code)
            if not flow:
                continue
            f_ratio = abs(flow["foreign_lots"]) / q["volume_lots"] * 100.0
            t_ratio = abs(flow["trust_lots"]) / q["volume_lots"] * 100.0
            if max(f_ratio, t_ratio) < 1.5:
                continue
        candidates.append(code)

    logger.info("Pre-filtered to %d liquid day-trade candidates.", len(candidates))
    return candidates


def screen_stocks(
    quotes: dict[str, dict[str, Any]],
    inst_flow: dict[str, dict[str, float]],
    hist_map: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Run 0-token LONG & SHORT screening and return 5~20 ranked picks with ATR/Pivot levels."""
    strict_longs: list[dict[str, Any]] = []
    strict_shorts: list[dict[str, Any]] = []
    relaxed_pool: list[dict[str, Any]] = []

    for code, bars in hist_map.items():
        q = quotes.get(code)
        if not q or len(bars) < 15:
            continue

        closes = [float(b["close"]) for b in bars]
        vols = [float(b["volume"]) for b in bars]

        ref_price = float(q["close"])
        open_p = float(q["open"])
        high_p = float(q["high"])
        low_p = float(q["low"])
        vol_lots = float(q["volume_lots"])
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
            score = round(vol_ratio * 1.5 + inst_strength * 0.4 + amp_pct * 0.2, 3)
            return {
                "ticker": code,
                "name": q["name"],
                "direction": direction,
                "ref_price": round(ref_price, 2),
                "base_tp": tp,
                "base_sl": sl,
                "score": score,
                "metrics": {
                    "close": round(ref_price, 2),
                    "change_pct": q["change_pct"],
                    "volume_lots": int(round(vol_lots)),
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

        if vol_ratio > MIN_VOLUME_RATIO:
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
                strict_longs.append(build_item("LONG", "strict"))
                continue
            if is_strict_short:
                strict_shorts.append(build_item("SHORT", "strict"))
                continue

        if vol_ratio >= 1.2:
            if (
                ref_price > ma5
                and bias_5d < 8.5
                and 50.0 <= rsi6 <= 82.0
                and close_pos >= 0.60
                and (foreign_ratio > 1.5 or trust_ratio > 1.5)
            ):
                relaxed_pool.append(build_item("LONG", "relaxed"))
            elif (
                (ref_price < ma5 or ref_price < ma10)
                and (black_k_body_pct > 1.2 or upper_shadow_pct > 1.8)
                and rsi6 < 58.0
                and (foreign_ratio < -1.5 or trust_ratio < -1.5)
            ):
                relaxed_pool.append(build_item("SHORT", "relaxed"))

    strict_longs.sort(key=lambda x: x["score"], reverse=True)
    strict_shorts.sort(key=lambda x: x["score"], reverse=True)

    selected = strict_longs[:MAX_PICKS_PER_DIRECTION] + strict_shorts[:MAX_PICKS_PER_DIRECTION]

    if len(selected) < MIN_TOTAL_PICKS and relaxed_pool:
        existing_tickers = {x["ticker"] for x in selected}
        relaxed_pool.sort(key=lambda x: x["score"], reverse=True)
        for item in relaxed_pool:
            if item["ticker"] in existing_tickers:
                continue
            selected.append(item)
            existing_tickers.add(item["ticker"])
            if len(selected) >= MIN_TOTAL_PICKS:
                break

    logger.info(
        "Screened %d picks (strict LONG=%d, strict SHORT=%d, final=%d).",
        len(selected),
        len(strict_longs),
        len(strict_shorts),
        len(selected),
    )
    return selected
