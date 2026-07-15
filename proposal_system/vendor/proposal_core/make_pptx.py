# -*- coding: utf-8 -*-
"""
M4 make_pptx — 스토리라인(JSON) → 제안서 PPTX 초안 생성

설계:
  - 디자인 풀재현(X). 슬라이드 구조 초안(O): 제목·핵심메시지·본문 불릿.
  - 발표노트에 [근거 출처]·[시각화 지시]·[검토요망] 을 넣어 사람 검토를 돕는다.
  - 모든 본문 텍스트는 storyline(=분석카드=RFP 원문 근거)에서만 옴 → 환각 차단.
  - 디자인 미세조정은 이후 pj_pt ops.json 연산재생 파이프라인으로 별도 처리.

사용:
  python make_pptx.py draft/<공고번호>_storyline.json
"""
import os
import sys
import json

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

# 섹션별 색상 (좌측 띠)
SECTION_COLORS = {
    "표지": "1F3864", "고민": "C00000", "목차": "1F3864",
    "Ⅰ.개요": "2E5496", "Ⅱ.업체": "2E5496", "Ⅲ.관리": "548235",
    "Ⅳ.수행": "BF8F00", "Ⅴ.예산": "7030A0", "Ⅴ.별첨": "7030A0", "마무리": "1F3864",
}
DEFAULT_COLOR = "404040"

EMU_W = Inches(13.333)   # 16:9
EMU_H = Inches(7.5)


def _rgb(hexstr):
    return RGBColor.from_string(hexstr)


def add_title_slide(prs, slide_data, meta):
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    # 배경 진한 색 박스
    bg = slide.shapes.add_shape(1, 0, 0, EMU_W, EMU_H)
    bg.fill.solid(); bg.fill.fore_color.rgb = _rgb("1F3864")
    bg.line.fill.background()
    # 메인 타이틀
    tb = slide.shapes.add_textbox(Inches(1), Inches(2.4), Inches(11.3), Inches(2))
    tf = tb.text_frame; tf.word_wrap = True
    p = tf.paragraphs[0]; p.text = slide_data["title"]
    p.font.size = Pt(40); p.font.bold = True; p.font.color.rgb = _rgb("FFFFFF")
    p.alignment = PP_ALIGN.CENTER
    # 컨셉/부제
    p2 = tf.add_paragraph(); p2.text = slide_data.get("message", "")
    p2.font.size = Pt(20); p2.font.color.rgb = _rgb("D6DCE5"); p2.alignment = PP_ALIGN.CENTER
    _set_notes(slide, slide_data)
    return slide


def add_content_slide(prs, slide_data):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    color = SECTION_COLORS.get(slide_data["section"], DEFAULT_COLOR)

    # 좌측 섹션 띠
    bar = slide.shapes.add_shape(1, 0, 0, Inches(0.25), EMU_H)
    bar.fill.solid(); bar.fill.fore_color.rgb = _rgb(color); bar.line.fill.background()

    # 섹션 라벨
    lbl = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(4), Inches(0.5))
    lp = lbl.text_frame.paragraphs[0]; lp.text = slide_data["section"]
    lp.font.size = Pt(13); lp.font.bold = True; lp.font.color.rgb = _rgb(color)

    # 제목
    tb = slide.shapes.add_textbox(Inches(0.5), Inches(0.75), Inches(12.3), Inches(1.0))
    tf = tb.text_frame; tf.word_wrap = True
    tp = tf.paragraphs[0]; tp.text = slide_data["title"]
    tp.font.size = Pt(28); tp.font.bold = True; tp.font.color.rgb = _rgb("1F1F1F")

    # 핵심 메시지 (강조 박스)
    msg = slide_data.get("message", "")
    if msg:
        mb = slide.shapes.add_shape(1, Inches(0.5), Inches(1.85), Inches(12.3), Inches(0.9))
        mb.fill.solid(); mb.fill.fore_color.rgb = _rgb("F2F2F2"); mb.line.fill.background()
        mtf = mb.text_frame; mtf.word_wrap = True
        mtf.margin_left = Inches(0.2); mtf.margin_top = Inches(0.1)
        mp = mtf.paragraphs[0]; mp.text = "▶ " + msg
        mp.font.size = Pt(16); mp.font.bold = True; mp.font.color.rgb = _rgb(color)

    # 본문 불릿
    bullets = slide_data.get("bullets", [])
    if bullets:
        bb = slide.shapes.add_textbox(Inches(0.7), Inches(3.0), Inches(12.0), Inches(3.6))
        btf = bb.text_frame; btf.word_wrap = True
        for i, b in enumerate(bullets):
            p = btf.paragraphs[0] if i == 0 else btf.add_paragraph()
            p.text = "• " + b
            p.font.size = Pt(16); p.font.color.rgb = _rgb("333333")
            p.space_after = Pt(8)

    # 시각화 지시 (우하단 회색 안내) — 제작자 참고용
    visual = slide_data.get("visual", "")
    if visual:
        vb = slide.shapes.add_textbox(Inches(0.7), Inches(6.7), Inches(12.0), Inches(0.5))
        vp = vb.text_frame.paragraphs[0]; vp.text = "🎨 시각화: " + visual
        vp.font.size = Pt(11); vp.font.italic = True; vp.font.color.rgb = _rgb("808080")

    # 검토요망 플래그 (우상단 빨강)
    if slide_data.get("flag"):
        fb = slide.shapes.add_textbox(Inches(8.8), Inches(0.3), Inches(4.0), Inches(0.5))
        fp = fb.text_frame.paragraphs[0]; fp.text = "🔴 " + slide_data["flag"]
        fp.font.size = Pt(10); fp.font.bold = True; fp.font.color.rgb = _rgb("C00000")
        fp.alignment = PP_ALIGN.RIGHT

    _set_notes(slide, slide_data)
    return slide


def _set_notes(slide, slide_data):
    notes = slide.notes_slide.notes_text_frame
    lines = [
        f"[근거] {slide_data.get('evidence', '-')}",
        f"[시각화] {slide_data.get('visual', '-')}",
    ]
    if slide_data.get("flag"):
        lines.append(f"[🔴 검토요망] {slide_data['flag']}")
    notes.text = "\n".join(lines)


def build(storyline_path):
    with open(storyline_path, encoding="utf-8") as f:
        data = json.load(f)
    meta = data["meta"]
    slides = data["slides"]

    prs = Presentation()
    prs.slide_width = EMU_W
    prs.slide_height = EMU_H

    for sd in slides:
        if sd["section"] == "표지":
            add_title_slide(prs, sd, meta)
        else:
            add_content_slide(prs, sd)

    out = storyline_path.replace("_storyline.json", "_초안.pptx")
    # 출력 디렉터리 재지정(선택): DRAFT_OUT_DIR 가 있으면 그 폴더에 파일명만 떨군다.
    # (미설정 시 기존 동작 = storyline 옆에 생성. 원본 파이프라인 standalone 보존.)
    out_dir = os.environ.get("DRAFT_OUT_DIR")
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        out = os.path.join(out_dir, os.path.basename(out))
    prs.save(out)
    n_flags = sum(1 for s in slides if s.get("flag"))
    print(f"[완료] {len(slides)}장 생성 → {out}")
    print(f"[검토요망] {n_flags}건 (제안사 실데이터·컨셉 확정 필요 슬라이드)")
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("사용: python make_pptx.py draft/<공고번호>_storyline.json")
        sys.exit(1)
    build(sys.argv[1])
