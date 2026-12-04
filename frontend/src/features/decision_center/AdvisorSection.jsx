import React from 'react';
import { AlertTriangle, BadgeCheck, Bot, FileText, Info, Loader2, ShieldCheck, Sparkles, XCircle } from 'lucide-react';
import { Badge, Details, Section } from './ui';

function Block({ title, icon: Icon, tone = 'text-gray-700', children }) {
  return (
    <div className="rounded-lg border border-gray-100 bg-gray-50/60 p-2.5">
      <p className={`text-xs font-semibold mb-1 flex items-center gap-1 ${tone}`}>
        {Icon && <Icon className="w-3.5 h-3.5" />} {title}
      </p>
      {children}
    </div>
  );
}

function List({ items, empty = '—' }) {
  if (!items?.length) return <p className="text-xs text-gray-400">{empty}</p>;
  return (
    <ul className="text-xs text-gray-700 space-y-1 list-disc ml-4">
      {items.map((t, i) => <li key={i}>{t}</li>)}
    </ul>
  );
}

function Verdict({ advice, analysis }) {
  const noBuy = !advice.purchase_needed;
  const positives = analysis.findings.filter((f) => ['no_purchase', 'protection_sufficient'].includes(f.code));
  return (
    <div className={`rounded-lg p-3 mb-3 border ${noBuy ? 'bg-emerald-50 border-emerald-200' : 'bg-purple-50 border-purple-200'}`}>
      <p className={`text-sm font-bold flex items-center gap-1 ${noBuy ? 'text-emerald-700' : 'text-purple-800'}`}>
        {noBuy ? <ShieldCheck className="w-4 h-4" /> : <BadgeCheck className="w-4 h-4" />}
        是否需要購買商品：{noBuy ? '目前不需要購買任何新商品' : '建議與專人進一步評估新商品'}
      </p>
      {positives.map((f) => <p key={f.code} className="text-xs text-emerald-700 mt-0.5">{f.text}</p>)}
    </div>
  );
}

