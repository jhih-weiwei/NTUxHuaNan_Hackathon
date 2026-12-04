import React from 'react';
import { Accessibility, Briefcase, HeartPulse, RotateCcw, TrendingDown, Users } from 'lucide-react';
import { GapBar, GapLegend, RunwayMeter } from './charts';
import { Badge, Details, Kpi, Section, StatusBadge, money, runwayText, wan } from './ui';

export const SCENARIO_ICONS = {
  critical_illness: HeartPulse,
  unemployment: Briefcase,
  death: Users,
  long_term_care: Accessibility,
  market_crash: TrendingDown,
};

function CustomerSummary({ analysis }) {
  const c = analysis.customer;
  const s = analysis.summary;
  const rp = c.risk_profile;
  return (
    <div className="rounded-lg bg-gray-50 border border-gray-100 p-3 mb-3">
      <div className="flex flex-wrap items-center gap-2 mb-2">
        <span className="font-semibold text-gray-800">{c.display_name}</span>
        <Badge>{[c.age && `${c.age} 歲`, c.marital_status, c.children != null && `子女 ${c.children} 人`].filter(Boolean).join('・')}</Badge>
        <Badge tone={rp.confirmed ? 'purple' : 'amber'}>風險屬性：{rp.confirmed && rp.level ? rp.level : '未確認'}</Badge>
        {c.goals.map((g) => <Badge key={g.id} tone="blue">{g.label}</Badge>)}
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <Kpi label="每月收入" value={money(s.monthly_income)} />
        <Kpi label="必要支出＋保費＋負債" value={money(s.monthly_fixed_outflow)} hint={`既有保費 ${money(s.existing_premiums_monthly)}`} />
        <Kpi label="每月可分配預算" value={money(s.monthly_budget)} tone="text-purple-700" />
        <Kpi label="存款總額" value={money(s.deposits_total)} hint={s.earmarked_total ? `其中 ${money(s.earmarked_total)} 已指定用途` : ''} tone="text-sky-700" />
        <Kpi label="投資市值" value={money(s.investments_market_value)} tone="text-emerald-700" />
        <Kpi label="可評估的存量資金" value={money(s.capital)} hint={`已先保留 ${analysis.emergency_months} 個月預備金`} />
      </div>
    </div>
  );
}

function ScenarioCards({ analysis, scenario, setScenario, plan }) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2 mb-3">
      {analysis.scenario_order.map((sid) => {
        const def = analysis.scenario_defs[sid];
        const r = analysis.baseline[sid];
        const after = plan?.stress?.[sid];
        const Icon = SCENARIO_ICONS[sid];
        const active = sid === scenario;
        return (
          <button
            key={sid}
            type="button"
            aria-pressed={active}
            onClick={() => setScenario(sid)}
            className={`text-left rounded-lg border p-2.5 transition-colors ${
              active ? 'border-purple-600 bg-purple-50 ring-1 ring-purple-600' : 'border-gray-200 hover:border-purple-300 bg-white'
            }`}
          >
            <div className="flex items-center gap-1.5 mb-1">
              <Icon className={`w-4 h-4 ${active ? 'text-purple-700' : 'text-gray-500'}`} />
              <span className="text-sm font-semibold text-gray-800">{def.label}</span>
            </div>
            {r.gap > 0 ? (
              <p className="text-sm font-bold text-rose-600 tabular-nums">缺口 {wan(r.gap)}</p>
            ) : (
              <p className="text-sm font-bold text-emerald-600">無缺口</p>
            )}
            <p className="text-[11px] text-gray-500">{runwayText(r)}</p>
            {after && plan.id !== 'A' && after.gap !== r.gap && (
              <p className="text-[11px] text-purple-700 mt-0.5">方案 {plan.id} 後：{after.gap > 0 ? wan(after.gap) : '無缺口'}</p>
            )}
          </button>
        );
      })}
    </div>
  );
}

function ParamControl({ spec, value, onChange }) {
  if (spec.type === 'bool') {
    return (
      <label className="flex items-start gap-2 text-sm py-1 cursor-pointer">
        <input type="checkbox" className="mt-1 accent-purple-600" checked={!!value} onChange={(e) => onChange(e.target.checked)} />
        <span>
          <span className="text-gray-700">{spec.label}</span>
          {spec.help && <span className="block text-[11px] text-gray-400">{spec.help}</span>}
        </span>
      </label>
    );
  }
  const display = spec.unit === '元' ? money(value) : `${Number(value).toLocaleString('zh-TW')} ${spec.unit}`;
  return (
    <div className="py-1">
      <div className="flex justify-between text-xs">
        <span className="text-gray-600">{spec.label}</span>
        <span className="font-semibold tabular-nums text-gray-900">{display}</span>
      </div>
      <input
        type="range"
        className="w-full accent-purple-600"
        min={spec.min}
        max={spec.max}
        step={spec.step}
        value={value}
        aria-label={spec.label}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      {spec.help && <p className="text-[11px] text-gray-400 -mt-0.5">{spec.help}</p>}
    </div>
  );
}

