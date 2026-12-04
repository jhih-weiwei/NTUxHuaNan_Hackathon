"""理賠申請書草稿（HTML，可直接列印成 PDF）。所有動態值都經過 HTML 跳脫。"""
from html import escape
from datetime import date
from typing import Any, Dict


def _e(v: Any) -> str:
    return escape("" if v is None else str(v))


def _blank(v: Any) -> str:
    return _e(v) if v else '<span class="blank">（請填寫）</span>'


def render_claim_form(claim: Dict[str, Any], policy: Dict[str, Any], applicant: Dict[str, Any]) -> str:
    same_day = claim.get("date_from") == claim.get("date_to")
    period = _e(claim.get("date_from")) if same_day else f"{_e(claim.get('date_from'))} ～ {_e(claim.get('date_to'))}"
    docs = "".join(f"<li>☐ {_e(d)}</li>" for d in claim.get("required_documents", []))
    notes = "".join(f"<li>{_e(n)}</li>" for n in claim.get("cap_notes", []))
    notes_block = f"<p class='small'>預估金額已套用：</p><ul class='small'>{notes}</ul>" if notes else ""
    days = claim.get("days", 1)
    incident = _e(claim.get("incident"))
    incident_block = f"{incident}<br>" if incident else ""
    description = incident_block + (
        f"本人於 {period} 前往 {_e(claim.get('merchant'))} 就醫"
        f"{'，共 ' + str(days) + ' 天' if days and days > 1 else ''}，"
        f"醫療費用共計新臺幣 {claim.get('billed_amount', 0):,.0f} 元，"
        f"依保單「{_e(claim.get('claim_type'))}」保障申請理賠。"
        "（以上為系統草稿，請依實際就醫情形修改）"
    )
    return f"""<!DOCTYPE html>
<html lang="zh-TW"><head><meta charset="UTF-8">
<title>理賠申請書草稿 {_e(claim.get('claim_id'))}</title>
<style>
body{{font-family:'Noto Sans TC','Microsoft JhengHei',sans-serif;max-width:780px;margin:24px auto;color:#222;padding:0 16px}}
h1{{text-align:center;margin-bottom:4px}} .draft{{text-align:center;color:#b45309;font-size:13px;margin-bottom:20px}}
table{{width:100%;border-collapse:collapse;margin-bottom:16px}}
th,td{{border:1px solid #999;padding:8px 10px;text-align:left;vertical-align:top}}
th{{background:#f3f4f6;width:28%}} .blank{{color:#9ca3af}} .small{{font-size:13px;color:#555}}
.sign{{margin-top:36px;display:flex;justify-content:space-between}}
@media print{{body{{margin:0}}}}
</style></head><body>
<h1>保險理賠申請書</h1>
<div class="draft">草稿・由「漏賠雷達」依保單條款與交易紀錄預填，非保險公司正式表單，送件前請核對</div>
<table>
<tr><th>保險公司</th><td>{_e(policy.get('insurance_company'))}</td></tr>
<tr><th>保單號碼</th><td>{_e(claim.get('policy_number'))}</td></tr>
<tr><th>險種</th><td>{_e(policy.get('policy_type'))}</td></tr>
<tr><th>被保險人姓名</th><td>{_blank(applicant.get('name'))}</td></tr>
<tr><th>身分證字號</th><td><span class="blank">（請填寫）</span></td></tr>
<tr><th>聯絡電話</th><td><span class="blank">（請填寫）</span></td></tr>
<tr><th>申請理賠項目</th><td>{_e(claim.get('claim_type'))}</td></tr>
<tr><th>就醫日期</th><td>{period}</td></tr>
<tr><th>醫療機構</th><td>{_e(claim.get('merchant'))}</td></tr>
<tr><th>醫療費用總額</th><td>新臺幣 {claim.get('billed_amount', 0):,.0f} 元</td></tr>
<tr><th>預估理賠金額</th><td>新臺幣 {claim.get('estimated_amount', 0):,.0f} 元（實際以保險公司審核為準）{notes_block}</td></tr>
<tr><th>事故說明</th><td>{description}</td></tr>
<tr><th>匯款帳號</th><td><span class="blank">（請填寫）</span></td></tr>
</table>
<h3>應檢附文件</h3>
<ul style="list-style:none;padding-left:0">{docs}</ul>
<div class="sign"><div>申請人簽章：＿＿＿＿＿＿＿＿</div><div>日期：{date.today().isoformat()}</div></div>
</body></html>"""
