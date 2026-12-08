import { CheckCircle2, ShieldAlert, TrendingDown, TrendingUp } from 'lucide-react';
import type { DailyPick } from '../types';

interface BacktestViewProps {
  picks: DailyPick[];
}

function fmtRet(v: number | null): string {
  if (v === null || v === undefined) return '—';
  const n = Number(v);
  return `${n > 0 ? '+' : ''}${n.toFixed(2)}%`;
}

function retColor(v: number | null): string {
  if (v === null || v === undefined) return 'text-slate-500';
  const n = Number(v);
  if (n > 0) return 'text-rose-400';
  if (n < 0) return 'text-emerald-400';
  return 'text-slate-300';
}

export function BacktestView({ picks }: BacktestViewProps) {
  // Only evaluate rows that have at least 1 tracked day for hit rates & D+1 average
  const tracked = picks.filter((p) => p.days_tracked > 0 || p.d1_return_pct !== null);
  const completedCount = picks.filter((p) => p.status === 'COMPLETED').length;

  const tpHits = tracked.filter((p) => p.hit_take_profit).length;
  const slHits = tracked.filter((p) => p.hit_stop_loss).length;

  const tpRate = tracked.length > 0 ? (tpHits / tracked.length) * 100 : null;
  const slRate = tracked.length > 0 ? (slHits / tracked.length) * 100 : null;

  const d1Values = tracked
    .map((p) => (p.d1_return_pct !== null ? Number(p.d1_return_pct) : null))
    .filter((v): v is number => v !== null);
  const avgD1 =
    d1Values.length > 0
      ? d1Values.reduce((acc, v) => acc + v, 0) / d1Values.length
      : null;

  return (
    <div className="space-y-4">
      {/* KPI Summary Cards (Taiwan convention: red = profit/up, green = loss/down) */}
      <div className="grid grid-cols-3 gap-2.5">
        <div className="rounded-2xl border border-rose-500/20 bg-surface p-3">
          <div className="text-[11px] text-slate-400">歷史達標率</div>
          <div className="mt-1 font-mono text-xl font-bold text-rose-400 tabular-nums">
            {tpRate !== null ? `${tpRate.toFixed(1)}%` : '—'}
          </div>
          <div className="mt-0.5 text-[10px] text-slate-500">
            {tpHits} / {tracked.length} 筆
          </div>
        </div>

        <div className="rounded-2xl border border-emerald-500/20 bg-surface p-3">
          <div className="text-[11px] text-slate-400">歷史停損率</div>
          <div className="mt-1 font-mono text-xl font-bold text-emerald-400 tabular-nums">
            {slRate !== null ? `${slRate.toFixed(1)}%` : '—'}
          </div>
          <div className="mt-0.5 text-[10px] text-slate-500">
            {slHits} / {tracked.length} 筆
          </div>
        </div>

        <div className="rounded-2xl border border-sky-500/20 bg-surface p-3">
          <div className="text-[11px] text-slate-400">平均 D+1</div>
          <div
            className={`mt-1 font-mono text-xl font-bold tabular-nums ${
              avgD1 === null
                ? 'text-slate-400'
                : avgD1 >= 0
                ? 'text-rose-400'
                : 'text-emerald-400'
            }`}
          >
            {avgD1 !== null ? `${avgD1 >= 0 ? '+' : ''}${avgD1.toFixed(2)}%` : '—'}
          </div>
          <div className="mt-0.5 text-[10px] text-slate-500">
            結案 {completedCount} 筆
          </div>
        </div>
      </div>

      {/* Tracking History List */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between px-1">
          <h2 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
            追蹤明細（共 {picks.length} 筆）
          </h2>
          <span className="text-[11px] text-slate-500">0 Token 自動回測</span>
        </div>

        {picks.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-surface p-8 text-center text-sm text-slate-400">
            尚無歷史追蹤資料
          </div>
        ) : (
          picks.map((p) => {
            const isLong = p.direction === 'LONG';
            return (
              <div
                key={p.id}
                className="rounded-2xl border border-slate-800/90 bg-surface/90 p-3 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span
                      className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[10px] font-bold ${
                        isLong
                          ? 'bg-rose-500/15 text-rose-400'
                          : 'bg-emerald-500/15 text-emerald-400'
                      }`}
                    >
                      {isLong ? (
                        <TrendingUp className="w-2.5 h-2.5" />
                      ) : (
                        <TrendingDown className="w-2.5 h-2.5" />
                      )}
                      {isLong ? '多' : '空'}
                    </span>
                    <span className="font-mono text-sm font-bold text-white">
                      {p.ticker}
                    </span>
                    <span className="text-xs text-slate-300 truncate">{p.name}</span>
                  </div>

                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className="text-[10px] font-mono text-slate-400">
                      {p.target_trade_date}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                        p.status === 'COMPLETED'
                          ? 'bg-slate-800 text-slate-300'
                          : 'bg-sky-500/15 text-sky-300'
                      }`}
                    >
                      {p.status === 'COMPLETED' ? '已結案' : `追蹤 D${p.days_tracked}`}
                    </span>
                  </div>
                </div>

                {/* D1 / D2 / D3 Returns & Hit Badges */}
                <div className="flex items-center justify-between rounded-xl bg-canvas/75 px-3 py-2 border border-slate-800/60">
                  <div className="flex items-center gap-4 font-mono text-xs tabular-nums">
                    <div>
                      <span className="text-[10px] text-slate-500 mr-1">D1</span>
                      <span className={`font-semibold ${retColor(p.d1_return_pct)}`}>
                        {fmtRet(p.d1_return_pct)}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-500 mr-1">D2</span>
                      <span className={`font-semibold ${retColor(p.d2_return_pct)}`}>
                        {fmtRet(p.d2_return_pct)}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-500 mr-1">D3</span>
                      <span className={`font-semibold ${retColor(p.d3_return_pct)}`}>
                        {fmtRet(p.d3_return_pct)}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-1.5">
                    {p.hit_take_profit && (
                      <span className="inline-flex items-center gap-0.5 rounded-md bg-rose-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-rose-400">
                        <CheckCircle2 className="w-3 h-3" />
                        達標
                      </span>
                    )}
                    {p.hit_stop_loss && (
                      <span className="inline-flex items-center gap-0.5 rounded-md bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-400">
                        <ShieldAlert className="w-3 h-3" />
                        停損
                      </span>
                    )}
                    {!p.hit_take_profit && !p.hit_stop_loss && (
                      <span className="text-[10px] text-slate-500">
                        {p.session === '0810_PRE' ? '盤前' : '盤後'}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