export default function AdvisorSection({ analysis, result, aiState, onAskAI, llmConfigured, planId }) {
  const advice = result.advice;
  const isAI = result.source === 'llm';
  const recPlan = analysis.plans.find((p) => p.id === advice.recommended_plan);
  const removed = result.validation?.removed || [];
  const notes = result.validation?.notes || [];
  const button = (
    <button
      type="button"
      onClick={onAskAI}
      disabled={!llmConfigured || aiState.loading}
      title={llmConfigured ? '以 Amazon Bedrock 產生白話分析' : '後端未設定 BEDROCK_MODEL_ID，目前使用規則式分析'}
      className="text-xs flex items-center gap-1 bg-purple-600 text-white px-3 py-1.5 rounded-lg hover:bg-purple-700 disabled:opacity-40"
    >
      {aiState.loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
      {aiState.loading ? 'AI 分析中…' : isAI ? '重新產生 AI 分析' : '請 AI 解釋'}
    </button>
  );

  return (
    <Section step="4" title="AI 推薦理由" subtitle="數字由規則引擎計算，AI 只負責解釋，不可推翻限制" right={button}>
      <div className="flex flex-wrap items-center gap-2 mb-2">
        <Badge tone={isAI ? 'purple' : 'gray'} className="flex items-center gap-1">
          {isAI ? <Bot className="w-3 h-3 inline mr-0.5" /> : <Info className="w-3 h-3 inline mr-0.5" />}
          {result.label}{isAI && result.model ? `・${result.model}` : ''}
        </Badge>
        {isAI && result.validation?.passed && <Badge tone="green">已通過數字與引用驗證</Badge>}
        {aiState.stale && isAI && <Badge tone="amber">參數已變更，請重新產生</Badge>}
        {!llmConfigured && <span className="text-[11px] text-gray-400">未設定 Amazon Bedrock，顯示規則式分析</span>}
      </div>
      {(result.llm_error || aiState.error) && (
        <p className="text-[11px] text-amber-700 bg-amber-50 rounded px-2 py-1 mb-2">{aiState.error || result.llm_error}</p>
      )}
      {(removed.length > 0 || notes.length > 0) && (
        <Details summary={`AI 回覆驗證：移除 ${removed.length} 段不一致內容${notes.length ? `、${notes.length} 項提醒` : ''}`}>
          <ul className="text-[11px] text-gray-600 space-y-0.5">
            {notes.map((n) => <li key={n}>・{n}</li>)}
            {removed.map((r, i) => <li key={i}>・[{r.field}] {r.reason}：{r.text}</li>)}
          </ul>
        </Details>
      )}

      <Verdict advice={advice} analysis={analysis} />

      <p className="text-sm text-gray-800 leading-relaxed mb-3">{advice.summary}</p>
      {recPlan && planId !== recPlan.id && (
        <p className="text-xs text-gray-500 mb-2">您目前檢視方案 {planId}；以下說明針對系統建議的方案 {recPlan.id}「{recPlan.name}」。</p>
      )}

      <div className="grid md:grid-cols-2 gap-2">
        <Block title={`為什麼建議方案 ${advice.recommended_plan}${recPlan ? `「${recPlan.name}」` : ''}`} icon={BadgeCheck} tone="text-purple-800">
          <List items={advice.recommendation_reasons} />
        </Block>
        <Block title="解決了哪些財務風險" icon={ShieldCheck} tone="text-emerald-700">
          {advice.expected_improvements?.length ? (
            <ul className="text-xs space-y-1">
              {advice.expected_improvements.map((m) => (
                <li key={m.metric}>
                  <span className="text-gray-600">{m.label}：</span>
                  <span className="tabular-nums text-gray-400">{m.before}</span> → <span className="tabular-nums font-semibold text-gray-900">{m.after}</span>
                  {m.comment && <span className="block text-gray-500">{m.comment}</span>}
                </li>
              ))}
            </ul>
          ) : <p className="text-xs text-gray-400">—</p>}
        </Block>
        <Block title="為什麼不推薦其他選項" icon={XCircle} tone="text-gray-700">
          <ul className="text-xs space-y-1">
            {advice.rejected_options.map((o) => (
              <li key={o.id}><span className="font-semibold text-gray-800">{o.name}</span>：<span className="text-gray-600">{o.reason}</span></li>
            ))}
          </ul>
          {!advice.rejected_options.length && <p className="text-xs text-gray-400">—</p>}
        </Block>
        <Block title="可能的成本與風險" icon={AlertTriangle} tone="text-rose-600">
          <List items={advice.tradeoffs} />
        </Block>
        <Block title="主要財務風險" icon={AlertTriangle} tone="text-gray-700">
          <List items={advice.key_risks} empty="目前各情境皆無財務缺口" />
        </Block>
        <Block title="系統判斷（規則引擎）" icon={Info} tone="text-gray-700">
          <List items={analysis.findings.filter((f) => !['no_purchase', 'protection_sufficient'].includes(f.code)).map((f) => f.text)} />
        </Block>
        <Block title="後續行動" icon={ArrowIcon} tone="text-purple-800">
          <List items={advice.next_actions} />
        </Block>
        <Block title="尚未確認的資訊" icon={Info} tone="text-amber-700">
          <List items={advice.missing_information} empty="必要資料皆已提供" />
        </Block>
      </div>

      <Details summary={`資料來源與條款引用（${advice.evidence.length} 項）`}>
        <ul className="text-xs space-y-1.5">
          {advice.evidence.map((e) => (
            <li key={e.id} className="border-l-2 border-purple-200 pl-2">
              <p className="font-semibold text-gray-800 flex items-center gap-1"><FileText className="w-3 h-3" />{e.document}
                {e.clause && <span className="font-normal text-gray-500">・{e.clause}</span>}
                {e.page && <span className="font-normal text-gray-500">・第 {e.page} 頁</span>}
              </p>
              <p className="text-gray-600">「{e.excerpt}」</p>
              {e.reasoning && <p className="text-purple-700">判斷理由：{e.reasoning}</p>}
              {!e.page && !e.clause && <p className="text-gray-400">{e.note}</p>}
            </li>
          ))}
        </ul>
      </Details>
      <Details summary="分析假設">
        <List items={advice.assumptions} />
      </Details>
      <p className="text-[11px] text-gray-400 mt-3 leading-relaxed">{analysis.disclaimer}</p>
    </Section>
  );
}

function ArrowIcon(props) {
  return <Sparkles {...props} />;
}
