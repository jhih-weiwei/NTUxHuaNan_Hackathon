import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import axios from 'axios';
import { AlertTriangle, ArrowRight, Loader2, Maximize2, Minimize2, RefreshCw } from 'lucide-react';
import RiskSection, { SCENARIO_ICONS } from './RiskSection';
import PlanSection from './PlanSection';
import CompareSection from './CompareSection';
import AdvisorSection from './AdvisorSection';
import { Badge, SourceBadge, money, runwayText, wan } from './ui';

// AI 財務決策中心：人生風險壓力測試 × 保障與資產配置最佳化 × 可信賴 AI 顧問
// 所有金額由後端規則引擎計算；切換情境與方案在前端即時完成，調整參數時重新計算。

function errorText(e) {
  const d = e.response?.data?.detail;
  if (Array.isArray(d)) return d.map((x) => x.msg || JSON.stringify(x)).join('；');
  return d || e.message || '無法連線到後端，請確認後端是否已啟動';
}

function SummaryStrip({ analysis, scenario, plan, advice, source }) {
  const def = analysis.scenario_defs[scenario];
  const b = analysis.baseline[scenario];
  const a = plan.stress[scenario];
  const Icon = SCENARIO_ICONS[scenario];
  const al = plan.allocation;
  const reasons = (advice.recommendation_reasons || []).slice(1, 3);
  const tiles = [
    {
      title: '原本面臨的風險',
      body: (
        <>
          <p className="text-xs text-gray-500 flex items-center gap-1"><Icon className="w-3.5 h-3.5" />{def.label}・{b.duration_months} 個月</p>
          <p className={`text-2xl font-extrabold tabular-nums ${b.gap > 0 ? 'text-rose-600' : 'text-emerald-600'}`}>
            {b.gap > 0 ? `缺口 ${wan(b.gap)}` : '無缺口'}
          </p>
          <p className="text-xs text-gray-600">資金{runwayText(b)}</p>
        </>
      ),
    },
    {
      title: '整合改善方案',
      body: (
        <>
          <p className="text-xs text-gray-500 flex items-center gap-1">方案 {plan.id} {plan.recommended && <Badge tone="purple">系統建議</Badge>}</p>
          <p className="text-2xl font-extrabold text-purple-800">{plan.name}</p>
          <p className="text-xs text-gray-600 tabular-nums">
            保費 +{money(al.new_premium)}・儲蓄 {money(al.savings)}・投資 {money(al.invest_monthly)}／月
            {plan.capital.invest_lump > 0 && `・單筆 ${wan(plan.capital.invest_lump)}`}
          </p>
        </>
      ),
    },
    {
      title: '調整後的風險變化',
      body: (
        <>
          <p className="text-xs text-gray-500">{def.label}缺口</p>
          <p className="text-2xl font-extrabold tabular-nums">
            {plan.id !== 'A' && a.gap !== b.gap && <span className="text-gray-300 line-through text-lg mr-1">{wan(b.gap)}</span>}
            <span className={a.gap > 0 ? 'text-rose-600' : 'text-emerald-600'}>{a.gap > 0 ? wan(a.gap) : '補足'}</span>
          </p>
          <p className="text-xs text-gray-600">可支撐 {b.runway_label} <ArrowRight className="w-3 h-3 inline" /> <b>{a.runway_label}</b></p>
        </>
      ),
    },
    {
      title: 'AI 為什麼這樣建議',
      body: (
        <>
          <p className="text-xs text-gray-500 flex flex-wrap items-center gap-1">
            <SourceBadge source={source} />
            建議評估方案 {advice.recommended_plan}・{advice.purchase_needed ? '需專人評估新商品' : '不需購買新商品'}
          </p>
          <ul className="text-xs text-gray-700 mt-0.5 space-y-0.5">
            {(reasons.length ? reasons : [advice.summary]).map((r) => <li key={r} className="line-clamp-2">・{r}</li>)}
          </ul>
        </>
      ),
    },
  ];
  return (
    <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-2 mb-3">
      {tiles.map((t, i) => (
        <div key={t.title} className="bg-white rounded-xl border border-gray-200 p-3">
          <p className="text-[11px] font-semibold text-purple-700 mb-1">
            <span className="inline-flex w-4 h-4 rounded-full bg-purple-600 text-white text-[10px] items-center justify-center mr-1">{i + 1}</span>
            {t.title}
          </p>
          {t.body}
        </div>
      ))}
    </div>
  );
}

