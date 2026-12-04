"""產生比賽用的一頁橫式簡報（.pptx），背景可自訂圖片。

用法（在 docs 資料夾）：
    pip install python-pptx
    python make_pptx.py                 # 自動找 docs/background.png / .jpg / .jpeg
    python make_pptx.py 我的背景圖.png    # 或指定背景圖路徑

背景圖請用 PNG 或 JPG（不支援 WebP），建議 16:9。找不到圖片時會用淺色底。
輸出：docs/pitch-slide.pptx。所有文字都可在 PowerPoint 中直接編輯。
"""
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

FONT = "Microsoft JhengHei"
NAVY = RGBColor(0x1F, 0x3A, 0x5F)
TEAL = RGBColor(0x1F, 0x8A, 0x8A)
GREEN = RGBColor(0x04, 0x78, 0x57)
GRAY = RGBColor(0x4B, 0x55, 0x63)
INK = RGBColor(0x1F, 0x29, 0x37)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
STEP_BG = RGBColor(0xE6, 0xF4, 0xF4)
RESULT_BG = RGBColor(0xEC, 0xF9, 0xF1)
CARD_LINE = RGBColor(0xBF, 0xDD, 0xE3)


def style_run(run, size, bold=False, color=INK):
    f = run.font
    f.size = Pt(size)
    f.bold = bold
    f.name = FONT
    f.color.rgb = color
    # 中文字型要設在 a:ea，否則 PowerPoint 可能改用其他字型
    rpr = run._r.get_or_add_rPr()
    ea = rpr.makeelement(qn("a:ea"), {"typeface": FONT})
    rpr.append(ea)


def P(parts, align=PP_ALIGN.LEFT, after=4):
    """一個段落。parts 是 [(文字, 字級, 粗體, 顏色), ...]"""
    return parts, align, after


def write(shape, paragraphs, anchor=MSO_ANCHOR.TOP, margin=0.15):
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(0.08)
    for i, (parts, align, after) in enumerate(paragraphs):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        para.space_after = Pt(after)
        for text, size, bold, color in parts:
            run = para.add_run()
            run.text = text
            style_run(run, size, bold, color)


def card(slide, x, y, w, h, fill=WHITE, line=CARD_LINE, paragraphs=None, anchor=MSO_ANCHOR.TOP):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.adjustments[0] = 0.05
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
        shape.line.width = Pt(1)
    shape.shadow.inherit = False
    if paragraphs:
        write(shape, paragraphs, anchor=anchor)
    return shape


