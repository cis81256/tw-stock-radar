import { useState } from 'react';
import {
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  Newspaper,
  Sparkles,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import type { DailyPick, LiveQuote } from '../types';
import { Sparkline } from './Sparkline';

interface PickCardProps {
  pick: DailyPick;
  liveQuote?: LiveQuote;
}

function calcPctDiff(target: number, ref: number, direction: 'LONG' | 'SHORT'): number {
  if (!ref) return 0;
  const raw = ((target - ref) / ref) * 100;
  return direction === 'SHORT' ? -raw : raw;
}

function fmtPrice(val: number): string {
  return Number(val).toFixed(val >= 100 ? 1 : 2);
}

export function PickCard({ pick, liveQuote }: PickCardProps) {
  const [expanded, setExpanded] = useState(false);
  const isLong = pick.direction === 'LONG';
  const ref = Number(pick.ref_price);
  const tp = Number(pick.take_profit_price);
  const sl = Number(pick.stop_loss_price);

  const tpPct = calcPctDiff(tp, ref, pick.direction);
  const slPct = calcPctDiff(sl, ref, pick.direction);
  const m = pick.metrics_json || {};

  const hasLive = Boolean(liveQuote && liveQuote.price > 0);
  const livePrice = liveQuote?.price ?? ref;
  const livePct = liveQuote?.changePct ?? m.change_pct ?? 0;
  const isPriceUp = livePct >= 0;

  const hitTpNow = hasLive && (isLong ? livePrice >= tp : livePrice <= tp);
  const hitSlNow = hasLive && (isLong ? livePrice <= sl : livePrice >= sl);

  return (
    <article
      onClick={() => setExpanded((prev) => !prev)}
      className="rounded-2xl border border-slate-800/90 bg-surface/95 p-3.5 shadow-lg shadow-black/25 active:scale-[0.99] transition-transform cursor-pointer select-none"
    >
      {/* Top Row: Ticker + Name + Sparkline + Live Price */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span
            className={`inline-flex items-center gap-1 rounded-lg px-2 py-0.5 text-[11px] font-bold tracking-wide shrink-0 ${
              isLong
                ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                : 'bg-rose-500/15 text-rose-400 border border-rose-500/30'
            }`}
          >
            {isLong ? <TrendingUp className="w-3 h-3" /> : <TrendingDown className="w-3 h-3" />}
            {isLong ? '做多' : '做空'}
          </span>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="font-mono text-base font-bold text-white tracking-tight leading-none">
                {pick.ticker}
              </span>
              <span className="text-sm font-medium text-slate-200 truncate leading-none">
                {pick.name}
              </span>
            </div>
            {hitTpNow ? (
              <span className="inline-block mt-1 rounded bg-emerald-500/20 px-1.5 py-0.2 text-[10px] font-semibold text-emerald-300">
                現價已達 TP
              </span>
            ) : hitSlNow ? (
              <span className="inline-block mt-1 rounded bg-rose-500/20 px-1.5 py-0.2 text-[10px] font-semibold text-rose-300">
                現價觸及 SL
              </span>
            ) : null}
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {liveQuote && liveQuote.sparkline.length >= 2 && (
            <Sparkline
              data={liveQuote.sparkline}
              prevClose={liveQuote.prevClose}
              isUp={isPriceUp}
              width={64}
              height={26}
            />
          )}

          <div className="text-right">
            <div className="font-mono text-sm font-bold text-white tabular-nums leading-none">
              {fmtPrice(livePrice)}
            </div>
            <div
              className={`mt-1 font-mono text-[10px] font-semibold tabular-nums leading-none ${
                hasLive
                  ? isPriceUp
                    ? 'text-emerald-400'
                    : 'text-rose-400'
                  : 'text-slate-400'
              }`}
            >
              {hasLive
                ? `${livePct > 0 ? '+' : ''}${livePct.toFixed(2)}%`
                : `參考 ${fmtPrice(ref)}`}
            </div>
          </div>

          {expanded ? (
            <ChevronUp className="w-4 h-4 text-slate-400" />
          ) : (
            <ChevronDown className="w-4 h-4 text-slate-400" />
          )}
        </div>
      </div>

      {/* Price Action Strip: Entry Zone | Take Profit (Green) | Stop Loss (Red) */}
      <div className="mt-2.5 grid grid-cols-3 gap-2 rounded-xl bg-canvas/80 p-2.5 border border-slate-800/70">
        <div>
          <div className="text-[10px] text-slate-400">進場區間</div>
          <div className="mt-0.5 font-mono text-xs font-semibold text-sky-300 tabular-nums truncate">
            {pick.entry_zone || fmtPrice(ref)}
          </div>
        </div>

        <div className="border-l border-slate-800 pl-2">
          <div className="text-[10px] text-emerald-400/80">獲利點 TP</div>
          <div className="mt-0.5 font-mono text-xs font-bold text-emerald-400 tabular-nums">
            {fmtPrice(tp)}{' '}
            <span className="text-[10px] font-medium">
              ({tpPct >= 0 ? '+' : ''}
              {tpPct.toFixed(1)}%)
            </span>
          </div>
        </div>

        <div className="border-l border-slate-800 pl-2">
          <div className="text-[10px] text-rose-400/80">停損點 SL</div>
          <div className="mt-0.5 font-mono text-xs font-bold text-rose-400 tabular-nums">
            {fmtPrice(sl)}{' '}
            <span className="text-[10px] font-medium">
              ({slPct >= 0 ? '+' : ''}
              {slPct.toFixed(1)}%)
            </span>
          </div>
        </div>
      </div>

      {/* 1-Line Entry Timing */}
      <div className="mt-2.5 flex items-center gap-1.5 text-xs text-amber-300/95">
        <Clock className="w-3.5 h-3.5 shrink-0 text-amber-400" />
        <p className="truncate font-medium">{pick.entry_timing}</p>
      </div>

      {/* Expandable Details: AI Summary + Technical Metrics + News */}
      {expanded && (
        <div className="mt-3 pt-3 border-t border-slate-800/90 space-y-3 text-xs">
          {pick.ai_summary && (
            <div className="rounded-xl bg-indigo-500/10 border border-indigo-500/20 p-2.5">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold text-indigo-300 mb-1">
                <Sparkles className="w-3.5 h-3.5" />
                AI 短評
              </div>
              <p className="text-slate-200 leading-relaxed">{pick.ai_summary}</p>
            </div>
          )}

          {/* Technical & Institutional Grid */}
          <div className="grid grid-cols-3 gap-1.5">
            <MetricPill
              label="成交量"
              value={m.volume_lots != null ? `${m.volume_lots.toLocaleString()} 張` : '-'}
              accent="text-slate-100"
            />
            <MetricPill
              label="成交值"
              value={m.turnover_yi != null ? `${m.turnover_yi} 億` : '-'}
              accent="text-amber-300"
            />
            <MetricPill label="量比" value={m.vol_ratio != null ? `${m.vol_ratio}x` : '-'} />
            <MetricPill label="RSI(6)" value={m.rsi6 != null ? `${m.rsi6}` : '-'} />
            <MetricPill label="ATR(14)" value={m.atr14 != null ? `${m.atr14}` : '-'} />
            <MetricPill
              label="盈虧比"
              value={m.rr_ratio != null ? `${m.rr_ratio}:1` : '-'}
              accent="text-sky-300"
            />
            <MetricPill
              label="外資佔比"
              value={m.foreign_ratio_pct != null ? `${m.foreign_ratio_pct > 0 ? '+' : ''}${m.foreign_ratio_pct}%` : '-'}
              accent={
                m.foreign_ratio_pct != null
                  ? m.foreign_ratio_pct > 0
                    ? 'text-emerald-400'
                    : m.foreign_ratio_pct < 0
                    ? 'text-rose-400'
                    : undefined
                  : undefined
              }
            />
            <MetricPill
              label="投信佔比"
              value={m.trust_ratio_pct != null ? `${m.trust_ratio_pct > 0 ? '+' : ''}${m.trust_ratio_pct}%` : '-'}
              accent={
                m.trust_ratio_pct != null
                  ? m.trust_ratio_pct > 0
                    ? 'text-emerald-400'
                    : m.trust_ratio_pct < 0
                    ? 'text-rose-400'
                    : undefined
                  : undefined
              }
            />
            <MetricPill label="振幅" value={m.amplitude_pct != null ? `${m.amplitude_pct}%` : '-'} />
            <MetricPill label="5MA / 乖離" value={m.ma5 != null ? `${m.ma5} (${m.bias_5d_pct ?? 0}%)` : '-'} />
            <MetricPill label="Pivot R1/S1" value={m.r1 != null && m.s1 != null ? `${m.r1}/${m.s1}` : '-'} />
            <MetricPill
              label="價位族群"
              value={
                m.price_band === 'RANGE_100_140'
                  ? '100-140元'
                  : m.price_band === 'UNDER_100'
                  ? '100元以下'
                  : ref >= 100 && ref <= 140
                  ? '100-140元'
                  : ref < 100
                  ? '100元以下'
                  : '其他'
              }
            />
          </div>

          {/* News Headlines with External Browser Links */}
          {((m.news_items && m.news_items.length > 0) ||
            (pick.news_titles && pick.news_titles.length > 0)) && (
            <div className="space-y-1.5">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-400">
                <Newspaper className="w-3.5 h-3.5" />
                近期焦點新聞（點擊外部開啟）
              </div>
              <ul className="space-y-1.5">
                {(m.news_items && m.news_items.length > 0
                  ? m.news_items
                  : (pick.news_titles || []).map((title) => ({
                      title,
                      url: `https://news.google.com/search?q=${encodeURIComponent(
                        `${pick.ticker} ${pick.name} ${title}`
                      )}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant`,
                    }))
                ).map((item, idx) => (
                  <li key={idx}>
                    <a
                      href={
                        item.url ||
                        `https://news.google.com/search?q=${encodeURIComponent(
                          `${pick.ticker} ${pick.name} ${item.title}`
                        )}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant`
                      }
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={(e) => e.stopPropagation()}
                      className="flex items-start justify-between gap-2 rounded-lg bg-slate-900/90 px-2.5 py-2 text-[11px] text-sky-300 hover:text-sky-200 leading-snug border border-slate-800/70 active:bg-slate-800 transition-colors"
                    >
                      <span className="underline decoration-sky-400/40 underline-offset-2">
                        {item.title}
                      </span>
                      <ExternalLink className="w-3.5 h-3.5 shrink-0 mt-0.5 text-slate-400" />
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </article>
  );
}

function MetricPill({
  label,
  value,
  accent,
}: {
  label: string;
  value: string;
  accent?: string;
}) {
  return (
    <div className="rounded-lg bg-canvas/70 border border-slate-800/70 px-2 py-1.5">
      <div className="text-[10px] text-slate-400">{label}</div>
      <div className={`font-mono text-[11px] font-semibold tabular-nums truncate ${accent || 'text-slate-200'}`}>
        {value}
      </div>
    </div>
  );
}
