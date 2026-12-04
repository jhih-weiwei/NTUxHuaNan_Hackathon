import React from 'react';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import { BudgetBar } from './charts';
import { Badge, COLORS, Details, Section, money, wan } from './ui';

function Formula({ analysis, emergencyMonths, setEmergencyMonths }) {
  const b = analysis.budget;
  const c = analysis.capital;
  return (
    <div className="grid lg:grid-cols-2 gap-2 mb-3 text-xs">
      <div className="rounded-lg bg-gray-50 border border-gray-100 p-2.5">
        <p className="font-semibold text-gray-700 mb-1">每月可分配預算（流量）</p>
        <p className="text-gray-600 tabular-nums leading-relaxed">
          收入 {money(b.income)}
          {b.deductions.map((d) => <span key={d.label}> − {d.label} {money(d.amount)}</span>)}
          {' = '}<b className="text-purple-700">{money(b.budget)}</b>
        </p>
        <p className="text-gray-400 mt-0.5">保留 {Math.round(b.flex_buffer_ratio * 100)}% 生活彈性，最多配置 {money(b.allocatable)}。{b.notes.join('；')}</p>
      </div>
      <div className="rounded-lg bg-gray-50 border border-gray-100 p-2.5">
        <p className="font-semibold text-gray-700 mb-1">可評估的存量資金（存量，與每月預算分開）</p>
        <p className="text-gray-600 tabular-nums leading-relaxed">
          存款 {money(c.eligible_liquid)} − 緊急預備金 {money(c.emergency_fund)} − 短期承諾 {money(c.short_term_commitments)} − 其他保留 {money(c.other_reserved)}
          {' = '}<b className="text-purple-700">{money(c.capital)}</b>
        </p>
        <div className="flex items-center gap-2 mt-1">
          <label htmlFor="dc-emergency" className="text-gray-500 shrink-0">緊急預備金月數</label>
          <input id="dc-emergency" type="range" min="3" max="12" step="1" value={emergencyMonths}
            onChange={(e) => setEmergencyMonths(Number(e.target.value))} className="flex-1 accent-purple-600" />
          <span className="font-semibold w-12 text-right">{emergencyMonths} 個月</span>
        </div>
        {c.emergency_shortfall > 0 && <p className="text-rose-600 mt-0.5">緊急預備金不足 {money(c.emergency_shortfall)}，所有方案皆不投資</p>}
      </div>
    </div>
  );
}

