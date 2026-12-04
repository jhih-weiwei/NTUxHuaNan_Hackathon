import React from 'react';
import { ArrowRight } from 'lucide-react';
import { GapBar } from './charts';
import { Badge, Delta, Section, money, wan } from './ui';

const months = (n) => `${Math.round(Math.abs(n))} 個月`;

function Row({ label, before, after, betterWhen, format = money, beforeText, afterText }) {
  return (
    <tr className="border-t border-gray-100">
      <td className="py-1.5 text-gray-600">{label}</td>
      <td className="py-1.5 text-right tabular-nums text-gray-500">{beforeText ?? format(before)}</td>
      <td className="py-1.5 text-center text-gray-300"><ArrowRight className="w-3 h-3 inline" /></td>
      <td className="py-1.5 text-right tabular-nums font-semibold text-gray-900">{afterText ?? format(after)}</td>
      <td className="py-1.5 text-right w-28 whitespace-nowrap"><Delta before={before} after={after} betterWhen={betterWhen} format={format} /></td>
    </tr>
  );
}

export default function CompareSection({ analysis, plan, scenario }) {
  const base = analysis.plans[0];
  const def = analysis.scenario_defs[scenario];
  const b = base.stress[scenario];
  const a = plan.stress[scenario];
  const scale = Math.max(b.needs.total, a.needs.total);
  const isBaseline = plan.id === 'A';
  return (
    <Section
      step="3"
      title="改善前後比較"
      subtitle={`維持現況 vs 方案 ${plan.id}「${plan.name}」・${def.label}情境（方案已重新帶入壓力測試）`}
      right={plan.recommended ? <Badge tone="purple">系統建議方案</Badge> : null}
    >
      {isBaseline && (
        <p className="text-xs text-gray-500 bg-gray-50 rounded px-2 py-1 mb-2">目前選擇「維持現況」，請在上方點選其他方案查看改善效果。</p>
      )}
      <div className="space-y-2 mb-3">
        <GapBar result={b} scaleMax={scale} label="改善前：維持現況" />
        <GapBar result={a} scaleMax={scale} label={`改善後：方案 ${plan.id} ${plan.name}`} />
      </div>
      <div className="grid grid-cols-2 gap-2 mb-3">
        <div className={`rounded-lg p-2.5 ${a.gap < b.gap ? 'bg-emerald-50' : a.gap > b.gap ? 'bg-rose-50' : 'bg-gray-50'}`}>
          <p className="text-[11px] text-gray-500">財務缺口</p>
          <p className="font-bold tabular-nums"><span className="text-gray-400 line-through mr-1">{wan(b.gap)}</span>
            <span className={a.gap > 0 ? 'text-rose-600' : 'text-emerald-600'}>{wan(a.gap)}</span></p>
        </div>
        <div className={`rounded-lg p-2.5 ${a.runway_months > b.runway_months ? 'bg-emerald-50' : a.runway_months < b.runway_months ? 'bg-rose-50' : 'bg-gray-50'}`}>
          <p className="text-[11px] text-gray-500">家庭資金可支撐</p>
          <p className="font-bold"><span className="text-gray-400 mr-1">{b.runway_label}</span>→ <span className="text-gray-900">{a.runway_label}</span></p>
        </div>
      </div>
      <table className="w-full text-xs">
        <thead>
          <tr className="text-gray-400">
            <th className="text-left font-normal">指標</th>
            <th className="text-right font-normal">現況</th>
            <th />
            <th className="text-right font-normal">方案 {plan.id}</th>
            <th className="text-right font-normal">變化</th>
          </tr>
        </thead>
        <tbody>
          <Row label="財務缺口" before={b.gap} after={a.gap} betterWhen="lower" />
          <Row label="符合條件的保險給付" before={b.insurance.eligible_total} after={a.insurance.eligible_total} betterWhen="higher" />
          <Row label="可動用流動資產" before={b.liquid.total} after={a.liquid.total} betterWhen="higher" />
          <Row label="可支撐月數" before={b.runway_months} after={a.runway_months} betterWhen="higher" format={months}
            beforeText={b.runway_label} afterText={a.runway_label} />
          <Row label="每月總保費" before={base.allocation.total_premium} after={plan.allocation.total_premium} betterWhen="neutral" />
          <Row label="每月儲蓄" before={base.allocation.savings} after={plan.allocation.savings} betterWhen="neutral" />
          <Row label="每月可投資金額" before={base.allocation.invest_monthly} after={plan.allocation.invest_monthly} betterWhen="neutral" />
          <Row label="保留的存款" before={base.capital.keep_liquid} after={plan.capital.keep_liquid} betterWhen="neutral" />
        </tbody>
      </table>
      <div className="mt-3">
        <p className="text-xs font-semibold text-gray-700 mb-1">五種情境同步重算（保險與投資決策共同影響財務韌性）</p>
        <table className="w-full text-xs tabular-nums">
          <thead>
            <tr className="text-gray-400">
              <th className="text-left font-normal">情境</th>
              <th className="text-right font-normal">缺口：現況 → 方案</th>
              <th className="text-right font-normal">可支撐</th>
            </tr>
          </thead>
          <tbody>
            {analysis.scenario_order.map((sid) => {
              const x = base.stress[sid];
              const y = plan.stress[sid];
              const tone = y.gap < x.gap ? 'text-emerald-600' : y.gap > x.gap ? 'text-rose-600' : 'text-gray-700';
              return (
                <tr key={sid} className={`border-t border-gray-100 ${sid === scenario ? 'bg-purple-50/60' : ''}`}>
                  <td className="py-1">{analysis.scenario_defs[sid].label}</td>
                  <td className="py-1 text-right">
                    <span className="text-gray-400">{wan(x.gap)}</span> → <span className={`font-semibold ${tone}`}>{wan(y.gap)}</span>
                  </td>
                  <td className="py-1 text-right text-gray-600">{x.runway_label} → <span className="font-semibold text-gray-900">{y.runway_label}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Section>
  );
}
