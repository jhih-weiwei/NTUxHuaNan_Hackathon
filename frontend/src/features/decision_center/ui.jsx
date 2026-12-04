import React from 'react';

// 金額一律由後端計算，前端只負責格式化
export const money = (n) => `NT$ ${Math.round(Number(n) || 0).toLocaleString('zh-TW')}`;
export const wan = (n) => {
  const v = Number(n) || 0;
  return Math.abs(v) >= 10000 ? `${(v / 10000).toLocaleString('zh-TW', { maximumFractionDigits: 1 })} 萬` : money(v);
};

// 色彩：保險＝紫、現金存款＝藍、投資＝綠、缺口＝紅、其他收入＝灰
export const COLORS = {
  insurance: { bar: 'bg-violet-500', text: 'text-violet-700', soft: 'bg-violet-50', label: '保險給付' },
  liquid: { bar: 'bg-sky-500', text: 'text-sky-700', soft: 'bg-sky-50', label: '可動用資產' },
  income: { bar: 'bg-slate-400', text: 'text-slate-600', soft: 'bg-slate-50', label: '其他收入' },
  invest: { bar: 'bg-emerald-500', text: 'text-emerald-700', soft: 'bg-emerald-50', label: '投資' },
  savings: { bar: 'bg-sky-500', text: 'text-sky-700', soft: 'bg-sky-50', label: '儲蓄' },
  premium: { bar: 'bg-violet-500', text: 'text-violet-700', soft: 'bg-violet-50', label: '保費' },
  gap: { bar: 'bg-rose-500', text: 'text-rose-600', soft: 'bg-rose-50', label: '財務缺口' },
  free: { bar: 'bg-gray-200', text: 'text-gray-500', soft: 'bg-gray-50', label: '未配置' },
};

export function Section({ step, title, subtitle, right, children, className = '' }) {
  return (
    <section className={`bg-white rounded-xl border border-gray-200 p-4 md:p-5 ${className}`}>
      <div className="flex flex-wrap items-start justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <span className="w-6 h-6 rounded-full bg-purple-600 text-white text-xs font-bold flex items-center justify-center shrink-0">
            {step}
          </span>
          <div>
            <h3 className="font-bold text-gray-900 leading-tight">{title}</h3>
            {subtitle && <p className="text-xs text-gray-500">{subtitle}</p>}
          </div>
        </div>
        {right}
      </div>
      {children}
    </section>
  );
}

export function Badge({ tone = 'gray', children, className = '' }) {
  const tones = {
    gray: 'bg-gray-100 text-gray-600',
    purple: 'bg-purple-100 text-purple-700',
    green: 'bg-emerald-100 text-emerald-700',
    red: 'bg-rose-100 text-rose-700',
    amber: 'bg-amber-100 text-amber-800',
    blue: 'bg-sky-100 text-sky-700',
  };
  return <span className={`inline-block text-[11px] px-2 py-0.5 rounded-full whitespace-nowrap ${tones[tone]} ${className}`}>{children}</span>;
}

export function Kpi({ label, value, hint, tone = 'text-gray-900' }) {
  return (
    <div className="min-w-0">
      <p className="text-[11px] text-gray-500 truncate">{label}</p>
      <p className={`text-sm md:text-[15px] font-bold tabular-nums whitespace-nowrap ${tone}`}>{value}</p>
      {hint && <p className="text-[11px] text-gray-400 truncate" title={hint}>{hint}</p>}
    </div>
  );
}

// 可支撐月數的顯示文字：每月仍有結餘時不顯示「可支撐」
export const runwayText = (r) => (r.runway_capped && r.monthly_net >= 0 ? '每月收支仍有結餘' : `可支撐 ${r.runway_label}`);

export function SourceBadge({ source }) {
  return source === 'llm'
    ? <Badge tone="purple">AI 產生（Amazon Bedrock）</Badge>
    : <Badge>規則式分析（非 AI）</Badge>;
}

const STATUS = {
  eligible: { tone: 'green', text: '符合條件' },
  pending: { tone: 'amber', text: '待確認' },
  not_applicable: { tone: 'gray', text: '不適用' },
};
export function StatusBadge({ status }) {
  const s = STATUS[status] || STATUS.not_applicable;
  return <Badge tone={s.tone}>{s.text}</Badge>;
}

export function Details({ summary, children, defaultOpen = false }) {
  return (
    <details className="group mt-2" open={defaultOpen}>
      <summary className="cursor-pointer text-xs text-purple-700 hover:text-purple-900 select-none list-none flex items-center gap-1">
        <span className="inline-block transition-transform group-open:rotate-90">›</span> {summary}
      </summary>
      <div className="mt-2">{children}</div>
    </details>
  );
}

export function Delta({ before, after, betterWhen = 'lower', format = money }) {
  const d = (Number(after) || 0) - (Number(before) || 0);
  if (!d) return <span className="text-xs text-gray-400">不變</span>;
  const good = betterWhen === 'lower' ? d < 0 : d > 0;
  const tone = betterWhen === 'neutral' ? 'text-gray-600' : good ? 'text-emerald-600' : 'text-rose-600';
  return <span className={`text-xs font-semibold tabular-nums ${tone}`}>{d > 0 ? '+' : '−'}{format(Math.abs(d))}</span>;
}