function PlanCard({ plan, active, onSelect, scenario, baseline }) {
  const a = plan.allocation;
  const s = plan.stress[scenario];
  const b = baseline[scenario];
  const deferred = plan.status === 'deferred';
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onSelect}
      className={`text-left rounded-xl border p-3 transition-colors flex flex-col ${
        active ? 'border-purple-600 ring-2 ring-purple-600 bg-purple-50/50' : 'border-gray-200 hover:border-purple-300 bg-white'
      }`}
    >
      <div className="flex items-start justify-between gap-1 mb-1">
        <p className="font-bold text-gray-900">
          <span className="text-purple-700 mr-1">{plan.id}</span>{plan.name}
        </p>
        <div className="flex flex-col items-end gap-1">
          {plan.recommended && <Badge tone="purple">系統建議</Badge>}
          {deferred && <Badge tone="amber">暫緩</Badge>}
          {plan.same_as_baseline && !deferred && <Badge>同現況</Badge>}
        </div>
      </div>
      <p className="text-[11px] text-gray-500 mb-2 min-h-[2rem]">{plan.tagline}</p>
      <BudgetBar allocation={a} />
      <dl className="grid grid-cols-2 gap-x-2 gap-y-1 text-[11px] mt-2">
        <dt className="text-gray-500">新增保費</dt><dd className={`text-right font-semibold tabular-nums ${COLORS.premium.text}`}>{money(a.new_premium)}</dd>
        <dt className="text-gray-500">每月儲蓄</dt><dd className={`text-right font-semibold tabular-nums ${COLORS.savings.text}`}>{money(a.savings)}</dd>
        <dt className="text-gray-500">每月投資</dt><dd className={`text-right font-semibold tabular-nums ${COLORS.invest.text}`}>{money(a.invest_monthly)}</dd>
        <dt className="text-gray-500">單筆投入</dt><dd className="text-right font-semibold tabular-nums text-emerald-700">{money(plan.capital.invest_lump)}</dd>
        <dt className="text-gray-500">保留存款</dt><dd className="text-right font-semibold tabular-nums text-sky-700">{money(plan.capital.keep_liquid)}</dd>
      </dl>
      <div className="mt-2 pt-2 border-t border-gray-100 text-[11px] flex-1">
        <div className="flex justify-between">
          <span className="text-gray-500">選定情境缺口</span>
          <span className={`font-bold tabular-nums ${s.gap > 0 ? 'text-rose-600' : 'text-emerald-600'}`}>
            {s.gap !== b.gap && plan.id !== 'A' ? `${wan(b.gap)} → ` : ''}{wan(s.gap)}
          </span>
        </div>
        <div className="flex justify-between">
          <span className="text-gray-500">可支撐</span>
          <span className="font-semibold">{s.runway_label}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-gray-500">綜合評分</span>
          <span className="font-semibold tabular-nums">{plan.score_total}</span>
        </div>
      </div>
      <p className={`mt-2 text-[11px] font-semibold ${plan.requires_purchase ? 'text-purple-700' : 'text-emerald-700'}`}>
        {deferred ? plan.deferred_reason : plan.requires_purchase ? '需評估購買新商品' : '不需購買任何商品'}
      </p>
    </button>
  );
}

