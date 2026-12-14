import { useCallback, useEffect, useMemo, useState } from 'react';
import { BarChart3, BookOpen, Radar, RefreshCw } from 'lucide-react';
import { BacktestView } from './components/BacktestView';
import { GuideView } from './components/GuideView';
import { PickCard } from './components/PickCard';
import { supabase } from './lib/supabase';
import type { DailyPick, DirectionType, LiveQuote, PriceBandKey, SessionType } from './types';

type TabType = 'today' | 'backtest' | 'guide';
type DirectionFilter = 'ALL' | DirectionType;
type PriceBandFilter = 'ALL' | PriceBandKey;

const SUPABASE_URL = (import.meta.env.VITE_SUPABASE_URL as string | undefined) || '';

function isTwMarketHours(): boolean {
  const now = new Date();
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: 'Asia/Taipei',
    weekday: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).formatToParts(now);
  const wk = parts.find((p) => p.type === 'weekday')?.value || '';
  if (wk === 'Sat' || wk === 'Sun') return false;
  const hh = Number(parts.find((p) => p.type === 'hour')?.value || '0');
  const mm = Number(parts.find((p) => p.type === 'minute')?.value || '0');
  const mins = hh * 60 + mm;
  return mins >= 8 * 60 + 55 && mins <= 13 * 60 + 35;
}

function getPriceBand(p: DailyPick): PriceBandKey | 'OTHER' {
  const price = Number(p.ref_price);
  if (price > 15 && price < 100) return 'UNDER_100';
  if (price >= 100 && price < 200) return 'RANGE_100_200';
  if (price >= 200 && price < 300) return 'RANGE_200_300';
  if (price >= 300 && price <= 400) return 'RANGE_300_400';
  return 'OTHER';
}