function DecisionCenter({ apiUrl, policies }) {
  const [analysis, setAnalysis] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [scenario, setScenario] = useState('critical_illness');
  const [planId, setPlanId] = useState(null);
  const [userPicked, setUserPicked] = useState(false);
  const [overrides, setOverrides] = useState({});
  const [emergencyMonths, setEmergencyMonths] = useState(6);
  const [present, setPresent] = useState(false);
  const [ai, setAi] = useState({ result: null, key: null, loading: false, error: null });
  const seq = useRef(0);
  const firstLoad = useRef(true);

  // App 每次重繪都會產生新的 policies 陣列，改用內容判斷是否需要重新計算
  const policiesKey = JSON.stringify(policies || []);
  const body = useMemo(
    () => ({
      policies: JSON.parse(policiesKey),
      scenario_params: overrides,
      emergency_months: emergencyMonths,
      selected_scenario: scenario,
    }),
    [policiesKey, overrides, emergencyMonths, scenario]
  );
  const bodyKey = JSON.stringify(body);

  const load = useCallback(async () => {
    const id = ++seq.current;
    setLoading(true);
    try {
      const { data } = await axios.post(`${apiUrl}/api/features/decision_center/analyze`, body);
      if (id !== seq.current) return; // 只採用最新一次的結果
      setAnalysis(data);
      setError(null);
    } catch (e) {
      if (id === seq.current) setError(errorText(e));
    } finally {
      if (id === seq.current) setLoading(false);
    }
  }, [apiUrl, body]);

  useEffect(() => {
    const t = setTimeout(load, firstLoad.current ? 0 : 250); // 拖曳滑桿時稍候再算
    firstLoad.current = false;
    return () => clearTimeout(t);
  }, [load]);

  useEffect(() => {
    if (!analysis || analysis.status !== 'ok') return;
    if (!userPicked || !analysis.plans.some((p) => p.id === planId)) setPlanId(analysis.recommended_plan);
  }, [analysis, userPicked, planId]);

  useEffect(() => {
    if (!present) return undefined;
    const onKey = (e) => e.key === 'Escape' && setPresent(false);
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener('keydown', onKey);
    };
  }, [present]);

  const setParam = (sid, key, value) =>
    setOverrides((o) => ({ ...o, [sid]: { ...(o[sid] || {}), [key]: value } }));
  const resetParams = (sid) =>
    setOverrides((o) => {
      const next = { ...o };
      delete next[sid];
      return next;
    });
  const pickPlan = (id) => {
    setPlanId(id);
    setUserPicked(true);
  };
  const resetAll = () => {
    setOverrides({});
    setEmergencyMonths(6);
    setScenario('critical_illness');
    setUserPicked(false);
    setAi({ result: null, key: null, loading: false, error: null });
  };

  const askAI = async () => {
    const key = bodyKey;
    setAi((s) => ({ ...s, loading: true, error: null }));
    try {
      const { data } = await axios.post(`${apiUrl}/api/features/decision_center/advice`, body);
      setAi({ result: data, key, loading: false, error: null });
    } catch (e) {
      setAi((s) => ({ ...s, loading: false, error: `AI 分析失敗：${errorText(e)}（下方為規則式分析）` }));
    }
  };

  if (!analysis) {
    return (
      <div className="text-center py-16 text-gray-500">
        {error ? (
          <div>
            <AlertTriangle className="w-8 h-8 mx-auto text-amber-500 mb-2" />
            <p className="text-sm mb-3">{error}</p>
            <button type="button" onClick={load} className="text-sm bg-purple-600 text-white px-4 py-2 rounded-lg">重試</button>
          </div>
        ) : (
          <p className="flex items-center justify-center gap-2 text-sm"><Loader2 className="w-4 h-4 animate-spin" />正在載入示範客戶並計算…</p>
        )}
      </div>
    );
  }

  const header = (
    <div className="flex flex-wrap items-start justify-between gap-3 mb-3">
      <div>
        <h2 className="text-2xl font-bold text-gray-900">AI 財務決策中心 <span className="text-sm font-normal text-gray-400">AI Financial Decision Center</span></h2>
        <p className="text-sm text-gray-500 italic">Other platforms tell you what to buy. We help you understand what you need.</p>
        <div className="flex flex-wrap gap-1.5 mt-1">
          <Badge tone="amber">Demo Data・虛構資料與商品，非華南銀行正式在售商品</Badge>
          <Badge>保單：{analysis.sources.policies}</Badge>
        </div>
      </div>
      <div className="flex items-center gap-2">
        {loading && <span className="text-xs text-gray-400 flex items-center gap-1"><Loader2 className="w-3 h-3 animate-spin" />重新計算中</span>}
        <button type="button" onClick={resetAll} className="text-xs flex items-center gap-1 border border-gray-300 text-gray-600 px-3 py-1.5 rounded-lg hover:bg-gray-50">
          <RefreshCw className="w-3.5 h-3.5" /> 重設 Demo
        </button>
        <button type="button" onClick={() => setPresent((p) => !p)} className="text-xs flex items-center gap-1 bg-gray-900 text-white px-3 py-1.5 rounded-lg hover:bg-gray-700">
          {present ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
          {present ? '離開簡報模式' : '簡報模式'}
        </button>
      </div>
    </div>
  );

  if (analysis.status !== 'ok') {
    return (
      <div>
        {header}
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
          <p className="font-semibold text-amber-800 mb-2">現有資料不足，暫時無法產生可靠的推薦</p>
          <ul className="text-sm text-amber-800 list-disc ml-5">
            {analysis.missing_information.map((m) => <li key={m.field}>{m.message}{m.impact && `：${m.impact}`}</li>)}
          </ul>
          <p className="text-xs text-amber-700 mt-2">這是正常的分析結果：資料不足時，系統不會推薦任何商品。</p>
        </div>
      </div>
    );
  }

  const plan = analysis.plans.find((p) => p.id === planId) || analysis.plans.find((p) => p.recommended);
  const aiFresh = ai.result && ai.key === bodyKey;
  const advisorResult = aiFresh ? ai.result : analysis.advice;
  const advice = advisorResult.advice;

  const sections = {
    s1: <RiskSection analysis={analysis} scenario={scenario} setScenario={setScenario} plan={plan}
      overrides={overrides} setParam={setParam} resetParams={resetParams} />,
    s2: <PlanSection analysis={analysis} planId={plan.id} setPlanId={pickPlan} scenario={scenario}
      emergencyMonths={emergencyMonths} setEmergencyMonths={setEmergencyMonths} />,
    s3: <CompareSection analysis={analysis} plan={plan} scenario={scenario} />,
    s4: <AdvisorSection analysis={analysis} result={advisorResult} onAskAI={askAI} planId={plan.id}
      llmConfigured={analysis.llm_configured}
      aiState={{ loading: ai.loading, error: ai.error, stale: !!ai.result && !aiFresh }} />,
  };

  const content = (
    <>
      {header}
      {error && <p className="text-xs text-rose-600 bg-rose-50 rounded px-2 py-1 mb-2">重新計算失敗：{error}（目前顯示上一次結果）</p>}
      {analysis.warnings.length > 0 && (
        <p className="text-xs text-amber-700 bg-amber-50 rounded px-2 py-1 mb-2">{analysis.warnings.join('；')}</p>
      )}
      <SummaryStrip analysis={analysis} scenario={scenario} plan={plan} advice={advice} source={advisorResult.source} />
      {present ? (
        <div className="grid xl:grid-cols-2 gap-3 items-start">
          <div className="space-y-3">{sections.s1}{sections.s2}</div>
          <div className="space-y-3">{sections.s3}{sections.s4}</div>
        </div>
      ) : (
        <div className="space-y-3">{sections.s1}{sections.s2}{sections.s3}{sections.s4}</div>
      )}
    </>
  );

  if (present) {
    return (
      <div className="fixed inset-0 z-50 overflow-auto bg-slate-100" role="dialog" aria-label="AI 財務決策中心簡報模式">
        <div className="max-w-[1680px] mx-auto p-4">{content}</div>
      </div>
    );
  }
  return <div className="text-left">{content}</div>;
}

export default { id: 'decision_center', title: 'AI 財務決策中心', component: DecisionCenter };
