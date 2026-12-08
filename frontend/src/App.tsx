import { useCallback, useEffect, useMemo, useState } from 'react';
import { BarChart3, Radar, RefreshCw } from 'lucide-react';
import { BacktestView } from './components/BacktestView';
import { PickCard } from './components/PickCard';
import { supabase } from './lib/supabase';
import type { DailyPick, DirectionType, SessionType } from './types';

type TabType = 'today' | 'backtest';
type DirectionFilter = 'ALL' | DirectionType;

export default function App() {
  const [activeTab, setActiveTab] = useState<TabType>('today');
  const [session, setSession] = useState<SessionType>('0810_PRE');
  const [dirFilter, setDirFilter] = useState<DirectionFilter>('ALL');
  const [allPicks, setAllPicks] = useState<DailyPick[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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

    // Auto-select session with latest available data if 0810_PRE has none yet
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

  // Latest target_trade_date for the active session
  const latestSessionData = useMemo(() => {
    const bySession = allPicks.filter((p) => p.session === session);
    if (bySession.length === 0) {
      return { latestDate: null as string | null, picks: [] as DailyPick[] };
    }
    const latestDate = bySession[0].target_trade_date;
    const picks = bySession.filter((p) => p.target_trade_date === latestDate);
    return { latestDate, picks };
  }, [allPicks, session]);

  const filteredPicks = useMemo(() => {
    if (dirFilter === 'ALL') return latestSessionData.picks;
    return latestSessionData.picks.filter((p) => p.direction === dirFilter);
  }, [latestSessionData.picks, dirFilter]);

  const longCount = latestSessionData.picks.filter((p) => p.direction === 'LONG').length;
  const shortCount = latestSessionData.picks.filter((p) => p.direction === 'SHORT').length;
  const marketContext = latestSessionData.picks[0]?.market_context || null;
  const usOvernight = latestSessionData.picks[0]?.metrics_json?.us_overnight || null;

  return (
    <div className="min-h-screen bg-canvas text-slate-100 flex flex-col max-w-md mx-auto relative">
      {/* Sticky Header */}
      <header className="sticky top-0 z-20 bg-canvas/90 backdrop-blur-md border-b border-slate-800/80 px-4 pb-3 safe-top">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-xl bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center">
              <Radar className="w-4.5 h-4.5 text-emerald-400" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-white leading-none">
                台股當沖雷達
              </h1>
              <p className="text-[11px] text-slate-400 mt-0.5 font-mono">
                {activeTab === 'today'
                  ? latestSessionData.latestDate
                    ? `目標交易日 ${latestSessionData.latestDate}`
                    : '等待最新掃描'
                  : 'D+1 ~ D+3 勝率回測'}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={fetchPicks}
            disabled={loading}
            aria-label="重新整理"
            className="w-9 h-9 rounded-xl bg-surface border border-slate-800 flex items-center justify-center text-slate-300 active:scale-95 transition-transform disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>

        {/* Today Tab Controls: Session Switcher + Direction Filter */}
        {activeTab === 'today' && (
          <div className="mt-3 space-y-2.5">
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

            {/* Direction Filter Pills */}
            <div className="flex items-center gap-2">
              {(
                [
                  { key: 'ALL', label: `全部 (${latestSessionData.picks.length})` },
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
                          ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-300'
                          : item.key === 'SHORT'
                          ? 'bg-rose-500/20 border-rose-500/50 text-rose-300'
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
            {/* Market Context & US Overnight Strip */}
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
                              ? 'bg-emerald-500/15 text-emerald-400'
                              : 'bg-rose-500/15 text-rose-400'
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

            {/* Pick Cards */}
            {filteredPicks.length === 0 ? (
              <div className="rounded-2xl border border-slate-800 bg-surface p-8 text-center text-sm text-slate-400">
                此時段尚無符合條件的當沖標的
              </div>
            ) : (
              <div className="space-y-3">
                {filteredPicks.map((pick) => (
                  <PickCard key={pick.id} pick={pick} />
                ))}
              </div>
            )}
          </>
        ) : (
          <BacktestView picks={allPicks} />
        )}
      </main>

      {/* Bottom Fixed iOS-style Navigation Bar */}
      <nav className="fixed bottom-0 left-0 right-0 z-30 bg-surface/95 backdrop-blur-lg border-t border-slate-800/90 safe-bottom">
        <div className="max-w-md mx-auto grid grid-cols-2">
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
        </div>
      </nav>
    </div>
  );
}
