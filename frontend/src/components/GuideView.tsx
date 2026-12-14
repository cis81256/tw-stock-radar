import { AlertTriangle, CheckCircle2, Clock, Filter, ShieldAlert } from 'lucide-react';

export function GuideView() {
  return (
    <div className="space-y-3.5 text-xs leading-relaxed">
      {/* Early Morning Execution SOP */}
      <section className="rounded-2xl border border-slate-800/90 bg-surface p-4 space-y-3">
        <div className="flex items-center gap-2 text-sm font-bold text-white">
          <Clock className="w-4 h-4 text-emerald-400" />
          早盤當沖實戰 SOP
        </div>
        <ol className="space-y-2.5 text-slate-300">
          <li className="flex gap-2.5">
            <span className="shrink-0 font-mono text-[11px] font-bold text-emerald-400 bg-emerald-500/15 px-1.5 py-0.5 rounded h-fit">
              08:15
            </span>
            <span>
              切換至「<strong className="text-white">08:10 盤前校準</strong>」，從 20 檔中挑選{' '}
              <strong className="text-white">2～3 檔</strong> 與昨晚美股氣氛一致、成交值大的標的放入券商自選股（勿一次盯盤 20 檔）。
            </span>
          </li>
          <li className="flex gap-2.5">
            <span className="shrink-0 font-mono text-[11px] font-bold text-sky-400 bg-sky-500/15 px-1.5 py-0.5 rounded h-fit">
              08:55
            </span>
            <span>
              觀察試撮合價是否落在「進場區間」附近。若開盤直接大幅跳空（如 &gt; 3%～4%）偏離區間太遠，<strong className="text-amber-300">直接放棄不追高殺低</strong>。
            </span>
          </li>
          <li className="flex gap-2.5">
            <span className="shrink-0 font-mono text-[11px] font-bold text-amber-400 bg-amber-500/15 px-1.5 py-0.5 rounded h-fit">
              09:03
            </span>
            <span>
              等開盤前 3～5 分鐘雜訊消化，確認符合卡片上的「<strong className="text-white">進場時機</strong>」再進場，並於成交後立刻掛好停損觸價單。
            </span>
          </li>
          <li className="flex gap-2.5">
            <span className="shrink-0 font-mono text-[11px] font-bold text-indigo-400 bg-indigo-500/15 px-1.5 py-0.5 rounded h-fit">
              09:15
            </span>
            <span>
              09:15～09:30 為黃金第一波收割期：觸及獲利點（TP）直接收割；若動能轉弱或時間到 09:30，只要獲利覆蓋交易成本即可移動停利平倉，不凹單留倉。
            </span>
          </li>
        </ol>
      </section>

      {/* Key Principles */}
      <section className="rounded-2xl border border-slate-800/90 bg-surface p-4 space-y-2.5">
        <div className="flex items-center gap-2 text-sm font-bold text-white">
          <CheckCircle2 className="w-4 h-4 text-sky-400" />
          掛單與風控提醒
        </div>
        <ul className="space-y-2 text-slate-300">
          <li>
            • <strong className="text-white">不建議盤前盲掛進場單</strong>：08:30～09:00 試撮合變動大，盲掛限價單容易在開盤瞬間接到反方向跳空的刀子。
          </li>
          <li>
            • <strong className="text-white">計入當沖成本</strong>：現股當沖證交稅減半（0.15%）加來回手續費約 0.3%～0.45%，短線停利需高於此門檻。
          </li>
          <li>
            • <strong className="text-white">嚴守停損紀律</strong>：方向錯誤或跌破／站回關鍵均線時果斷停損，避免套牢變留倉或違約交割。
          </li>
        </ul>
      </section>

      {/* Screening & Liquidity Rules */}
      <section className="rounded-2xl border border-slate-800/90 bg-surface p-4 space-y-2.5">
        <div className="flex items-center gap-2 text-sm font-bold text-white">
          <Filter className="w-4 h-4 text-amber-400" />
          系統選股與流動性標準（上限 400 元）
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div className="rounded-xl bg-canvas border border-slate-800 p-2.5">
            <div className="text-[11px] font-semibold text-sky-300">100 元以下（最多 5 檔）</div>
            <div className="mt-1 text-[11px] text-slate-300">
              日量 ≥ 5,000 張｜成交值 ≥ 1 億
            </div>
          </div>
          <div className="rounded-xl bg-canvas border border-slate-800 p-2.5">
            <div className="text-[11px] font-semibold text-amber-300">100-200 元（最多 5 檔）</div>
            <div className="mt-1 text-[11px] text-slate-300">
              日量 ≥ 2,000 張｜成交值 ≥ 2 億
            </div>
          </div>
          <div className="rounded-xl bg-canvas border border-slate-800 p-2.5">
            <div className="text-[11px] font-semibold text-indigo-300">200-300 元（最多 5 檔）</div>
            <div className="mt-1 text-[11px] text-slate-300">
              日量 ≥ 1,200 張｜成交值 ≥ 2.5 億
            </div>
          </div>
          <div className="rounded-xl bg-canvas border border-slate-800 p-2.5">
            <div className="text-[11px] font-semibold text-rose-300">300-400 元（最多 5 檔）</div>
            <div className="mt-1 text-[11px] text-slate-300">
              日量 ≥ 800 張｜成交值 ≥ 2.5 億
            </div>
          </div>
        </div>
        <p className="text-[11px] text-slate-400">
          所有標的皆限定證交所可現股當沖名單，做多排除乖離過大（5日乖離 ≤ 4.5%、RSI ≤ 70）以防隔日沖倒貨；停利限制於 2.5%～4.5%、停損 1.5%～2.5%（盈虧比 ≥ 1.5:1），盤後自動追蹤 D+1～D+3 績效。
        </p>
      </section>

      {/* Disclaimer */}
      <section className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 space-y-2">
        <div className="flex items-center gap-2 text-sm font-bold text-rose-300">
          <AlertTriangle className="w-4 h-4 text-rose-400" />
          免責聲明
        </div>
        <p className="text-rose-100/90 leading-relaxed">
          本應用程式所提供之台股選股名單、技術指標、進出場區間、AI 摘要與歷史回測數據，皆由公開市場資料自動彙整運算產生，僅供個人盤前研究、紀錄與交易紀律輔助之用，<strong>不構成任何投資建議、買賣邀約或獲利保證</strong>。
        </p>
        <div className="flex items-start gap-1.5 text-[11px] text-rose-200/80 pt-1">
          <ShieldAlert className="w-3.5 h-3.5 shrink-0 mt-0.5 text-rose-400" />
          <span>
            現股當沖具高度價格波動與違約交割風險，過往回測績效亦不代表未來表現。投資人應獨立審慎評估自身風險承受能力，並對所有交易決策及損益自負全責。
          </span>
        </div>
      </section>
    </div>
  );
}