function PlanDetail({ plan, analysis }) {
  const proj = plan.projection;
  return (
    <div className="mt-3 rounded-lg border border-gray-200 p-3">
      <div className="flex flex-wrap items-center gap-2 mb-2">
        <p className="font-semibold text-gray-800">方案 {plan.id}「{plan.name}」內容</p>
        {plan.insurance.map((i) => (
          <Badge key={i.product_id} tone="purple">{i.name} {money(i.amount)}{i.kind === 'ltc_monthly' ? '／月' : ''}・月繳 {money(i.monthly_premium)}</Badge>
        ))}
        {plan.investment_product && <Badge tone="green">{plan.investment_product.name}（RR{plan.investment_product.risk_level}）</Badge>}
        {!plan.insurance.length && !plan.investment_product && <Badge>不購買新商品</Badge>}
      </div>
      {plan.fit_warnings.map((w) => (
        <p key={w} className="text-xs text-amber-700 bg-amber-50 rounded px-2 py-1 mb-2 flex gap-1"><AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />{w}</p>
      ))}
      <div className="grid md:grid-cols-2 gap-3 text-xs">
        <div>
          <p className="font-semibold text-emerald-700 mb-1">主要優點</p>
          <ul className="space-y-1">{plan.pros.map((p) => <li key={p} className="flex gap-1"><CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0 mt-0.5" />{p}</li>)}</ul>
          {!plan.pros.length && <p className="text-gray-400">—</p>}
        </div>
        <div>
          <p className="font-semibold text-rose-600 mb-1">成本與取捨</p>
          <ul className="space-y-1">{plan.tradeoffs.map((p) => <li key={p} className="flex gap-1"><AlertTriangle className="w-3.5 h-3.5 text-rose-400 shrink-0 mt-0.5" />{p}</li>)}</ul>
          {!plan.tradeoffs.length && <p className="text-gray-400">—</p>}
        </div>
      </div>
      {(plan.investment_product || plan.allocation.savings > 0) && (
        <div className="mt-3">
          <p className="text-xs font-semibold text-gray-700 mb-1">長期資產情境試算（新增儲蓄與投資部分，非保證報酬）</p>
          <table className="w-full text-xs tabular-nums">
            <thead><tr className="text-gray-500"><th className="text-left font-normal">期間</th><th className="text-right font-normal">投入本金</th><th className="text-right font-normal">悲觀</th><th className="text-right font-normal">基準</th><th className="text-right font-normal">樂觀</th></tr></thead>
            <tbody>
              {proj.map((p) => (
                <tr key={p.years} className="border-t border-gray-100">
                  <td className="py-1">{p.years} 年後</td>
                  <td className="text-right">{money(p.principal)}</td>
                  <td className="text-right text-rose-600">{money(p.pessimistic)}</td>
                  <td className="text-right font-semibold">{money(p.base)}</td>
                  <td className="text-right text-emerald-700">{money(p.optimistic)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {plan.investment_product && (
            <p className="text-[11px] text-gray-500 mt-1">
              投資風險：若股市下跌 {plan.risk.market_drop_pct}%，第一年新增投資部位 {money(plan.risk.exposure_first_year)} 估計減少 {money(plan.risk.potential_loss)}。報酬率為 Demo 假設。
            </p>
          )}
        </div>
      )}
    </div>
  );
}

function ScoreTable({ analysis }) {
  return (
    <table className="w-full text-xs tabular-nums">
      <thead>
        <tr className="text-gray-500">
          <th className="text-left font-normal">構面（0–100）</th>
          {analysis.plans.map((p) => <th key={p.id} className="text-right font-normal">{p.id}</th>)}
        </tr>
      </thead>
      <tbody>
        {analysis.dimensions.map((d) => (
          <tr key={d.key} className="border-t border-gray-100">
            <td className="py-1">{d.label}</td>
            {analysis.plans.map((p) => <td key={p.id} className="text-right">{p.scores[d.key]}</td>)}
          </tr>
        ))}
        <tr className="border-t border-gray-200 font-semibold">
          <td className="py-1">綜合評分（中性權重）</td>
          {analysis.plans.map((p) => <td key={p.id} className="text-right">{p.score_total}</td>)}
        </tr>
      </tbody>
    </table>
  );
}

export default function PlanSection({ analysis, planId, setPlanId, scenario, emergencyMonths, setEmergencyMonths }) {
  const plan = analysis.plans.find((p) => p.id === planId) || analysis.plans[0];
  const opt = analysis.optimizer;
  return (
    <Section step="2" title="財務改善方案" subtitle="同時考慮保障、預備金、短期目標與長期投資，一次點擊切換方案">
      <Formula analysis={analysis} emergencyMonths={emergencyMonths} setEmergencyMonths={setEmergencyMonths} />
      <div className="flex flex-wrap gap-3 text-[11px] text-gray-500 mb-2">
        {['premium', 'savings', 'invest', 'free'].map((k) => (
          <span key={k} className="flex items-center gap-1"><span className={`w-2.5 h-2.5 rounded-sm ${COLORS[k].bar}`} />{COLORS[k].label}</span>
        ))}
        <span>（長條＝每月可分配預算 {money(analysis.budget.budget)}）</span>
      </div>
      <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-2">
        {analysis.plans.map((p) => (
          <PlanCard key={p.id} plan={p} active={p.id === plan.id} onSelect={() => setPlanId(p.id)} scenario={scenario} baseline={analysis.baseline} />
        ))}
      </div>
      <PlanDetail plan={plan} analysis={analysis} />
      <Details summary={`最佳化方式：評估 ${opt.evaluated.toLocaleString()} 個候選方案，${opt.feasible.toLocaleString()} 個通過硬性限制`}>
        <p className="text-xs text-gray-600 mb-1">{opt.method}</p>
        {opt.rejected.length > 0 && (
          <p className="text-xs text-gray-600 mb-2">排除原因：{opt.rejected.map((r) => `${r.label} ${r.count} 個`).join('、')}</p>
        )}
        <ScoreTable analysis={analysis} />
      </Details>
    </Section>
  );
}