export function ParamsPanel({ analysis, scenario, overrides, setParam, resetParams }) {
  const def = analysis.scenario_defs[scenario];
  const current = { ...analysis.params[scenario], ...(overrides[scenario] || {}) };
  const changed = overrides[scenario] && Object.keys(overrides[scenario]).length > 0;
  return (
    <div className="rounded-lg border border-gray-200 p-3">
      <div className="flex justify-between items-center mb-1">
        <p className="text-sm font-semibold text-gray-800">調整情境參數</p>
        {changed && (
          <button type="button" onClick={() => resetParams(scenario)} className="text-xs text-purple-700 flex items-center gap-1 hover:text-purple-900">
            <RotateCcw className="w-3 h-3" /> 還原預設
          </button>
        )}
      </div>
      <p className="text-[11px] text-gray-500 mb-1">{def.short}</p>
      {def.params.map((spec) => (
        <ParamControl key={spec.key} spec={spec} value={current[spec.key]} onChange={(v) => setParam(scenario, spec.key, v)} />
      ))}
    </div>
  );
}

export function BenefitList({ items }) {
  if (!items.length) return <p className="text-xs text-gray-400">此情境沒有相關的保險給付來源</p>;
  return (
    <ul className="divide-y divide-gray-100 text-xs">
      {items.map((b, i) => (
        <li key={i} className="py-1.5 flex justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 flex-wrap">
              <StatusBadge status={b.status} />
              <span className="text-gray-800">{b.label}</span>
              {b.source === 'plan' && <Badge tone="purple">方案新增</Badge>}
            </div>
            <p className="text-gray-500 mt-0.5">{b.reason}{b.status === 'eligible' && `（約第 ${b.month} 個月入帳${b.monthly_months ? `，按月給付` : ''}）`}</p>
          </div>
          {b.amount > 0 && (
            <span className={`shrink-0 tabular-nums font-semibold ${b.status === 'eligible' ? 'text-violet-700' : 'text-gray-400'}`}>
              {b.status === 'pending' ? '最高 ' : ''}{money(b.amount)}{b.monthly_months ? '／月' : ''}
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

export function LiquidList({ liquid }) {
  return (
    <ul className="divide-y divide-gray-100 text-xs">
      {liquid.items.map((it, i) => (
        <li key={i} className="py-1.5 flex justify-between gap-3">
          <div className="min-w-0">
            <span className={it.counted ? 'text-gray-800' : 'text-gray-400 line-through'}>{it.label}</span>
            <p className="text-gray-500">{it.note}</p>
          </div>
          <span className={`shrink-0 tabular-nums font-semibold ${it.counted ? 'text-sky-700' : 'text-gray-400'}`}>{money(it.amount)}</span>
        </li>
      ))}
    </ul>
  );
}

export default function RiskSection({ analysis, scenario, setScenario, plan, overrides, setParam, resetParams }) {
  const r = analysis.baseline[scenario];
  const def = analysis.scenario_defs[scenario];
  return (
    <Section step="1" title="目前的財務風險" subtitle="如果明天真的發生意外，家庭還能維持多久的正常生活？">
      <CustomerSummary analysis={analysis} />
      <ScenarioCards analysis={analysis} scenario={scenario} setScenario={setScenario} plan={plan} />
      <div className="grid md:grid-cols-5 gap-3">
        <div className="md:col-span-3">
          <div className="flex items-end justify-between mb-2">
            <div>
              <p className="text-xs text-gray-500">{def.label}・{r.duration_months} 個月期間</p>
              <p className="text-xs text-gray-500">財務缺口</p>
              <p className={`text-3xl font-extrabold tabular-nums ${r.gap > 0 ? 'text-rose-600' : 'text-emerald-600'}`}>{money(r.gap)}</p>
            </div>
            <div className="text-right">
              <p className="text-xs text-gray-500">家庭資金可支撐</p>
              <p className={`text-3xl font-extrabold ${r.gap > 0 ? 'text-rose-600' : 'text-emerald-600'}`}>{r.runway_label}</p>
              <p className="text-[11px] text-gray-400">假設收入未恢復</p>
            </div>
          </div>
          <GapBar result={r} />
          <GapLegend result={r} />
          <div className="mt-2"><RunwayMeter result={r} /></div>
          <div className="mt-2 rounded-md bg-purple-50 border border-purple-100 p-2.5 text-sm text-gray-700">
            <Badge tone="purple" className="mr-1">規則式白話說明</Badge>
            {r.narrative}
          </div>
          {r.policy_loan_hint && (
            <p className="text-[11px] text-gray-500 mt-1">
              既有「資金建議」功能參考：{r.policy_loan_hint.recommendation}（保單借款額度 {money(r.policy_loan_hint.total_loan_capacity)}，屬借款，不計入缺口）
            </p>
          )}
          <Details summary={`保險給付明細（符合條件 ${money(r.insurance.eligible_total)}・待確認 ${money(r.insurance.pending_total)}）`}>
            <BenefitList items={r.insurance.items} />
          </Details>
          <Details summary={`可動用資產明細（${money(r.liquid.total)}）`}>
            <LiquidList liquid={r.liquid} />
          </Details>
          <Details summary={`需求組成（${money(r.needs.total)}，收入損失 ${money(r.income_loss)} 僅供參考，不重複計入）`}>
            <ul className="text-xs divide-y divide-gray-100">
              {r.needs.breakdown.map((n) => (
                <li key={n.label} className="py-1 flex justify-between"><span>{n.label}</span><span className="tabular-nums">{money(n.amount)}</span></li>
              ))}
              <li className="py-1 flex justify-between text-gray-500"><span>情境期間其他收入</span><span className="tabular-nums">{money(r.other_income)}</span></li>
            </ul>
          </Details>
        </div>
        <div className="md:col-span-2">
          <ParamsPanel analysis={analysis} scenario={scenario} overrides={overrides} setParam={setParam} resetParams={resetParams} />
        </div>
      </div>
    </Section>
  );
}
