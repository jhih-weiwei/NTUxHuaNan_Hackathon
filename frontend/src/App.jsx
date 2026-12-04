import React, { useRef, useState } from 'react';
import { FileText, DollarSign, AlertCircle, TrendingUp, Download, Trash2 } from 'lucide-react';
import axios from 'axios';
import PolicyForm, { BENEFIT_LABELS, EVENT_LABELS } from './PolicyForm';
import ExpenseStep from './ExpenseStep';
import features from './features';

// 開發時連本機後端；正式部署時前端由後端一併提供，使用同網域
const API_URL = import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? 'http://localhost:8000' : '');
const money = (n) => `NT$ ${Math.round(Number(n)).toLocaleString()}`;

function limitText(c) {
  const p = [];
  if (c.daily_amount) p.push(`每日 ${c.daily_amount.toLocaleString()}`);
  if (c.lump_sum) p.push(`一次 ${c.lump_sum.toLocaleString()}`);
  if (c.max_per_day) p.push(`每日上限 ${c.max_per_day.toLocaleString()}`);
  if (c.max_per_visit) p.push(`每次上限 ${c.max_per_visit.toLocaleString()}`);
  if (c.max_total) p.push(`總上限 ${c.max_total.toLocaleString()}`);
  return p.join('／');
}

const STEPS = ['我的保單', '事故與花費', '理賠分析', '資金建議'];

// 後端驗證錯誤的 detail 可能是字串，也可能是物件陣列
function errorText(e) {
  const d = e.response?.data?.detail;
  if (Array.isArray(d)) return d.map((x) => x.msg || JSON.stringify(x)).join('；');
  return d || e.message || '發生錯誤，請確認後端是否已啟動';
}

