import React, { useState } from 'react';
import axios from 'axios';

export const EVENT_LABELS = {
  hospitalization: '住院',
  emergency: '急診',
  surgery: '手術',
  outpatient_surgery: '門診手術',
  outpatient: '門診',
  accident: '意外傷害',
};
export const BENEFIT_LABELS = {
  reimbursement: '實支實付',
  fixed_daily: '日額定額',
  fixed_lump: '一次給付',
};

const emptyCoverage = () => ({
  name: '',
  event_type: 'hospitalization',
  benefit_type: 'reimbursement',
  max_per_day: '',
  max_per_visit: '',
  max_total: '',
  daily_amount: '',
  lump_sum: '',
});

const num = (v) => (v === '' || v === null ? undefined : Number(v));
const pct = (v) => (v === '' ? undefined : Number(v) / 100);

const inputCls = 'border border-gray-300 rounded px-2 py-1 w-full text-sm';

function Field({ label, children }) {
  return (
    <label className="block text-sm">
      <span className="text-gray-600">{label}</span>
      {children}
    </label>
  );
}

export default function PolicyForm({ apiUrl, onAdd, onCancel }) {
  const [base, setBase] = useState({ insurance_company: '', policy_type: '', policy_number: '' });
  const [coverages, setCoverages] = useState([emptyCoverage()]);
  const [fin, setFin] = useState({ cash_value: '', loan_rate: '', loan_ratio: '', surrender_fee: '' });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const setCov = (i, k, v) => setCoverages((cs) => cs.map((c, j) => (j === i ? { ...c, [k]: v } : c)));

  const submit = async () => {
    setError(null);
    if (!base.policy_type.trim()) return setError('請填寫保單類型');
    const items = coverages
      .filter((c) => c.name.trim())
      .map((c) => ({
        name: c.name.trim(),
        event_type: c.event_type,
        benefit_type: c.benefit_type,
        max_per_day: num(c.max_per_day),
        max_per_visit: num(c.max_per_visit),
        max_total: num(c.max_total),
        daily_amount: num(c.daily_amount),
        lump_sum: num(c.lump_sum),
      }));
    const raw = {
      ...base,
      coverage_items: items,
      cash_value: num(fin.cash_value),
      loan_info: { annual_interest_rate: pct(fin.loan_rate), max_loan_ratio: pct(fin.loan_ratio) },
      surrender_info: { surrender_charge_rate: pct(fin.surrender_fee) },
    };
    setBusy(true);
    try {
      const { data } = await axios.post(`${apiUrl}/api/policies/validate`, { policy: raw });
      onAdd(data.policy, data.warnings);
    } catch (e) {
      setError(e.response?.data?.detail || e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="border border-purple-200 rounded-lg p-4 mb-6 bg-purple-50">
      <h3 className="font-semibold mb-3">手動新增保單</h3>
      <div className="grid grid-cols-3 gap-3 mb-4">
        <Field label="保險公司">
          <input className={inputCls} value={base.insurance_company}
            onChange={(e) => setBase({ ...base, insurance_company: e.target.value })} />
        </Field>
        <Field label="保單類型 *">
          <input className={inputCls} placeholder="例：實支實付醫療險" value={base.policy_type}
            onChange={(e) => setBase({ ...base, policy_type: e.target.value })} />
        </Field>
        <Field label="保單號碼">
          <input className={inputCls} value={base.policy_number}
            onChange={(e) => setBase({ ...base, policy_number: e.target.value })} />
        </Field>
      </div>

      <p className="text-sm font-semibold mb-2">保障項目</p>
      {coverages.map((c, i) => (
        <div key={i} className="bg-white rounded p-3 mb-2 border border-gray-200">
          <div className="grid grid-cols-3 gap-3 mb-2">
            <Field label="名稱">
              <input className={inputCls} placeholder="例：住院醫療費用" value={c.name}
                onChange={(e) => setCov(i, 'name', e.target.value)} />
            </Field>
            <Field label="適用事故">
              <select className={inputCls} value={c.event_type} onChange={(e) => setCov(i, 'event_type', e.target.value)}>
                {Object.entries(EVENT_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
            <Field label="給付方式">
              <select className={inputCls} value={c.benefit_type} onChange={(e) => setCov(i, 'benefit_type', e.target.value)}>
                {Object.entries(BENEFIT_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
          </div>
          <div className="grid grid-cols-3 gap-3">
            {c.benefit_type === 'reimbursement' && (
              <>
                <Field label="每日上限（元）"><input type="number" min="0" className={inputCls} value={c.max_per_day} onChange={(e) => setCov(i, 'max_per_day', e.target.value)} /></Field>
                <Field label="每次上限（元）"><input type="number" min="0" className={inputCls} value={c.max_per_visit} onChange={(e) => setCov(i, 'max_per_visit', e.target.value)} /></Field>
                <Field label="總額上限（元）"><input type="number" min="0" className={inputCls} value={c.max_total} onChange={(e) => setCov(i, 'max_total', e.target.value)} /></Field>
              </>
            )}
            {c.benefit_type === 'fixed_daily' && (
              <>
                <Field label="每日給付（元）"><input type="number" min="0" className={inputCls} value={c.daily_amount} onChange={(e) => setCov(i, 'daily_amount', e.target.value)} /></Field>
                <Field label="總額上限（元，選填）"><input type="number" min="0" className={inputCls} value={c.max_total} onChange={(e) => setCov(i, 'max_total', e.target.value)} /></Field>
              </>
            )}
            {c.benefit_type === 'fixed_lump' && (
              <Field label="一次給付金額（元）"><input type="number" min="0" className={inputCls} value={c.lump_sum} onChange={(e) => setCov(i, 'lump_sum', e.target.value)} /></Field>
            )}
          </div>
          {coverages.length > 1 && (
            <button className="text-xs text-red-600 mt-2" onClick={() => setCoverages((cs) => cs.filter((_, j) => j !== i))}>
              移除此項
            </button>
          )}
        </div>
      ))}
      <button className="text-sm text-purple-700 mb-4" onClick={() => setCoverages((cs) => [...cs, emptyCoverage()])}>
        ＋ 新增保障項目
      </button>

      <p className="text-sm font-semibold mb-2">儲蓄／解約資訊（選填，用於借款或解約試算）</p>
      <div className="grid grid-cols-4 gap-3 mb-4">
        <Field label="解約金（元）"><input type="number" min="0" className={inputCls} value={fin.cash_value} onChange={(e) => setFin({ ...fin, cash_value: e.target.value })} /></Field>
        <Field label="借款年利率（%）"><input type="number" min="0" step="0.01" className={inputCls} value={fin.loan_rate} onChange={(e) => setFin({ ...fin, loan_rate: e.target.value })} /></Field>
        <Field label="可借成數（%）"><input type="number" min="0" max="100" className={inputCls} value={fin.loan_ratio} onChange={(e) => setFin({ ...fin, loan_ratio: e.target.value })} /></Field>
        <Field label="解約費用率（%）"><input type="number" min="0" max="100" step="0.01" className={inputCls} value={fin.surrender_fee} onChange={(e) => setFin({ ...fin, surrender_fee: e.target.value })} /></Field>
      </div>

      {error && <p className="text-sm text-red-600 mb-2">{error}</p>}
      <div className="flex gap-2">
        <button onClick={submit} disabled={busy} className="bg-purple-600 text-white px-5 py-2 rounded-lg hover:bg-purple-700 disabled:opacity-50">
          {busy ? '驗證中...' : '加入保單'}
        </button>
        <button onClick={onCancel} className="text-gray-600 px-4 py-2">取消</button>
      </div>
    </div>
  );
}