def text(slide, x, y, w, h, paragraphs, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    write(box, paragraphs, anchor=anchor, margin=0.05)
    return box


def bullets(items, size=12):
    return [P([("・" + t, size, False, INK)], after=5) for t in items]


def find_background(argv):
    if len(argv) > 1:
        p = Path(argv[1])
        return p if p.exists() else None
    here = Path(__file__).resolve().parent
    for name in ("background.png", "background.jpg", "background.jpeg"):
        if (here / name).exists():
            return here / name
    return None


def build(bg_path):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # 空白版面

    if bg_path:
        # 第一個加入的物件在最底層，當作背景
        slide.shapes.add_picture(str(bg_path), 0, 0, prs.slide_width, prs.slide_height)
    else:
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor(0xF7, 0xFB, 0xFC)

    # ---- 標題列 ----
    text(slide, 0.5, 0.3, 8.2, 0.7, [P([("漏賠雷達", 34, True, NAVY)], after=0)])
    text(slide, 0.5, 0.98, 8.6, 0.5,
         [P([("整合銀行消費紀錄與名下保單，用 AI 找出你沒領到的理賠", 16, False, GRAY)], after=0)])
    text(slide, 8.8, 0.35, 4.03, 1.0, [
        P([("Aurora_39", 16, True, TEAL)], PP_ALIGN.RIGHT, 2),
        P([("賽道三｜Open Finance × AI", 12, False, GRAY)], PP_ALIGN.RIGHT, 2),
        P([("2026 臺大 × 華南 金融科技黑客松", 12, False, GRAY)], PP_ALIGN.RIGHT, 0),
    ])
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.5), Inches(1.55), Inches(12.33), Inches(0.04))
    line.fill.solid()
    line.fill.fore_color.rgb = TEAL
    line.line.fill.background()
    line.shadow.inherit = False

    # ---- 第一列：痛點、解法 ----
    card(slide, 0.5, 1.8, 3.9, 2.05, paragraphs=[
        P([("痛點", 16, True, NAVY)], after=6),
        *bullets(["有保險，看病後卻不知道哪張保單、哪一項可以申請",
                  "保單分散在不同公司，條款複雜難讀",
                  "刷卡紀錄與保障內容對不起來，常常放棄申請"]),
    ])
    card(slide, 4.6, 1.8, 8.23, 2.05)
    text(slide, 4.75, 1.85, 5, 0.4, [P([("解法：四步完成", 16, True, NAVY)], after=0)])
    steps = [
        ("① 我的保單", "銀行帶入、手動輸入或上傳 PDF（AI 解析）"),
        ("② 事故與花費", "描述事故；刷卡紀錄自動帶入，可自行修改"),
        ("③ AI 理賠分析", "跨保單比對，說明可申請與不可申請的原因"),
        ("④ 行動建議", "申請書草稿、文件清單、借款或解約建議"),
    ]
    sx, sw, gap = 4.8, 1.7, 0.34
    for i, (title, body) in enumerate(steps):
        x = sx + i * (sw + gap)
        card(slide, x, 2.4, sw, 1.3, fill=STEP_BG, line=None, paragraphs=[
            P([(title, 13, True, TEAL)], after=3),
            P([(body, 11, False, INK)], after=0),
        ])
        if i < len(steps) - 1:
            text(slide, x + sw, 2.8, gap, 0.4, [P([("▶", 12, False, TEAL)], PP_ALIGN.CENTER, 0)])

    # ---- 第二列：示範結果、為什麼可信、開放金融 ----
    card(slide, 0.5, 4.05, 5.4, 2.8, fill=RESULT_BG, paragraphs=[
        P([("示範結果（模擬資料：4 張保單、6 筆醫療消費）", 13, True, GREEN)], after=2),
        P([("NT$ 72,600 ", 28, True, GREEN), ("預估可申請，共 6 項", 12, False, GRAY)], after=4),
        P([("住院 2 天：實支實付 6,000 ＋ 日額 4,000", 11, False, INK)], after=2),
        P([("手術：實支實付 32,000 ＋ 津貼 15,000", 11, False, INK)], after=2),
        P([("急診（騎車跌倒）：醫療險與意外險分攤，合計 15,600", 11, False, INK)], after=2),
        P([("門診、藥妝：判定不可申請，並說明原因", 11, False, INK)], after=4),
        P([("含日額與津貼等定額給付，因此合計可高於實際花費 NT$ 68,280。金額為估算，以保險公司審核為準。",
            9, False, GRAY)], after=0),
    ])
    card(slide, 6.1, 4.05, 3.35, 2.8, paragraphs=[
        P([("為什麼可信", 16, True, NAVY)], after=6),
        *bullets(["AI 只判斷適用哪項保障，金額由程式依條款計算，不讓 AI 算錢",
                  "多張保單重複保障時，合計不超過實際花費",
                  "AI 輸出經過驗證，失敗時退回規則比對並顯示原因",
                  "連「為什麼不能申請」都會說明"], size=11),
    ])
    card(slide, 9.65, 4.05, 3.18, 2.8, paragraphs=[
        P([("開放金融：可接銀行 API", 16, True, NAVY)], after=6),
        *bullets(["資料來源已抽成介面，目前以 JSON 模擬銀行 Open API",
                  "銀行端提供保單與交易後，只需實作一個資料來源類別",
                  "下一步：串接銀行 API、保障缺口檢查、重複投保偵測"], size=11),
    ])

    # ---- 頁尾 ----
    text(slide, 0.5, 6.98, 4.6, 0.35, [P([("技術：FastAPI ・ React ・ AWS Bedrock（Claude）", 10, False, GRAY)], after=0)])
    text(slide, 5.2, 6.98, 7.63, 0.35, [P([("本專案僅使用模擬資料，理賠金額為估算，實際以保險公司審核為準", 10, False, GRAY)],
                                          PP_ALIGN.RIGHT, 0)])
    return prs


def main():
    bg = find_background(sys.argv)
    if bg:
        print(f"使用背景圖：{bg}")
    else:
        print("找不到背景圖，改用淺色底。請把圖片存成 docs/background.png，或執行 python make_pptx.py 圖片路徑")
    out = Path(__file__).resolve().parent / "pitch-slide.pptx"
    build(bg).save(out)
    print(f"已輸出：{out}")


if __name__ == "__main__":
    main()