function App() {
  const [tab, setTab] = useState('main');
  const [step, setStep] = useState(1);
  const [policies, setPolicies] = useState([]); // [{policy, origin}]
  const [customer, setCustomer] = useState({});
  const [warnings, setWarnings] = useState([]);
  const [showForm, setShowForm] = useState(false);
  const [incident, setIncident] = useState('');
  const [expenses, setExpenses] = useState([]);
  const [result, setResult] = useState(null);
  const [funding, setFunding] = useState(null);
  const [needAmount, setNeedAmount] = useState(30000);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const seq = useRef(0);

  const plain = policies.map((x) => x.policy);

  const run = async (fn) => {
    setLoading(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setLoading(false);
    }
  };

  const addPolicy = (policy, origin, warns = []) => {
    seq.current += 1;
    const withId = { ...policy, policy_id: `${origin}-${seq.current}` };
    setPolicies((ps) => [...ps, { policy: withId, origin }]);
    setWarnings((w) => [...w, ...warns.map((m) => `${withId.policy_type}：${m}`)]);
  };

  const loadBankData = () =>
    run(async () => {
      const { data } = await axios.get(`${API_URL}/api/demo/policies`);
      setCustomer(data.customer);
      setPolicies(data.policies.map((p) => ({ policy: p, origin: '銀行帶入' })));
      setWarnings([]);
    });

  const handleUploadPdf = (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    run(async () => {
      const form = new FormData();
      form.append('file', file);
      const { data } = await axios.post(`${API_URL}/api/policy/upload`, form);
      addPolicy(data.policy, 'PDF', data.warnings);
    });
  };

  const handleLoadBankExpenses = () =>
    run(async () => {
      const { data } = await axios.get(`${API_URL}/api/demo/transactions`, { params: { medical_only: true } });
      setCustomer((c) => (c.name ? c : data.customer));
      setExpenses((prev) => {
        const have = new Set(prev.map((r) => r.id));
        const added = data.transactions
          .filter((t) => !have.has(t.id))
          .map((t) => {
            const row = { date: t.date, merchant: t.merchant, description: t.description, amount: String(t.amount) };
            return { id: t.id, ...row, include: true, source: 'bank', orig: row };
          });
        return [...prev, ...added];
      });
    });

  const handleAnalyze = () =>
    run(async () => {
      const rows = expenses.filter((r) => r.include);
      if (rows.length === 0) throw new Error('請至少勾選一筆要分析的花費');
      for (const r of rows) {
        const name = r.merchant || r.description || r.id;
        if (!r.date) throw new Error(`「${name}」缺少日期`);
        if (!(Number(r.amount) > 0)) throw new Error(`「${name}」的金額必須大於 0`);
        if (!r.merchant.trim() && !r.description.trim()) throw new Error('每一筆花費至少要填醫院／店家或項目說明');
      }
      const { data } = await axios.post(`${API_URL}/api/transactions/analyze`, {
        transactions: rows.map((r) => ({
          id: r.id,
          date: r.date,
          merchant: r.merchant.trim(),
          amount: Number(r.amount),
          description: r.description.trim(),
        })),
        policies: plain,
        incident,
      });
      setResult(data);
      setStep(3);
    });

  const handleDownloadForm = (claim) =>
    run(async () => {
      const policy = plain.find((p) => p.policy_id === claim.policy_id) || {};
      const { data } = await axios.post(
        `${API_URL}/api/claims/form`,
        { claim, policy, applicant: customer },
        { responseType: 'text', transformResponse: (r) => r }
      );
      const url = URL.createObjectURL(new Blob([data], { type: 'text/html;charset=utf-8' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = `理賠申請書草稿_${claim.claim_id}.html`;
      a.click();
      URL.revokeObjectURL(url);
    });

  const handleFunding = () =>
    run(async () => {
      const { data } = await axios.post(`${API_URL}/api/advice/funding`, {
        need_amount: needAmount,
        policies: plain,
      });
      setFunding(data);
    });

  const reset = () => {
    setStep(1);
    setPolicies([]);
    setWarnings([]);
    setIncident('');
    setExpenses([]);
    setResult(null);
    setFunding(null);
    setError(null);
    setShowForm(false);
  };

  return (
    <div className="min-h-screen py-8 px-4">
      <div className="max-w-4xl mx-auto">
        <div className="text-center mb-8">
          <h1 className="text-4xl font-bold text-white mb-2">🔍 漏賠雷達</h1>
          <p className="text-white opacity-90">整合您名下所有保單，找出沒領到的理賠</p>
        </div>

        {features.length > 0 && (
          <div className="flex flex-wrap justify-center gap-2 mb-6">
            {[{ id: 'main', title: '漏賠雷達' }, ...features].map((f) => (
              <button
                key={f.id}
                onClick={() => setTab(f.id)}
                className={`px-4 py-1 rounded-full text-sm ${
                  tab === f.id ? 'bg-white text-purple-700 font-semibold' : 'bg-purple-500 text-white'
                }`}
              >
                {f.title}
              </button>
            ))}
          </div>
        )}

        {tab !== 'main' && (
          <div className="bg-white rounded-lg shadow-xl p-8">
            {(() => {
              const F = features.find((f) => f.id === tab);
              return F ? <F.component apiUrl={API_URL} policies={plain} customer={customer} /> : null;
            })()}
          </div>
        )}

        {tab === 'main' && (
          <>
        <div className="flex justify-center mb-8">
          <div className="flex items-center space-x-3">
            {STEPS.map((label, i) => {
              const num = i + 1;
              return (
                <div key={label} className="flex items-center">
                  <div className="flex flex-col items-center">
                    <div className={`w-8 h-8 rounded-full flex items-center justify-center ${
                      step >= num ? 'bg-green-500 text-white' : 'bg-white text-gray-400'
                    }`}>{step > num ? '✓' : num}</div>
                    <span className="text-xs text-white mt-1">{label}</span>
                  </div>
                  {num < STEPS.length && <div className={`w-16 h-1 mx-2 mb-4 ${step > num ? 'bg-green-500' : 'bg-white'}`} />}
                </div>
              );
            })}
          </div>
        </div>

        <div className="bg-white rounded-lg shadow-xl p-8">
          {error && (
            <div className="bg-red-50 border border-red-300 text-red-700 rounded-lg p-3 mb-4 text-sm">{error}</div>
          )}

          {/* Step 1: 我的保單 */}
          {step === 1 && (
            <div>
              <FileText className="w-14 h-14 mx-auto mb-3 text-purple-600" />
              <h2 className="text-2xl font-bold mb-2 text-center">我的保單</h2>
              <p className="text-gray-600 mb-5 text-center text-sm">
                可從銀行帶入、手動輸入，或上傳保單 PDF（需可選取文字）。競賽規定僅限模擬資料，請勿上傳真實保單
              </p>

              <div className="flex flex-wrap justify-center gap-3 mb-6">
                <button onClick={loadBankData} disabled={loading}
                  className="bg-purple-600 text-white px-5 py-2 rounded-lg hover:bg-purple-700 disabled:opacity-50">
                  從銀行帶入保單（示範）
                </button>
                <button onClick={() => setShowForm(true)} disabled={loading || showForm}
                  className="bg-white border border-purple-600 text-purple-700 px-5 py-2 rounded-lg hover:bg-purple-50 disabled:opacity-50">
                  手動新增
                </button>
                <label className={`cursor-pointer bg-white border border-purple-600 text-purple-700 px-5 py-2 rounded-lg hover:bg-purple-50 ${loading ? 'opacity-50 pointer-events-none' : ''}`}>
                  上傳 PDF
                  <input type="file" accept="application/pdf,.pdf" className="hidden" onChange={handleUploadPdf} />
                </label>
              </div>

              {showForm && (
                <PolicyForm
                  apiUrl={API_URL}
                  onCancel={() => setShowForm(false)}
                  onAdd={(p, w) => { addPolicy(p, '手動', w); setShowForm(false); }}
                />
              )}

              {warnings.length > 0 && (
                <div className="bg-yellow-50 border border-yellow-300 text-yellow-800 rounded-lg p-3 mb-4 text-sm">
                  <p className="font-semibold">請核對：</p>
                  <ul className="list-disc ml-5">{warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
                </div>
              )}

              <div className="space-y-3 mb-6">
                {policies.map(({ policy: p, origin }) => (
                  <div key={p.policy_id} className="border border-gray-200 rounded-lg p-4">
                    <div className="flex justify-between items-start">
                      <div>
                        <p className="font-semibold">{p.policy_type}
                          <span className="ml-2 text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded">{origin}</span>
                        </p>
                        <p className="text-sm text-gray-600">{p.insurance_company}　{p.policy_number}</p>
                      </div>
                      <button title="移除" className="text-gray-400 hover:text-red-600"
                        onClick={() => setPolicies((ps) => ps.filter((x) => x.policy.policy_id !== p.policy_id))}>
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                    <div className="flex flex-wrap gap-2 mt-2">
                      {p.coverage_items.map((c) => (
                        <span key={c.name} className="bg-purple-100 text-purple-700 px-3 py-1 rounded-full text-xs">
                          {c.name}｜{EVENT_LABELS[c.event_type] || '未分類'}・{BENEFIT_LABELS[c.benefit_type]}｜{limitText(c)}
                        </span>
                      ))}
                      {p.cash_value && (
                        <span className="bg-blue-100 text-blue-700 px-3 py-1 rounded-full text-xs">解約金 {money(p.cash_value)}</span>
                      )}
                    </div>
                  </div>
                ))}
                {policies.length === 0 && <p className="text-center text-gray-400 text-sm">尚未加入任何保單</p>}
              </div>

              <div className="text-center">
                <button onClick={() => setStep(2)} disabled={loading || policies.length === 0}
                  className="bg-green-600 text-white px-8 py-3 rounded-lg hover:bg-green-700 disabled:opacity-50">
                  {`下一步：填寫事故與花費（${policies.length} 張保單）`}
                </button>
              </div>
            </div>
          )}

          {/* Step 2: 事故與花費 */}
          {step === 2 && (
            <ExpenseStep
              incident={incident}
              setIncident={setIncident}
              expenses={expenses}
              setExpenses={setExpenses}
              onLoadBank={handleLoadBankExpenses}
              onBack={() => setStep(1)}
              onAnalyze={handleAnalyze}
              loading={loading}
            />
          )}

          {/* Step 3: 理賠分析 */}
          {step === 3 && result && (
            <div>
              <AlertCircle className="w-14 h-14 mx-auto mb-3 text-orange-500" />
              <h2 className="text-2xl font-bold mb-2 text-center">發現 {result.claims.length} 項可申請理賠</h2>
              <p className="text-center text-gray-600 mb-1">
                預估理賠合計：<span className="text-2xl font-bold text-green-600">{money(result.estimated_total)}</span>
              </p>
              <p className="text-center text-xs text-gray-500 mb-6">
                判斷方式：{result.source === 'llm' ? 'AI 解讀保單條款' : '規則比對（LLM 未啟用或呼叫失敗）'}
                {result.llm_error && `　LLM 錯誤：${result.llm_error}`}
              </p>

              <div className="space-y-4 mb-6">
                {result.claims.map((c) => (
                  <div key={c.claim_id} className="border border-gray-200 rounded-lg p-4">
                    <div className="flex justify-between items-start mb-2">
                      <div className="pr-4">
                        <h3 className="font-semibold text-lg">
                          {c.claim_type}
                          <span className="ml-2 text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded">
                            {BENEFIT_LABELS[c.benefit_type]}
                          </span>
                        </h3>
                        <p className="text-sm text-purple-700">{c.insurance_company} {c.policy_type}（{c.policy_number}）</p>
                        <p className="text-sm text-gray-700">
                          {c.merchant}　{c.date_from === c.date_to ? c.date_from : `${c.date_from} ～ ${c.date_to}`}
                        </p>
                        <p className="text-sm text-gray-600 mt-1">{c.reason}</p>
                        {c.cap_notes.length > 0 && (
                          <p className="text-xs text-orange-600 mt-1">
                            實際花費 {money(c.billed_amount)}。{c.cap_notes.join('；')}
                          </p>
                        )}
                      </div>
                      <div className="text-right shrink-0">
                        <p className="text-sm text-gray-600">預估理賠</p>
                        <p className="text-xl font-bold text-green-600">{money(c.estimated_amount)}</p>
                        <p className="text-xs text-gray-500">信心 {Math.round(c.confidence * 100)}%</p>
                      </div>
                    </div>
                    <div className="mt-3 pt-3 border-t border-gray-100 flex justify-between items-end">
                      <div>
                        <p className="text-sm font-semibold mb-1">需準備文件</p>
                        <ul className="text-sm text-gray-600">
                          {c.required_documents.map((d) => <li key={d}>☐ {d}</li>)}
                        </ul>
                      </div>
                      <button onClick={() => handleDownloadForm(c)} disabled={loading}
                        className="flex items-center gap-1 bg-green-600 text-white px-4 py-2 rounded-lg hover:bg-green-700 disabled:opacity-50">
                        <Download className="w-4 h-4" /> 申請書草稿
                      </button>
                    </div>
                  </div>
                ))}
                {result.claims.length === 0 && <p className="text-center text-gray-500">沒有找到可申請的項目</p>}
              </div>

              {result.unclaimable.length > 0 && (
                <div className="bg-gray-50 rounded-lg p-4 mb-6">
                  <h3 className="font-semibold mb-2">醫療相關但判斷無法申請</h3>
                  {result.unclaimable.map((u) => (
                    <div key={u.transaction.id} className="text-sm py-1">
                      <span className="font-medium">{u.transaction.merchant} {money(u.transaction.amount)}</span>
                      <span className="text-gray-600">：{u.reason}</span>
                    </div>
                  ))}
                </div>
              )}

              <p className="text-xs text-gray-500 text-center mb-4">
                以上為估算，實際理賠以保險公司審核及正式收據為準。
              </p>
              <div className="flex justify-center gap-4">
                <button onClick={() => setStep(2)} className="text-gray-600 px-4 py-2">返回修改花費</button>
                <button onClick={() => setStep(4)} className="bg-gray-200 text-gray-700 px-6 py-3 rounded-lg hover:bg-gray-300">
                  需要資金？查看借款／解約建議
                </button>
              </div>
            </div>
          )}

          {/* Step 4: 資金建議 */}
          {step === 4 && (
            <div>
              <DollarSign className="w-14 h-14 mx-auto mb-3 text-blue-500" />
              <h2 className="text-2xl font-bold mb-4 text-center">資金建議</h2>
              <div className="mb-6">
                <label className="block text-sm font-semibold mb-2">您需要多少資金？</label>
                <input type="number" min="1" value={needAmount} onChange={(e) => setNeedAmount(Number(e.target.value))}
                  className="w-full border border-gray-300 rounded-lg px-4 py-2 mb-3" />
                <button onClick={handleFunding} disabled={loading}
                  className="bg-blue-600 text-white px-6 py-2 rounded-lg hover:bg-blue-700 disabled:opacity-50">
                  {loading ? '分析中...' : '取得建議'}
                </button>
              </div>

              {funding && (
                <div>
                  <div className={`p-4 rounded-lg mb-4 ${
                    funding.strategy === 'loan' ? 'bg-green-50 border-2 border-green-500' : 'bg-orange-50 border-2 border-orange-500'
                  }`}>
                    <TrendingUp className="w-8 h-8 mb-2 text-blue-600" />
                    <h3 className="font-bold text-lg mb-2">{funding.recommendation}</h3>
                    <p className="text-gray-700 text-sm">{funding.reason}</p>
                  </div>

                  {(funding.loans?.length > 0 || funding.surrender) && (
                    <div className="border border-gray-200 rounded-lg p-4 mb-4">
                      <h4 className="font-semibold mb-2">建議方案</h4>
                      {funding.surrender && (
                        <div className="flex justify-between text-sm py-1">
                          <span>解約：{funding.surrender.label}</span>
                          <span className="font-semibold">實拿 {money(funding.surrender.net)}</span>
                        </div>
                      )}
                      {funding.loans.map((l) => (
                        <div key={l.policy_id} className="flex justify-between text-sm py-1">
                          <span>借款：{l.label}（年利率 {(l.annual_rate * 100).toFixed(2)}%）</span>
                          <span className="font-semibold">{money(l.amount)}，年息約 {money(l.annual_interest)}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  <h4 className="font-semibold mb-2">各保單條件</h4>
                  <div className="space-y-2">
                    {funding.per_policy.map((o) => (
                      <div key={o.policy_id} className="border border-gray-200 rounded-lg p-3 text-sm">
                        <p className="font-medium">{o.label}</p>
                        <p className="text-gray-600">
                          解約金 {money(o.cash_value)}　
                          {o.loan_cap ? `可借 ${money(o.loan_cap)}（年利率 ${(o.loan_rate * 100).toFixed(2)}%）` : '無借款資料'}　
                          {o.surrender_net != null ? `解約實拿 ${money(o.surrender_net)}` : '無解約費用資料'}　
                          保障項目 {o.coverage_count} 項
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="flex justify-center gap-4 mt-6">
                <button onClick={() => setStep(3)} className="text-gray-600">返回分析</button>
                <button onClick={reset} className="text-purple-600 hover:text-purple-700">重新開始</button>
              </div>
            </div>
          )}
        </div>

          </>
        )}

        <div className="text-center mt-8 text-white opacity-75">
          <p className="text-sm">2026 臺大 × 華南金融科技黑客松 - 賽道三：Open Finance × AI</p>
        </div>
      </div>
    </div>
  );
}

export default App;
