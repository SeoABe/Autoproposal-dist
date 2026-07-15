# -*- coding: utf-8 -*-
"""REF-1: 조각 25종 시각 사전(카탈로그 프리뷰) 생성기.

배경: 기존 레퍼런스 이미지가 책 페이지 통짜 캡처라 도식이 노이즈에 묻힌다(사용자 지적).
[4] 테마 공정·EXP-3 실험의 레퍼런스 지시는 이 정제 도식(조각 렌더러 결과물)을 써야 한다.

packs/core/pieces.json의 25조각을 각각 1장짜리 덱(frame=full, size=full)으로
render_html(core)에 태운 뒤, playwright(chromium)로 `.compose` 요소만 스크린샷해
packs/core/catalog_previews/<piece_id>.png 로 저장한다. 재실행 멱등(기존 png 덮어쓰기).

픽스처(PIECE_FIXTURES)는 dashboard/test_smoke.py의 ComposeEngineSmoke.PIECE_FIXTURES를
그대로 복사한 것(계약 25종 전수 렌더 검증에 쓰이는 최소 유효 데이터) — 스크립트 독립성을
위해 import가 아니라 사본을 둔다. 출처: dashboard/test_smoke.py ComposeEngineSmoke.PIECE_FIXTURES.

사용:
    python tools/piece_catalog.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "app" / "render"))

import htmlgen  # noqa: E402

PIECES_JSON = ROOT / "packs" / "core" / "pieces.json"
OUT_DIR = ROOT / "packs" / "core" / "catalog_previews"
SOURCE_CROP_DIR = OUT_DIR / "원전_원형"
VIEWPORT_W = 1280
VIEWPORT_H = 720

# 원전 도식 crop 원형(작업 2) — 소스: proposal_system/workspace/runs/mnd2016_run4_w18/exp2/ref_images/.
# id → (원본 파일명, crop 유무, 비고). p053은 도식 없는 텍스트 페이지라 crop 대상에서 제외.
SOURCE_CROPS = [
    {"src": "p053_뇌가좋아하는4가지숫자.png", "crop": None,
     "note": "도식 없음, 원칙은 텍스트 목록 — 정제판 = stat_card 프리뷰 참조"},
    {"src": "p060_비교표_작성예시.png", "crop": "p060_비교표_작성예시_crop.png", "note": None},
    {"src": "p062_비교표_템플릿.png", "crop": "p062_비교표_템플릿_crop.png", "note": None},
    {"src": "p116_그룹핑_2x2매트릭스.png", "crop": "p116_그룹핑_2x2매트릭스_crop.png", "note": None},
]

# 계약(pieces.json) 25종 전수 렌더 픽스처 — 최소 유효 데이터(requires 충족).
# 출처: dashboard/test_smoke.py ComposeEngineSmoke.PIECE_FIXTURES (사본, 독립화).
PIECE_FIXTURES = {
    "text_block": {"body": ["a", "b"]},
    "big_number": {"value": "7.8", "unit": "배", "label": "도달", "source_note": "리포트"},
    "stat_card": {"label": "인원", "value": "1.2만", "source_note": "결산"},
    "calc_arrow": {"narrative": "지연 1일당", "result_value": "4.2배", "formula_footnote": "식"},
    "contrast_pair": {"reject": "A", "adopt": "B"},
    "compare_table": {"axes": [{"label": "투명성", "voice": "돈이 잘 가나?"}], "columns": ["자사", "A"],
                      "cells": [["공개", "부분"]], "selection_criteria": ["", "1위"], "source_note": "조사"},
    "before_after": {"metrics": ["도달"], "before": ["12만"], "after": ["94만"]},
    "loop_pair": {"vicious_loop": ["불신", "회피"], "virtuous_loop": ["신뢰", "참여"]},
    "part_of_whole": {"whole": "전체 예산", "part": "1.5억", "part_label": "모니터링", "ratio": 15, "source_note": "RFP"},
    "flow_arrow": {"stages": [{"label": "전", "description": "d"}, {"label": "후"}]},
    "matrix_2x2": {"axis_x": "비용", "axis_y": "효과", "quadrants": ["q1", "q2", "q3", "q4"], "current": 3, "target": 2},
    "connect_diagram": {"items": ["a", "b", "c"], "relation": "그룹핑",
                        "groups": [{"name": "G1", "items": ["a", "b"]}]},
    "group_naming": {"collected": ["x", "y"], "groups": [{"name": "이름", "items": ["x"]}], "names": ["이름"]},
    "analogy_hero": {"analogy": "이건 마치 OO이다", "proof": "숫자 근거"},
    "journey_flow": {"nodes": [{"label": "문제", "content": "c"}, {"label": "사용 후"}]},
    "match_pairs": {"complaints": ["불만"], "proposals": ["제안"],
                    "pairs": [{"complaint": "불만", "proposal": "제안"}]},
    "claim_proof_split": {"claim": "총평", "components": ["요소1", "요소2"], "proofs": ["95%"]},
    "funnel_3layer": {"tam": {"value": "5조", "source_note": "통계"}, "sam": {"value": "8000억"}, "som": "300억"},
    "chart": {"chart_type": "bar", "series": [{"label": "전", "value": 45}, {"label": "후", "value": 80}], "source_note": "조사"},
    "quote": {"text": "가상 반응", "attribution": "예상 헤드라인", "is_example": True},
    "image_evidence": {"asset_path": "assets/x.png", "caption": "실측 화면"},
    "timeline_gantt": {"tasks": [{"label": "과업A", "start": 1, "end": 2}], "period_labels": ["3월", "4월", "5월"], "period": ["3월", "4월", "5월"]},
    "org_table": {"lead": "PM", "roles": [{"team": "기획", "role": "전략"}]},
    "case_card": {"cases": [{"client": "C사", "description": "d", "metric": "97%", "is_example": True}]},
    "agenda": {"items": [{"title": "왜 하나", "relief": "원인"}, {"title": "성과는"}]},
    "pillar_card": {"claim": "3대 실행 전략", "pillars": [
        {"label": "진단", "line": "현행 격차를 데이터로 규명"},
        {"label": "설계", "line": "표준 프로세스로 재정렬"},
        {"label": "정착", "line": "운영 체계로 이관·지속"}]},
}


def _load_piece_contract() -> list[dict]:
    data = json.loads(PIECES_JSON.read_text(encoding="utf-8"))
    return data["pieces"]


def _render_piece_html(piece_id: str, fixture: dict, out_html: Path) -> dict:
    deck = {
        "meta": {"project": f"piece catalog · {piece_id}"},
        "slides": [
            {"slide_id": "1", "title": piece_id, "frame": "full",
             "slots": [{"piece": piece_id, "size": "full", "data": fixture}]},
        ],
    }
    return htmlgen.render_html(deck, "core", out_html)


def build_catalog(out_dir: Path = OUT_DIR) -> dict:
    """25조각 각각을 렌더 → 스크린샷. 반환: {"ok": [...], "failed": [{"id":..,"reason":..}]}."""
    from playwright.sync_api import sync_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    pieces = _load_piece_contract()
    missing_fixture = [p["id"] for p in pieces if p["id"] not in PIECE_FIXTURES]
    if missing_fixture:
        raise SystemExit(f"픽스처 없음(스크립트 사본이 pieces.json과 드리프트): {missing_fixture}")

    ok: list[str] = []
    failed: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": VIEWPORT_W, "height": VIEWPORT_H})
        try:
            with tempfile.TemporaryDirectory() as td:
                for piece in pieces:
                    pid = piece["id"]
                    fixture = PIECE_FIXTURES[pid]
                    html_path = Path(td) / f"{pid}.html"
                    try:
                        rep = _render_piece_html(pid, fixture, html_path)
                    except Exception as exc:  # noqa: BLE001
                        failed.append({"id": pid, "reason": f"render 실패({type(exc).__name__}: {exc})"})
                        continue
                    if rep.get("warnings"):
                        failed.append({"id": pid, "reason": f"render 경고: {rep['warnings']}"})
                        continue
                    html_text = html_path.read_text(encoding="utf-8")
                    if "미구현" in html_text or "필수 필드 누락" in html_text:
                        failed.append({"id": pid, "reason": "미구현/필수 필드 누락 표면화"})
                        continue
                    page.goto(html_path.resolve().as_uri())
                    page.wait_for_load_state("networkidle")
                    locator = page.locator(".compose")
                    if locator.count() == 0:
                        failed.append({"id": pid, "reason": ".compose 요소 0건 — 조합 렌더 실패"})
                        continue
                    png_path = out_dir / f"{pid}.png"
                    locator.first.screenshot(path=str(png_path))
                    ok.append(pid)
        finally:
            browser.close()

    return {"ok": ok, "failed": failed, "total": len(pieces)}


def build_index(result: dict, pieces: list[dict], out_dir: Path = OUT_DIR) -> Path:
    ok_ids = set(result["ok"])
    lines = [
        "# 조각(piece) 카탈로그 프리뷰 — 시각 사전",
        "",
        "조각 렌더러 = 원전 표현원칙의 정제 도식. [4] 레퍼런스 지시·EXP-3 번들은 페이지 통짜 "
        "캡처가 아니라 이것과 crop 원형을 쓴다(레퍼런스 이미지가 책 페이지 통짜 캡처면 도식이 "
        "노이즈에 묻힌다 — 사용자 지적).",
        "",
        "생성: `python tools/piece_catalog.py` (재실행 멱등, 기존 png 덮어쓰기). "
        "픽스처=계약 requires 충족 최소 데이터(tools/piece_catalog.py의 PIECE_FIXTURES).",
        "",
        "| id | group | 원전 source | 이미지 |",
        "|---|---|---|---|",
    ]
    for piece in pieces:
        pid = piece["id"]
        group = piece.get("group", "")
        source = piece.get("source", "")
        if pid in ok_ids:
            link = f"[{pid}.png](./{pid}.png)"
        else:
            link = "(렌더 실패 — 아래 실패 목록 참조)"
        lines.append(f"| {pid} | {group} | {source} | {link} |")

    if result["failed"]:
        lines += ["", "## 실패·비정상 렌더", ""]
        for f in result["failed"]:
            lines.append(f"- `{f['id']}`: {f['reason']}")

    lines += ["", f"총 {result['total']}종 중 {len(result['ok'])}종 성공, {len(result['failed'])}종 실패."]

    lines += [
        "",
        "## 원전 도식 crop 원형 (원전_원형/)",
        "",
        "원전 책 페이지(통짜 캡처)에서 도식 영역만 잘라낸 원형 — 위 조각 프리뷰와 함께 "
        "[4] 레퍼런스·EXP-3 지시가 참조할 대상.",
        "",
        "| 원본 | crop |",
        "|---|---|",
    ]
    for item in SOURCE_CROPS:
        if item["crop"] and (SOURCE_CROP_DIR / item["crop"]).exists():
            crop_link = f"[원전_원형/{item['crop']}](./원전_원형/{item['crop']})"
        else:
            crop_link = item["note"] or "(미생성)"
        lines.append(f"| {item['src']} | {crop_link} |")

    idx_path = out_dir / "INDEX.md"
    idx_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return idx_path


def main() -> int:
    pieces = _load_piece_contract()
    result = build_catalog()
    idx_path = build_index(result, pieces)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"INDEX: {idx_path}")
    return 0 if not result["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
