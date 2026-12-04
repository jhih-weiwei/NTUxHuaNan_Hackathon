import React, { useState } from 'react';
import { FileText, DollarSign, AlertCircle, CheckCircle, TrendingUp, Download } from 'lucide-react';
import axios from 'axios';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const money = (n) => `NT$ ${Number(n).toLocaleString()}`;

function limitText(c) {
  const parts = [];
  if (c.max_per_day) parts.push(`每日 ${c.max_per_day.toLocaleString()}`);
  if (c.max_per_visit) parts.push(`每次 ${c.max_per_visit.toLocaleString()}`);
  if (c.max_total) parts.push(`上限 ${c.max_total.toLocaleString()}`);
  return parts.join('／');
}

function App() {
  const [step, setStep] = useState(1);
  const [policy, setPolicy] = useState(null);
  const [user, setUser] = useState({});
  const [warnings, setWarnings] = useState([]);
  const [result, setResult] = useState(null);
  const [loanAdvice, setLoanAdvice] = useState(null);
  const [needAmount, setNeedAmount] = useState(30000);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const run = async (fn) => {
    setLoading(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e.response?.data?.detail || e.message || '發生錯誤，請確認後端是否已啟動');
    } finally {
      setLoading(false);
    }
  };

  const handleLoadPolicy = () =>
    run(async () => {
      const { data } = await axios.get(`${API_URL}/api/demo/policy`);
      setPolicy(data);
      setWarnings([]);
      setStep(2);
    });

  const handleUploadPdf = (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    run(async () => {
      const form = new FormData();
      form.append('file', file);
      const { data } = await axios.post(`${API_URL}/api/policy/upload`, form);
      setPolicy(data.policy);
      setWarnings(data.warnings);
      setStep(2);
    });
  };

  const handleAnalyze = () =>
    run(async () => {
      const tx = await axios.get(`${API_URL}/api/demo/transactions`);
      setUser(tx.data.user);
      const { data } = await axios.post(`${API_URL}/api/transactions/analyze`, {
        transactions: tx.data.transactions,
        policy,
      });
      setResult(data);
      setStep(3);
    });

  const handleDownloadForm = (claim) =>
    run(async () => {
      const { data } = await axios.post(
        `${API_URL}/api/claims/form`,
        { claim, policy, applicant: user },
        { responseType: 'text', transformResponse: (r) => r }
      );
      const url = URL.createObjectURL(new Blob([data], { type: 'text/html;charset=utf-8' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = `理賠申請書草稿_${claim.claim_id}.html`;
      a.click();
      URL.revokeObjectURL(url);
    });

  const handleGetAdvice = () =>
    run(async () => {
      const { data } = await axios.post(`${API_URL}/api/advice/loan-or-surrender`, {
        need_amount: needAmount,
        policy,
      });
      setLoanAdvice(data);
    });

  const reset = () => {
    setStep(1);
    setPolicy(null);
    setWarnings([]);
    setResult(null);
    setLoanAdvice(null);
    setError(null);
  };

  return (
    <div className="min-h-screen py-8 px-4">
      <div className="max-w-4xl mx-auto">
        <div className="text-center mb-8">
          <h1 className="text-4xl font-bold text-white mb-2">🔍 漏賠雷達</h1>
          <p className="text-white opacity-90">保險智能助手 - 再也不漏掉任何理賠機會</p>
        </div>

        <div className="flex justify-center mb-8">
          <div className="flex items-center space-x-4">
            {[1, 2, 3, 4].map((num) => (
              <div key={num} className="flex items-center">
                <div className={`w-8 h-8 rounded-full flex items-center justify-center ${
                  step >= num ? 'bg-green-500 text-white' : 'bg-white text-gray-400'
                }`}>
                  {step > num ? '✓' : num}
                </div>
                {num < 4 && <div className={`w-16 h-1 ${step > num ? 'bg-green-500' : 'bg-white'}`} />}
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-lg shadow-xl p-8">
          {error && (
            <div className="bg-red-50 border border-red-300 text-red-700 rounded-lg p-3 mb-4 text-sm">
              {error}
            </div>
          )}

          {step === 1 && (
            <div className="text-center">
              <FileText className="w-16 h-16 mx-auto mb-4 text-purple-600" />
              <h2 className="text-2xl font-bold mb-4">載入您的保單</h2>
              <p className="text-gray-600 mb-6">上傳保單 PDF（需可選取文字，10MB 以內），或使用示範保單</p>
              <label className={`inline-block cursor-pointer bg-purple-600 text-white px-8 py-3 rounded-lg hover:bg-purple-700 mr-3 ${loading ? 'opacity-50 pointer-events-none' : ''}`}>
                {loading ? 'AI 解析中...' : '上傳保單 PDF'}
                <input type="file" accept="application/pdf,.pdf" className="hidden" onChange={handleUploadPdf} />
              </label>
              <button
                onClick={handleLoadPolicy}
                disabled={loading}
                className="bg-gray-200 text-gray-700 px-8 py-3 rounded-lg hover:bg-gray-300 disabled:opacity-50"
              >
                {loading ? '載入中...' : '使用示範保單'}
              </button>
            </div>
          )}

          {step === 2 && policy && (
            <div>
              <CheckCircle className="w-16 h-16 mx-auto mb-4 text-green-500" />
              <h2 className="text-2xl font-bold mb-4 text-center">保單內容</h2>
              {warnings.length > 0 && (
                <div className="bg-yellow-50 border border-yellow-300 text-yellow-800 rounded-lg p-3 mb-4 text-sm">
                  <p className="font-semibold">AI 解析提醒，請核對內容：</p>
                  <ul className="list-disc ml-5">{warnings.map((w) => <li key={w}>{w}</li>)}</ul>
                </div>
              )}
              <div className="bg-gray-50 rounded-lg p-6 mb-6">
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <p className="text-sm text-gray-600">保單號碼</p>
                    <p className="font-semibold">{policy.policy_number}</p>
                  </div>
                  <div>
                    <p className="text-sm text-gray-600">保單類型</p>
                    <p className="font-semibold">{policy.policy_type}</p>
                  </div>
                  <div>
                    <p className="text-sm text-gray-600">保險公司</p>
                    <p className="font-semibold">{policy.insurance_company}</p>
                  </div>
                  <div>
                    <p className="text-sm text-gray-600">解約金</p>
                    <p className="font-semibold">{policy.cash_value ? money(policy.cash_value) : '未提供'}</p>
                  </div>
                </div>
                <p className="text-sm text-gray-600 mt-4 mb-2">保障項目</p>
                <div className="flex flex-wrap gap-2">
                  {policy.coverage_items.map((c) => (
                    <span key={c.name} className="bg-purple-100 text-purple-700 px-3 py-1 rounded-full text-sm">
                      {c.name}（{limitText(c)}）
                    </span>
                  ))}
                </div>
              </div>
              <div className="text-center">
                <button
                  onClick={handleAnalyze}
                  disabled={loading}
                  className="bg-purple-600 text-white px-8 py-3 rounded-lg hover:bg-purple-700 disabled:opacity-50"
                >
                  {loading ? 'AI 分析中...' : '授權並分析銀行交易'}
                </button>
              </div>
            </div>
          )}

          {step === 3 && result && (
            <div>
              <AlertCircle className="w-16 h-16 mx-auto mb-4 text-orange-500" />
              <h2 className="text-2xl font-bold mb-2 text-center">
                發現 {result.claims.length} 筆可申請理賠
              </h2>
              <p className="text-center text-gray-600 mb-1">
                預估理賠合計：
                <span className="text-2xl font-bold text-green-600">{money(result.estimated_total)}</span>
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
                        <h3 className="font-semibold text-lg">{c.claim_type}</h3>
                        <p className="text-sm text-gray-700">
                          {c.merchant}　{c.date_from === c.date_to ? c.date_from : `${c.date_from} ～ ${c.date_to}`}
                        </p>
                        <p className="text-sm text-gray-600 mt-1">{c.reason}</p>
                        {c.cap_notes.length > 0 && (
                          <p className="text-xs text-orange-600 mt-1">
                            花費 {money(c.billed_amount)}，受保單限制：{c.cap_notes.join('；')}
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
                      <button
                        onClick={() => handleDownloadForm(c)}
                        disabled={loading}
                        className="flex items-center gap-1 bg-green-600 text-white px-4 py-2 rounded-lg hover:bg-green-700 disabled:opacity-50"
                      >
                        <Download className="w-4 h-4" /> 申請書草稿
                      </button>
                    </div>
                  </div>
                ))}
              </div>

              {result.unclaimable.length > 0 && (
                <div className="bg-gray-50 rounded-lg p-4 mb-6">
                  <h3 className="font-semibold mb-2">醫療相關但判斷無法申請</h3>
                  {result.unclaimable.map((u) => (
                    <div key={u.transaction.id} className="text-sm py-1">
                      <span className="font-medium">
                        {u.transaction.merchant} {money(u.transaction.amount)}
                      </span>
                      <span className="text-gray-600">：{u.reason}</span>
                    </div>
                  ))}
                </div>
              )}

              <div className="text-center">
                <button
                  onClick={() => setStep(4)}
                  className="bg-gray-200 text-gray-700 px-6 py-3 rounded-lg hover:bg-gray-300"
                >
                  需要資金？查看借款／解約建議
                </button>
              </div>
            </div>
          )}

          {step === 4 && (
            <div>
              <DollarSign className="w-16 h-16 mx-auto mb-4 text-blue-500" />
              <h2 className="text-2xl font-bold mb-4 text-center">財務規劃建議</h2>
              <div className="mb-6">
                <label className="block text-sm font-semibold mb-2">您需要多少資金？</label>
                <input
                  type="number"
                  value={needAmount}
                  onChange={(e) => setNeedAmount(Number(e.target.value))}
                  className="w-full border border-gray-300 rounded-lg px-4 py-2 mb-3"
                />
                <button
                  onClick={handleGetAdvice}
                  disabled={loading}
                  className="bg-blue-600 text-white px-6 py-2 rounded-lg hover:bg-blue-700 disabled:opacity-50"
                >
                  {loading ? '分析中...' : '取得建議'}
                </button>
              </div>

              {loanAdvice && (
                <div>
                  <div className={`p-4 rounded-lg mb-4 ${
                    loanAdvice.recommendation.includes('借款') && !loanAdvice.recommendation.includes('不足')
                      ? 'bg-green-50 border-2 border-green-500'
                      : 'bg-orange-50 border-2 border-orange-500'
                  }`}>
                    <TrendingUp className="w-8 h-8 mb-2 text-blue-600" />
                    <h3 className="font-bold text-lg mb-2">{loanAdvice.recommendation}</h3>
                    <p className="text-gray-700">{loanAdvice.reason}</p>
                  </div>
                  <div className="grid md:grid-cols-2 gap-4">
                    {[['📋 保單借款方案', loanAdvice.loan_option], ['📋 解約方案', loanAdvice.surrender_option]].map(
                      ([title, obj]) => (
                        <div key={title} className="border border-gray-200 rounded-lg p-4">
                          <h4 className="font-semibold mb-3">{title}</h4>
                          {Object.entries(obj).map(([k, v]) => (
                            <div key={k} className="flex justify-between py-1 gap-2">
                              <span className="text-gray-600 text-sm">{k}</span>
                              <span className="font-semibold text-sm text-right">
                                {typeof v === 'number' ? money(v) : v}
                              </span>
                            </div>
                          ))}
                        </div>
                      )
                    )}
                  </div>
                </div>
              )}

              <div className="text-center mt-6">
                <button onClick={reset} className="text-purple-600 hover:text-purple-700">重新開始</button>
              </div>
            </div>
          )}
        </div>

        <div className="text-center mt-8 text-white opacity-75">
          <p className="text-sm">2026 臺大 × 華南金融科技黑客松 - 賽道三：Open Finance × AI</p>
        </div>
      </div>
    </div>
  );
}

export default App;
