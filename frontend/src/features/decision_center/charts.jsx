import React from 'react';
import { COLORS, money, wan } from './ui';

// 財務需求堆疊長條：其他收入 → 保險給付 → 可動用資產 → 尚未覆蓋的缺口
export function GapBar({ result, scaleMax, label, compact = false }) {
  const total = Math.max(result.needs.total, 1);
  const max = Math.max(scaleMax || total, 1);
  const widthPct = (total / max) * 100;
  return (
    <div>
      {label && (
        <div className="flex justify-between text-xs mb-1">
          <span className="font-semibold text-gray-700">{label}</span>
          <span className="text-gray-500 tabular-nums">需求 {wan(result.needs.total)}</span>
        </div>
      )}
      <div className="w-full bg-gray-100 rounded-md overflow-hidden" style={{ height: compact ? 22 : 34 }}>
        <div className="flex h-full transition-all duration-300" style={{ width: `${widthPct}%` }}>
          {result.bar.map((seg) =>
            seg.amount > 0 ? (
              <div
                key={seg.key}
                title={`${seg.label}：${money(seg.amount)}`}
                className={`${COLORS[seg.key].bar} h-full flex items-center justify-center text-[10px] md:text-[11px] text-white font-semibold overflow-hidden whitespace-nowrap ${seg.key === 'gap' ? 'bg-[repeating-linear-gradient(45deg,rgba(255,255,255,.18)_0_6px,transparent_6px_12px)]' : ''}`}
                style={{ width: `${(seg.amount / total) * 100}%` }}
              >
                {seg.amount / total > 0.12 ? wan(seg.amount) : ''}
              </div>
            ) : null
          )}
        </div>
      </div>
    </div>
  );
}

export function GapLegend({ result }) {
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-2">
      {result.bar.map((seg) => (
        <div key={seg.key} className={`rounded-md px-2 py-1.5 ${COLORS[seg.key].soft}`}>
          <div className="flex items-center gap-1.5">
            <span className={`w-2.5 h-2.5 rounded-sm ${COLORS[seg.key].bar}`} />
            <span className="text-[11px] text-gray-600 truncate">{seg.label}</span>
          </div>
          <p className={`text-[13px] font-bold tabular-nums whitespace-nowrap ${COLORS[seg.key].text}`}>{money(seg.amount)}</p>
        </div>
      ))}
    </div>
  );
}

// 每月預算配置：保費／儲蓄／投資／未配置
export function BudgetBar({ allocation }) {
  const budget = Math.max(allocation.budget, 1);
  const segs = [
    ['premium', allocation.new_premium],
    ['savings', allocation.savings],
    ['invest', allocation.invest_monthly],
    ['free', allocation.unallocated],
  ];
  return (
    <div className="w-full h-2.5 bg-gray-100 rounded-full overflow-hidden flex" title="每月可分配預算配置">
      {segs.map(([k, v]) =>
        v > 0 ? <div key={k} className={`${COLORS[k].bar} h-full transition-all duration-300`} style={{ width: `${(v / budget) * 100}%` }} /> : null
      )}
    </div>
  );
}

// 可支撐月數的刻度條（0～情境期間），超過期間時填滿
export function RunwayMeter({ result }) {
  const d = result.duration_months;
  const months = result.runway_capped ? d : Math.min(result.runway_months, d);
  const pct = Math.max(2, (months / Math.max(d, 1)) * 100);
  const ok = result.gap === 0;
  return (
    <div>
      <div className="w-full h-2 bg-gray-100 rounded-full overflow-hidden">
        <div className={`h-full rounded-full transition-all duration-300 ${ok ? 'bg-emerald-500' : 'bg-rose-500'}`} style={{ width: `${pct}%` }} />
      </div>
      <div className="flex justify-between text-[10px] text-gray-400 mt-0.5">
        <span>事件發生</span>
        <span>情境期間 {d} 個月</span>
      </div>
    </div>
  );
}