function formatTwTimestamp(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  const parts = new Intl.DateTimeFormat('zh-TW', {
    timeZone: 'Asia/Taipei',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).formatToParts(d);
  const get = (type: string) => parts.find((p) => p.type === type)?.value || '';
  return `${get('month')}/${get('day')} ${get('hour')}:${get('minute')}`;
}

export default function App() {
  const [activeTab, setActiveTab] = useState<TabType>('today');
  const [session, setSession] = useState<SessionType>('0810_PRE');
  const [dirFilter, setDirFilter] = useState<DirectionFilter>('ALL');
  const [priceBandFilter, setPriceBandFilter] = useState<PriceBandFilter>('ALL');
  const [allPicks, setAllPicks] = useState<DailyPick[]>([]);
  const [liveQuotes, setLiveQuotes] = useState<Record<string, LiveQuote>>({});
  const [quotesLoading, setQuotesLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchLiveQuotes = useCallback(async (tickers: string[]) => {
    if (!SUPABASE_URL || tickers.length === 0) return;
    setQuotesLoading(true);
    try {
      const qs = encodeURIComponent(tickers.join(','));
      const resp = await fetch(`${SUPABASE_URL}/functions/v1/live-quotes?tickers=${qs}`);
      if (!resp.ok) return;
      const json = await resp.json();
      if (json?.quotes && typeof json.quotes === 'object') {
        setLiveQuotes((prev) => ({ ...prev, ...json.quotes }));
      }
    } catch {
      // Keep previous quotes silently on transient network blip
    } finally {
      setQuotesLoading(false);
    }
  }, []);

  const fetchPicks = useCallback(async () => {
    setLoading(true);
    setError(null);
    const { data, error: sbErr } = await supabase
      .from('daily_picks')
      .select('*')
      .order('target_trade_date', { ascending: false })
      .order('created_at', { ascending: false })
      .limit(200);

    if (sbErr) {
      setError(sbErr.message);
      setLoading(false);
      return;
    }

    const rows = (data as DailyPick[]) || [];
    setAllPicks(rows);

    if (rows.length > 0) {
      const hasPre = rows.some((r) => r.session === '0810_PRE');
      const hasPost = rows.some((r) => r.session === '1530_POST');
      if (!hasPre && hasPost) {
        setSession('1530_POST');
      }
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    fetchPicks();
  }, [fetchPicks]);

  const latestSessionData = useMemo(() => {
    const bySession = allPicks.filter((p) => p.session === session);
    if (bySession.length === 0) {
      return {
        latestDate: null as string | null,
        updatedAt: null as string | null,
        picks: [] as DailyPick[],
      };
    }
    const latestDate = bySession[0].target_trade_date;
    const picks = bySession.filter((p) => p.target_trade_date === latestDate);
    // Most recent created_at in this batch
    const latestCreatedAt = picks.reduce<string | null>((acc, p) => {
      if (!p.created_at) return acc;
      if (!acc || new Date(p.created_at) > new Date(acc)) return p.created_at;
      return acc;
    }, null);
    return {
      latestDate,
      updatedAt: formatTwTimestamp(latestCreatedAt),
      picks,
    };
  }, [allPicks, session]);

  const latestTickersKey = useMemo(
    () =>
      Array.from(new Set(latestSessionData.picks.map((p) => p.ticker)))
        .sort()
        .join(','),
    [latestSessionData.picks]
  );

  // Fetch live quotes + sparklines whenever active tickers change; auto-refresh every 20s during TW trading hours
  useEffect(() => {
    if (!latestTickersKey) return;
    const tickers = latestTickersKey.split(',');
    fetchLiveQuotes(tickers);

    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible' && isTwMarketHours()) {
        fetchLiveQuotes(tickers);
      }
    }, 20_000);
    return () => window.clearInterval(timer);
  }, [latestTickersKey, fetchLiveQuotes]);

  const handleManualRefresh = useCallback(() => {
    fetchPicks();
    if (latestTickersKey) {
      fetchLiveQuotes(latestTickersKey.split(','));
    }
  }, [fetchPicks, fetchLiveQuotes, latestTickersKey]);

  const bandCounts = useMemo(() => {
    const counts: Record<PriceBandKey, number> = {
      UNDER_100: 0,
      RANGE_100_200: 0,
      RANGE_200_300: 0,
      RANGE_300_400: 0,
    };
    for (const p of latestSessionData.picks) {
      const b = getPriceBand(p);
      if (b !== 'OTHER') counts[b] += 1;
    }
    return counts;
  }, [latestSessionData.picks]);

  const bandFilteredPicks = useMemo(() => {
    if (priceBandFilter === 'ALL') return latestSessionData.picks;
    return latestSessionData.picks.filter((p) => getPriceBand(p) === priceBandFilter);
  }, [latestSessionData.picks, priceBandFilter]);

  const filteredPicks = useMemo(() => {
    if (dirFilter === 'ALL') return bandFilteredPicks;
    return bandFilteredPicks.filter((p) => p.direction === dirFilter);
  }, [bandFilteredPicks, dirFilter]);

  const longCount = bandFilteredPicks.filter((p) => p.direction === 'LONG').length;
  const shortCount = bandFilteredPicks.filter((p) => p.direction === 'SHORT').length;
  const marketContext = latestSessionData.picks[0]?.market_context || null;
  const usOvernight = latestSessionData.picks[0]?.metrics_json?.us_overnight || null;

  return (
    <div className="min-h-screen bg-canvas text-slate-100 flex flex-col max-w-md mx-auto relative">
      {/* Sticky Header: solid bg-canvas without backdrop-blur to keep Retina text razor-sharp on iOS */}
      <header className="sticky top-0 z-20 bg-canvas border-b border-slate-800/90 px-4 pb-3 safe-top">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <div className="w-8 h-8 rounded-xl bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center shrink-0">
              <Radar className="w-4.5 h-4.5 text-emerald-400" />
            </div>
            <div className="min-w-0">
              <h1 className="text-base font-bold tracking-tight text-white leading-none">
                台股當沖雷達
              </h1>
              {activeTab === 'today' ? (
                <div className="mt-1 flex items-center gap-2 flex-wrap text-[11px] text-slate-400 font-mono leading-none">
                  <span>
                    {latestSessionData.latestDate
                      ? `目標 ${latestSessionData.latestDate}`
                      : '等待最新掃描'}
                  </span>
                  {latestSessionData.updatedAt && (
                    <span className="text-emerald-400/90">
                      • 更新 {latestSessionData.updatedAt}
                    </span>
                  )}
                </div>
              ) : activeTab === 'backtest' ? (
                <p className="text-[11px] text-slate-400 mt-1 font-mono leading-none">
                  D+1 ~ D+3 勝率回測
                </p>
              ) : (
                <p className="text-[11px] text-slate-400 mt-1 font-mono leading-none">
                  早盤 SOP 與免責聲明
                </p>
              )}
            </div>
          </div>

          <button
            type="button"
            onClick={handleManualRefresh}
            disabled={loading || quotesLoading}
            aria-label="重新整理"
            className="w-9 h-9 rounded-xl bg-surface border border-slate-800 flex items-center justify-center text-slate-300 active:scale-95 transition-transform disabled:opacity-50 shrink-0"
          >
            <RefreshCw className={`w-4 h-4 ${loading || quotesLoading ? 'animate-spin' : ''}`} />
          </button>
        </div>

        {/* Today Tab Controls */}
        {activeTab === 'today' && (
          <div className="mt-3 space-y-2">
            {/* Segmented Session Control */}
            <div className="grid grid-cols-2 gap-1 rounded-xl bg-surface p-1 border border-slate-800/90">
              <button
                type="button"
                onClick={() => setSession('0810_PRE')}
                className={`rounded-lg py-1.5 text-xs font-semibold transition-colors ${
                  session === '0810_PRE'
                    ? 'bg-emerald-500 text-slate-950 shadow-sm'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                08:10 盤前校準
              </button>
              <button
                type="button"
                onClick={() => setSession('1530_POST')}
                className={`rounded-lg py-1.5 text-xs font-semibold transition-colors ${
                  session === '1530_POST'
                    ? 'bg-sky-500 text-slate-950 shadow-sm'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                15:30 盤後初選
              </button>
            </div>

            {/* Price Band Selector: 4 bands (every 100 TWD up to 400 TWD) */}
            <div className="grid grid-cols-5 gap-1">
              {(
                [
                  { key: 'ALL', label: '全價位', count: latestSessionData.picks.length },
                  { key: 'UNDER_100', label: '<100', count: bandCounts.UNDER_100 },
                  { key: 'RANGE_100_200', label: '100-200', count: bandCounts.RANGE_100_200 },
                  { key: 'RANGE_200_300', label: '200-300', count: bandCounts.RANGE_200_300 },
                  { key: 'RANGE_300_400', label: '300-400', count: bandCounts.RANGE_300_400 },
                ] as const
              ).map((band) => {
                const active = priceBandFilter === band.key;
                return (
                  <button
                    key={band.key}
                    type="button"
                    onClick={() => setPriceBandFilter(band.key)}
                    className={`rounded-lg py-1 px-0.5 text-center border transition-colors ${
                      active
                        ? 'bg-amber-500/20 border-amber-500/50 text-amber-300'
                        : 'bg-surface border-slate-800 text-slate-400'
                    }`}
                  >
                    <div className="text-[10px] font-semibold leading-tight">{band.label}</div>
                    <div className="text-[9px] font-mono opacity-80 leading-tight">
                      ({band.count})
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Direction Filter Pills */}
            <div className="flex items-center gap-2">
              {(
                [
                  { key: 'ALL', label: `全部 (${bandFilteredPicks.length})` },
                  { key: 'LONG', label: `做多 (${longCount})` },
                  { key: 'SHORT', label: `做空 (${shortCount})` },
                ] as const
              ).map((item) => {
                const active = dirFilter === item.key;
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => setDirFilter(item.key)}
                    className={`flex-1 rounded-full py-1 text-xs font-medium border transition-colors ${
                      active
                        ? item.key === 'LONG'
                          ? 'bg-rose-500/20 border-rose-500/50 text-rose-300'
                          : item.key === 'SHORT'
                          ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-300'
                          : 'bg-slate-700/80 border-slate-600 text-white'
                        : 'bg-surface border-slate-800 text-slate-400'
                    }`}
                  >
                    {item.label}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </header>

      {/* Main Content */}
      <main className="flex-1 px-4 pt-3 pb-24 space-y-3">
        {error && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
            讀取 Supabase 失敗：{error}
          </div>
        )}

        {loading && allPicks.length === 0 ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <div
                key={i}
                className="h-32 rounded-2xl bg-surface/70 border border-slate-800 animate-pulse"
              />
            ))}
          </div>
        ) : activeTab === 'today' ? (
          <>
            {(marketContext || usOvernight) && (
              <section className="rounded-2xl border border-slate-800/80 bg-surface/75 p-3 space-y-2">
                {usOvernight && Object.keys(usOvernight).length > 0 && (
                  <div className="flex items-center gap-1.5 flex-wrap">
                    {Object.entries(usOvernight).map(([label, q]) => {
                      const pos = q.change_pct >= 0;
                      return (
                        <span
                          key={label}
                          className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 font-mono text-[11px] font-semibold tabular-nums ${
                            pos
                              ? 'bg-rose-500/15 text-rose-400'
                              : 'bg-emerald-500/15 text-emerald-400'
                          }`}
                        >
                          {label} {pos ? '+' : ''}
                          {q.change_pct.toFixed(2)}%
                        </span>
                      );
                    })}
                  </div>
                )}
                {marketContext && (
                  <p className="text-xs text-slate-300 leading-relaxed">{marketContext}</p>
                )}
              </section>
            )}

            {filteredPicks.length === 0 ? (
              <div className="rounded-2xl border border-slate-800 bg-surface p-8 text-center text-sm text-slate-400">
                此篩選條件尚無符合的當沖標的
              </div>
            ) : (
              <div className="space-y-3">
                {filteredPicks.map((pick) => (
                  <PickCard key={pick.id} pick={pick} liveQuote={liveQuotes[pick.ticker]} />
                ))}
              </div>
            )}
          </>
        ) : activeTab === 'backtest' ? (
          <BacktestView picks={allPicks} />
        ) : (
          <GuideView />
        )}
      </main>

      {/* Bottom Fixed iOS-style Navigation Bar (solid bg-surface for crisp Retina rendering) */}
      <nav className="fixed bottom-0 left-0 right-0 z-30 bg-surface border-t border-slate-800/90 safe-bottom">
        <div className="max-w-md mx-auto grid grid-cols-3">
          <button
            type="button"
            onClick={() => setActiveTab('today')}
            className={`flex flex-col items-center justify-center py-2.5 gap-1 transition-colors ${
              activeTab === 'today' ? 'text-emerald-400' : 'text-slate-400'
            }`}
          >
            <Radar className="w-5 h-5" />
            <span className="text-[11px] font-semibold">今日當沖</span>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab('backtest')}
            className={`flex flex-col items-center justify-center py-2.5 gap-1 transition-colors ${
              activeTab === 'backtest' ? 'text-emerald-400' : 'text-slate-400'
            }`}
          >
            <BarChart3 className="w-5 h-5" />
            <span className="text-[11px] font-semibold">勝率回測</span>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab('guide')}
            className={`flex flex-col items-center justify-center py-2.5 gap-1 transition-colors ${
              activeTab === 'guide' ? 'text-emerald-400' : 'text-slate-400'
            }`}
          >
            <BookOpen className="w-5 h-5" />
            <span className="text-[11px] font-semibold">操作指南</span>
          </button>
        </div>
      </nav>
    </div>
  );
}
