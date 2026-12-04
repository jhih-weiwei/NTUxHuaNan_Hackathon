import React from 'react';
import { ClipboardList, Plus, Trash2 } from 'lucide-react';

const money = (n) => `NT$ ${Math.round(Number(n) || 0).toLocaleString()}`;
const today = () => new Date().toISOString().slice(0, 10);
const inputCls = 'border border-gray-300 rounded px-2 py-1 w-full text-sm';

function isEdited(row) {
  if (row.source !== 'bank' || !row.orig) return false;
  return ['date', 'merchant', 'description', 'amount'].some((k) => String(row[k]) !== String(row.orig[k]));
}

function nextManualId(rows) {
  const used = rows
    .map((r) => /^MAN-(\d+)$/.exec(r.id))
    .filter(Boolean)
    .map((m) => Number(m[1]));
  return `MAN-${(used.length ? Math.max(...used) : 0) + 1}`;
}

export default function ExpenseStep({
  incident, setIncident, expenses, setExpenses,
  onLoadBank, onBack, onAnalyze, loading,
}) {
  const update = (id, key, value) =>
    setExpenses((rows) => rows.map((r) => (r.id === id ? { ...r, [key]: value } : r)));

  const addRow = () =>
    setExpenses((rows) => [
      ...rows,
      {
        id: nextManualId(rows),
        date: rows.length ? rows[rows.length - 1].date : today(),
        merchant: '',
        description: '',
        amount: '',
        include: true,
        source: 'manual',
      },
    ]);

  const included = expenses.filter((r) => r.include);
  const total = included.reduce((sum, r) => sum + (Number(r.amount) || 0), 0);

  return (
    <div>
      <ClipboardList className="w-14 h-14 mx-auto mb-3 text-purple-600" />
      <h2 className="text-2xl font-bold mb-2 text-center">事故與花費</h2>
      <p className="text-gray-600 mb-5 text-center text-sm">
        告訴我們發生了什麼事，並確認這次花了哪些錢。系統只會分析您勾選的項目。
      </p>

      <label className="block text-sm font-semibold mb-1">發生了什麼事？</label>
      <textarea
        value={incident}
        onChange={(e) => setIncident(e.target.value)}
        maxLength={1000}
        rows={3}
        placeholder="例：10 月中旬因膝蓋舊傷到新光醫院住院兩天並開刀；11/1 騎機車跌倒，到長庚急診"
        className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm mb-1"
      />
      <p className="text-xs text-gray-500 mb-5">
        會用來判斷是疾病或意外（例如提到「跌倒」「車禍」才會評估意外險）。{incident.length}/1000
      </p>

      <div className="flex justify-between items-center mb-2">
        <h3 className="font-semibold">花費清單</h3>
        <div className="flex gap-2">
          <button onClick={onLoadBank} disabled={loading}
            className="text-sm bg-purple-600 text-white px-4 py-1.5 rounded-lg hover:bg-purple-700 disabled:opacity-50">
            從銀行帶入刷卡紀錄（示範）
          </button>
          <button onClick={addRow}
            className="flex items-center gap-1 text-sm border border-purple-600 text-purple-700 px-3 py-1.5 rounded-lg hover:bg-purple-50">
            <Plus className="w-4 h-4" /> 新增一筆
          </button>
        </div>
      </div>
      <p className="text-xs text-gray-500 mb-3">
        銀行帶入的是看起來與醫療相關的刷卡紀錄，請核對。可直接修改內容、取消勾選或刪除；找不到的花費（例如現金支付）請手動新增。
      </p>

      {expenses.length > 0 ? (
        <div className="border border-gray-200 rounded-lg overflow-hidden mb-3">
          <div className="grid grid-cols-12 gap-2 bg-gray-50 px-3 py-2 text-xs text-gray-600 font-semibold">
            <div className="col-span-1">分析</div>
            <div className="col-span-2">日期</div>
            <div className="col-span-3">醫院／店家</div>
            <div className="col-span-3">項目說明</div>
            <div className="col-span-2">金額（元）</div>
            <div className="col-span-1" />
          </div>
          {expenses.map((r) => (
            <div key={r.id} className={`px-3 py-2 border-t border-gray-100 ${r.include ? '' : 'opacity-50'}`}>
              <div className="grid grid-cols-12 gap-2 items-center">
                <div className="col-span-1">
                  <input type="checkbox" checked={r.include} onChange={(e) => update(r.id, 'include', e.target.checked)} />
                </div>
                <div className="col-span-2">
                  <input type="date" className={inputCls} value={r.date} onChange={(e) => update(r.id, 'date', e.target.value)} />
                </div>
                <div className="col-span-3">
                  <input className={inputCls} maxLength={100} value={r.merchant} onChange={(e) => update(r.id, 'merchant', e.target.value)} />
                </div>
                <div className="col-span-3">
                  <input className={inputCls} maxLength={200} placeholder="例：住院費用" value={r.description} onChange={(e) => update(r.id, 'description', e.target.value)} />
                </div>
                <div className="col-span-2">
                  <input type="number" min="0" className={inputCls} value={r.amount} onChange={(e) => update(r.id, 'amount', e.target.value)} />
                </div>
                <div className="col-span-1 text-right">
                  <button title="刪除" className="text-gray-400 hover:text-red-600"
                    onClick={() => setExpenses((rows) => rows.filter((x) => x.id !== r.id))}>
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
              <div className="mt-1 ml-8 text-xs">
                <span className={`px-2 py-0.5 rounded ${r.source === 'bank' ? 'bg-blue-100 text-blue-700' : 'bg-gray-100 text-gray-600'}`}>
                  {r.source === 'bank' ? '銀行刷卡' : '手動新增'}
                </span>
                {isEdited(r) && <span className="ml-2 px-2 py-0.5 rounded bg-yellow-100 text-yellow-700">已修改</span>}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-center text-gray-400 text-sm border border-dashed border-gray-300 rounded-lg py-6 mb-3">
          尚未加入任何花費
        </p>
      )}

      <p className="text-right text-sm mb-6">
        已勾選 {included.length} 筆，合計 <span className="font-bold">{money(total)}</span>
      </p>

      <div className="flex justify-center gap-4">
        <button onClick={onBack} className="text-gray-600 px-4 py-2">返回保單</button>
        <button onClick={onAnalyze} disabled={loading || included.length === 0}
          className="bg-green-600 text-white px-8 py-3 rounded-lg hover:bg-green-700 disabled:opacity-50">
          {loading ? 'AI 分析中...' : '開始分析理賠'}
        </button>
      </div>
    </div>
  );
}
