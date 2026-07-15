# -*- coding: utf-8 -*-
"""Network-free dashboard smoke tests.

Run from the repository root:
    python dashboard/test_smoke.py
"""
from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import build_data
import server

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "render"))
import brainstorm  # noqa: E402
import storyline_merge  # noqa: E402
import divergence_auto  # noqa: E402
import image_slots  # noqa: E402  (stage9 B-9)

_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "proposal_system" / "scripts"))
import cinematic  # noqa: E402  (W3c 시네마틱 파생)
import deck_review  # noqa: E402  (W3c 승인 전 덱 평가)
import design_brief  # noqa: E402  (W3a 브리핑 / W3b 슬롯 동기화)
import review_resolve  # noqa: E402  (W5 검토요망 해소)
import pipeline_state  # noqa: E402  (W7-C2 단계 순서)
import proposal_pipeline  # noqa: E402  (W7-C3 브리핑 정지)
import skeleton  # noqa: E402  (W10 표준 시나리오 스켈레톤 역제안)
import message_map  # noqa: E402  (W15 메시지맵 결정 게이트 산출물)
import bind as _bind  # noqa: E402  (app/ — W5 재투영용 바인더 / W7-C1 자동배정 폴백)
import adapt_storyline as _adapt  # noqa: E402  (W7-C1 자동배정 provenance)
import ingest as _ingest  # noqa: E402  (W7-C1 템플릿 카탈로그)
import enrich as _enrich  # noqa: E402  (W7-C1 폴백 슬라이드 상호작용)
import htmlgen  # noqa: E402  (W8-D1 r_data 방어)
import storyline_prompt  # noqa: E402  (W8-D1 schema 예시)
import knowledge_gaps  # noqa: E402  (가공 어휘 갭 로그 — find/update_status)
import piece_forge  # noqa: E402  (조각 신설 부품 — bundle 핸드오프·apply 스키마검증)
import curate  # noqa: E402  (큐레이션 생애주기 — 라이브러리·register·참고자료 반입)


REPO_ROOT = Path(__file__).resolve().parents[1]

# 독립 배포판: house 팩(packs_excluded/infomaster)은 재배포에서 제외됐다.
# 이를 렌더 픽스처로 쓰는 스모크는 팩이 있을 때만 돈다(없으면 skip — 코어 경로는 그대로 검증).
_HAS_INFOMASTER = (
    (REPO_ROOT / "packs" / "infomaster" / "pack.json").exists()
    or (REPO_ROOT / "packs_excluded" / "infomaster" / "pack.json").exists()
)
_requires_infomaster = unittest.skipUnless(
    _HAS_INFOMASTER, "infomaster house 팩이 이 배포판에 없음 — 코어 경로만 검증"
)
SAMPLE_STORYLINE = (
    REPO_ROOT
    / "proposal_system"
    / "vendor"
    / "proposal_core"
    / "draft"
    / "R26BK01573755-000_storyline.json"
)
REQUIRED_BID_KEYS = {
    "dday", "close_dt", "bid_name", "inst_name", "budget_label",
    "budget_num", "bid_no", "detail_url", "id", "digest_date",
}


def _create_bids_db(path: Path, rows: list[tuple]) -> None:
    con = sqlite3.connect(str(path))
    try:
        con.execute(
            """
            CREATE TABLE bids (
                bid_no TEXT PRIMARY KEY,
                bid_ord TEXT,
                bid_name TEXT,
                inst_name TEXT,
                demand_inst TEXT,
                notice_dt TEXT,
                close_dt TEXT,
                budget TEXT,
                detail_url TEXT,
                collected_at TEXT,
                raw TEXT
            )
            """
        )
        con.executemany("INSERT INTO bids VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        con.commit()
    finally:
        con.close()


def _post_json(path: str, payload: dict) -> tuple[int, dict]:
    """Invoke a JSON POST Handler branch without opening a socket."""
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler = server.Handler.__new__(server.Handler)
    handler.path = path
    handler.headers = {"Content-Length": str(len(encoded))}
    handler.rfile = io.BytesIO(encoded)
    captured: dict = {}

    def capture(code, obj):
        captured["code"] = code
        captured["body"] = obj

    handler._json = capture
    handler.do_POST()
    return captured["code"], captured["body"]


def _feedback_post(payload: dict) -> tuple[int, dict]:
    return _post_json("/api/feedback", payload)


class LoadBidsFallbackSmoke(unittest.TestCase):
    def test_empty_newest_digest_falls_back_to_prior_nonempty(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            digests = root / "digest"
            digests.mkdir()
            (digests / "2026-06-29.md").write_text(
                "# 입찰공고 다이제스트\n\n> 신규 공고 없음", encoding="utf-8"
            )
            (digests / "2026-06-28.md").write_text(
                "\n".join([
                    "# 입찰공고 다이제스트",
                    "| D-day | 마감일시 | 사업명 | 공고기관 | 사업금액 |",
                    "|---|---|---|---|---|",
                    "| D-3 | 2026-07-02 10:00 | 안전한 사업 | 테스트기관 | 1000원 |",
                ]),
                encoding="utf-8",
            )
            db = root / "bids.db"
            _create_bids_db(db, [(
                "SAFE-001", "00", "안전한 사업", "테스트기관", "수요기관",
                "2026-06-28 09:00", "2026-07-02 10:00", "1000",
                "https://example.invalid/bid", "2026-06-28T09:00:00", "{}",
            )])
            with (
                mock.patch.object(build_data, "DIGEST_DIR", digests),
                mock.patch.object(build_data, "DB", db),
            ):
                bids = build_data.load_bids()
            self.assertEqual(1, len(bids))
            self.assertEqual("SAFE-001", bids[0]["bid_no"])
            self.assertEqual("2026-06-28", bids[0]["digest_date"])
            self.assertTrue(REQUIRED_BID_KEYS.issubset(bids[0]))

    def test_db_fallback_excludes_replacement_character_rows(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            digests = root / "digest"
            digests.mkdir()
            (digests / "2026-06-29.md").write_text(
                "# 빈 digest\n\n> 신규 공고 없음", encoding="utf-8"
            )
            db = root / "bids.db"
            _create_bids_db(db, [
                (
                    "SAFE-002", "00", "정상 한글 사업", "정상기관", "수요기관",
                    "2026-06-28 08:00", "2026-07-03 10:00", "2000",
                    "https://example.invalid/safe", "2026-06-28T08:00:00", "{}",
                ),
                (
                    "BAD-001", "00", "손상\ufffd사업", "기관", "수요기관",
                    "2026-06-28 07:00", "2026-07-04 10:00", "3000",
                    "https://example.invalid/bad", "2026-06-28T07:00:00", "{}",
                ),
            ])
            with (
                mock.patch.object(build_data, "DIGEST_DIR", digests),
                mock.patch.object(build_data, "DB", db),
            ):
                bids = build_data.load_bids()
            self.assertEqual(["SAFE-002"], [row["bid_no"] for row in bids])
            self.assertTrue(REQUIRED_BID_KEYS.issubset(bids[0]))
            self.assertFalse(build_data._safe_text("\ud800"))


class RenderSmoke(unittest.TestCase):
    def setUp(self):
        self.bid_no = "smoke-" + uuid.uuid4().hex
        self.run_dir = server.RUNS / f"gen_{self.bid_no}"

    def tearDown(self):
        if self.run_dir.exists():
            shutil.rmtree(self.run_dir)

    @_requires_infomaster
    def test_local_storyline_renders_html_and_gating(self):
        storyline = json.loads(SAMPLE_STORYLINE.read_text(encoding="utf-8"))
        bid = {
            "id": self.bid_no,
            "bid_no": self.bid_no,
            "bid_name": "로컬 스모크 공고",
            "inst_name": "테스트기관",
            "budget_label": "-",
            "close_dt": "-",
            "detail_url": "",
        }
        with tempfile.TemporaryDirectory() as td:
            with (
                mock.patch.object(server, "RUNTIME", Path(td)),
                mock.patch.object(server, "current_bids", return_value=([bid], {"query": None})),
            ):
                result = server.run_render(self.bid_no, "infomaster", storyline, pptx=False)
        self.assertTrue(Path(result["deck_path"]).is_file())
        self.assertEqual(f"/generated/gen_{self.bid_no}/deck.html", result["deck_url"])
        self.assertIsInstance(result["slides"], int)
        self.assertGreater(result["slides"], 0)
        self.assertIsInstance(result["warnings"], list)
        self.assertIsInstance(result["schema_errors"], list)
        self.assertEqual([], result["schema_errors"])
        self.assertIsInstance(result["review_needed_total"], int)
        self.assertIsNone(result["pptx_path"])


class PersistenceSmoke(unittest.TestCase):
    def test_save_card_feedback_and_reviewed_merge_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            analysis = root / "analysis"
            feedback = root / "feedback.json"
            analyzer = SimpleNamespace(os=os, ANALYSIS_DIR=str(analysis))
            with mock.patch.object(server, "_load_analyzer", return_value=analyzer):
                saved = server.save_card("CARD-001", "# 분석카드\n정상 내용")
            self.assertTrue(Path(saved["path"]).is_file())
            self.assertIn("정상 내용", Path(saved["path"]).read_text(encoding="utf-8"))

            feedback.write_text(
                json.dumps(
                    {"CARD-001": {"decision": "go", "memo": "유지할 메모"}},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            with mock.patch.object(server, "FEEDBACK", feedback):
                legacy = server.load_feedback()
                self.assertFalse(legacy["CARD-001"]["reviewed"])

                code, response = _feedback_post({"bid_no": "CARD-001", "reviewed": True})
                self.assertEqual(200, code)
                self.assertTrue(response["entry"]["reviewed"])
                self.assertEqual("go", response["entry"]["decision"])
                self.assertEqual("유지할 메모", response["entry"]["memo"])

                code, response = _feedback_post({"bid_no": "CARD-001", "memo": "새 메모"})
                self.assertEqual(200, code)
                self.assertTrue(response["entry"]["reviewed"])
                self.assertEqual("go", response["entry"]["decision"])
                self.assertEqual("새 메모", response["entry"]["memo"])
                persisted = server.load_feedback()["CARD-001"]
                self.assertTrue(persisted["reviewed"])
                self.assertEqual("go", persisted["decision"])

    def test_run_analyze_uses_stubbed_attachment_boundary(self):
        with tempfile.TemporaryDirectory() as td:
            combined_text = mock.Mock(return_value=("첨부 본문", ["local.txt"]))
            analyzer = SimpleNamespace(
                find_bid=lambda _bid: (
                    "STUB-001", json.dumps({"bidNtceNm": "스텁 공고"}, ensure_ascii=False)
                ),
                combined_text=combined_text,
                build_prompt=lambda raw, body, manifest: "로컬 프롬프트",
                deterministic_facts=lambda raw: [("공고명", raw["bidNtceNm"])],
                os=os,
                ANALYSIS_DIR=td,
            )
            with mock.patch.object(server, "_load_analyzer", return_value=analyzer):
                result = server.run_analyze("STUB-001")
            self.assertEqual("STUB-001", result["bid_no"])
            self.assertEqual(["local.txt"], result["manifest"])
            self.assertEqual("로컬 프롬프트", result["prompt"])
            combined_text.assert_called_once()


class BrainstormSmoke(unittest.TestCase):
    """P3-2 Assisted 발산 스캐폴딩 라운드트립(프롬프트 생성 → 수거·파싱)."""

    def test_prompt_generation_and_inbox_roundtrip(self):
        deck = {"slides": [{
            "slide_id": 6, "role": "전략", "title": "채널별 홍보 전략",
            "key_message": "멀티채널", "body": ["a", "b"],
        }]}
        badges = {"divergence_candidates": [6]}
        card = "## 근거\n- 발주처 KIAT\n- 과업: 홍보영상 4건"
        with tempfile.TemporaryDirectory() as td:
            prompts = Path(td) / "prompts"
            written = brainstorm.generate_prompts(deck, badges, card, prompts)
            self.assertEqual(1, len(written))
            text = written[0].read_text(encoding="utf-8")
            for token in ("```json", "심사위원", "KIAT", "창작경계"):
                self.assertIn(token, text)

            inbox = Path(td) / "inbox"
            inbox.mkdir()
            (inbox / "slide_6.md").write_text(
                "설명 산문...\n```json\n" + json.dumps({
                    "target_slide": 6, "section": "전략", "candidates": [
                        {"title": "숏폼 우선", "message": "타겟에서 만난다",
                         "bullets": ["릴스 4건"], "flags": ["조회수 [확인필요]"]},
                        {"bullets": ["제목/메시지 없는 후보 → 필터"]},
                    ],
                }, ensure_ascii=False) + "\n```\n",
                encoding="utf-8",
            )
            (inbox / "broken.md").write_text("```json\n{oops,,}\n```", encoding="utf-8")
            collected = brainstorm.collect_inbox(inbox)
            self.assertEqual(1, len(collected))
            self.assertEqual(6, collected[0]["target_slide"])
            self.assertEqual(1, len(collected[0]["candidates"]))  # garbage filtered
            cand = collected[0]["candidates"][0]
            self.assertEqual("숏폼 우선", cand["title"])
            self.assertTrue(set(brainstorm._CANDIDATE_KEYS).issubset(cand))

    def test_collect_missing_dir_is_empty(self):
        self.assertEqual([], brainstorm.collect_inbox("/nonexistent/inbox/xyz"))


class StorylineMergeSmoke(unittest.TestCase):
    """P3-3 병합기: 슬롯 교체/확장 + n 재번호 + 결정론 슬라이드 불변."""

    def _storyline(self):
        return {"meta": {"project": "P"}, "slides": [
            {"n": 1, "section": "표지", "title": "표지", "message": "", "bullets": [], "flag": []},
            {"n": 2, "section": "전략", "title": "옛 전략", "message": "낡음", "bullets": ["x"], "flag": []},
            {"n": 3, "section": "일정", "title": "일정", "message": "7개월", "bullets": ["a"], "flag": []},
        ]}

    def test_expand_slot_renumbers_and_preserves_others(self):
        chosen = [{"target_slide": 2, "section": "전략", "candidates": [
            {"title": "새 전략 A", "message": "mA", "bullets": ["b1"],
             "template_id": "strategy_pillars", "flags": ["도달목표 [확인필요]"]},
            {"title": "새 전략 B", "message": "mB", "bullets": ["b2", "b3"]},
        ]}]
        merged = storyline_merge.merge_selections(self._storyline(), chosen)
        slides = merged["slides"]
        self.assertEqual([1, 2, 3, 4], [s["n"] for s in slides])           # 확장+재번호
        self.assertEqual("표지", slides[0]["title"])                        # 불변
        self.assertEqual("새 전략 A", slides[1]["title"])
        self.assertEqual("strategy_pillars", slides[1]["template_id"])
        self.assertEqual(["도달목표 [확인필요]"], slides[1]["flag"])         # flags→flag 이월
        self.assertEqual("새 전략 B", slides[2]["title"])
        self.assertEqual("전략", slides[2]["section"])                      # section 상속
        self.assertEqual("일정", slides[3]["title"])                        # 결정론 슬라이드 불변
        self.assertEqual({"slots_replaced": 1, "candidates_inserted": 2,
                          "slides_before": 3, "slides_after": 4}, merged["meta"]["merge"])

    def test_empty_selection_is_renumber_identity(self):
        merged = storyline_merge.merge_selections(self._storyline(), [])
        self.assertEqual([1, 2, 3], [s["n"] for s in merged["slides"]])
        self.assertEqual("옛 전략", merged["slides"][1]["title"])
        self.assertEqual(0, merged["meta"]["merge"]["slots_replaced"])

    def test_unknown_target_slide_skipped(self):
        chosen = [{"target_slide": 99, "candidates": [{"title": "무시됨", "message": "m"}]}]
        merged = storyline_merge.merge_selections(self._storyline(), chosen)
        self.assertEqual(3, len(merged["slides"]))
        self.assertNotIn("무시됨", [s["title"] for s in merged["slides"]])


class ImageSlotsSmoke(unittest.TestCase):
    """stage9 B-9: 이미지 슬롯 렌더(degrade)+생성 게이트. W27 D6: evidence도 생성 허용(딱지 표시)·tier<2 degrade."""

    def _ov(self):
        return {"version": 1, "slides": {"6": {"image_slots": [
            {"id": "m1", "role": "mood", "prompt": "무드"},
            {"id": "c1", "role": "conceptual", "prompt": "개념"},
            {"id": "ev", "role": "evidence", "prompt": "실적"},
        ]}}}

    def test_placeholder_and_embed_gate(self):
        for role in ("mood", "conceptual", "evidence"):
            h = image_slots.render_slot_html({"id": "s", "role": role})
            self.assertIn(f"dov-slot--{role}", h)
        # S5a: evidence 도 **실제 자산**은 임베드 허용(생성 금지와 별개 게이트 — fill 쪽은 test_fill_gating).
        h = image_slots.render_slot_html({"id": "e", "role": "evidence"}, asset_svg="<svg><rect/></svg>")
        self.assertIn("<svg", h)
        # 래스터 자산 → 상대경로 <img>(base64 아님).
        h = image_slots.render_slot_html({"id": "e", "role": "evidence"},
                                         asset_src="stage9_design/slots/slide6_e.png")
        self.assertIn('<img src="stage9_design/slots/slide6_e.png"', h)
        # mood/conceptual은 <svg>만 추출해 인라인(주변 텍스트 제거).
        h = image_slots.render_slot_html({"id": "c", "role": "conceptual"},
                                         asset_svg="pre<svg id='g'><rect/></svg>post")
        self.assertIn("<svg id='g'>", h)
        self.assertNotIn("pre", h)

    def test_fill_gating(self):
        run = tempfile.mkdtemp()
        try:
            calls = []

            def fake(prompt, meta):
                calls.append(meta["slot"])
                return "x <svg viewBox='0 0 8 6'><circle/></svg> y"

            # tier 0 → 전부 degrade, 러너 미호출.
            r0 = image_slots.fill_images(json.loads(json.dumps(self._ov())), run, tier=0, runner=fake)
            self.assertEqual([], calls)
            self.assertEqual(0, len(r0["skipped_evidence"]))   # W27 D6: 더 이상 자동 skip 없음
            self.assertEqual(3, len(r0["degraded"]))
            # tier 2 → mood/conceptual/evidence 전부 생성(W27 D6: evidence도 개방).
            r2 = image_slots.fill_images(json.loads(json.dumps(self._ov())), run, tier=2, runner=fake)
            self.assertEqual(3, len(r2["generated"]))
            self.assertEqual(0, len(r2["skipped_evidence"]))
            self.assertIn("slide6:ev", calls)
            # 재실행 → 자산 캐시(재렌더 결정론).
            r2b = image_slots.fill_images(json.loads(json.dumps(self._ov())), run, tier=2, runner=fake)
            self.assertEqual(3, len(r2b["cached"]))
            self.assertEqual(0, len(r2b["generated"]))
        finally:
            shutil.rmtree(run, ignore_errors=True)

    def test_allow_generate_overrides_tier_for_all_roles(self):
        """W3b/N3-4: 단발 위임(--fill-images)은 tier 다이얼과 무관 — W27 D6로 evidence도 포함."""
        run = tempfile.mkdtemp()
        try:
            calls = []

            def fake(prompt, meta):
                calls.append(meta["slot"])
                return "<svg viewBox='0 0 8 6'><circle/></svg>"

            # tier 0 이어도 allow_generate=True 면 mood/conceptual/evidence 전부 생성.
            r = image_slots.fill_images(json.loads(json.dumps(self._ov())), run, tier=0,
                                        runner=fake, allow_generate=True)
            self.assertEqual(3, len(r["generated"]))
            self.assertEqual(0, len(r["skipped_evidence"]))
            self.assertIn("slide6:ev", calls)
            # 반대로 tier 2 여도 allow_generate=False 면 생성 안 함(명시가 tier를 이긴다).
            calls.clear()
            run2 = tempfile.mkdtemp()
            try:
                r2 = image_slots.fill_images(json.loads(json.dumps(self._ov())), run2, tier=2,
                                             runner=fake, allow_generate=False)
                self.assertEqual([], calls)
                self.assertEqual(3, len(r2["degraded"]))
                self.assertEqual(0, len(r2["skipped_evidence"]))
            finally:
                shutil.rmtree(run2, ignore_errors=True)
        finally:
            shutil.rmtree(run, ignore_errors=True)

    def test_empty_prompt_slot_skips_generation_not_generic(self):
        """결정 2026-07-15: 빈 프롬프트 mood/conceptual 슬롯은 제네릭 생성 대신 skip+경고.

        재현(run gen_R26BK01631547): 빈 프롬프트 bg 슬롯이 다크 '플렉서스' 제네릭을 뽑았다.
        이제 프롬프트가 비면 러너에 도달조차 안 하고 skipped_no_prompt로 표면화(placeholder degrade).
        """
        run = tempfile.mkdtemp()
        try:
            calls = []

            def fake(prompt, meta):
                calls.append(meta["slot"])
                return "<svg viewBox='0 0 8 6'><circle/></svg>"

            ov = {"version": 1, "slides": {"1": {"image_slots": [
                {"id": "bg", "role": "mood", "layer": "background", "format": "svg"},  # 빈 프롬프트
                {"id": "c", "role": "conceptual", "prompt": "실주제"},                  # 프롬프트 있음
            ]}}}
            rep = image_slots.fill_images(ov, run, tier=2, runner=fake, allow_generate=True)
            self.assertEqual(["slide1:bg"], rep["skipped_no_prompt"])  # 빈 프롬프트 → 생성 안 함
            self.assertEqual(["slide1:c"], rep["generated"])           # 프롬프트 있는 건 생성
            self.assertNotIn("slide1:bg", calls)                       # 러너에 도달조차 안 함
        finally:
            shutil.rmtree(run, ignore_errors=True)

    def test_generated_evidence_persists_flag_and_renders_tag(self):
        """③ W27 D6: evidence 생성 시 slot dict에 generated:true 영속 +
        render_slot_html에 "AI 생성 예시" 딱지. generated_resolved 있으면 딱지 생략."""
        run = tempfile.mkdtemp()
        try:
            def fake(prompt, meta):
                return "<svg viewBox='0 0 8 6'><circle/></svg>"

            ov = {"version": 1, "slides": {"1": {"image_slots": [
                {"id": "ev", "role": "evidence", "prompt": "실적 그래프"},
            ]}}}
            rep = image_slots.fill_images(ov, run, tier=2, runner=fake, allow_generate=True)
            self.assertEqual(["slide1:ev"], rep["generated"])
            slot = ov["slides"]["1"]["image_slots"][0]
            self.assertTrue(slot.get("generated"))  # override dict에 영속(재렌더 결정론)

            asset_path = image_slots.slot_asset_path(run, "1", "ev", fmt="svg")
            asset_svg = asset_path.read_text(encoding="utf-8")
            h = image_slots.render_slot_html(slot, asset_svg=asset_svg)
            self.assertIn("AI 생성 예시", h)
            self.assertIn("dov-slot__tag--gen", h)

            # 사람이 generated_resolved를 명시하면 딱지 생략(코드가 임의로 안 지운다).
            slot["generated_resolved"] = "실제 실적 데이터로 확인, 표기 유지 불필요"
            h2 = image_slots.render_slot_html(slot, asset_svg=asset_svg)
            self.assertNotIn("AI 생성 예시", h2)

            # mood/conceptual 생성물은 generated:true라도 딱지 없음(장식이라 기만 소지 없음).
            mood_slot = {"id": "m", "role": "mood", "generated": True}
            h3 = image_slots.render_slot_html(mood_slot, asset_svg="<svg><rect/></svg>")
            self.assertNotIn("AI 생성 예시", h3)
        finally:
            shutil.rmtree(run, ignore_errors=True)

    def test_compute_image_provenance_counts(self):
        """④ image_provenance 카운트 정확 — 생성 evidence 미해소 N 포함."""
        run = Path(tempfile.mkdtemp())
        try:
            real_asset_path = run / "design_refs" / "real.jpg"
            real_asset_path.parent.mkdir(parents=True, exist_ok=True)
            real_asset_path.write_bytes(b"fake-jpg")

            ov = {"version": 1, "slides": {
                "1": {"image_slots": [
                    {"id": "ev1", "role": "evidence", "generated": True},          # 미해소
                    {"id": "ev2", "role": "evidence", "generated": True,
                     "generated_resolved": "해소 사유"},                            # 해소됨
                    {"id": "m1", "role": "mood", "generated": True},               # 생성(비-evidence)
                ]},
                "2": {"image_slots": [
                    {"id": "web1", "role": "conceptual", "source_url": "https://example.com/a.jpg"},
                    {"id": "web2", "role": "conceptual", "source_route": "web_sample"},  # 출처 미기록
                    {"id": "asset1", "role": "evidence", "path": "design_refs/real.jpg"},
                ]},
            }}
            prov = image_slots.compute_image_provenance(ov, run_dir=run)
            self.assertEqual(6, prov["total"])
            self.assertEqual(3, prov["generated"])
            self.assertEqual(2, prov["generated_evidence"])
            self.assertEqual(1, prov["generated_evidence_unresolved"])
            self.assertEqual(2, prov["web_sample"])
            self.assertEqual(1, prov["web_sample_sourced"])
            self.assertEqual(1, prov["real_asset"])
            self.assertEqual(2, prov["placeholder"])  # web1·web2: 자산 없음, generated 아님
        finally:
            shutil.rmtree(run, ignore_errors=True)


class ImageProvenanceSurfaceSmoke(unittest.TestCase):
    """W27 P2 D6·D7: image_provenance → ship 경고 문자열 + web_sample 임베드 경고(비차단)."""

    def test_ship_warnings_surface_generated_tag_and_web_sample(self):
        """⑤ ship 경고 문자열 표면화(생성 딱지 잔존·web_sample) — 둘 다 0이면 경고 없음."""
        gating_empty = {"image_provenance": {
            "generated_evidence_unresolved": 0, "web_sample": 0, "web_sample_sourced": 0,
        }}
        self.assertEqual([], proposal_pipeline._image_provenance_ship_warnings(gating_empty))

        gating = {"image_provenance": {
            "generated_evidence_unresolved": 2, "web_sample": 3, "web_sample_sourced": 1,
        }}
        warnings = proposal_pipeline._image_provenance_ship_warnings(gating)
        self.assertEqual(2, len(warnings))
        self.assertIn("AI 생성 evidence 딱지 잔존 2건", warnings[0])
        self.assertIn("웹 수급 자산 3건", warnings[1])
        self.assertIn("출처 기록 1건", warnings[1])

        # 게이트 리포트에 image_provenance 자체가 없으면 조용히 빈 리스트(부가 관측·차단자 아님).
        self.assertEqual([], proposal_pipeline._image_provenance_ship_warnings({}))

    def test_embed_time_web_sample_missing_source_url_warns_not_blocks(self):
        """web_sample 슬롯인데 source_url 없으면 경고 1줄 — 검증 오류(errors)는 아니다."""
        overrides = self._import_overrides()
        ov = {"version": 1, "slides": {"1": {"image_slots": [
            {"id": "w1", "role": "conceptual", "source_route": "web_sample"},          # 출처 없음
            {"id": "w2", "role": "conceptual", "source_route": "web_sample",
             "source_url": "https://example.com/b.jpg"},                              # 출처 있음
        ]}}}
        warns = overrides.image_slot_warnings(ov)
        self.assertEqual(1, len(warns))
        self.assertIn("w1", warns[0])
        self.assertIn("source_url", warns[0])

    @staticmethod
    def _import_overrides():
        import overrides  # noqa: (app/render 경로는 모듈 상단에서 이미 sys.path에 실려있다)
        return overrides


class DesignBriefSlotSyncSmoke(unittest.TestCase):
    """W3b: design_brief.image_slots_plan → design_overrides.json(정본) 추가 동기화."""

    def _brief(self):
        return {"image_slots_plan": {"slots": [
            {"slide_id": 10, "id": "conceptual_1", "role": "conceptual", "format": "svg",
             "treatment": "밝게", "prompt": "", "source": "기본값"},
            {"slide_id": 3, "id": "mood_1", "role": "mood", "format": "svg",
             "treatment": "어둡게", "prompt": "표지 무드"},
        ]}}

    def test_adds_only_missing_and_strips_plan_fields(self):
        ov = {"version": 1, "slides": {}}
        added = design_brief.sync_slots_into_overrides(self._brief(), ov)
        self.assertEqual(["slide10:conceptual_1", "slide3:mood_1"], added)
        slot = ov["slides"]["10"]["image_slots"][0]
        self.assertEqual("conceptual", slot["role"])
        self.assertNotIn("slide_id", slot)     # 계획 전용 필드는 override에 새지 않는다
        self.assertNotIn("source", slot)
        self.assertNotIn("prompt", slot)       # 빈 문자열은 안 싣는다(fill 쪽이 빈 프롬프트를 skip)
        self.assertEqual("표지 무드", ov["slides"]["3"]["image_slots"][0]["prompt"])

    def test_idempotent_and_preserves_human_edits(self):
        ov = {"version": 1, "slides": {"10": {"image_slots": [
            {"id": "conceptual_1", "role": "mood", "prompt": "사람이 고침"}]}}}
        added = design_brief.sync_slots_into_overrides(self._brief(), ov)
        self.assertEqual(["slide3:mood_1"], added)                       # 10번은 이미 있음 → 추가 안 함
        self.assertEqual(1, len(ov["slides"]["10"]["image_slots"]))
        self.assertEqual("mood", ov["slides"]["10"]["image_slots"][0]["role"])   # 편집본 보존
        self.assertEqual([], design_brief.sync_slots_into_overrides(self._brief(), ov))  # 멱등


class DesignChecksSmoke(unittest.TestCase):
    """W3b/N3-5: 결정론 디자인 게이트 — deck.html 마크업 실측(0토큰·차단 없음)."""

    def _html(self, body: str) -> str:
        return f'<html><body>{body}</body></html>'

    def _slide(self, n: int, inner: str) -> str:
        return f'<section id="slide-{n}" class="slide">{inner}</section>'

    def test_density_bounds_and_overflow_risk(self):
        import design_checks
        thin = self._slide(1, "<h2>짧다</h2>")
        fat = self._slide(2, "<div>" + ("가" * 950) + "</div>")
        long_line = self._slide(3, "<p>" + ("나" * 130) + "</p>")
        bullets = self._slide(4, "<ul>" + "<li>항목입니다 조금 길게</li>" * 9 + "</ul>")
        dc = design_checks.compute_design_checks(self._html(thin + fat + long_line + bullets))
        by = {s["slide_id"]: s for s in dc["slides"]}
        self.assertIn("density_under", by["1"]["flags"])
        self.assertIn("density_over", by["2"]["flags"])
        self.assertIn("overflow_risk", by["3"]["flags"])
        self.assertIn("bullets_over", by["4"]["flags"])
        self.assertEqual(9, by["4"]["bullets"])
        self.assertEqual(1, dc["summary"]["overflow_risk"])
        self.assertEqual("warn", dc["status"])
        self.assertNotIn("fail", dc["status"])  # 게이트는 차단하지 않는다

    def test_image_slot_fulfillment_measured_from_markup(self):
        import design_checks
        ph = ('<div class="dov-slot dov-slot--ph dov-slot--mood" data-role="mood">'
              '<span class="dov-slot__tag">MOOD</span><span class="dov-slot__cap">무드</span></div>')
        filled = ('<div class="dov-slot dov-slot--conceptual" data-role="conceptual">'
                  '<span class="dov-slot__tag">CONCEPT</span><svg><rect/></svg></div>')
        html = self._html(self._slide(1, "<p>본문이 충분히 길게 들어간 슬라이드 본문 텍스트입니다.</p>" + ph)
                          + self._slide(2, "<p>본문이 충분히 길게 들어간 슬라이드 본문 텍스트입니다.</p>" + filled))
        dc = design_checks.compute_design_checks(html)
        im = dc["summary"]["image_slots"]
        self.assertEqual({"total": 2, "filled": 1, "placeholder": 1, "fulfillment": 0.5}, im)
        # 슬롯(장식)은 본문 텍스트 밀도에 섞이지 않는다 — 두 슬라이드 본문 길이가 같아야 한다.
        self.assertEqual(dc["slides"][0]["text_chars"], dc["slides"][1]["text_chars"])

    def test_no_slots_means_null_fulfillment_not_zero(self):
        import design_checks
        dc = design_checks.compute_design_checks(self._html(self._slide(1, "<p>" + "다" * 100 + "</p>")))
        self.assertIsNone(dc["summary"]["image_slots"]["fulfillment"])  # 지어내지 않는다
        self.assertEqual("pass", dc["status"])

    def test_unparsed_html_is_unmeasured_not_pass(self):
        """조용한 0 슬라이드 = 가짜 pass. 측정 실패는 실패라고 말해야 한다."""
        import design_checks
        dc = design_checks.compute_design_checks("<html><body><div>슬라이드 아님</div></body></html>")
        self.assertEqual("unmeasured", dc["status"])
        self.assertEqual(0, dc["summary"]["slides"])

    def test_legacy_sections_without_id_are_measured(self):
        """구 렌더본은 `<section class="slide">`(id 없음) — 인덱스로 번호를 매겨 측정한다."""
        import design_checks
        html = ('<html><body><section class="slide cover"><p>' + "가" * 100 + '</p></section>'
                '<section class="slide "><p>' + "나" * 100 + '</p></section></body></html>')
        dc = design_checks.compute_design_checks(html)
        self.assertEqual(2, dc["summary"]["slides"])
        self.assertEqual(["1", "2"], [s["slide_id"] for s in dc["slides"]])


class LayoutProbeSmoke(unittest.TestCase):
    """W6-A1: 브라우저 실측 계층 — 2026-07-08 정주행 마찰(슬롯이 차트를 덮는데 overflow_risk=0)의 재현.

    각 픽스처는 **먼저 정적 계층이 못 본다는 것**을 단언하고, 그 다음 브라우저가 본다는 것을 단언한다.
    (정적 계층이 언젠가 이걸 보게 되면 이 테스트가 먼저 깨진다 — 그건 좋은 실패다.)
    """

    SLIDE_CSS = (
        "<style>"
        "body{margin:0} section.slide{position:relative;width:1280px;height:720px;"
        "overflow:hidden;box-sizing:border-box;padding:40px;font-family:sans-serif}"
        ".chart{position:relative;width:600px;height:400px;border:1px solid #333}"
        ".dov-slot{position:absolute;left:100px;top:300px;width:300px;height:150px;"
        "background:#eee;z-index:5}"
        ".wash{position:absolute;left:0;right:0;bottom:0;height:40%;background:#f5f5f5;z-index:1}"
        ".fg{position:relative;z-index:9}"
        "</style>"
    )

    def _probe(self, body: str) -> dict:
        import layout_probe
        run = Path(tempfile.mkdtemp())
        html = f"<html><head>{self.SLIDE_CSS}</head><body>{body}</body></html>"
        p = run / "deck.html"
        p.write_text(html, encoding="utf-8")
        try:
            return layout_probe.probe_html(p)
        finally:
            shutil.rmtree(run, ignore_errors=True)

    def _skip_without_browser(self):
        import layout_probe
        if not layout_probe.available():
            self.skipTest("playwright 미설치 — 브라우저 계층 미측정(가짜 pass 금지)")

    # 재현 ① 슬롯이 차트 사각형을 침범(절대배치) — 정적 파싱은 원리적으로 못 본다.
    SLOT_OVER_CHART = (
        '<section id="slide-9" class="slide">'
        '<p>데이터 슬라이드 본문입니다. 평가 구조가 말하는 것 — 기술 80 대 가격 20.</p>'
        '<p>가격 경쟁이 아니라 기획의 설득력이 승부처입니다. 배점표는 과업지시서 확인.</p>'
        '<div class="chart"><span>80</span></div>'
        '<div class="dov-slot dov-slot--ph dov-slot--conceptual" data-role="conceptual">'
        '<span class="dov-slot__tag">CONCEPT</span></div>'
        '</section>'
    )

    def test_static_layer_misses_slot_over_chart(self):
        """정적 design_checks는 절대배치 슬롯이 차트를 침범해도 overflow_risk=0·플래그 없음."""
        import design_checks
        dc = design_checks.compute_design_checks(f"<html><body>{self.SLOT_OVER_CHART}</body></html>")
        self.assertEqual(0, dc["summary"]["overflow_risk"])
        self.assertEqual(["slot_placeholder"], dc["slides"][0]["flags"])  # 겹침은 안 보인다

    def test_browser_layer_catches_slot_over_chart(self):
        self._skip_without_browser()
        probe = self._probe(self.SLOT_OVER_CHART)
        self.assertEqual("warn", probe["status"])
        row = probe["slides"][0]
        self.assertIn("slot_overlaps_content", row["flags"])
        boxes = [o["box"] for o in row["content_overlaps"]]
        self.assertIn("div.chart", boxes)
        self.assertEqual(1, probe["summary"]["content_overlap"])

    # 재현 ② scrollHeight > clientHeight (마찰 로그가 쓴 프로브) + 경계 밖 자손 사각형.
    OVERFLOWING = (
        '<section id="slide-7" class="slide" style="overflow:visible">'
        '<p style="height:900px">본문이 슬라이드보다 길다 — 브라우저에서만 보이는 사실.</p>'
        '</section>'
    )

    def test_static_layer_misses_pixel_overflow(self):
        import design_checks
        dc = design_checks.compute_design_checks(f"<html><body>{self.OVERFLOWING}</body></html>")
        self.assertEqual(0, dc["summary"]["overflow_risk"])  # 짧은 문장 = long_lines 0

    def test_browser_layer_measures_overflow_px(self):
        self._skip_without_browser()
        probe = self._probe(self.OVERFLOWING)
        row = probe["slides"][0]
        self.assertIn("overflow_measured", row["flags"])
        self.assertGreater(row["scroll_overflow_px"], 100)
        self.assertGreater(row["content_overflow_px"], 100)
        self.assertEqual(1, probe["summary"]["overflow"])

    def test_background_wash_slot_is_not_a_false_positive(self):
        """커버의 전면 워시 슬롯(본문 아래·의도된 장식)은 신고하지 않는다 — 오탐이 게이트를 죽인다."""
        self._skip_without_browser()
        probe = self._probe(
            '<section id="slide-1" class="slide">'
            '<h1 class="fg">표지 제목입니다 — 충분한 길이의 본문 텍스트를 위해 늘립니다.</h1>'
            '<p class="fg">부제 문장. 여기에 본문이 조금 더 들어갑니다. 밀도 하한 통과용.</p>'
            '<div class="dov-slot wash" data-role="mood"></div>'
            '</section>'
        )
        self.assertEqual("pass", probe["status"])
        self.assertEqual([], probe["slides"][0]["flags"])

    def test_missing_playwright_is_unmeasured_not_pass(self):
        """의존성 부재는 '결함 없음'이 아니라 '안 봤음'이다."""
        import layout_probe
        run = Path(tempfile.mkdtemp())
        (run / "deck.html").write_text("<html><body></body></html>", encoding="utf-8")
        try:
            with mock.patch.object(layout_probe, "available", return_value=False):
                probe = layout_probe.probe_html(run / "deck.html")
        finally:
            shutil.rmtree(run, ignore_errors=True)
        self.assertEqual("unmeasured", probe["status"])
        self.assertIn("playwright", probe["reason"])
        self.assertNotEqual("pass", probe["status"])

    def test_attach_browser_layer_preserves_keys_and_escalates_status(self):
        import design_checks
        static = design_checks.compute_design_checks(
            f"<html><body>{self.SLOT_OVER_CHART}</body></html>")
        static["status"] = "pass"  # 정적 계층이 통과라고 말한 상황을 만든다
        merged = design_checks.attach_browser_layer(static, {
            "status": "warn", "method": "브라우저 실측",
            "summary": {"slides": 1, "overflow": 0, "occlusion": 0,
                        "content_overlap": 1, "void": 2},
            "slides": [],
        })
        self.assertEqual("warn", merged["status"])                    # 승격
        self.assertEqual(1, merged["summary"]["browser"]["content_overlap"])
        self.assertEqual(2, merged["summary"]["browser"]["void"])
        self.assertIn("overflow_risk", merged["summary"])             # 기존 소비 키 보존
        self.assertIn("image_slots", merged["summary"])
        self.assertIn("브라우저 실측", merged["method"])

        unmeasured = design_checks.attach_browser_layer(
            {"status": "pass", "method": "정적", "summary": {}},
            {"status": "unmeasured", "reason": "playwright 미설치", "summary": {}})
        self.assertEqual("pass", unmeasured["status"])  # 미측정은 status를 흔들지 않는다
        self.assertEqual("unmeasured", unmeasured["summary"]["browser"]["status"])


class LayoutProbeVoidSmoke(unittest.TestCase):
    """W27 P1b: 브라우저 원시 행의 영역 공허 임계·집계·수리 배선을 결정론 검증한다."""

    @staticmethod
    def _row(sid, *, void_candidates=None, scroll=0, content=0, occlusions=None):
        return {
            "slide_id": sid,
            "scroll_overflow_px": scroll,
            "content_overflow_px": content,
            "content_overflow_x_px": 0,
            "occlusions": occlusions or [],
            "content_overlaps": [],
            "decoration_occlusions": [],
            "readability": [],
            "void_candidates": void_candidates or [],
        }

    @staticmethod
    def _candidate(selector="div.card", *, height=400, ratio=0.75,
                   has_text=True, background=False):
        return {"selector": selector, "height_px": height, "void_ratio": ratio,
                "has_visible_text": has_text, "is_background": background}

    def _browser(self, *rows):
        import layout_probe
        slides, summary = layout_probe._summarize_rows(list(rows))
        return {"status": "warn" if any(r["flags"] for r in slides) else "pass",
                "viewport": {"width": 1280, "height": 720}, "method": "fake rows",
                "summary": summary, "slides": slides}

    def test_tall_high_void_text_block_is_flagged(self):
        browser = self._browser(self._row("3", void_candidates=[self._candidate()]))
        row = browser["slides"][0]
        self.assertIn("void_measured", row["flags"])
        self.assertEqual([{"selector": "div.card", "height_px": 400, "void_ratio": 0.75}],
                         row["void_blocks"])
        self.assertEqual(1, browser["summary"]["void"])

    def test_below_threshold_and_decorative_blocks_are_not_flagged(self):
        candidates = [
            self._candidate("div.short", height=239, ratio=0.9),
            self._candidate("div.filled", ratio=0.49),
            self._candidate("div.deco", ratio=0.9, has_text=False),
            self._candidate("div.background", ratio=0.9, background=True),
        ]
        browser = self._browser(self._row("4", void_candidates=candidates))
        self.assertNotIn("void_measured", browser["slides"][0]["flags"])
        self.assertEqual([], browser["slides"][0]["void_blocks"])
        self.assertEqual(0, browser["summary"]["void"])

    def test_void_is_a_typed_repair_target_and_review_quotes_ratio(self):
        import layout_probe
        browser = self._browser(self._row("8", void_candidates=[self._candidate(ratio=0.6)]))
        targets = layout_probe.repair_targets(browser)
        self.assertEqual("void", targets[0]["kind"])
        self.assertEqual(0.6, targets[0]["void_blocks"][0]["void_ratio"])
        measured = "\n".join(deck_review._render_browser_layer(browser))
        self.assertIn("void_ratio=0.6", measured)

    def test_existing_overflow_and_occlusion_aggregation_is_unchanged(self):
        browser = self._browser(
            self._row("7", scroll=9),
            self._row("9", occlusions=[{"target": "p", "ratio": 0.2}]),
        )
        self.assertEqual(1, browser["summary"]["overflow"])
        self.assertEqual(1, browser["summary"]["occlusion"])
        self.assertEqual(0, browser["summary"]["content_overlap"])
        self.assertIn("overflow_measured", browser["slides"][0]["flags"])
        self.assertIn("slot_occlusion", browser["slides"][1]["flags"])


class Stage9ScreenshotSmoke(unittest.TestCase):
    """W6-A2: stage9 번들이 "PNG를 보라"고 하면서 스크린샷을 안 붙이던 공백(MANUAL §10 불일치)."""

    def _pp(self):
        import proposal_pipeline
        return proposal_pipeline

    def test_block_says_no_screenshots_honestly(self):
        pp = self._pp()
        run = Path(tempfile.mkdtemp())
        try:
            block = pp._stage9_screenshot_block(run, [], "playwright 미설치", ["7"])
        finally:
            shutil.rmtree(run, ignore_errors=True)
        self.assertIn("스크린샷 없음", block)
        self.assertIn("텍스트", block)
        self.assertIn("playwright 미설치", block)

    def test_block_attaches_paths_and_marks_targets(self):
        pp = self._pp()
        run = Path(tempfile.mkdtemp())
        shots = [run / "assets" / "slides" / f"slide-{i:02d}.png" for i in (7, 9)]
        try:
            block = pp._stage9_screenshot_block(run, shots, None, ["9"])
        finally:
            shutil.rmtree(run, ignore_errors=True)
        self.assertIn("slide-07.png", block)
        self.assertIn("slide-09.png ← 대상", block)
        self.assertNotIn("slide-07.png ← 대상", block)
        self.assertIn("direct", block)

    def test_screenshots_are_actually_rasterized_into_the_run(self):
        pp = self._pp()
        import rasterize
        if not rasterize.available():
            self.skipTest("playwright 미설치")
        run = Path(tempfile.mkdtemp())
        try:
            (run / "deck.html").write_text(
                '<html><body><section id="slide-1" class="slide" '
                'style="width:1280px;height:720px">A</section>'
                '<section id="slide-2" class="slide" '
                'style="width:1280px;height:720px">B</section></body></html>',
                encoding="utf-8")
            shots, reason = pp._stage9_screenshots(run)
            self.assertIsNone(reason)
            self.assertEqual(2, len(shots))
            for p in shots:
                self.assertTrue(p.is_file(), f"PNG 실존해야 한다: {p}")
                self.assertGreater(p.stat().st_size, 0)
            self.assertEqual(run / "assets" / "slides", shots[0].parent)
        finally:
            shutil.rmtree(run, ignore_errors=True)

    def test_missing_html_reports_reason_not_crash(self):
        pp = self._pp()
        run = Path(tempfile.mkdtemp())
        try:
            shots, reason = pp._stage9_screenshots(run)
        finally:
            shutil.rmtree(run, ignore_errors=True)
        self.assertEqual([], shots)
        self.assertIn("deck.html 없음", reason)


class DeckReviewSmoke(unittest.TestCase):
    """W3c/N6-1: 승인 전 덱 평가 — 산출물 계약 검증(결정론). LLM 호출 없음."""

    VALID = ("# 덱 평가 — r\n\n## 총평\n" + "가" * 320 +
             "\n\n## 슬라이드별\n- slide 1: 문제\n\n## 리스크\n- 없음\n\n"
             "## 승인 권고\n- verdict: approve\n- reasons: 이유\n")

    def test_valid_review_passes_and_verdict_extracted(self):
        self.assertEqual([], deck_review.validate(self.VALID))
        self.assertEqual("approve", deck_review.verdict_of(self.VALID))

    def test_missing_sections_and_bad_verdict_are_rejected(self):
        errs = deck_review.validate("# 덱 평가\n\n좋아 보인다.\n")
        self.assertEqual(4 + 1, len(errs))                       # 섹션 3 + verdict + 길이
        bad = self.VALID.replace("- verdict: approve", "- verdict: 좋음")
        self.assertTrue(any("verdict" in e for e in deck_review.validate(bad)))
        self.assertIsNone(deck_review.verdict_of(bad))           # 계약 밖 값은 verdict가 아니다

    def test_collect_reports_missing_file_without_pretending(self):
        run = tempfile.mkdtemp()
        try:
            rep = deck_review.collect(Path(run))
            self.assertFalse(rep["found"])
            self.assertIsNone(rep["verdict"])
            self.assertTrue(rep["errors"])
        finally:
            shutil.rmtree(run, ignore_errors=True)

    def test_measurement_mismatch_is_surfaced_not_smoothed(self):
        """기록본과 지금 잰 값이 다르면 프롬프트가 '불일치'라고 말해야 한다(정합 신호)."""
        measured = {"measured_from": "m", "method": "p", "status": "pass",
                    "summary": {"slides": 2, "density_over": 0, "density_under": 0, "bullets_over": 0,
                                "overflow_risk": 0,
                                "image_slots": {"total": 0, "filled": 0, "placeholder": 0, "fulfillment": None}},
                    "slides": []}
        same = json.loads(json.dumps(measured))
        self.assertIn("**일치**", deck_review.render_measurements(measured, same))
        stale = json.loads(json.dumps(measured))
        stale["summary"]["density_under"] = 3
        self.assertIn("**불일치**", deck_review.render_measurements(measured, stale))
        self.assertIn("미측정", deck_review.render_measurements(measured, None))
        # 슬롯 0이면 충족률은 0.0이 아니라 "미정의"로 인용된다(지어내지 않는다).
        self.assertIn("미정의(슬롯 0)", deck_review.render_measurements(measured, same))


class CinematicSmoke(unittest.TestCase):
    """W3c/N6-2: 시네마틱 파생 — 정본이 SSOT. 파생본은 텍스트를 만들지 않는다."""

    DECK = {"meta": {"project": "P"}, "slides": [
        {"slide_id": 1, "role": "cover", "template_id": "cover_cinematic", "title": "표지 제목",
         "key_message": "한 문장 메시지", "body": ["버림1", "버림2"],
         "fields": {"visual_subject": "도시 야경"}, "review_needed": ["확인 필요"]},
        {"slide_id": 2, "role": "전략", "template_id": "strategy_pillars", "title": "전략",
         "body": ["첫 불릿", "둘째 불릿"], "fields": {"pillars": ["A", "B"]}},
    ]}

    def test_derive_picks_original_strings_only(self):
        derived, notes = cinematic.derive_deck(self.DECK)
        self.assertEqual([], cinematic.text_provenance(self.DECK, derived))
        s1, s2 = derived["slides"]
        self.assertEqual("한 문장 메시지", s1["fields"]["concept_message"])   # key_message 우선
        self.assertEqual("도시 야경", s1["fields"]["visual_subject"])
        self.assertEqual("전략", s2["fields"]["concept_message"])            # key_message 없음 → title
        self.assertEqual("전략", s2["fields"]["visual_subject"])             # visual_subject 없음 → role
        self.assertNotIn("body", s1)                                         # 한 문장 — 본문은 버린다
        self.assertEqual(["cover_cinematic"] * 2, [s["template_id"] for s in derived["slides"]])
        self.assertEqual(["확인 필요"], s1["review_needed"])                 # 플래그는 숨기지 않는다
        self.assertEqual([("key_message", 2), ("title", 2)],
                         sorted((n["sentence_from"], n["body_dropped"]) for n in notes))

    def test_provenance_catches_invented_text(self):
        derived, _ = cinematic.derive_deck(self.DECK)
        derived["slides"][0]["key_message"] = "LLM이 지어낸 카피"
        errs = cinematic.text_provenance(self.DECK, derived)
        self.assertEqual(1, len(errs))
        self.assertIn("원본에 없는 텍스트", errs[0])

    def test_slots_only_overrides_drop_director_layout(self):
        ov = {"version": 1, "global_css": "body{}", "slides": {
            "1": {"css": ".x{}", "append_html": "<b>장식</b>",
                  "image_slots": [{"id": "mood_1", "role": "mood"}]},
            "2": {"css": ".y{}"}}}
        out = cinematic.slots_only_overrides(ov)
        self.assertEqual({"1"}, set(out["slides"]))                 # 슬롯 없는 슬라이드는 안 옮김
        self.assertEqual(["image_slots"], list(out["slides"]["1"]))  # css/append_html 미이관
        self.assertNotIn("global_css", out)
        self.assertEqual({"version": 1, "slides": {}}, cinematic.slots_only_overrides(None))


class DivergenceAutoSmoke(unittest.TestCase):
    """P3-4 결정론 파트: 환경 판별 + 팬아웃 직전 플랜 조립(실행 X)."""

    def test_detect_mode_fallback_and_override(self):
        # tier 신호를 라이브 collab_state에서 격리 — tier 0 픽스처로 고정(codex CLI·실 tier 무관).
        import tempfile as _tf, os as _os, json as _json
        _fd, _p = _tf.mkstemp(suffix=".json")
        with _os.fdopen(_fd, "w", encoding="utf-8") as _f:
            _json.dump({"tier": 0}, _f)
        try:
            auto = divergence_auto.detect_mode(workflow_available=True, env={}, collab_state_path=_p)
            self.assertEqual(("auto", "ultracode"), (auto["mode"], auto["engine"]))
            # workflow 미상 + tier 0 → codex CLI 있어도 Assisted 폴백.
            assisted = divergence_auto.detect_mode(workflow_available=None, env={}, collab_state_path=_p)
            self.assertEqual("assisted", assisted["mode"])
            # env override 강제(Workflow 있어도 assisted로)
            forced = divergence_auto.detect_mode(
                workflow_available=True, env={"AUTOPROPOSAL_DIVERGENCE_MODE": "assisted"},
                collab_state_path=_p)
            self.assertEqual("assisted", forced["mode"])
        finally:
            _os.unlink(_p)

    def test_build_plan_assembles_axes_and_judge_without_executing(self):
        deck = {"slides": [{"slide_id": 6, "role": "전략", "title": "채널 전략",
                            "key_message": "멀티채널", "body": ["a", "b"]}]}
        badges = {"divergence_candidates": [6]}
        card = "## 근거\n- 발주처 KIAT\n- 홍보영상 4건"
        plan = divergence_auto.build_divergence_plan(
            deck, badges, card,
            mode_info={"mode": "assisted", "engine": None, "reason": "t"})
        self.assertEqual(1, len(plan["slides"]))
        self.assertEqual(5, plan["axes_per_slide"])
        s = plan["slides"][0]
        self.assertEqual(
            ["evaluator", "differentiation", "client", "contrarian", "reference_style"],
            [a["key"] for a in s["axes"]])
        self.assertIn("오직 다음 한 관점", s["axes"][0]["prompt"])  # 단일 렌즈
        self.assertIn("KIAT", s["axes"][0]["prompt"])              # 카드 근거
        self.assertIn("<<CANDIDATES>>", s["judge_prompt"])         # 후보 주입 자리
        self.assertIn("```json", s["judge_prompt"])                # 동일 파싱 계약
        self.assertIn("심사위원", s["assisted_prompt"])            # 폴백 통합 프롬프트


class ReviewResolveSmoke(unittest.TestCase):
    """W5 검토요망 해소 — 불변식(사람 기록 없으면 태그 불변) 중심."""

    TAG_FREE = "제도 인지도 수치는 근거 확인 필요"
    TAG_FIELD = "[필수입력 미확보] lead — 구조 데이터 필요(지어내지 않음)"

    def _deck(self):
        return {"slides": [
            {"slide_id": 3, "template_id": "problem_questions", "role": "문제",
             "title": "문제", "key_message": "핵심 질문",
             "body": ["기존 불릿"],
             "fields": {"core_question": "핵심 질문", "sub_questions": ["기존 불릿"]},
             "review_needed": [self.TAG_FREE, "다른 태그 — 결정 없음"]},
            {"slide_id": 8, "template_id": "org_roles", "role": "조직",
             "title": "조직", "key_message": "팀", "body": ["역할 A"],
             "fields": {"roles": ["역할 A"]},
             "review_needed": [self.TAG_FIELD]},
        ]}

    def _doc(self, items):
        return {"schema_version": 1, "items": items}

    def test_skeleton_covers_every_tag_and_infers_field_target(self):
        with tempfile.TemporaryDirectory() as td:
            doc, added = review_resolve.build_skeleton(Path(td) / "run", self._deck())
        self.assertEqual(3, len(doc["items"]))          # 태그 전수
        self.assertEqual(3, added)
        by_tag = {i["tag"]: i for i in doc["items"]}
        # 필드명은 태그 문자열에서 결정론 추론(bind가 박아 넣은 것) — 나머지는 body.
        self.assertEqual({"kind": "field", "name": "lead"}, by_tag[self.TAG_FIELD]["target"])
        self.assertEqual({"kind": "body"}, by_tag[self.TAG_FREE]["target"])
        self.assertTrue(all(i["decision"] == "" for i in doc["items"]))   # 코드는 결정하지 않는다

    def test_skeleton_preserves_existing_decisions_and_marks_stale(self):
        existing = self._doc([
            {"slide_id": 3, "tag": self.TAG_FREE, "decision": "deferred", "decided_at": "2026-07-08T00:00:00"},
            {"slide_id": 99, "tag": "사라진 태그", "decision": "no_basis_confirmed"},
        ])
        with tempfile.TemporaryDirectory() as td:
            doc, added = review_resolve.build_skeleton(Path(td) / "run", self._deck(), existing)
        by_key = {(i["slide_id"], i["tag"]): i for i in doc["items"]}
        self.assertEqual("deferred", by_key[(3, self.TAG_FREE)]["decision"])       # 사람 편집본 보존
        self.assertEqual("2026-07-08T00:00:00", by_key[(3, self.TAG_FREE)]["decided_at"])
        self.assertTrue(by_key[(99, "사라진 태그")]["stale"])                       # 기록은 지우지 않는다
        self.assertEqual(2, added)                                                 # 신규는 나머지 2건뿐

    def test_no_tag_removed_without_a_recorded_decision(self):
        """불변식: 결정이 없으면 코드는 태그를 절대 지우지 않는다(창작금지의 대칭)."""
        deck = self._deck()
        for doc in (None, self._doc([]),
                    self._doc([{"slide_id": 3, "tag": self.TAG_FREE, "decision": ""}]),
                    self._doc([{"slide_id": 3, "tag": self.TAG_FREE, "decision": "deferred"}]),
                    # fact 없는 fact_supplied = 무효 → 태그 유지
                    self._doc([{"slide_id": 3, "tag": self.TAG_FREE, "decision": "fact_supplied", "fact": ""}]),
                    # 미상 decision → 무효
                    self._doc([{"slide_id": 3, "tag": self.TAG_FREE, "decision": "resolved"}]),
                    # 태그 문자열 불일치 → 근사 매칭 없음
                    self._doc([{"slide_id": 3, "tag": "제도 인지도 수치는", "decision": "no_basis_confirmed"}]),
                    # stale 기록은 무시
                    self._doc([{"slide_id": 3, "tag": self.TAG_FREE, "decision": "no_basis_confirmed", "stale": True}])):
            with self.subTest(doc=doc):
                d = json.loads(json.dumps(deck))
                rep = review_resolve.apply(d, doc, binders=_bind.BINDERS)
                self.assertEqual(0, rep["tags_removed"])
                self.assertEqual([self.TAG_FREE, "다른 태그 — 결정 없음"], d["slides"][0]["review_needed"])
                self.assertEqual([self.TAG_FIELD], d["slides"][1]["review_needed"])

    def test_fact_supplied_writes_body_and_reprojects_bound_field(self):
        """body 기입분이 bind 파생 필드에 재투영돼야 렌더러(fields 소비)에 도달한다."""
        deck = self._deck()
        fact = "2025년 인지도 41.2%(발주처 자료)"
        rep = review_resolve.apply(deck, self._doc([
            {"slide_id": 3, "tag": self.TAG_FREE, "decision": "fact_supplied", "fact": fact},
        ]), binders=_bind.BINDERS)
        s3 = deck["slides"][0]
        self.assertEqual(1, rep["tags_removed"])
        self.assertEqual(1, rep["facts_applied"])
        self.assertIn(fact, s3["body"])
        self.assertIn(fact, s3["fields"]["sub_questions"])          # ← 재투영(없으면 html에 안 나온다)
        self.assertEqual(["다른 태그 — 결정 없음"], s3["review_needed"])  # 결정 없는 태그는 보존
        self.assertEqual([], rep["notes"])

    def test_fact_supplied_field_target_writes_field_only(self):
        deck = self._deck()
        rep = review_resolve.apply(deck, self._doc([
            {"slide_id": 8, "tag": self.TAG_FIELD, "decision": "fact_supplied",
             "fact": "홍길동 팀장", "target": {"kind": "field", "name": "lead"}},
        ]), binders=_bind.BINDERS)
        s8 = deck["slides"][1]
        self.assertEqual("홍길동 팀장", s8["fields"]["lead"])
        self.assertEqual(["역할 A"], s8["body"])                     # body는 안 건드린다
        self.assertEqual([], s8["review_needed"])
        self.assertEqual("fields.lead", rep["applied"][0]["wrote"])

    def test_no_basis_confirmed_removes_tag_but_keeps_content(self):
        deck = self._deck()
        before = json.loads(json.dumps(deck["slides"][1]))
        rep = review_resolve.apply(deck, self._doc([
            {"slide_id": 8, "tag": self.TAG_FIELD, "decision": "no_basis_confirmed"},
        ]), binders=_bind.BINDERS)
        s8 = deck["slides"][1]
        self.assertEqual(1, rep["tags_removed"])
        self.assertEqual(0, rep["facts_applied"])                    # 아무것도 기입하지 않는다
        for key in ("body", "fields", "key_message", "title"):
            self.assertEqual(before[key], s8[key])
        self.assertEqual([], s8["review_needed"])

    def test_apply_is_idempotent_and_report_is_measured_not_selfreported(self):
        deck = self._deck()
        doc = self._doc([{"slide_id": 3, "tag": self.TAG_FREE, "decision": "no_basis_confirmed"}])
        first = review_resolve.apply(deck, doc, binders=_bind.BINDERS)
        second = review_resolve.apply(deck, doc, binders=_bind.BINDERS)   # 태그가 이미 없다
        self.assertEqual(1, first["tags_removed"])
        self.assertEqual(0, second["tags_removed"])                        # 결정 수(1)를 되풀이 보고하지 않는다
        self.assertEqual(1, second["counts"]["no_basis_confirmed"])
        self.assertEqual(1, len(second["unmatched"]))

    def test_stamp_decisions_records_time_only_for_decided_items(self):
        doc = self._doc([
            {"slide_id": 3, "tag": self.TAG_FREE, "decision": "deferred", "decided_at": None},
            {"slide_id": 8, "tag": self.TAG_FIELD, "decision": "", "decided_at": None},
        ])
        self.assertEqual(1, review_resolve._stamp_decisions(doc))
        self.assertTrue(doc["items"][0]["decided_at"])
        self.assertIsNone(doc["items"][1]["decided_at"])

    def test_summarize_counts_match_resolution_records(self):
        deck = self._deck()
        doc = self._doc([
            {"slide_id": 3, "tag": self.TAG_FREE, "decision": "no_basis_confirmed"},
            {"slide_id": 8, "tag": self.TAG_FIELD, "decision": "deferred"},
        ])
        summary = review_resolve.summarize(review_resolve.apply(deck, doc, binders=_bind.BINDERS), "p.json")
        self.assertEqual(1, summary["resolved"])
        self.assertEqual(1, summary["deferred"])
        self.assertEqual(1, summary["tags_removed"])
        # "숫자가 좋아지면 의심하라": 제거 수는 해소 기록 수를 넘을 수 없다.
        self.assertLessEqual(summary["tags_removed"], summary["resolved"])
        # 3개 태그 중 해소 1건만 빠진다 — deferred·결정없음은 남는다.
        self.assertEqual(2, sum(len(s["review_needed"]) for s in deck["slides"]))
        self.assertIn(self.TAG_FIELD, deck["slides"][1]["review_needed"])


class TemplateFallbackSmoke(unittest.TestCase):
    """W7-C1 자동배정 폴백 — 재현: 근거 없는 '일정' 슬라이드가 강제 gantt 배정으로 태그 3건을 낳는다.

    폴백은 **검사를 없애는 게 아니라 거짓 배정을 없앤다**: 태그가 줄어든 자리에는 반드시
    template_fallback warning이 1건 생긴다(조용한 폴백 금지).
    """

    PACK = "infomaster"
    GANTT_REQUIRED = ["time_units", "workstreams", "milestones"]

    def _storyline(self):
        return {"meta": {"project": "재현"}, "slides": [
            # 1: 자동배정 cover — 필수필드 일부(project_title/concept_message)가 채워짐 → 템플릿 유지
            {"n": 1, "section": "표지", "title": "제안서", "message": "우리가 한다", "bullets": []},
            # 2: 자동배정 gantt — 불릿이 workstreams를 채움 → 부분 충족이므로 템플릿 유지
            {"n": 2, "section": "일정", "title": "추진 일정", "message": "3개월 안에 끝낸다",
             "bullets": ["1개월차 착수", "2개월차 개발", "3개월차 검수"]},
            # 3: 자동배정 gantt — 근거 0 → 필수필드 3개 전부 미확보 → generic 폴백 (재현 대상)
            {"n": 3, "section": "일정", "title": "세부 일정", "message": "단계별로 진행", "bullets": []},
            # 4: 스토리라인이 **명시 지정** — 근거가 없어도 폴백 대상이 아니다
            {"n": 4, "section": "일정", "title": "명시 지정 일정", "message": "명시", "bullets": [],
             "template_id": "roadmap_gantt"},
        ]}

    def _bound(self, **kw):
        deck = _adapt.adapt_storyline(self._storyline(), project="재현", pack=self.PACK)
        report = _bind.bind_deck(deck, _ingest._load_templates(self.PACK), **kw)
        return deck, report, {s["slide_id"]: s for s in deck["slides"]}

    @_requires_infomaster
    def test_provenance_marks_only_inferred_templates(self):
        deck = _adapt.adapt_storyline(self._storyline(), project="재현", pack=self.PACK)
        # 명시 지정(4)은 provenance에 없다 → 폴백 면제의 유일한 근거.
        self.assertEqual([1, 2, 3], deck["meta"][_adapt.AUTO_TEMPLATE_META_KEY])

    @_requires_infomaster
    def test_unfillable_auto_template_falls_back_to_generic_with_a_warning(self):
        _, report, by_id = self._bound()
        # 재현: 폴백 전이라면 slide 3은 필수필드 3개가 전부 비어 태그 3건이었다.
        self.assertEqual(3, len(self.GANTT_REQUIRED))
        self.assertIsNone(by_id[3]["template_id"])           # generic (스키마의 null=미정)
        self.assertEqual([], by_id[3]["review_needed"])      # 태그 3건 → 0건
        self.assertEqual(1, len(report["template_fallback"]))  # …그 자리에 warning 1건
        fb = report["template_fallback"][0]
        self.assertEqual((3, "roadmap_gantt"), (fb["slide_id"], fb["from"]))
        self.assertEqual(self.GANTT_REQUIRED, fb["missing"])
        self.assertIn("generic 폴백", fb["warning"])

    @_requires_infomaster
    def test_explicit_template_id_is_never_downgraded(self):
        _, report, by_id = self._bound()
        # slide 4는 slide 3과 콘텐츠가 동일(근거 0)하지만 명시 지정이므로 템플릿·태그가 그대로다.
        self.assertEqual("roadmap_gantt", by_id[4]["template_id"])
        self.assertEqual(3, len(by_id[4]["review_needed"]))
        self.assertNotIn(4, [f["slide_id"] for f in report["template_fallback"]])

    @_requires_infomaster
    def test_partially_bound_auto_template_is_kept(self):
        _, report, by_id = self._bound()
        # 하나라도 채워지면(workstreams) 템플릿을 유지한다 — 검사를 없애지 않는다.
        self.assertEqual("roadmap_gantt", by_id[2]["template_id"])
        self.assertEqual(2, len(by_id[2]["review_needed"]))   # time_units, milestones
        self.assertEqual("cover_cinematic", by_id[1]["template_id"])
        self.assertEqual(1, len(by_id[1]["review_needed"]))   # visual_subject
        self.assertEqual([3], [f["slide_id"] for f in report["template_fallback"]])

    @_requires_infomaster
    def test_fallback_is_idempotent_and_deferrable_for_enrich(self):
        deck, report, _ = self._bound(allow_fallback=False)
        self.assertEqual([], report["template_fallback"])              # 미룸 = 폴백 없음
        self.assertEqual(3, len(deck["slides"][2]["review_needed"]))   # 태그는 아직 붙어 있다
        # enrich가 필드를 채울 기회를 준 뒤 호출부가 판정한다.
        first = _bind.apply_template_fallback(deck, _ingest._load_templates(self.PACK))
        self.assertEqual([3], [f["slide_id"] for f in first])
        self.assertEqual([], deck["slides"][2]["review_needed"])       # 그 템플릿의 필수필드 태그만 회수
        # 멱등: 두 번째 호출은 아무것도 하지 않는다(template_id가 이미 없다).
        self.assertEqual([], _bind.apply_template_fallback(deck, _ingest._load_templates(self.PACK)))

    def test_fallback_never_touches_unrelated_tags(self):
        """W5 불변식: 폴백은 **그 템플릿의 필수필드 태그**만 회수한다(태그 임의 제거 금지)."""
        deck, _, _ = self._bound(allow_fallback=False)
        deck["slides"][2]["review_needed"].append("사람이 붙인 다른 태그")
        _bind.apply_template_fallback(deck, _ingest._load_templates(self.PACK))
        self.assertEqual(["사람이 붙인 다른 태그"], deck["slides"][2]["review_needed"])

    def test_enrich_does_not_retag_a_generic_slide(self):
        """폴백이 만든 generic 슬라이드를 enrich가 다시 태그하면 폴백이 무의미해진다."""
        deck, _, _ = self._bound()
        _enrich.enrich_deck(deck, {}, "")
        by_id = {s["slide_id"]: s for s in deck["slides"]}
        self.assertEqual([], by_id[3]["review_needed"])
        self.assertIsNone(by_id[3]["template_id"])


class ConfirmOrderSmoke(unittest.TestCase):
    """W7-C2/C3 — 해소→브리핑 순서, 그리고 브리핑 생성 시 1회 정지."""

    def _deck(self):
        return {"meta": {"project": "순서"}, "slides": [
            {"slide_id": 1, "template_id": "org_roles", "role": "조직", "title": "조직",
             "key_message": "팀 구성", "body": ["역할 A"], "fields": {"roles": ["역할 A"]},
             "review_needed": ["[필수입력 미확보] lead — 구조 데이터 필요(지어내지 않음)"]},
            {"slide_id": 2, "template_id": "org_roles", "role": "조직", "title": "조직 2",
             "key_message": "팀 구성 2", "body": ["역할 B"], "fields": {"roles": ["역할 B"]},
             "review_needed": ["[필수입력 미확보] teams — 구조 데이터 필요(지어내지 않음)"]},
        ]}

    def test_resolution_runs_before_the_brief(self):
        order = pipeline_state.STAGE_ORDER
        self.assertLess(order.index("review_resolve"), order.index("design_brief"))

    def test_evidence_candidates_exclude_resolved_slides(self):
        """재현: 해소 **전** 덱으로 브리핑을 만들면 서명이 끝난 슬라이드가 후보로 잔존한다."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            run.mkdir()
            before = design_brief.build_default(run, self._deck())
            stale = [e["slide_id"] for e in before["image_slots_plan"]["evidence_candidates"]]
            self.assertEqual([1, 2], stale)          # 현행(역순) — 둘 다 후보

            deck = self._deck()
            doc = {"schema_version": 1, "items": [
                {"slide_id": 1, "tag": deck["slides"][0]["review_needed"][0],
                 "decision": "no_basis_confirmed"},
            ]}
            review_resolve.apply(deck, doc, binders=_bind.BINDERS)
            after = design_brief.build_default(run, deck)
            fresh = [e["slide_id"] for e in after["image_slots_plan"]["evidence_candidates"]]
        self.assertEqual([2], fresh)                 # 교정(해소→브리핑) — 해소 슬라이드 제외

    def test_brief_creation_pauses_go_once_then_proceeds(self):
        """C3: 첫 confirm은 브리핑에서 정지(created=True), 두 번째 go는 진행(멱등)."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            run.mkdir()
            (run / "deck.json").write_text(json.dumps(self._deck(), ensure_ascii=False), encoding="utf-8")
            args = SimpleNamespace(design_guide=None)
            with mock.patch.object(proposal_pipeline, "_record_state"):
                first = proposal_pipeline._go_design_brief(run, args)
                second = proposal_pipeline._go_design_brief(run, args)
        self.assertTrue(first)      # 생성 → go 정지
        self.assertFalse(second)    # 기존 보존(사람 편집본) → 정지 없이 진행


class RDataStrDefenseSmoke(unittest.TestCase):
    """W8-D1: 재현 — LLM이 comparison에 리스트 대신 문자열 요약("70% vs 30%")을 넣으면
    r_data가 AttributeError로 죽는다. 방어 후에는 폴백 렌더 + warning이어야 한다(조용한 폴백 금지)."""

    def _deck(self, comparison):
        return {"meta": {"project": "P"}, "slides": [
            {"slide_id": 1, "role": "data", "template_id": "data_interpretation",
             "title": "지표", "message": "핵심", "bullets": [],
             "fields": {"metric": "성장률", "comparison": comparison, "interpretation": ["해석"]}},
        ]}

    def test_str_comparison_still_raises_from_r_data_itself(self):
        # r_data 단독 호출은 방어 전과 동일하게 AttributeError를 낸다 — 방어는 호출부(render())의 몫이다.
        slide, fields = {"title": "t"}, {"metric": "m", "comparison": "70% vs 30%", "interpretation": ["x"]}
        with self.assertRaises(AttributeError):
            htmlgen.r_data(slide, fields)

    @_requires_infomaster
    def test_str_comparison_falls_back_with_visible_warning_through_full_render(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "deck.html"
            rep = htmlgen.render_html(self._deck("70% vs 30%"), "infomaster", out)  # 방어 전엔 여기서 크래시
            self.assertTrue(out.is_file())
        self.assertEqual(1, len(rep["warnings"]))
        self.assertIn("렌더 실패", rep["warnings"][0])
        self.assertIn("AttributeError", rep["warnings"][0])

    @_requires_infomaster
    def test_valid_comparison_still_renders_chart(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "deck.html"
            rep = htmlgen.render_html(
                self._deck([{"label": "A", "value": 70}, {"label": "B", "value": 30}]),
                "infomaster", out)
        self.assertEqual([], rep["warnings"])

    def test_schema_block_documents_data_interpretation_shape(self):
        block = storyline_prompt.STORYLINE_SCHEMA_BLOCK
        self.assertIn("data_interpretation", block)
        self.assertIn('"comparison"', block)
        self.assertIn('"label"', block)
        self.assertIn('"value"', block)


class Stage9SlotPlacementPromptSmoke(unittest.TestCase):
    """W8-D2: 재현 — 슬롯 선언에 배치 CSS가 없으면 여러 슬롯이 본문 위에 쌓인다(overlap).
    프롬프트가 배치 CSS를 명시적으로 요구하는지 검증(계약은 텍스트지만 회귀 감지는 가능)."""

    def test_prompt_requires_placement_css_for_declared_slots(self):
        from proposal_pipeline import PROMPTS
        text = (PROMPTS / "stage9_design_director.md").read_text(encoding="utf-8")
        self.assertIn("#slide-N .dov-slot", text)
        self.assertIn("배치", text)


class DeckReviewRecollectSmoke(unittest.TestCase):
    """W8-B1: 재현 — deck_review.md가 수거 이후 사람 손으로 갱신되면(revise→approve) 낡은
    verdict가 영원히 남는다(재수거 경로가 없었다). mtime 비교로 재수거하되 계약 검증은 그대로 통과해야 한다."""

    VALID = ("# 덱 평가 — r\n\n## 총평\n" + "가" * 320 +
             "\n\n## 슬라이드별\n- slide 1: 문제\n\n## 리스크\n- 없음\n\n"
             "## 승인 권고\n- verdict: {v}\n- reasons: 이유\n")

    def _run_with_recorded_verdict(self, td, verdict):
        run = Path(td)
        old_stamp = (
            __import__("datetime").datetime.now() - __import__("datetime").timedelta(minutes=10)
        ).isoformat(timespec="seconds")
        state = pipeline_state._blank(run)
        state["stages"]["deck_review"] = {"at": old_stamp, "source": "recorded",
                                           "verdict": verdict, "chars": 500}
        (run / pipeline_state.STATE_NAME).write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        return run

    def test_verdict_recollected_when_file_updated_after_recording(self):
        with tempfile.TemporaryDirectory() as td:
            run = self._run_with_recorded_verdict(td, "revise")
            (run / "deck_review.md").write_text(self.VALID.format(v="approve"), encoding="utf-8")
            view = pipeline_state.resolve(run)
        self.assertEqual("approve", view["stages"]["deck_review"]["verdict"])
        self.assertIn("recollected_at", view["stages"]["deck_review"])

    def test_contract_violation_keeps_old_verdict_not_silently_updated(self):
        with tempfile.TemporaryDirectory() as td:
            run = self._run_with_recorded_verdict(td, "revise")
            (run / "deck_review.md").write_text("# 계약 위반\n너무 짧다.\n", encoding="utf-8")
            view = pipeline_state.resolve(run)
        self.assertEqual("revise", view["stages"]["deck_review"]["verdict"])
        self.assertNotIn("recollected_at", view["stages"]["deck_review"])

    def test_unchanged_file_does_not_recollect(self):
        with tempfile.TemporaryDirectory() as td:
            run = self._run_with_recorded_verdict(td, "revise")
            # 파일 없음 → 재수거 트리거 자체가 없어야 한다(recorded 그대로).
            view = pipeline_state.resolve(run)
        self.assertEqual("revise", view["stages"]["deck_review"]["verdict"])
        self.assertNotIn("recollected_at", view["stages"]["deck_review"])


class GatingRenderBytesRefreshSmoke(unittest.TestCase):
    """W8-B2: 재현 — stage9 --apply 후 gating_report.applied_axes는 갱신되지만
    render.html(bytes 등)은 render 시점 값에 낡은 채로 남는다(74867 vs 실제 86171B 실측)."""

    def _deck(self):
        return {"meta": {"project": "P"}, "slides": [
            {"slide_id": 1, "role": "data", "template_id": "data_interpretation",
             "title": "지표", "message": "핵심", "bullets": [],
             "fields": {"metric": "m", "comparison": [{"label": "A", "value": 1}],
                        "interpretation": ["x"]}},
        ]}

    @_requires_infomaster
    def test_apply_stage9_refreshes_render_html_bytes_not_just_applied_axes(self):
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            (run / "deck.json").write_text(json.dumps(self._deck(), ensure_ascii=False), encoding="utf-8")

            stale_rep = htmlgen.render_html(self._deck(), "infomaster", run / "deck.html")
            stale_bytes = stale_rep["bytes"]
            gating = {
                "applied_axes": {
                    "html": {"pack": "infomaster", "skins": [], "overrides": False,
                              "image_slots": 0, "manual_layer": False},
                    "pptx": None,
                },
                "render": {"html": stale_rep, "pptx": None},
            }
            (run / "gating_report.json").write_text(
                json.dumps(gating, ensure_ascii=False, indent=2), encoding="utf-8")

            overrides = {"version": 1, "slides": {"1": {
                "css": "#slide-1 .dov-cover{padding:2vw;border:1px solid red;display:block}"}}}
            (run / "design_overrides.json").write_text(
                json.dumps(overrides, ensure_ascii=False), encoding="utf-8")

            args = SimpleNamespace(overrides=None, pack="infomaster")
            rep, ov_path, _skins = proposal_pipeline.apply_stage9(run, args)
            proposal_pipeline._update_applied_axes(
                run, overrides_path=ov_path, html_path=Path(rep["out"]), render_rep=rep)

            report = json.loads((run / "gating_report.json").read_text(encoding="utf-8"))
            # bytes 규약은 프로젝트 전역과 동일하게 len(doc.encode("utf-8"))이다(rep["bytes"]) —
            # OS 파일 크기(stat().st_size)는 Windows에서 개행 변환(\n→\r\n)으로 더 커져 다른 수치다.
            self.assertEqual(rep["bytes"], report["render"]["html"]["bytes"])
            self.assertNotEqual(stale_bytes, report["render"]["html"]["bytes"])


class AppliedAxesPptxRasterSmoke(unittest.TestCase):
    """W8-B3: 재현 — ship --pptx-mode image가 만든 이미지 PPTX는 pptx_raster에만 기록되고
    gating_report.applied_axes.pptx는 계속 null이었다("경로별 실제 적용 축" 정의 위반)."""

    def _deck(self):
        return {"meta": {"project": "P"}, "slides": [
            {"slide_id": 1, "role": "data", "template_id": "data_interpretation",
             "title": "지표", "message": "핵심", "bullets": [],
             "fields": {"metric": "m", "comparison": [{"label": "A", "value": 1}],
                        "interpretation": ["x"]}},
        ]}

    @_requires_infomaster
    def test_image_mode_pptx_records_applied_axes_pptx_not_null(self):
        import rasterize
        if not rasterize.available():
            self.skipTest("playwright 미설치")
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            (run / "deck.json").write_text(json.dumps(self._deck(), ensure_ascii=False), encoding="utf-8")
            overrides = {"version": 1, "slides": {"1": {
                "image_slots": [{"id": "s1", "role": "mood"}]}}}
            (run / "design_overrides.json").write_text(
                json.dumps(overrides, ensure_ascii=False), encoding="utf-8")
            args = SimpleNamespace(overrides=None, pack="infomaster")
            rep, ov_path, _skins = proposal_pipeline.apply_stage9(run, args)
            gating = {"applied_axes": {
                "html": {"pack": "infomaster", "skins": [], "overrides": True, "image_slots": 1,
                          "manual_layer": False},
                "pptx": None,
            }}
            (run / "gating_report.json").write_text(
                json.dumps(gating, ensure_ascii=False, indent=2), encoding="utf-8")

            view = {"stages": {"render": {"pack": "infomaster", "skins": None}}}
            pptx_rep = proposal_pipeline._ship_pptx_image(run, view)
            report = json.loads((run / "gating_report.json").read_text(encoding="utf-8"))
        self.assertIsNotNone(report["applied_axes"]["pptx"])
        self.assertEqual("image", report["applied_axes"]["pptx"]["mode"])
        self.assertGreaterEqual(report["applied_axes"]["pptx"]["image_slots"], 1)
        self.assertTrue(report["applied_axes"]["pptx"]["overrides"])
        self.assertGreater(pptx_rep["slides"], 0)


class ShipNextExcludesExistingDerivativesSmoke(unittest.TestCase):
    """W8-B4: 재현 — 승인 완료 후 "다음"이 이미 만든 파생물(pptx/cinematic)도 계속 제안했다.
    실제 파일 존재로 판정한다(approve 단계 자기보고는 ship 호출마다 덮여 신뢰할 수 없다)."""

    def _approved_run(self, td):
        run = Path(td)
        pipeline_state.init(run, mode="direct", input_kind="brief", input_ref="x")
        pipeline_state.clear_checkpoint(run, "decision")
        pipeline_state.record(run, "render")
        pipeline_state.record(run, "review_resolve")
        pipeline_state.record(run, "design_brief")
        (run / "design_overrides.json").write_text('{"version":1,"slides":{}}', encoding="utf-8")
        pipeline_state.record(run, "stage9_apply")
        pipeline_state.clear_checkpoint(run, "design")
        pipeline_state.record(run, "approve")
        return run

    def test_no_derivatives_suggests_both(self):
        with tempfile.TemporaryDirectory() as td:
            run = self._approved_run(td)
            view = pipeline_state.resolve(run)
        self.assertEqual("done", view["next"]["kind"])
        self.assertIn("--cinematic", view["next"]["command"])
        self.assertIn("--pptx", view["next"]["command"])

    def test_pptx_already_made_is_excluded(self):
        with tempfile.TemporaryDirectory() as td:
            run = self._approved_run(td)
            (run / "deck.pptx").write_text("x", encoding="utf-8")
            view = pipeline_state.resolve(run)
        self.assertNotIn("--pptx", view["next"]["command"])
        self.assertIn("--cinematic", view["next"]["command"])

    def test_all_derivatives_made_reports_fully_done(self):
        with tempfile.TemporaryDirectory() as td:
            run = self._approved_run(td)
            (run / "deck.pptx").write_text("x", encoding="utf-8")
            (run / "deck.cinematic.html").write_text("x", encoding="utf-8")
            view = pipeline_state.resolve(run)
        self.assertNotIn("--pptx", view["next"]["command"])
        self.assertNotIn("--cinematic", view["next"]["command"])


class WireframeGateSmoke(unittest.TestCase):
    """③ go 자동 편입(2026-07-14): [3]와이어프레임은 decision 체크포인트(✋② 내용 동결)로
    게이트된다 — 동결 전 탐색 루프에선 next로 안 뜨고(탐색 보호), 청산 후에만 자동 진입.
    회귀 방지: STAGE_ORDER/라우팅을 만져 이 게이트가 조용히 깨지는 것을 잡는다."""

    def _at_wireframe_boundary(self, td, *, decision_cleared):
        run = Path(td)
        pipeline_state.init(run, mode="direct", input_kind="brief", input_ref="x")
        if decision_cleared:
            pipeline_state.clear_checkpoint(run, "decision")
        pipeline_state.record(run, "render")          # 콘텐츠 루프 통과("render" in stages)
        pipeline_state.record(run, "review_resolve")  # 해소 통과 → 다음은 [3] 경계
        return run

    def test_wireframe_gated_before_freeze(self):
        # 동결 전: 결정 체크포인트에서 멈춘다 — wireframe이 next가 아니다
        with tempfile.TemporaryDirectory() as td:
            view = pipeline_state.resolve(self._at_wireframe_boundary(td, decision_cleared=False))
        nxt = view["next"]
        self.assertEqual("checkpoint", nxt["kind"])
        self.assertEqual("decision", nxt.get("checkpoint"))
        self.assertNotIn(nxt.get("stage"), ("wireframe_bundle", "wireframe_apply"))

    def test_wireframe_is_next_after_freeze(self):
        # 청산 후: [3] 뼈대(wireframe_bundle)가 자동 next로 뜬다
        with tempfile.TemporaryDirectory() as td:
            view = pipeline_state.resolve(self._at_wireframe_boundary(td, decision_cleared=True))
        self.assertEqual("wireframe_bundle", view["next"].get("stage"))


class ExampleDataPolicySmoke(unittest.TestCase):
    """W9: 예시 데이터 정책(창작금지의 정교화) + 청중 계약.

    재현 = 구조 슬라이드를 '예시'로 명시하면 (①렌더 라벨 ②자동 태그 ③ship 경고)의 3중
    안전장치가 걸리고, W5 해소지 fact_supplied가 예시 마크까지 제거해야 한다. 예시 없는 덱은
    바이트 불변. 청중 계약 = '가격 배점 20%' 내부 전략이 슬라이드로 유출되지 않도록 프롬프트가 막는다.
    """

    LABEL = "예시 데이터"
    REPL = "실데이터로 교체 필요"
    PRICE_LEAK = "가격 배점 20%"

    def _example_storyline(self):
        return {"meta": {"project": "P"}, "slides": [
            {"n": 1, "section": "표지", "title": "표지", "message": "M", "bullets": []},
            {"n": 2, "section": "데이터", "title": "시장", "message": "규모",
             "template_id": "data_interpretation", "example": True,
             "fields": {"metric": "m", "comparison": [{"label": "A", "value": 70},
                                                       {"label": "B", "value": 30}],
                        "interpretation": ["예시 해석"]}},
        ]}

    def _render_bytes(self, deck):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "deck.html"
            htmlgen.render_html(deck, "infomaster", out)
            return out.read_bytes()

    # --- 계약 & 안전장치 ① 렌더 라벨 / ② 자동 태그 ---
    def test_example_flag_survives_adapt_and_only_when_true(self):
        deck = _adapt.adapt_storyline(self._example_storyline(), pack="infomaster")
        self.assertIs(True, deck["slides"][1].get("example"))
        self.assertNotIn("example", deck["slides"][0])   # false는 키 자체를 심지 않는다(바이트 보존)

    def test_bind_auto_tags_example_slide_idempotently(self):
        deck = _adapt.adapt_storyline(self._example_storyline(), pack="infomaster")
        templates = _ingest._load_templates("infomaster")
        rep1 = _bind.bind_deck(deck, templates)
        self.assertEqual(1, rep1["example_tagged"])
        self.assertIn(_bind.EXAMPLE_REVIEW_TAG, deck["slides"][1]["review_needed"])
        self.assertIn(self.REPL, _bind.EXAMPLE_REVIEW_TAG)
        rep2 = _bind.bind_deck(deck, templates)
        self.assertEqual(0, rep2["example_tagged"])       # 이미 붙은 태그는 다시 안 붙인다

    @_requires_infomaster
    def test_render_stamps_visual_label_bytes(self):
        deck = _adapt.adapt_storyline(self._example_storyline(), pack="infomaster")
        _bind.bind_deck(deck, _ingest._load_templates("infomaster"))
        html = self._render_bytes(deck)
        self.assertIn(self.LABEL.encode("utf-8"), html)   # "예시 데이터" 라벨 바이트 존재
        self.assertIn(b"example-watermark", html)         # 워터마크 CSS도 이 덱에만 실린다

    # --- 안전장치 ③ 교체: W5 fact_supplied가 예시 마크 제거(불변식 유지) ---
    @_requires_infomaster
    def test_fact_supplied_clears_example_mark_and_label(self):
        deck = _adapt.adapt_storyline(self._example_storyline(), pack="infomaster")
        _bind.bind_deck(deck, _ingest._load_templates("infomaster"))
        doc = {"schema_version": 1, "items": [
            {"slide_id": 2, "tag": _bind.EXAMPLE_REVIEW_TAG, "decision": "fact_supplied",
             "fact": {"metric": "실측", "comparison": [{"label": "A", "value": 55}]},
             "target": {"kind": "field", "name": "comparison"}}]}
        rep = review_resolve.apply(deck, doc, binders=_bind.BINDERS)
        self.assertEqual(1, rep["tags_removed"])
        self.assertTrue(rep["applied"][0].get("example_cleared"))
        self.assertNotIn("example", deck["slides"][1])           # 마크 제거
        self.assertNotIn(_bind.EXAMPLE_REVIEW_TAG, deck["slides"][1]["review_needed"])
        self.assertNotIn(self.LABEL.encode("utf-8"), self._render_bytes(deck))  # 라벨도 사라진다

    def test_no_basis_confirmed_keeps_example_mark(self):
        """근거 없음 확정은 태그만 지운다 — 예시 마크(라벨/경고)는 유지(불변식 비대칭)."""
        deck = _adapt.adapt_storyline(self._example_storyline(), pack="infomaster")
        _bind.bind_deck(deck, _ingest._load_templates("infomaster"))
        doc = {"schema_version": 1, "items": [
            {"slide_id": 2, "tag": _bind.EXAMPLE_REVIEW_TAG, "decision": "no_basis_confirmed"}]}
        rep = review_resolve.apply(deck, doc, binders=_bind.BINDERS)
        self.assertEqual(1, rep["tags_removed"])
        self.assertIsNone(rep["applied"][0].get("example_cleared"))
        self.assertIs(True, deck["slides"][1].get("example"))    # 예시는 유지된다

    def test_example_mark_not_cleared_without_recorded_decision(self):
        """불변식: 사람 결정 없으면 예시 마크도 태그도 그대로(창작금지의 대칭)."""
        deck = _adapt.adapt_storyline(self._example_storyline(), pack="infomaster")
        _bind.bind_deck(deck, _ingest._load_templates("infomaster"))
        rep = review_resolve.apply(deck, {"schema_version": 1, "items": []}, binders=_bind.BINDERS)
        self.assertEqual(0, rep["tags_removed"])
        self.assertIs(True, deck["slides"][1].get("example"))

    # --- 안전장치 ④ 관측 + 바이트 불변 ---
    @_requires_infomaster
    def test_plain_deck_has_no_example_markup(self):
        """예시 없는 덱: 라벨·배지 CSS 어느 것도 실리지 않는다(바이트 불변 보증)."""
        plain = {"meta": {"project": "P"}, "slides": [
            {"n": 1, "section": "표지", "title": "표지", "message": "M", "bullets": ["a"]}]}
        deck = _adapt.adapt_storyline(plain, pack="infomaster")
        _bind.bind_deck(deck, _ingest._load_templates("infomaster"))
        html = self._render_bytes(deck)
        self.assertNotIn(self.LABEL.encode("utf-8"), html)
        self.assertNotIn(b"example-badge", html)

    # --- 청중 계약: 내부 배점표 유출 차단 ---
    def test_prompt_carries_audience_contract_against_score_leak(self):
        block = storyline_prompt.STORYLINE_SCHEMA_BLOCK
        self.assertIn(self.PRICE_LEAK, block)         # 유출 사례를 반례로 명시
        self.assertIn("배점", block)
        self.assertIn("수신 기관", block)

    def test_prompt_carries_example_data_policy(self):
        block = storyline_prompt.STORYLINE_SCHEMA_BLOCK
        self.assertIn('"example": true', block)
        self.assertIn(self.REPL, block)
        self.assertIn("예시임을 명시", block)          # 창작금지 개정 문구


class SkeletonReverseProposalSmoke(unittest.TestCase):
    """W10: 탐색 루프 시작 = 백지가 아니라 역제안(표준 시나리오 더미 즉시 렌더·0토큰)."""

    def test_generator_marks_every_slide_as_example_in_sequence(self):
        sc = skeleton.load_scenario(None)                 # 기본 시나리오(public_proposal)
        doc = skeleton.build_skeleton(sc, project="[예시] 테스트")
        self.assertTrue(doc["meta"]["skeleton"])
        self.assertGreaterEqual(len(doc["slides"]), 1)
        for i, s in enumerate(doc["slides"], 1):
            self.assertEqual(i, s["n"])                    # 연속 번호
            self.assertTrue(s["example"])                  # 전 장표 예시(W9 3중 안전장치 진입)
            self.assertEqual([skeleton.EXAMPLE_FLAG], s["flag"])

    def test_unknown_scenario_is_a_surfaced_error_not_silent(self):
        with self.assertRaises(skeleton.SkeletonError):
            skeleton.load_scenario("does_not_exist")

    def test_structure_block_injects_confirmed_shape_for_fill_handoff(self):
        sc = skeleton.load_scenario(None)
        doc = skeleton.build_skeleton(sc)
        block = skeleton.structure_block(doc)
        self.assertIn("확정된 스켈레톤 구조", block)          # 채움 핸드오프에 구조 주입
        self.assertIn("슬라이드 수·순서", block)
        for s in doc["slides"]:                            # 사용자가 뺀/바꾼 장표가 그대로 반영
            self.assertIn(f"슬라이드 {s['n']}", block)

    def test_go_skeleton_pauses_once_and_writes_editable_file(self):
        """역제안 정지: _go_skeleton은 True(1회 멈춤)를 돌려주고 skeleton.json을 쓴다(편집 UI)."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            run.mkdir()
            pipeline_state.init(run, mode="direct", input_kind="brief", input_ref="demo.md")
            args = SimpleNamespace(scenario=None, pack="infomaster", skins=None)
            with mock.patch.object(proposal_pipeline, "render_run") as render:
                paused = proposal_pipeline._go_skeleton(run, args)
            self.assertTrue(paused)                        # 사용자가 모양을 볼 틈에 정지
            self.assertTrue(render.called)                 # 더미를 즉시 렌더(역제안)
            self.assertTrue(skeleton.skeleton_path(run).is_file())  # 파일이 편집 UI


class ImageFormatFreedomSmoke(unittest.TestCase):
    """결정 5: 포맷은 내용이 정한다 — jpg/jpeg를 1급으로(예전엔 svg로 강등). 이모지 금지·팔레트 전달."""

    def test_jpg_and_jpeg_are_first_class_raster_not_downgraded_to_svg(self):
        for f in ("jpg", "jpeg", "JPG", ".jpg", "png"):
            self.assertTrue(image_slots._is_raster(image_slots._slot_format({"format": f})))
        self.assertEqual("jpg", image_slots._slot_format({"format": "JPG"}))
        self.assertEqual("svg", image_slots._slot_format({"format": "webp"}))   # 미지원 → svg 폴백
        self.assertEqual("svg", image_slots._slot_format({}))

    def test_raster_runner_contract_writes_jpg_file_and_ignores_return(self):
        """래스터 계약(png/jpg/jpeg): 러너가 target_path에 파일을 쓴다. 반환값 아닌 파일로 검증."""
        run = tempfile.mkdtemp()
        try:
            ov = {"version": 1, "slides": {"1": {"image_slots": [
                {"id": "bg", "role": "mood", "layer": "background", "format": "jpg",
                 "prompt": "안동 한옥 배경", "treatment": "오버레이 55%"}]}}}

            def raster_runner(prompt, meta):
                # 실 Codex 러너처럼 target_path에 파일을 쓰고 자기보고는 무의미한 텍스트만 반환.
                Path(meta["target_path"]).write_bytes(b"\xff\xd8\xff\xe0fake-jpeg-bytes")
                self.assertEqual("jpg", meta["format"])
                self.assertIn("JPG", prompt)              # 포맷이 프롬프트에 명시
                self.assertIn("이모지", prompt)           # 이모지 금지 계약
                return "다른 출력"
            rep = image_slots.fill_images(ov, run, tier=2, runner=raster_runner,
                                          palette={"navy": "#1E4A8C"})
            self.assertEqual(["slide1:bg"], rep["generated"])
            asset = image_slots.slot_asset_path(run, "1", "bg", fmt="jpg")
            self.assertTrue(asset.exists() and asset.stat().st_size > 0)
            self.assertEqual(".jpg", asset.suffix)
        finally:
            shutil.rmtree(run, ignore_errors=True)

    def test_raster_degrades_when_runner_writes_nothing(self):
        run = tempfile.mkdtemp()
        try:
            ov = {"version": 1, "slides": {"1": {"image_slots": [
                {"id": "bg", "role": "mood", "format": "jpg", "prompt": "산맥 실루엣"}]}}}
            rep = image_slots.fill_images(ov, run, tier=2, runner=lambda p, m: "경로만",
                                          allow_generate=True)
            self.assertEqual(["slide1:bg"], rep["degraded"])   # 파일 없음 → degrade(자기보고 불신)
        finally:
            shutil.rmtree(run, ignore_errors=True)

    @_requires_infomaster
    def test_palette_from_skin_tokens_feeds_prompt(self):
        pal = proposal_pipeline._skin_palette("infomaster")
        self.assertIn("navy", pal)
        prompt = image_slots.build_fill_prompt(
            {"id": "i", "role": "conceptual", "format": "svg"}, palette=pal)
        self.assertIn(pal["navy"], prompt)                 # 스킨 토큰이 프롬프트 팔레트에
        self.assertIn("이모지", prompt)                    # 이모지 금지


class LayeredBackgroundSmoke(unittest.TestCase):
    """결정 6: layer=background 선언 계약 + 가독성 실측 대체(선언만으로 pass 금지)."""

    def test_background_slot_renders_layer_marker_and_scrim(self):
        h = image_slots.render_slot_html(
            {"id": "bg", "role": "mood", "layer": "background", "treatment": "오버레이"},
            asset_src="stage9_design/slots/slide1_bg.jpg")
        self.assertIn('data-layer="background"', h)        # probe가 읽는 계약 표면
        self.assertIn("dov-slot--bg", h)
        self.assertIn("dov-slot__scrim", h)                # treatment의 실체(DOM 오버레이)

    def test_foreground_default_has_no_background_markers(self):
        h = image_slots.render_slot_html({"id": "c", "role": "conceptual"},
                                         asset_src="x.png")
        self.assertNotIn("data-layer", h)
        self.assertNotIn("dov-slot__scrim", h)

    def test_validator_requires_treatment_for_declared_background(self):
        import overrides as ov_mod
        deck = {"slides": [{"slide_id": 1, "title": "표지"}]}
        bad = {"version": 1, "slides": {"1": {"image_slots": [
            {"id": "x", "role": "mood", "layer": "background"}]}}}     # treatment 없음
        errs = ov_mod.validate_overrides(bad, deck)
        self.assertTrue(any("treatment 필수" in e for e in errs))
        ok = {"version": 1, "slides": {"1": {"image_slots": [
            {"id": "x", "role": "mood", "layer": "background", "treatment": "오버레이 55%"}]}}}
        self.assertEqual([], ov_mod.validate_overrides(ok, deck))

    def test_validator_rejects_bad_format_and_layer(self):
        import overrides as ov_mod
        deck = {"slides": [{"slide_id": 1, "title": "표지"}]}
        errs = ov_mod.validate_overrides({"version": 1, "slides": {"1": {"image_slots": [
            {"id": "x", "role": "mood", "format": "webp", "layer": "middle"}]}}}, deck)
        self.assertTrue(any("format" in e for e in errs))
        self.assertTrue(any("layer" in e for e in errs))


class LayoutProbeW11Smoke(unittest.TestCase):
    """결정 6: probe 확장 — 디렉터 장식의 텍스트 가림 + 선언 배경의 가독성 실측."""

    _BASE = ("section.slide{position:relative;width:1280px;height:720px;overflow:hidden;"
             "background:#fff}.msg{position:absolute;top:340px;left:200px;width:500px;"
             "font-size:40px;color:#fff}")
    _IMG = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' "
            "height='10'%3E%3Crect width='10' height='10' fill='%23333'/%3E%3C/svg%3E")

    def _probe(self, body_css, section):
        import layout_probe
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "deck.html"
            p.write_text(f"<!doctype html><html><head><style>{self._BASE}{body_css}</style>"
                         f"</head><body>{section}</body></html>", encoding="utf-8")
            return layout_probe.probe_html(p)

    def test_director_decoration_over_text_is_detected(self):
        import layout_probe
        if not layout_probe.available():
            self.skipTest("playwright 미설치 — 브라우저 실측 불가")
        css = ".dov-deco{position:absolute;top:330px;left:180px;width:520px;height:90px;background:#F37321;z-index:5}"
        sec = ('<section class="slide" id="slide-5"><div class="msg" style="color:#111">'
               '전환 이제 비전으로</div><div class="dov-deco"></div></section>')
        rep = self._probe(css, sec)
        self.assertEqual("warn", rep["status"])
        self.assertIn("decoration_occlusion", rep["slides"][0]["flags"])

    def test_declared_background_without_treatment_is_flagged(self):
        import layout_probe
        if not layout_probe.available():
            self.skipTest("playwright 미설치 — 브라우저 실측 불가")
        css = (".dov-slot--bg{position:absolute;inset:0;z-index:0}"
               ".dov-slot--bg img{width:100%;height:100%;object-fit:cover}"
               ".dov-slot__scrim{position:absolute;inset:0;background:none}")   # 스크림 죽임
        sec = (f'<section class="slide" id="slide-1">'
               f'<div class="dov-slot dov-slot--bg" data-layer="background" data-treatment="선언만">'
               f'<img src="{self._IMG}"/><div class="dov-slot__scrim" aria-hidden="true"></div></div>'
               f'<div class="msg">배경 위 한 문장</div></section>')
        rep = self._probe(css, sec)
        self.assertIn("background_no_treatment", rep["slides"][0]["flags"])
        self.assertEqual([], rep["slides"][0]["content_overlaps"])   # 배경은 겹침 결함에서 제외

    def test_declared_background_with_real_scrim_passes(self):
        import layout_probe
        if not layout_probe.available():
            self.skipTest("playwright 미설치 — 브라우저 실측 불가")
        css = (".dov-slot--bg{position:absolute;inset:0;z-index:0}"
               ".dov-slot--bg img{width:100%;height:100%;object-fit:cover}"
               ".dov-slot__scrim{position:absolute;inset:0;"
               "background:linear-gradient(180deg,rgba(5,5,5,.2),rgba(5,5,5,.6))}")
        sec = (f'<section class="slide" id="slide-1">'
               f'<div class="dov-slot dov-slot--bg" data-layer="background" data-treatment="오버레이 55%">'
               f'<img src="{self._IMG}"/><div class="dov-slot__scrim" aria-hidden="true"></div></div>'
               f'<div class="msg">배경 위 한 문장</div></section>')
        rep = self._probe(css, sec)
        self.assertNotIn("background_no_treatment", rep["slides"][0]["flags"])


class HeroRhythmSmoke(unittest.TestCase):
    """결정 1: hero 리듬 = 스토리 피크 기반(상한 2~3). '밋밋→hero' 폐기(리듬 사망 방지)."""

    def _deck(self):
        titles = ["표지", "목차", "사업 배경", "현황 문제", "추진 전략", "차별화 방안",
                  "핵심 약속", "추진 일정", "기대효과", "조직", "마무리"]
        return {"slides": [{"slide_id": i, "role": t, "title": t, "body": ["a"],
                            "key_message": "짧", "fields": {}} for i, t in enumerate(titles, 1)]}

    def test_thin_slides_do_not_all_become_hero(self):
        with tempfile.TemporaryDirectory() as td:
            brief = design_brief.build_default(Path(td), self._deck())
        heroes = [r for r in brief["page_rhythm"]["slides"] if r["density"] == "hero"]
        self.assertLessEqual(len(heroes), design_brief._HERO_CAP)   # 상한 준수(리듬 생존)
        self.assertGreaterEqual(len(heroes), 1)
        ids = {r["slide_id"] for r in heroes}
        self.assertIn(1, ids)                                       # 표지 = 스토리 피크
        self.assertIn(7, ids)                                       # 핵심 약속 = 스토리 피크

    def test_hero_background_is_candidate_not_auto_live_slot(self):
        """결정 2026-07-15: hero 배경은 **자동 라이브 슬롯이 아니라 제안(candidate)** 으로만 표면화.
        빈 프롬프트 자동 슬롯이 제네릭을 뽑거나 디렉터 선언 배경을 조용히 덮던 문제를 원천 차단."""
        with tempfile.TemporaryDirectory() as td:
            brief = design_brief.build_default(Path(td), self._deck())
        plan = brief["image_slots_plan"]
        self.assertEqual([], plan["slots"])                        # 자동 라이브 슬롯 0(주입 없음)
        cands = plan["background_candidates"]
        self.assertTrue(cands)                                     # 대신 제안으로 표면화
        for c in cands:                                            # 권장 연출 = 배경 이미지(결정 1·5·6)
            self.assertEqual("background", c["suggested_layer"])
            self.assertEqual("jpg", c["suggested_format"])
            self.assertTrue(c["suggested_treatment"])
            self.assertNotIn("id", c)                              # 라이브 슬롯 id 없음(sync 대상 아님)

    def test_no_peak_vocab_means_no_forced_hero(self):
        """피크 어휘가 없으면 hero 0 — 얇다고 hero로 승격하지 않는다(폐기된 규칙 회귀 감지)."""
        deck = {"slides": [{"slide_id": 1, "role": "일정", "title": "추진 일정",
                            "body": ["a"], "key_message": "짧", "fields": {}}]}
        with tempfile.TemporaryDirectory() as td:
            brief = design_brief.build_default(Path(td), deck)
        self.assertEqual([], [r for r in brief["page_rhythm"]["slides"]
                              if r["density"] == "hero"])


class W12GatePromotionSmoke(unittest.TestCase):
    """W12: 실측 게이트 승격 — 실결함 계열 flag가 조용한 warn을 지나가지 못하게 1급 표시.

    마찰 로그 핵심 교훈: 실측 게이트가 실결함을 잡았으나(warn) 비차단이라 조용히 통과 —
    육안 검증 없었으면 놓칠 뻔. 여기서 그 '조용한 통과'가 소멸했음을 회귀로 고정한다.
    """

    def _row(self, sid, flags):
        return {"slide_id": sid, "flags": flags, "overflow_px": 0,
                "content_overlaps": [], "occlusions": []}

    def _browser(self, *rows):
        return {"status": "warn", "viewport": {"width": 1280, "height": 720},
                "summary": {"slides": len(rows)}, "slides": list(rows)}

    def test_repair_targets_keeps_only_real_defect_flags(self):
        import layout_probe
        browser = self._browser(
            self._row("1", ["background_no_treatment"]),
            self._row("5", ["decoration_occlusion", "slot_occlusion"]),
            self._row("7", ["overflow_measured"]),
            # slot_overlaps_content는 더 보수적 신호 — 수리 대상에서 제외한다.
            self._row("9", ["slot_overlaps_content"]),
            self._row("3", []),
        )
        targets = layout_probe.repair_targets(browser)
        ids = [t["slide_id"] for t in targets]
        self.assertEqual(["1", "5", "7"], ids)                 # 9(overlaps_content)·3(무결) 제외
        self.assertIn("slot_occlusion", targets[1]["flags"])   # 5는 decoration+slot 둘 다 유효

    def test_unmeasured_browser_yields_no_repair_targets(self):
        import layout_probe
        self.assertEqual([], layout_probe.repair_targets(None))
        self.assertEqual([], layout_probe.repair_targets(
            {"status": "unmeasured", "reason": "playwright 미설치", "slides": []}))

    def _gate_with_defects(self, run):
        import design_checks
        browser = self._browser(self._row("1", ["background_no_treatment"]),
                                 self._row("5", ["decoration_occlusion"]))
        # 정적 계층은 실제 계산본을 써서 _print_design_checks가 읽는 요약 키를 모두 채운다.
        checks = design_checks.compute_design_checks(
            "<html><body><section id='slide-1' class='slide'><p>x</p></section></body></html>")
        checks = design_checks.attach_browser_layer(checks, browser)
        (run / "gating_report.json").write_text(
            json.dumps({"design_checks": checks}, ensure_ascii=False, indent=2), encoding="utf-8")

    def test_design_defect_warning_is_surfaced_in_status(self):
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            self._gate_with_defects(run)
            warns = pipeline_state._design_defect_warnings(run)
        self.assertTrue(warns)
        self.assertIn("수리 대상 2건", warns[0])
        self.assertIn("slide 1", warns[0])
        self.assertIn("slide 5", warns[0])

    def test_no_gating_report_means_no_defect_warning(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual([], pipeline_state._design_defect_warnings(Path(td)))

    def test_resolve_carries_the_defect_warning(self):
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            self._gate_with_defects(run)
            view = pipeline_state.resolve(run)
        self.assertTrue(any("수리 대상 2건" in w for w in view["warnings"]))

    def test_stage9_apply_prints_repair_targets_first_class(self):
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            self._gate_with_defects(run)
            buf = io.StringIO()
            with mock.patch("sys.stdout", buf):
                proposal_pipeline._print_design_checks(run)
            out = buf.getvalue()
        self.assertIn("수리 대상 2건", out)                     # 1급 표시(조용한 warn 아님)

    def test_deck_review_bundle_foregrounds_repair_targets(self):
        browser = self._browser(self._row("1", ["background_no_treatment"]))
        block = "\n".join(deck_review._render_browser_layer(browser))
        self.assertIn("수리 대상 1건", block)


class W13ManualLayerDiffSmoke(unittest.TestCase):
    """W13(결정 7): Claude Design 자유편집 가드를 차단에서 표면화로 — freeze는 항상 진행,
    변경 명세만 diff로 남긴다. '차단이 자유를 되조인다'는 기각(선택지 b)의 반대편 회귀."""

    def _deck(self):
        return {"slides": [{
            "slide_id": "1",
            "title": "[예시] 표지 이미지 주제",
            "key_message": "핵심 메시지 문장입니다 충분히 길게",
            "review_needed": ["[예시] 표지 이미지 주제"],
        }]}

    def test_fact_deletion_is_recorded_but_does_not_block_freeze(self):
        import overrides as ov_mod
        deck = self._deck()
        baseline = "<html><body><h1>[예시] 표지 이미지 주제</h1><p>핵심 메시지 문장입니다 충분히 길게</p></body></html>"
        edited = "<html><body><p>핵심 메시지 문장입니다 충분히 길게</p></body></html>"  # 제목 삭제
        diff = ov_mod.manual_layer_diff(edited, deck, baseline)
        self.assertEqual(1, len(diff["removed"]))
        self.assertTrue(diff["removed"][0]["review_flag"])       # review_needed [예시]와 겹침
        self.assertEqual(0, len(diff["added"]))
        md = ov_mod.render_manual_layer_diff_md(diff)
        self.assertIn("삭제 1건", md)
        self.assertIn("예시 태그 겹침", md)

    def test_no_change_reports_zero_explicitly(self):
        import overrides as ov_mod
        deck = self._deck()
        baseline = "<html><body><h1>[예시] 표지 이미지 주제</h1></body></html>"
        diff = ov_mod.manual_layer_diff(baseline, deck, baseline)
        self.assertEqual([], diff["removed"])
        self.assertEqual([], diff["added"])
        md = ov_mod.render_manual_layer_diff_md(diff)
        self.assertIn("변경 0건", md)                             # 빈 파일 금지 — 명시적으로 0건 기록

    def test_added_text_is_detected_by_reverse_comparison(self):
        import overrides as ov_mod
        deck = self._deck()
        baseline = "<html><body><h1>[예시] 표지 이미지 주제</h1></body></html>"
        edited = ("<html><body><h1>[예시] 표지 이미지 주제</h1>"
                  "<p>출처 없이 새로 끼워넣은 문장입니다 테스트용</p></body></html>")
        diff = ov_mod.manual_layer_diff(edited, deck, baseline)
        self.assertEqual([], diff["removed"])
        self.assertEqual(1, len(diff["added"]))
        self.assertIn("새로 끼워넣은", diff["added"][0]["text"])
        self.assertFalse(diff["added"][0]["review_flag"])         # review_needed와 안 겹침 → 확인 필요 태그

    def test_manual_layer_diff_warning_surfaces_only_when_nonzero(self):
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            self.assertEqual([], pipeline_state._manual_layer_diff_warning(run))  # 파일 없음
            (run / "manual_layer_diff.md").write_text(
                "# ...\n\n변경 0건 — 편집본이 베이스라인 대비 사실 텍스트를 삭제·추가하지 않았다.\n",
                encoding="utf-8")
            self.assertEqual([], pipeline_state._manual_layer_diff_warning(run))  # 0건은 경고 아님
            (run / "manual_layer_diff.md").write_text(
                "# ...\n\n삭제 1건 · 추가 0건\n", encoding="utf-8")
            warns = pipeline_state._manual_layer_diff_warning(run)
            self.assertTrue(warns)
            self.assertIn("결정 7", warns[0])


class W14SelectionProvenanceSmoke(unittest.TestCase):
    """W14(결정 8): 공고 선택 출처(selected_by) 기록·표면화 — 무엇에 입찰하나는 사람 전속 판단.
    차단 없이 기록만 하고, agent/unspecified만 1급 경고로 띄운다. 기대값은 라이브 검증
    run 3종(workspace/runs/w14_test_agent·dashboard·unspecified)의 selection 블록과 동일."""

    def _start(self, td, bid, *, selected_by=None, feedback=None):
        """실제 start_cmd를 임시 REPO_ROOT/RUNS로 관통 — 자동 실측(파일 대조)까지 태운다."""
        root = Path(td)
        runs = root / "workspace" / "runs"
        runs.mkdir(parents=True)
        if feedback is not None:
            (root / "dashboard").mkdir()
            (root / "dashboard" / "feedback.json").write_text(
                json.dumps(feedback, ensure_ascii=False), encoding="utf-8")
        args = SimpleNamespace(bid=bid, brief=None, mode="direct",
                               run_name=None, selected_by=selected_by)
        buf = io.StringIO()
        with mock.patch.object(proposal_pipeline, "REPO_ROOT", root), \
             mock.patch.object(proposal_pipeline, "RUNS", runs), \
             mock.patch("sys.stdout", buf):
            proposal_pipeline.start_cmd(args)
        run = next(runs.iterdir())
        state = json.loads((run / pipeline_state.STATE_NAME).read_text(encoding="utf-8"))
        return run, state, buf.getvalue()

    def test_agent_selection_is_recorded_and_warned_first_class(self):
        with tempfile.TemporaryDirectory() as td:
            run, state, out = self._start(td, "TEST-W14-AGENT-001", selected_by="agent")
            self.assertEqual({"selected_by": "agent", "bid": "TEST-W14-AGENT-001",
                              "feedback_match": False}, state["selection"])
            view = pipeline_state.resolve(run)
        self.assertTrue(any("공고 선택 출처=agent" in w for w in view["warnings"]),
                        msg=str(view["warnings"]))       # status/go가 읽는 경고에 1급 노출
        self.assertIn("공고 선택 출처=agent", out)        # start 직후 status 출력에도 즉시 표시

    def test_feedback_go_bid_auto_measures_dashboard_and_stays_silent(self):
        feedback = {"R26BK01608833-000": {"decision": "go"},
                    "R26BK-OTHER-000": {"decision": "no_go"}}
        with tempfile.TemporaryDirectory() as td:
            run, state, out = self._start(td, "R26BK01608833-000", feedback=feedback)
            self.assertEqual("dashboard", state["selection"]["selected_by"])
            self.assertIs(True, state["selection"]["feedback_match"])  # 자기보고 아님 — 파일 대조 실측
            view = pipeline_state.resolve(run)
        self.assertFalse(any("공고 선택 출처" in w for w in view["warnings"]),
                         msg=str(view["warnings"]))       # 사람 Go 기록 있는 bid는 경고 침묵
        self.assertNotIn("[!] 누가 골랐는지", out)

    def test_unrecorded_bid_defaults_to_unspecified_with_notice(self):
        with tempfile.TemporaryDirectory() as td:
            run, state, out = self._start(td, "TEST-W14-NOFEEDBACK-001")  # feedback.json 자체가 없음
            self.assertEqual("unspecified", state["selection"]["selected_by"])
            self.assertIs(False, state["selection"]["feedback_match"])
            view = pipeline_state.resolve(run)
        self.assertIn("누가 골랐는지 기록되지 않음", out)   # start 직후 안내
        self.assertTrue(any("--selected-by user" in w for w in view["warnings"]),
                        msg=str(view["warnings"]))        # status에도 명시 유도 경고


class W15MessageMapSmoke(unittest.TestCase):
    """W15(결정 9①③④): message_map을 1급 산출물로 배선 — 메시지 우선 공정.

    검증 철학(결정 7~8): 구조 위반(governing 0/2+)만 차단, 나머지는 표면화(경고 1급).
    스토리라인 핸드오프에 message_map을 메시지 계약으로 주입한다."""

    def _map(self, *, governing="발주처의 신뢰 회복을 위한 통합 소통체계", axes=2, empty=False):
        ax = []
        for i in range(1, axes + 1):
            ax.append({
                "id": f"axis{i}", "message": f"하위 메시지 {i}",
                "evidence_slots": [{
                    "type": "데이터", "desc": f"근거 {i}",
                    "status": "empty" if empty else "filled",
                    "source": None if empty else "출처",
                }],
            })
        return {"governing_message": governing, "strategy_axes": ax,
                "audience_note": "심사위원은 실현가능성을 본다"}

    def _write_map(self, run, doc):
        run.mkdir(parents=True, exist_ok=True)
        message_map.map_path(run).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

    def test_two_governing_messages_is_a_hard_block(self):
        """① governing 2개 → 오류(구조 위반이라 이것만 차단)."""
        doc = self._map(governing=["주장 A", "주장 B"])          # 2개
        errors, _ = message_map.validate(doc)
        self.assertTrue(any("정확히 1개" in e for e in errors), msg=str(errors))
        self.assertFalse(message_map.gating_block(doc)["governing_ok"])
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            self._write_map(run, doc)
            with self.assertRaises(proposal_pipeline.PipelineInputError):
                proposal_pipeline._go_message_map_collect(run, SimpleNamespace())

    def test_five_axes_is_surfaced_as_warning_not_blocked(self):
        """② 축 5개 → 경고 1급 표면화(차단 없음)."""
        doc = self._map(axes=5)
        errors, warns = message_map.validate(doc)
        self.assertEqual([], errors)                              # 차단 아님
        self.assertTrue(any("전략 축 5개" in w for w in warns), msg=str(warns))
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            self._write_map(run, doc)
            view = pipeline_state.resolve(run)
        self.assertTrue(any("전략 축 5개" in w for w in view["warnings"]), msg=str(view["warnings"]))

    def test_empty_slot_is_tagged_review_needed(self):
        """③ empty 슬롯 → review_needed 계열로 표면화(창작금지 대칭·차단 없음)."""
        doc = self._map(empty=True)
        self.assertEqual(2, message_map.gating_block(doc)["slots"]["empty"])
        self.assertEqual(2, len(message_map.empty_slots(doc)))
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            self._write_map(run, doc)
            view = pipeline_state.resolve(run)
            buf = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_record_state"), \
                 mock.patch("sys.stdout", buf):
                proposal_pipeline._go_message_map_collect(run, SimpleNamespace())
        self.assertTrue(any("empty" in w and "검토요망" in w for w in view["warnings"]),
                        msg=str(view["warnings"]))
        self.assertIn("[검토요망]", buf.getvalue())               # collect도 검토요망으로 노출

    @_requires_infomaster
    def test_storyline_handoff_injects_axis_contract(self):
        """④ 스토리라인 핸드오프에 message_map(축 계약)이 주입된다."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            run.mkdir(parents=True)
            pipeline_state.init(run, mode="direct", input_kind="brief", input_ref="demo.md")
            (run / "brief.md").write_text("발주처 요구사항 문서", encoding="utf-8")
            self._write_map(run, self._map(axes=3))
            out = proposal_pipeline.bundle_storyline_from_brief(
                run, SimpleNamespace(pack="infomaster"))
            text = out.read_text(encoding="utf-8")
        self.assertIn("메시지 계약", text)                        # 계약 헤더
        self.assertIn("발주처의 신뢰 회복", text)                 # governing 주입
        self.assertIn("axis3", text)                              # 축 id 주입
        self.assertIn("축의 id를 함께 명시", text)                # 슬라이드 message→axis 지시


class W16SkeletonSubordinationSmoke(unittest.TestCase):
    """W16(결정 9①④⑤): 스켈레톤·장표 도출을 message_map에 종속화 + 대목차 의무 슬롯 + 분량 리듬.

    ① map 있으면 축별 조립+supports_axis 운반 ② map 없으면 기존 경로 바이트 동일
    ③ 기본 시나리오에 closing_matrix 부재+G6 존재 ④ 분량 밴드 위반→경고 표면화
    ⑤ Level 1 골격 순서 고정."""

    def _map(self, axes=3):
        ax = []
        for i in range(1, axes + 1):
            ax.append({
                "id": f"axis{i}", "message": f"하위 메시지 {i}",
                "evidence_slots": [{"type": "데이터", "desc": f"근거 {i}",
                                    "status": "example", "source": None}],
            })
        return {"governing_message": "발주처를 위한 통합 소통체계", "strategy_axes": ax}

    def test_axis_assembly_carries_supports_axis_into_deck(self):
        """① map 있으면 축별 조립 — supports_axis가 스켈레톤→deck.json까지 운반된다."""
        sc = skeleton.load_scenario(None)
        doc = skeleton.build_skeleton(sc, message_map_doc=self._map(axes=3))
        self.assertTrue(doc["meta"]["message_driven"])
        # 축별 전략+근거 장표에 supports_axis가 실린다.
        axis_slides = [s for s in doc["slides"] if s.get("supports_axis")]
        self.assertTrue(any(s["supports_axis"] == "axis3" for s in axis_slides))
        # 근거 슬롯 type=데이터 → data_interpretation로 매핑.
        self.assertTrue(any(s["template_id"] == "data_interpretation" for s in axis_slides))
        # deck.json까지 운반: adapt_storyline 통과 후에도 supports_axis 보존.
        deck = _adapt.adapt_storyline(doc, pack="infomaster")
        carried = [s for s in deck["slides"] if s.get("supports_axis")]
        self.assertTrue(carried)                                   # 최소 1장 운반
        self.assertTrue(any(s["supports_axis"] == "axis1" for s in carried))

    def test_map_absent_path_is_byte_identical_to_legacy_logic(self):
        """② map 없으면 기존 시나리오 경로 바이트 동일(축 로직 미주입·supports_axis 없음)."""
        # 밴드 선언 없는 고정 픽스처(레거시 시나리오와 동형) — 코드 경로가 불변임을 격리 검증.
        scenario = {"id": "fx", "label": "픽스처", "slides": [
            {"section": "표지", "title": "T", "message": "M", "template_id": "cover_cinematic",
             "bullets": ["b"], "note": "n"},
            {"section": "전략", "title": "S", "message": "MM", "template_id": "strategy_pillars",
             "bullets": []},
        ]}
        expected = {
            "meta": {"project": "픽스처", "scenario": "fx", "skeleton": True},
            "slides": [
                {"n": 1, "section": "표지", "title": "T", "message": "M", "bullets": ["b"],
                 "template_id": "cover_cinematic", "example": True,
                 "flag": [skeleton.EXAMPLE_FLAG], "note": "n"},
                {"n": 2, "section": "전략", "title": "S", "message": "MM", "bullets": [],
                 "template_id": "strategy_pillars", "example": True,
                 "flag": [skeleton.EXAMPLE_FLAG]},
            ],
        }
        got = skeleton.build_skeleton(scenario, message_map_doc=None)
        self.assertEqual(expected, got)                            # 바이트(구조) 동일
        # 밴드/축 키가 새지 않는다(map 없음 → 순수 시나리오 경로).
        for s in got["slides"]:
            self.assertNotIn("supports_axis", s)
            self.assertNotIn("length_band", s)

    def test_default_scenario_drops_closing_matrix_for_g6(self):
        """③ public_proposal(레거시·opt-in 시나리오)에서 closing_matrix 부재 + G6(성과관리·효과조사)
        존재(W28: 기본 시나리오는 public_proposal_core로 전환돼 G6 표현이 없다 — 이 레거시 검증은
        --scenario public_proposal 명시로 고정)."""
        sc = skeleton.load_scenario("public_proposal")
        tids = [s.get("template_id") for s in sc["slides"]]
        self.assertNotIn("closing_matrix", tids)                   # 결정 9④ — 홍보용역 기본 제외
        titles = " ".join(str(s.get("title", "")) + str(s.get("note", "")) for s in sc["slides"])
        self.assertIn("성과관리", titles)                          # G6 클로징으로 교체
        # 축 조립 경로에서도 마무리가 G6(성과관리)이고 closing_matrix가 아니다.
        doc = skeleton.build_skeleton(sc, message_map_doc=self._map())
        assembled = [s.get("template_id") for s in doc["slides"]]
        self.assertNotIn("closing_matrix", assembled)

    def test_band_violation_surfaces_as_warning_not_block(self):
        """④ 분량 밴드 위반 → gating_report.length_rhythm 실측 + 경고 1급 표면화(차단 없음)."""
        # 얇은 밴드를 선언한 슬라이드에 과한 분량 → over 위반. 동적 범위도 함께 실측.
        deck = {"meta": {"project": "P"}, "slides": [
            {"slide_id": 1, "role": "opening", "template_id": "problem_questions",
             "key_message": "짧다", "body": [], "fields": {}, "length_band": [20, 70]},
            {"slide_id": 2, "role": "evidence", "template_id": "data_interpretation",
             "key_message": " ".join(["어절"] * 120), "body": [], "fields": {},
             "length_band": [20, 70]},   # 120 > 70 → over 위반
        ]}
        rhythm = proposal_pipeline._compute_length_rhythm(deck)
        self.assertIsNotNone(rhythm)
        self.assertTrue(any(v["kind"] == "over" and v["slide_id"] == 2
                            for v in rhythm["band_violations"]))
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            (run / "gating_report.json").write_text(
                json.dumps({"length_rhythm": rhythm}, ensure_ascii=False), encoding="utf-8")
            warns = pipeline_state._length_rhythm_warnings(run)
        self.assertTrue(any("분량 밴드 위반" in w for w in warns), msg=str(warns))

    def test_level1_backbone_order_is_fixed(self):
        """⑤ Level 1 대목차 골격 순서 고정 — 고민→제안개요(복창의무)→제안업체→사업관리→(사업내용)→마무리.

        W28: public_proposal(레거시·자체 G1 declare)로 명시 고정 — 기본 시나리오는
        public_proposal_core로 전환돼 "고민"이 기본 경로에 없다(별도 W28 스모크가 검증)."""
        sc = skeleton.load_scenario("public_proposal")
        doc = skeleton.build_skeleton(sc, message_map_doc=self._map(axes=2))
        sections = [s["section"] for s in doc["slides"]]
        # Level 1 고정 슬롯이 선언 순서대로 등장(사업내용 축 그룹은 사업관리 뒤·마무리 앞).
        self.assertEqual("고민", sections[0])
        self.assertEqual("제안개요", sections[1])
        self.assertEqual("제안업체", sections[2])
        self.assertEqual("사업관리", sections[3])
        self.assertEqual("마무리", sections[-1])                   # G6 클로징이 맨 끝
        self.assertLess(sections.index("사업관리"), sections.index("마무리"))
        self.assertIn("전략", sections)                           # 사업내용 = 축별 전략 장표
        # 제안개요는 복창 의무 슬롯.
        overview = next(s for s in doc["slides"] if s["section"] == "제안개요")
        self.assertTrue(overview.get("mandatory"))


class W27GseriesOptInSmoke(unittest.TestCase):
    """W27(목표조정 2): 수주덱 채굴 지식(G계열)은 기본 골격에서 제외 — house_knowledge="gseries"
    명시 시에만 opt-in 복원된다. public_proposal.json은 자체 level1을 선언해 무영향(경계 확인은
    별도 픽스처로 DEFAULT_LEVEL1 폴백 경로를 직접 실측)."""

    def _map(self, axes=2):
        ax = []
        for i in range(1, axes + 1):
            ax.append({
                "id": f"axis{i}", "message": f"하위 메시지 {i}",
                "evidence_slots": [{"type": "데이터", "desc": f"근거 {i}",
                                    "status": "example", "source": None}],
            })
        return {"governing_message": "발주처를 위한 통합 소통체계", "strategy_axes": ax}

    def _no_level1_scenario(self):
        return {"id": "fx_no_level1", "label": "픽스처(level1 미선언)", "slides": []}

    def test_default_skeleton_has_no_gseries_content(self):
        """① 기본 skeleton 산출(house_knowledge 미지정)에 '고민' 섹션·G1/G8 문자열이 없다."""
        doc = skeleton.build_skeleton(self._no_level1_scenario(), message_map_doc=self._map())
        sections = [s.get("section") for s in doc["slides"]]
        self.assertNotIn("고민", sections)
        blob = " ".join(str(s.get("title", "")) + str(s.get("note", "")) for s in doc["slides"])
        self.assertNotIn("G1", blob)
        self.assertNotIn("G8", blob)

    def test_house_knowledge_gseries_restores_overlay(self):
        """② house_knowledge="gseries" 지정 시 고민 슬롯(G1)이 제안개요 앞에 등장한다."""
        doc = skeleton.build_skeleton(
            self._no_level1_scenario(), message_map_doc=self._map(), house_knowledge="gseries",
        )
        sections = [s.get("section") for s in doc["slides"]]
        self.assertIn("고민", sections)
        self.assertLess(sections.index("고민"), sections.index("제안개요"))
        blob = " ".join(str(s.get("title", "")) + str(s.get("note", "")) for s in doc["slides"])
        self.assertIn("G1", blob)
        self.assertIn("G8", blob)                                  # 제안업체 노트 복원
        self.assertIn("G6", blob)                                  # 마무리 노트 복원


class W28NeutralDefaultScenarioSmoke(unittest.TestCase):
    """W28(목표조정 2 완결): 기본 시나리오 자체가 수주덱 채굴 원산이었다(W27은 skeleton.py의
    DEFAULT_LEVEL1 폴백만 중립화했지만, public_proposal.json이 자체 level1을 선언해 폴백을
    가려버렸다) — 기본을 public_proposal_core로 전환하고, 레거시는 --scenario 명시로 opt-in."""

    def _map(self, axes=2):
        ax = []
        for i in range(1, axes + 1):
            ax.append({
                "id": f"axis{i}", "message": f"하위 메시지 {i}",
                "evidence_slots": [{"type": "데이터", "desc": f"근거 {i}",
                                    "status": "example", "source": None}],
            })
        return {"governing_message": "발주처를 위한 통합 소통체계", "strategy_axes": ax}

    def test_default_path_has_no_gomin_or_g_series_content(self):
        """① 기본 경로(스켈레톤 기본 시나리오) 산출에 "고민"·"G1"·"수주작" 부재, 의무 골격 순서 유지."""
        sc = skeleton.load_scenario(None)
        self.assertEqual("public_proposal_core", sc.get("id"))
        doc = skeleton.build_skeleton(sc, message_map_doc=self._map())
        sections = [s.get("section") for s in doc["slides"]]
        self.assertNotIn("고민", sections)
        blob = " ".join(str(s.get("title", "")) + str(s.get("note", "")) + str(s.get("message", ""))
                         for s in doc["slides"])
        self.assertNotIn("G1", blob)
        self.assertNotIn("수주작", blob)
        # 문서 프레임 의무 슬롯(D23 개정): 표지·목차는 맨 앞, 끝인사는 맨 끝.
        self.assertEqual("표지", sections[0])
        self.assertEqual("목차", sections[1])
        self.assertEqual("끝인사", sections[-1])
        # RFP 의무 골격(대목차 순서)은 프레임 안쪽에서 그대로 — 제안개요→제안업체→사업관리→(사업내용)→마무리.
        self.assertLess(sections.index("제안개요"), sections.index("제안업체"))
        self.assertLess(sections.index("제안업체"), sections.index("사업관리"))
        self.assertLess(sections.index("사업관리"), sections.index("마무리"))
        overview = next(s for s in doc["slides"] if s["section"] == "제안개요")
        self.assertTrue(overview.get("mandatory"))

    def test_scenario_public_proposal_explicit_keeps_legacy_gomin(self):
        """② --scenario public_proposal 명시 시 기존 G 골격(고민 등) 그대로(레거시 재현성)."""
        sc = skeleton.load_scenario("public_proposal")
        doc = skeleton.build_skeleton(sc, message_map_doc=self._map())
        sections = [s.get("section") for s in doc["slides"]]
        self.assertIn("고민", sections)
        self.assertEqual("고민", sections[0])

    def test_house_knowledge_gseries_restores_overlay_on_declared_core_level1(self):
        """③ house_knowledge=gseries + 기본(core) 시나리오 조합 — core가 level1을 선언해도
        오버레이가 그 위에 얹혀 G1이 삽입된다(선언 시나리오 위 오버레이 — W28 수정 대상)."""
        sc = skeleton.load_scenario(None)
        doc = skeleton.build_skeleton(sc, message_map_doc=self._map(), house_knowledge="gseries")
        sections = [s.get("section") for s in doc["slides"]]
        self.assertIn("고민", sections)
        self.assertLess(sections.index("고민"), sections.index("제안개요"))
        blob = " ".join(str(s.get("title", "")) + str(s.get("note", "")) for s in doc["slides"])
        self.assertIn("G1", blob)

    def test_legacy_scenario_gseries_overlay_does_not_duplicate_gomin(self):
        """레거시 public_proposal(자체 G1 declare)에 house_knowledge=gseries를 얹어도 "고민"이
        중복 삽입되지 않는다(멱등 가드)."""
        sc = skeleton.load_scenario("public_proposal")
        doc = skeleton.build_skeleton(sc, message_map_doc=self._map(), house_knowledge="gseries")
        sections = [s.get("section") for s in doc["slides"]]
        self.assertEqual(1, sections.count("고민"))


class D23DocumentFrameSlotsSmoke(unittest.TestCase):
    """D23 개정(2026-07-14): 문서 프레임 의무 슬롯 3종(표지·목차·끝인사)을 기본 시나리오
    (public_proposal_core) level1 골격에 배선. 표지=role cover(브랜드 마크 자리)·목차=대목차
    자동 조립·끝인사=정적 문구(마무리 G6 뒤 별도). 렌더 기계는 재사용(새 기계 아님)."""

    def _map(self, axes=2):
        ax = []
        for i in range(1, axes + 1):
            ax.append({
                "id": f"axis{i}", "message": f"하위 메시지 {i}",
                "evidence_slots": [{"type": "데이터", "desc": f"근거 {i}",
                                    "status": "example", "source": None}],
            })
        return {"governing_message": "발주처를 위한 통합 소통체계", "strategy_axes": ax}

    def test_frame_slots_present_in_default_skeleton(self):
        """① 기본 시나리오 축 조립 골격에 표지(cover)·목차(agenda)·끝인사(endcard)가 나온다."""
        sc = skeleton.load_scenario(None)
        doc = skeleton.build_skeleton(sc, message_map_doc=self._map())
        by_section = {s["section"]: s for s in doc["slides"]}
        # 표지: 맨 앞 · template cover_slide(텍스트 우선) · G6 마무리보다 앞.
        self.assertEqual("표지", doc["slides"][0]["section"])
        self.assertEqual("cover_slide", by_section["표지"]["template_id"])
        # 목차: 표지 다음 · template agenda · items = 대목차 섹션 자동 조립(지어내기 0).
        self.assertEqual("목차", doc["slides"][1]["section"])
        self.assertEqual("agenda", by_section["목차"]["template_id"])
        items = by_section["목차"]["fields"]["items"]
        self.assertIn("제안개요", items)
        self.assertIn("사업내용", items)
        self.assertIn("마무리", items)
        self.assertNotIn("표지", items)          # 프레임은 목차에 자기 자신을 열거하지 않는다
        self.assertNotIn("목차", items)
        self.assertNotIn("끝인사", items)
        # 끝인사: 맨 끝 · template closing_thanks · 마무리(G6)는 그 앞에 유지(둘 다 존재).
        self.assertEqual("끝인사", doc["slides"][-1]["section"])
        self.assertEqual("closing_thanks", by_section["끝인사"]["template_id"])
        sections = [s["section"] for s in doc["slides"]]
        self.assertLess(sections.index("마무리"), sections.index("끝인사"))

    def test_frame_slots_render_with_client_brand_on_cover(self):
        """② 기본 시나리오 골격을 core 팩+브랜드 스킨으로 렌더 — 표지/목차/끝인사가 폴백 경고
        없이 그려지고, 클라이언트 브랜드 마크가 표지 슬라이드에만 뜬다."""
        sc = skeleton.load_scenario(None)
        doc = skeleton.build_skeleton(sc, message_map_doc=self._map())
        deck = _adapt.adapt_storyline(doc, pack="core")
        roles = {s["role"] for s in deck["slides"]}
        self.assertIn("cover", roles)                    # 표지 section → role cover
        skin = {"brand": {"client_name": "테스트기관",
                          "placement": {"client": "cover", "proposer": "all"}}}
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "deck.html"
            rep = htmlgen.render(deck, catalog="core", skins=[skin], out_path=out)
            html = out.read_text(encoding="utf-8")
        # 프레임 슬롯 3종이 미지원 폴백(🔴)으로 떨어지지 않는다.
        self.assertNotIn("미지원 템플릿", html)
        # 클라이언트 마크가 표지(cover)에 뜬다(placement.client=cover).
        self.assertIn("slide__brand--client", html)
        self.assertIn("테스트기관", html)
        # 목차·끝인사 렌더 마크업이 실제로 존재(조각 재사용 확인).
        self.assertIn("core-agenda", html)
        self.assertIn("core-endcard", html)

    def test_gseries_overlay_keeps_frame_slots_ahead_of_gomin(self):
        """③ house_knowledge=gseries 오버레이 시 고민(G1)은 프레임(표지·목차) 뒤·제안개요 앞."""
        sc = skeleton.load_scenario(None)
        doc = skeleton.build_skeleton(sc, message_map_doc=self._map(), house_knowledge="gseries")
        sections = [s["section"] for s in doc["slides"]]
        self.assertEqual("표지", sections[0])
        self.assertEqual("목차", sections[1])
        self.assertLess(sections.index("목차"), sections.index("고민"))
        self.assertLess(sections.index("고민"), sections.index("제안개요"))
        self.assertEqual("끝인사", sections[-1])


class W12EvalBundleFreshnessSmoke(unittest.TestCase):
    """W12/마찰 D3: stage9 --apply 이후 기존 deck_review 번들이 stale이면 재번들 안내(mtime 계열)."""

    def _run_with_apply(self, td, *, apply_recent=True):
        run = Path(td)
        import datetime as _dt
        recent = _dt.datetime.now().isoformat(timespec="seconds")
        state = pipeline_state._blank(run)
        state["mode"] = "direct"
        state["input"] = {"kind": "brief", "ref": "b"}
        for cp in ("start", "decision"):
            state["checkpoints"][cp] = {"cleared_at": recent}
        state["stages"]["render"] = {"at": recent, "source": "recorded"}
        state["stages"]["stage9_apply"] = {"at": recent, "source": "recorded"}
        (run / pipeline_state.STATE_NAME).write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        (run / "deck.json").write_text("{}", encoding="utf-8")
        (run / "deck.html").write_text("<html></html>", encoding="utf-8")
        return run

    def _write_bundle(self, run, *, minutes_old):
        prompt = run / "deck_review" / "deck_review_prompt.md"
        prompt.parent.mkdir(parents=True, exist_ok=True)
        prompt.write_text("bundle", encoding="utf-8")
        old = prompt.stat().st_mtime - minutes_old * 60
        os.utime(prompt, (old, old))
        return prompt

    def test_bundle_older_than_apply_warns_to_rebundle(self):
        with tempfile.TemporaryDirectory() as td:
            run = self._run_with_apply(td)
            self._write_bundle(run, minutes_old=10)
            view = pipeline_state.resolve(run)
        self.assertTrue(any("재번들" in w for w in view["warnings"]),
                        msg=str(view["warnings"]))

    def test_fresh_bundle_does_not_warn(self):
        with tempfile.TemporaryDirectory() as td:
            run = self._run_with_apply(td)
            self._write_bundle(run, minutes_old=-10)   # 번들이 apply보다 새것
            view = pipeline_state.resolve(run)
        self.assertFalse(any("재번들" in w for w in view["warnings"]),
                         msg=str(view["warnings"]))


class W12StrategyPillarsSmoke(unittest.TestCase):
    """W12/마찰 C: strategy_pillars가 card_grid(다른 필드)로 매핑돼 계약 필드
    (pillars/one_line_per_pillar)를 채워도 본문이 빈 채 warnings=0 통과하던 조용한 폴백.
    """

    def _render(self):
        deck = {"meta": {"project": "P"}, "slides": [{
            "slide_id": "s1", "role": "strategy", "template_id": "strategy_pillars",
            "title": "핵심 추진 전략", "key_message": "실행을 3개 축으로",
            "fields": {"pillars": ["전략가", "전략나", "전략다"],
                       "one_line_per_pillar": ["설명가", "설명나", "설명다"]}}]}
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "deck.html"
            rep = htmlgen.render(deck, catalog="infomaster", skins=["infomaster"], out_path=out)
            return rep, out.read_text(encoding="utf-8")

    @_requires_infomaster
    def test_contract_fields_actually_render(self):
        rep, html = self._render()
        self.assertEqual([], rep["warnings"])
        self.assertEqual(3, html.count('class="card"'))        # 회귀 전엔 0(빈 본문)
        for tok in ("전략가", "전략나", "전략다", "설명가", "설명나", "설명다"):
            self.assertIn(tok, html, msg=f"계약 필드 '{tok}'가 렌더 안 됨(조용한 폴백 회귀)")


class W12HeroScrimSmoke(unittest.TestCase):
    """W12/마찰 D2: 배경 스크림이 하단 편중이라 상단(메타·eyebrow) 텍스트 보호가 약했다."""

    def test_scrim_protects_top_information_zone(self):
        css = image_slots.SLOT_CSS
        self.assertIn(".dov-slot__scrim", css)
        self.assertIn("rgba(5,5,5,.5) 0%", css)                # 상단(0%) 강한 보호 stop
        self.assertNotIn("rgba(5,5,5,.15) 0%", css)            # 종전 약한 상단 stop 소멸
        self.assertIn("linear-gradient", css)                  # 여전히 실체 있는 treatment

    def test_background_prompt_rule_mentions_top_zone(self):
        slot = {"role": "conceptual", "layer": "background", "prompt": "도시 야경",
                "format": "jpg", "treatment": "저대비"}
        prompt = image_slots.build_fill_prompt(slot)
        self.assertIn("상단", prompt)                          # 규칙층 한 줄: 상단 정보영역 보호


class W18WatermarkBleedSmoke(unittest.TestCase):
    """W18: 예시 워터마크(안전장치 ①)의 바운딩박스가 슬라이드 폭 밖으로 수평 블리드하던 결함.

    재현 근원 = `.example-watermark`가 `inset:0`(슬라이드 전체 크기 박스)인 채로 그 박스 자체를
    회전(rotate)해서, 회전 후 축정렬 바운딩박스가 원래 슬라이드보다 커졌다(회전한 각도만큼
    필연). 수리 = 텍스트 콘텐츠 크기만큼만 박스를 잡고(`translate(-50%,-50%) rotate(...)`)
    그것만 회전 — 봉쇄가 아니라 애초에 안 새게. 삭제로 통과하는 우회를 막기 위해 워터마크
    DOM 존재·가시성도 같이 잰다(정직성 장치 보존 확인).
    """

    def _example_storyline(self):
        return {"meta": {"project": "P"}, "slides": [
            {"n": 1, "section": "표지", "title": "표지", "message": "M", "bullets": []},
            {"n": 2, "section": "데이터", "title": "시장", "message": "규모",
             "template_id": "data_interpretation", "example": True,
             "fields": {"metric": "m", "comparison": [{"label": "A", "value": 70},
                                                       {"label": "B", "value": 30}],
                        "interpretation": ["예시 해석"]}},
        ]}

    def _render(self, td):
        deck = _adapt.adapt_storyline(self._example_storyline(), pack="infomaster")
        _bind.bind_deck(deck, _ingest._load_templates("infomaster"))
        out = Path(td) / "deck.html"
        htmlgen.render_html(deck, "infomaster", out)
        return out

    @_requires_infomaster
    def test_example_watermark_probe_overflow_is_zero(self):
        """① 워터마크가 있는 example 슬라이드를 실제로 렌더해 layout_probe로 재면 overflow 0."""
        import layout_probe
        if not layout_probe.available():
            self.skipTest("playwright 미설치 — 브라우저 실측 불가")
        with tempfile.TemporaryDirectory() as td:
            out = self._render(td)
            probe = layout_probe.probe_html(out)
        watermark_slide = next(s for s in probe["slides"] if s["slide_id"] == "2")
        self.assertNotIn("overflow_measured", watermark_slide["flags"])
        self.assertNotIn("overflow_measured_x", watermark_slide["flags"])
        self.assertEqual(0, watermark_slide["content_overflow_x_px"])

    @_requires_infomaster
    def test_watermark_dom_exists_and_visible_not_deleted_to_pass(self):
        """② overflow 0을 워터마크 삭제로 달성하는 우회 방지 — DOM이 실제로 존재·가시해야 한다."""
        with tempfile.TemporaryDirectory() as td:
            out = self._render(td)
            html = out.read_text(encoding="utf-8")
        self.assertIn("예시 데이터".encode("utf-8").decode("utf-8"), html)
        self.assertIn('class="example-watermark"', html)
        self.assertNotIn('.example-watermark { display: none', html)
        self.assertNotIn('.example-watermark{display:none', html)
        self.assertNotIn("visibility: hidden", html.split(".example-watermark")[1][:200])


class NeutralCorePackSmoke(unittest.TestCase):
    """W20(NORTHSTAR 결정 11): 하우스 스타일 제로 기본 — 중립 코어 팩.

    기본 파이프라인은 packs/core(무채·형태 어휘 카탈로그)만으로 완주하고,
    하우스 색(오렌지)은 기본 렌더 CSS에 없다. infomaster/mckinsey는 --pack 명시 시에만
    쓰는 플러그인 예제로 존치(동일 동작 유지).
    """

    @staticmethod
    def _render(pack: str, td: str):
        import re
        sc = skeleton.load_scenario(None)          # public_proposal(중립 어휘 template_id)
        doc = skeleton.build_skeleton(sc)
        out = Path(td) / "deck.html"
        rep = htmlgen.render_html(doc, pack, out)
        html = out.read_text(encoding="utf-8")
        css = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
        return doc, rep, html, css

    def test_default_pack_core_renders_skeleton_to_completion(self):
        """① 기본 팩=중립 코어로 표준 시나리오 스켈레톤이 폴백 경고 없이 완주한다."""
        with tempfile.TemporaryDirectory() as td:
            doc, rep, html, _css = self._render("core", td)
        self.assertGreaterEqual(len(doc["slides"]), 1)
        # 폴백 가시화: 적합 렌더러 없어 generic으로 떨어진 슬라이드가 없어야 한다(밋밋 경고 0).
        self.assertEqual([], rep.get("warnings") or [],
                         f"중립 코어 렌더에 폴백 경고: {rep.get('warnings')}")
        # 정직성 장치가 무채에서도 마크업으로 존재(엔진 하드코딩 대비 — [예시] 워터마크).
        self.assertIn('class="example-watermark"', html)

    def test_house_color_tokens_absent_from_default_render_css(self):
        """② 하우스 색 토큰(오렌지 등)이 기본 렌더 CSS에 없다 — 무채 팔레트."""
        with tempfile.TemporaryDirectory() as td:
            _doc, _rep, html, css = self._render("core", td)
        # infomaster 하우스 색 hex가 어디에도 나타나지 않는다(대소문자 무관).
        low = html.lower()
        for house_hex in ("f37321", "ff7900", "ea5628", "1e4a8c"):   # orange 3종 + infomaster navy
            self.assertNotIn(house_hex, low, f"하우스 색 {house_hex}가 기본 렌더에 누출")
        # 하우스 색 토큰 '정의'(--c-orange:)가 CSS에 없다(엔진 폴백 '참조'는 무해 — 정의만 검사).
        self.assertNotIn("--c-orange:", css)
        self.assertNotIn("--c-orange-deep:", css)
        self.assertNotIn("--c-navy:", css)
        # 중립 primary 토큰은 있다(무채 코어가 실제로 주입됐다는 증거).
        self.assertIn("--c-ink:", css)

    @_requires_infomaster
    def test_pack_infomaster_still_house_styled_when_explicit(self):
        """③ --pack infomaster 명시 시 기존 하우스 동작 유지 — 플러그인 예제 존치·오렌지 복귀."""
        with tempfile.TemporaryDirectory() as td:
            _doc, rep, html, css = self._render("infomaster", td)
        self.assertEqual([], rep.get("warnings") or [])
        # 명시 시엔 하우스 색이 돌아온다(중립화가 infomaster를 훼손하지 않았다).
        self.assertIn("--c-orange:", css)
        self.assertIn("f37321", html.lower())


class ComposeEngineSmoke(unittest.TestCase):
    """W21-0 2a(결정 12): 골격(frame)×조각(piece) 조합 렌더러.

    frame 선언 슬라이드는 template_id 대신 compose로 렌더된다.
    계약 = packs/core/frames.json·pieces.json. R2(빈 슬롯 배치 금지)·
    R4(출처요망 딱지 — 강등 아님)·R6(공통 베이스라인 구조 강제)·격리(하우스 모듈 미로드).
    """

    @staticmethod
    def _deck(slides):
        return {"meta": {"project": "compose smoke"}, "slides": slides}

    def _render(self, slides, td):
        out = Path(td) / "deck.html"
        rep = htmlgen.render_html(self._deck(slides), "core", out)
        return rep, out.read_text(encoding="utf-8")

    def test_frame_slide_renders_via_compose_with_r2_collapse(self):
        """① frame 슬라이드가 조합으로 완주하고, 빈 슬롯은 배치되지 않는다(R2 — cols 축소)."""
        slides = [{"slide_id": "1", "title": "t", "frame": "row_n", "layout_group": "g1", "slots": [
            {"piece": "stat_card", "size": "third", "data": {"label": "인원", "value": "1.2만", "source_note": "결산"}},
            {"piece": "stat_card", "size": "third", "data": {"label": "시간", "value": "6개월", "source_note": "계획"}},
            {"piece": "stat_card", "size": "third", "data": {}},   # 빈 슬롯 — 배치 금지 대상
        ]}]
        with tempfile.TemporaryDirectory() as td:
            rep, html = self._render(slides, td)
        self.assertEqual([], rep.get("warnings") or [])
        self.assertIn("compose--row_n cols-2", html)               # 3슬롯 중 2개만 유효 → cols-2
        self.assertIn('data-layout-group="g1"', html)              # R9 감시용 어트리뷰트
        self.assertIn(".compose--row_n", html)                     # 조합 CSS 주입

    def test_missing_source_gets_badge_not_demotion(self):
        """② R4: 출처 없는 수치는 '출처요망' 딱지 — 감춤·강등 아님(수치는 그대로 렌더)."""
        slides = [{"slide_id": "1", "title": "t", "frame": "full", "slots": [
            {"piece": "big_number", "size": "full", "data": {"value": "7.8", "unit": "배", "label": "도달"}},
        ]}]
        with tempfile.TemporaryDirectory() as td:
            _rep, html = self._render(slides, td)
        self.assertIn("출처요망", html)
        self.assertIn("7.8", html)                                 # 수치 자체는 온전히 표시(강등 없음)

    def test_unknown_piece_surfaces_review_not_silent(self):
        """③ 미구현 piece는 조용한 폴백이 아니라 검토요망+경고로 표면화(catalog_gap 런타임 짝)."""
        slides = [{"slide_id": "1", "title": "t", "frame": "full", "slots": [
            {"piece": "no_such_piece", "size": "full", "data": {"x": 1}},
        ]}]
        with tempfile.TemporaryDirectory() as td:
            rep, html = self._render(slides, td)
        self.assertIn("검토요망", html)
        self.assertTrue(any("no_such_piece" in w for w in rep.get("warnings") or []),
                        f"미구현 piece 경고 없음: {rep.get('warnings')}")

    def test_core_deck_does_not_absorb_house_layout_css(self):
        """④ 격리: core 덱 렌더는 하우스 레이아웃 **모듈**(layouts_infomaster/mckinsey)을 흡수하지 않는다.

        주의: 엔진 _base_css에 body.pack-infomaster 스코프 CSS가 박혀 있는 것은 별개
        잔재(비활성 — 백로그: 플러그인 이관). 여기선 모듈 흡수 차단만 고정한다.
        """
        slides = [{"slide_id": "1", "title": "t", "frame": "full", "slots": [
            {"piece": "text_block", "size": "full", "data": {"body": ["a"]}},
        ]}]
        with tempfile.TemporaryDirectory() as td:
            _rep, html = self._render(slides, td)
        # layouts_infomaster.py CSS 고유 클래스(엔진 base엔 없음) — 미주입 확인.
        self.assertNotIn(".infomaster-table", html)
        self.assertNotIn(".infomaster-step", html)
        # layouts_core는 로드된다(core 렌더러 구현 소유).
        self.assertIn(".core-table", html)

    def test_rendition_swaps_visual_metaphor_not_logic(self):
        """⑤ rendition = 시각 은유 계층 — frame(논리)·슬롯 불변, 은유 클래스만 바뀐다.

        [3]는 기본 boxed로 내고 [4]가 T2 조정권으로 갈아끼운다(사용자 우려
        "CSS가 레이아웃을 고착" 처방 — 같은 순서 논리를 spine 은유로도 그린다).
        """
        base = {"slide_id": "1", "title": "t", "frame": "flow_seq", "slots": [
            {"piece": "text_block", "size": "half", "data": {"body": ["a"]}},
            {"piece": "text_block", "size": "half", "data": {"body": ["b"]}},
        ]}
        with tempfile.TemporaryDirectory() as td:
            _rep, html_default = self._render([dict(base)], td)
        with tempfile.TemporaryDirectory() as td:
            _rep, html_spine = self._render([dict(base, rendition="spine")], td)
        self.assertIn("rend-boxed", html_default)                  # 기본 은유 = boxed
        self.assertIn("compose--flow_seq cols-2 rend-spine", html_spine)
        # 논리 구조(슬롯 내용·순서)는 두 은유에서 동일하게 존재.
        for html in (html_default, html_spine):
            self.assertIn(">a<", html.replace("<li>a</li>", ">a<"))
            self.assertIn("compose--flow_seq", html)

    # 계약(pieces.json) 25종 전수 렌더 픽스처 — 최소 유효 데이터(requires 충족).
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

    def test_every_contract_piece_has_renderer_and_renders(self):
        """⑥ 계약-구현 완전성: pieces.json의 전 조각이 렌더러를 갖고, 픽스처로 실제 렌더된다.

        계약(어휘)과 구현(PIECES 레지스트리)의 드리프트를 구조적으로 차단 — 조각을
        계약에 추가하면 이 테스트가 구현·픽스처를 강제한다.
        """
        import compose  # app/render는 htmlgen과 같은 경로로 이미 sys.path에 있음
        contract = json.loads((Path(server.ROOT) / "packs" / "core" / "pieces.json").read_text(encoding="utf-8"))
        contract_ids = [p["id"] for p in contract["pieces"]]
        missing_impl = [pid for pid in contract_ids if pid not in compose.PIECES]
        self.assertEqual([], missing_impl, f"계약에 있으나 렌더러 없음: {missing_impl}")
        missing_fixture = [pid for pid in contract_ids if pid not in self.PIECE_FIXTURES]
        self.assertEqual([], missing_fixture, f"픽스처 없음: {missing_fixture}")
        slides = [{"slide_id": str(i + 1), "title": pid, "frame": "full",
                   "slots": [{"piece": pid, "size": "full", "data": self.PIECE_FIXTURES[pid]}]}
                  for i, pid in enumerate(contract_ids)]
        with tempfile.TemporaryDirectory() as td:
            rep, html = self._render(slides, td)
        # requires 충족 픽스처이므로 검토요망(필수 누락)·미구현 경고가 없어야 한다.
        self.assertEqual([], rep.get("warnings") or [], f"전수 렌더 경고: {rep.get('warnings')}")
        self.assertNotIn("필수 필드 누락", html)
        self.assertNotIn("미구현", html)


class WireframeContractSmoke(unittest.TestCase):
    """W21 [3] 와이어프레임 결정기 계약 — wireframe.json 검증·병합·게이트 블록.

    오류 = 적용 중단(SSOT 안전) / 경고 = 표면화(R1·R2·R9·requires). 정본 = app/render/wireframe.py.
    """

    DECK = {"slides": [
        {"slide_id": "1", "title": "a", "fields": {"x": ["v"]}},
        {"slide_id": "2", "title": "b", "fields": {"x": ["v"]}},
    ]}

    @staticmethod
    def _wf(slides, selected_by="llm:test"):
        return {"schema_version": 1, "selected_by": selected_by, "slides": slides}

    def test_unknown_frame_or_piece_is_contract_error(self):
        """① 미정의 frame/piece·slide_id·selected_by 부재 = 오류(지어내기 차단, catalog_gap으로 유도)."""
        import wireframe
        wf = self._wf([
            {"slide_id": "1", "frame": "no_such_frame", "slots": [{"piece": "text_block", "binds": "x"}]},
            {"slide_id": "2", "frame": "full", "slots": [{"piece": "no_such_piece", "data": {"k": 1}}]},
            {"slide_id": "99", "frame": "full", "slots": [{"piece": "text_block", "binds": "x"}]},
        ], selected_by="")
        v = wireframe.validate(wf, self.DECK)
        joined = "\n".join(v["errors"])
        self.assertIn("no_such_frame", joined)
        self.assertIn("no_such_piece", joined)
        self.assertIn("99", joined)
        self.assertIn("selected_by", joined)

    def test_r9_variation_without_reason_is_surfaced(self):
        """② 같은 layout_group 내 frame 변주에 variation_reason 없음 → R9 경고(무사유 변주=AI티 신호)."""
        import wireframe
        wf = self._wf([
            {"slide_id": "1", "frame": "full", "layout_group": "g",
             "slots": [{"piece": "text_block", "binds": "x"}]},
            {"slide_id": "2", "frame": "split_v", "layout_group": "g",
             "slots": [{"piece": "text_block", "binds": "x"}]},
        ])
        v = wireframe.validate(wf, self.DECK)
        self.assertEqual([], v["errors"])
        self.assertTrue(any("R9" in w for w in v["warnings"]), f"R9 경고 없음: {v['warnings']}")
        # 사유를 선언하면 경고가 사라진다(의도의 기계 가시화).
        wf["slides"][1]["variation_reason"] = "전환 강조"
        v2 = wireframe.validate(wf, self.DECK)
        self.assertFalse(any("R9" in w for w in v2["warnings"]))

    def test_merge_and_gating_block(self):
        """③ 병합=frame/slots 이식+selected_by 각인, 게이트 블록=조합 통계·갭 표면화 키."""
        import copy
        import wireframe
        deck = copy.deepcopy(self.DECK)
        wf = self._wf([
            {"slide_id": "1", "message_type": "구조", "frame": "row_n", "layout_group": "g",
             "slots": [{"piece": "text_block", "binds": "x"}], "principles": ["3-2"],
             "knowledge_cards": ["카드A", "카드A"],
             "catalog_gap": ["chevron_flow"]},
        ])
        v = wireframe.validate(wf, deck)
        self.assertEqual([], v["errors"])
        self.assertEqual([{"slide_id": "1", "wanted": "chevron_flow"}], v["catalog_gap"])
        applied = wireframe.merge_into_deck(deck, wf)
        self.assertEqual(1, applied)
        s1 = deck["slides"][0]
        self.assertEqual("row_n", s1["frame"])
        self.assertEqual("llm:test", s1["wireframe_selected_by"])
        block = wireframe.gating_block(wf, v)
        for key in ("selected_by", "stats", "rule_warnings", "catalog_gap",
                    "applied_knowledge", "slides"):
            self.assertIn(key, block)
        self.assertEqual(["text_block"], block["slides"][0]["pieces"])
        self.assertEqual({
            "cards": ["카드A"],
            "slides_with_cards": 1,
            "slides_total": 1,
        }, block["applied_knowledge"])
        wf["slides"][0]["knowledge_cards"] = "카드A"
        v_bad = wireframe.validate(wf, deck)
        self.assertTrue(any("knowledge_cards" in e for e in v_bad["errors"]))


class RefineDesignSpecTests(unittest.TestCase):
    """W23 ④+ 디자인 고도화 목표 명세 계약 — design_spec.json 검증·형태 레퍼런스 수집·핸드오프.

    정본 = app/render/design_spec.py(wireframe.py의 자매). 오류=계약 위반(적용 중단) /
    경고=표면화 — wireframe과 동일 문법(결정 15·16·17).
    """

    DECK = {"slides": [
        {"slide_id": "1", "title": "a", "role": "전략", "key_message": "m1"},
        {"slide_id": "2", "title": "b", "role": "근거", "key_message": "m2"},
    ]}

    @staticmethod
    def _spec(slides, catalog_gap=None):
        return {"schema_version": 1, "run_id": "test", "generated_by": "llm:test",
                "slides": slides, "catalog_gap": catalog_gap or []}

    def test_missing_goal_is_contract_error(self):
        """① goal 없는 명세 = 계약 위반(의도 먼저)."""
        import design_spec
        spec = self._spec([
            {"slide_id": "1", "goal": "", "treatment": ["photo"], "image_kind": "mood"},
            {"slide_id": "2", "goal": "장표2 목표", "treatment": ["diagram"], "image_kind": "none"},
        ])
        v = design_spec.validate(spec, self.DECK)
        joined = "\n".join(v["errors"])
        self.assertTrue(("의도" in joined) or ("goal" in joined), f"goal 누락 오류 없음: {v['errors']}")

    def test_unknown_form_needs_piece_is_catalog_gap_error(self):
        """② form_needs에 미지 piece id → 오류에 catalog_gap 문구(지어내지 말라)."""
        import design_spec
        spec = self._spec([
            {"slide_id": "1", "goal": "목표", "treatment": ["diagram"], "image_kind": "conceptual",
             "form_needs": [{"kind": "piece", "id": "no_such_piece_xyz", "why": "형태 서술"}]},
            {"slide_id": "2", "goal": "목표2", "treatment": ["photo"], "image_kind": "none"},
        ])
        v = design_spec.validate(spec, self.DECK)
        joined = "\n".join(v["errors"])
        self.assertIn("no_such_piece_xyz", joined)
        self.assertIn("catalog_gap", joined)

    def test_image_kind_vocab_and_content_gap_surfaced(self):
        """③ image_kind 어휘 밖 = 오류 / content_gap 문자열 = 경고에 "내용 루프" 포함."""
        import design_spec
        spec = self._spec([
            {"slide_id": "1", "goal": "목표", "treatment": ["photo"], "image_kind": "portrait"},
            {"slide_id": "2", "goal": "목표2", "treatment": ["diagram"], "image_kind": "none",
             "content_gap": "근거 자산이 더 필요하다"},
        ])
        v = design_spec.validate(spec, self.DECK)
        joined_err = "\n".join(v["errors"])
        self.assertIn("portrait", joined_err)
        joined_warn = "\n".join(v["warnings"])
        self.assertIn("내용 루프", joined_warn)

    def test_collect_refs_copies_pieces_and_marks_frame_file_null(self):
        """④ collect_refs: 존재 piece 2종 + frame 1종 → design_refs/에 png 2장, frame은 file=null."""
        import design_spec
        spec = self._spec([
            {"slide_id": "1", "goal": "현위치 대비 목표 시각화", "treatment": ["diagram"],
             "image_kind": "conceptual",
             "form_needs": [
                 {"kind": "piece", "id": "matrix_2x2", "why": "현위치 대비 목표"},
                 {"kind": "piece", "id": "flow_arrow", "why": "단계 흐름"},
                 {"kind": "frame", "id": "hero_body", "why": "대형 강조"},
             ]},
        ])
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            run.mkdir()
            manifest = design_spec.collect_refs(run, spec)
            refs_dir = run / "design_refs"
            self.assertTrue((refs_dir / "matrix_2x2.png").is_file())
            self.assertTrue((refs_dir / "flow_arrow.png").is_file())
            self.assertTrue((refs_dir / "refs_manifest.json").is_file())
            items = manifest["per_slide"]["1"]
            by_id = {it["id"]: it for it in items}
            self.assertEqual("design_refs/matrix_2x2.png", by_id["matrix_2x2"]["file"])
            self.assertEqual("design_refs/flow_arrow.png", by_id["flow_arrow"]["file"])
            self.assertIsNone(by_id["hero_body"]["file"])
            self.assertFalse(by_id["hero_body"]["gap"])

    def test_build_prompt_includes_real_ids_and_catalog_gap(self):
        """⑤ build_prompt: 어휘 표에 실제 frame/piece id 포함 + catalog_gap 문구 포함."""
        import design_spec
        prompt = design_spec.build_prompt(Path("."), self.DECK)
        self.assertIn("matrix_2x2", prompt)
        self.assertIn("hero_body", prompt)
        self.assertIn("catalog_gap", prompt)

    def test_build_handoff_contract_phrases_and_stage_order(self):
        """⑥ build_handoff: 계약 문구(불변·생성 금지·approve --ingest·stage9 --apply) 포함 +
        STAGE_ORDER에서 refine_bundle이 stage9_apply와 deck_review_bundle 사이."""
        import design_spec
        spec = self._spec([{"slide_id": "1", "goal": "목표", "treatment": ["photo"], "image_kind": "mood"}])
        manifest = {"per_slide": {}, "catalog_gap": []}
        handoff = design_spec.build_handoff(Path("."), spec, manifest)
        self.assertIn("불변", handoff)
        self.assertIn("생성 금지", handoff)
        self.assertIn("approve --ingest", handoff)
        self.assertIn("stage9 --apply", handoff)

        order = pipeline_state.STAGE_ORDER
        self.assertLess(order.index("stage9_apply"), order.index("refine_bundle"))
        self.assertLess(order.index("refine_bundle"), order.index("deck_review_bundle"))

    def test_none_without_reason_is_contract_error_reason_present_passes(self):
        """⑦ W27 P2 D5: image_kind=none인데 none_reason 없음 → 오류 / 있으면 통과."""
        import design_spec
        spec_no_reason = self._spec([
            {"slide_id": "1", "goal": "목표", "treatment": [], "image_kind": "none"},
            {"slide_id": "2", "goal": "목표2", "treatment": ["photo"], "image_kind": "mood"},
        ])
        v = design_spec.validate(spec_no_reason, self.DECK)
        joined = "\n".join(v["errors"])
        self.assertIn("none_reason", joined)

        spec_with_reason = self._spec([
            {"slide_id": "1", "goal": "목표", "treatment": [], "image_kind": "none",
             "none_reason": "텍스트 위계만으로 충분"},
            {"slide_id": "2", "goal": "목표2", "treatment": ["photo"], "image_kind": "mood"},
        ])
        v2 = design_spec.validate(spec_with_reason, self.DECK)
        self.assertEqual([], v2["errors"])

    def test_source_route_defaults_filled_and_bad_route_is_error(self):
        """⑧ W27 P2 D5: source_route 미지정 → 기본값(mood/conceptual→codex_gen,
        evidence→user_asset) 채움. 불량 값은 오류."""
        import design_spec
        spec = self._spec([
            {"slide_id": "1", "goal": "목표", "treatment": ["photo"], "image_kind": "mood"},
            {"slide_id": "2", "goal": "목표2", "treatment": ["diagram"], "image_kind": "evidence"},
        ])
        v = design_spec.validate(spec, self.DECK)
        self.assertEqual([], v["errors"])
        by_id = {s["slide_id"]: s for s in spec["slides"]}
        self.assertEqual("codex_gen", by_id["1"]["source_route"])
        self.assertEqual("user_asset", by_id["2"]["source_route"])

        bad_spec = self._spec([
            {"slide_id": "1", "goal": "목표", "treatment": ["photo"], "image_kind": "mood",
             "source_route": "no_such_route"},
        ])
        v_bad = design_spec.validate(bad_spec, self.DECK)
        joined = "\n".join(v_bad["errors"])
        self.assertIn("no_such_route", joined)
        self.assertIn("source_route", joined)


class PresetParitySmoke(unittest.TestCase):
    """W21-0 프리셋 6종 동급 참여 + 조각 병렬 리스트 어댑터(§6 이행 표, 결정 12 후속).

    preset = 이름 붙은 frame×piece 조합일 뿐 특권 없음 — compose.render_slide가 frame이 없고
    preset만 있을 때 presets.json에서 채워 넣는다. 어댑터는 조각 함수 내부 데이터 정규화로
    구현(새 조각 추가 없음 — ComposeEngineSmoke⑥이 계약-구현 완전성을 지킨다).
    """

    @staticmethod
    def _deck(slides):
        return {"meta": {"project": "preset smoke"}, "slides": slides}

    def _render(self, slides, td):
        out = Path(td) / "deck.html"
        rep = htmlgen.render_html(self._deck(slides), "core", out)
        return rep, out.read_text(encoding="utf-8")

    def test_preset_slide_renders_via_compose(self):
        """① frame 없이 preset만 있어도 조합 엔진으로 렌더된다(frame/slots를 presets.json에서 채움)."""
        slides = [{"slide_id": "1", "title": "t", "preset": "executive_summary",
                   "fields": {"main_claim": "주장", "supporting_points": ["a", "b"]}}]
        with tempfile.TemporaryDirectory() as td:
            rep, html = self._render(slides, td)
        self.assertEqual([], rep.get("warnings") or [])
        self.assertIn("compose--hero_body", html)
        self.assertIn("주장", html)

    def test_org_roles_preset_parallel_list_adapter(self):
        """② p_org_table 어댑터: teams+roles(병렬 문자열 리스트) → {team, role} 3행. lead는 기존대로."""
        slides = [{"slide_id": "1", "title": "t", "preset": "org_roles", "fields": {
            "lead": "김PM",
            "teams": ["기획", "개발", "운영"],
            "roles": ["전략수립", "구현", "안정화"],
        }}]
        with tempfile.TemporaryDirectory() as td:
            rep, html = self._render(slides, td)
        self.assertEqual([], rep.get("warnings") or [])
        self.assertEqual(3, html.count('<tr><th scope="row">'))
        self.assertIn("김PM", html)

    def test_org_table_nested_team_dicts_render_names_not_repr(self):
        """p_org_table: teams가 dict({name, roles[...]})이고 lead가 dict인 정본 형상 —
        dict repr('{')가 화면에 새지 않고 name·하위 roles·설명이 렌더된다. 팀 수 > roles 수여도
        min() 절단 없이 전 팀 표시(조용한 표시 소실 금지 — 5차 run slide 11 실측 결함)."""
        slides = [{"slide_id": "1", "title": "t", "preset": "org_roles", "fields": {
            "lead": {"name": "총괄 책임자", "description": "단일 창구"},
            "teams": [
                {"name": "상주 운영", "roles": ["선임 1명", "상담원 1명"]},
                {"name": "홍보 지원", "roles": ["콘텐츠 제작"]},
                {"name": "본사 지원", "roles": ["백업 3명"]},
            ],
            "roles": ["감독·지휘 책임", "투명성 보고"],
        }}]
        with tempfile.TemporaryDirectory() as td:
            rep, html = self._render(slides, td)
        self.assertEqual([], rep.get("warnings") or [])
        self.assertNotIn("{&#x27;", html)   # dict repr 누출 없음(이스케이프된 형태 포함)
        self.assertNotIn("{'", html)
        self.assertEqual(3, html.count('<tr><th scope="row">'))  # 3팀 전부(절단 없음)
        for token in ("총괄 책임자", "단일 창구", "상주 운영", "본사 지원", "선임 1명"):
            self.assertIn(token, html)

    def test_case_card_parallel_lists_no_truncation(self):
        """p_case_card: cases 3 vs metrics·names 2(병렬 부족) — min() 절단으로 3번째 사례가
        조용히 사라지지 않고 전 건 표시된다(5차 run slide 2 실측 결함, org_table과 동일 원칙)."""
        slides = [{"slide_id": "1", "title": "t", "preset": "portfolio_cases", "fields": {
            "cases": ["A 위탁", "B 위탁", "C기관 상담 인력 위탁"],
            "metrics": ["m1", "m2"],
            "client_safe_names": ["A사", "B사"],
        }}]
        with tempfile.TemporaryDirectory() as td:
            rep, html = self._render(slides, td)
        self.assertEqual([], rep.get("warnings") or [])
        self.assertEqual(3, html.count('<div class="cp-case">'))
        self.assertIn("C기관 상담 인력 위탁", html)

    def test_case_card_preset_parallel_list_adapter(self):
        """② p_case_card 어댑터: cases(문자열)+metrics+client_safe_names(병렬) → 카드 3장. dict 리스트 경로는 불변(⑥이 고정)."""
        slides = [{"slide_id": "1", "title": "t", "preset": "portfolio_cases", "fields": {
            "cases": ["A사 물류 자동화", "B사 CS 챗봇", "C사 재고 최적화"],
            "metrics": ["처리시간 40%↓", "응답시간 3배↑", "재고비용 15%↓"],
            "client_safe_names": ["A사(가명)", "B사(가명)", "C사(가명)"],
        }}]
        with tempfile.TemporaryDirectory() as td:
            rep, html = self._render(slides, td)
        self.assertEqual([], rep.get("warnings") or [])
        self.assertEqual(3, html.count('class="cp-case"'))

    def test_roadmap_gantt_preset_parallel_list_adapter(self):
        """③+⑤-a p_timeline_gantt 어댑터: time_units+workstreams(cells) → period_labels/tasks 정규화.

        cells=[True, True, None] → start=1·end=2 → 3기간 중 2칸 점등. milestones는 이 어댑터 범위
        밖(무시). requires 정직성 검사는 조각 내부로 이관(requires=[]) — 병렬 입력에
        '필수 필드 누락' 오탐이 없어야 한다(⑤-a).
        """
        slides = [{"slide_id": "1", "title": "t", "preset": "roadmap_gantt", "fields": {
            "time_units": ["1월", "2월", "3월"],
            "workstreams": [{"label": "설계", "cells": [True, True, None]}],
        }}]
        with tempfile.TemporaryDirectory() as td:
            rep, html = self._render(slides, td)
        self.assertEqual(2, html.count("cp-gantt__on"))
        self.assertNotIn("필수 필드 누락", html)                    # ⑤-a: requires 오탐 없음
        self.assertEqual([], rep.get("warnings") or [])

    def test_roadmap_gantt_empty_input_surfaces_review(self):
        """⑤-b 무입력 gantt: 두 입력 형태 모두 없으면 빈 표 대신 검토요망 표면화(감춤 금지)."""
        slides = [{"slide_id": "1", "title": "t", "preset": "roadmap_gantt",
                   "fields": {"note": "일정 데이터 없음"}}]
        with tempfile.TemporaryDirectory() as td:
            _rep, html = self._render(slides, td)
        self.assertIn("검토요망", html)
        self.assertIn("timeline_gantt 입력 없음", html)
        self.assertNotIn("cp-gantt", html)                         # 빈 표를 조용히 그리지 않는다

    def test_wireframe_validate_accepts_preset_key(self):
        """④ wireframe.validate: 슬라이드 항목의 frame 대신 preset — 정의돼 있으면 통과, 없으면 오류."""
        import wireframe
        deck = {"slides": [{"slide_id": "1", "title": "a", "fields": {"lead": "PM"}}]}
        wf_ok = {"schema_version": 1, "selected_by": "llm:test",
                 "slides": [{"slide_id": "1", "preset": "org_roles"}]}
        v_ok = wireframe.validate(wf_ok, deck)
        self.assertEqual([], v_ok["errors"])
        self.assertIn("org_roles", v_ok["stats"]["presets_used"])

        wf_bad = {"schema_version": 1, "selected_by": "llm:test",
                  "slides": [{"slide_id": "1", "preset": "no_such_preset"}]}
        v_bad = wireframe.validate(wf_bad, deck)
        self.assertTrue(any("no_such_preset" in e for e in v_bad["errors"]), v_bad["errors"])


class BrandChromeTests(unittest.TestCase):
    """W22(통찰 14): 브랜드 크롬 — 로고=실자산 필수(생성 금지), 무브랜드 덱 바이트 불변,
    스킨 캐스케이드 해석 우선순위(CLI > design_brief.skin.skins > state rendered.skins)."""

    _PNG_1PX = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="

    @staticmethod
    def _deck():
        return {"meta": {"project": "P"}, "slides": [
            {"slide_id": 1, "role": "cover", "template_id": "cover",
             "title": "표지", "key_message": "핵심", "fields": {}},
            {"slide_id": 2, "role": "summary", "template_id": "card_grid",
             "title": "요약", "key_message": "메시지",
             "fields": {"main_claim": "주장", "supporting_points": ["a", "b"]}},
        ]}

    def _render(self, td: str, brand: dict | None):
        out = Path(td) / "deck.html"
        skins = [{"brand": brand}] if brand else None
        rep = htmlgen.render(self._deck(), catalog="core", skins=skins, out_path=out)
        return rep, out.read_text(encoding="utf-8")

    def test_brand_renders_with_real_asset(self):
        """① 실자산 로고 → 제안사 마크 전 장 + 클라이언트 마크 cover만 + data URI 임베드."""
        import base64 as _b64
        with tempfile.TemporaryDirectory() as td:
            logo = Path(td) / "logo.png"
            logo.write_bytes(_b64.b64decode(self._PNG_1PX))
            brand = {"client_name": "발주기관", "client_logo": str(logo),
                     "proposer_name": "제안사", "proposer_logo": str(logo)}
            rep, html = self._render(td, brand)
        # 마크업 마커로 센다(CSS(_BRAND_CSS)에도 클래스명이 등장하므로 bare 문자열 카운트 금지).
        proposer_mark = '<div class="slide__brand slide__brand--proposer">'
        client_mark = '<div class="slide__brand slide__brand--client">'
        self.assertEqual(2, html.count(proposer_mark), "제안사 마크는 전 장(2장)")
        # 클라이언트 마크는 cover 섹션에만: slide-1(cover)엔 있고 slide-2엔 없다.
        s1 = html.split('id="slide-1"')[1].split('id="slide-2"')[0]
        s2 = html.split('id="slide-2"')[1]
        self.assertIn(client_mark, s1)
        self.assertNotIn(client_mark, s2)
        self.assertIn("data:image/png;base64", html)
        self.assertEqual([], rep.get("warnings") or [], rep.get("warnings"))

    def test_brand_missing_logo_warns_not_fabricates(self):
        """② 선언된 로고 파일 없음 → 실자산 경고 + img 없음 + 이름 텍스트만(placeholder 금지)."""
        with tempfile.TemporaryDirectory() as td:
            brand = {"client_name": "숭의여대", "client_logo": str(Path(td) / "없는로고.png"),
                     "proposer_name": None, "proposer_logo": None}
            rep, html = self._render(td, brand)
        self.assertTrue(any("실자산" in w for w in rep.get("warnings") or []), rep.get("warnings"))
        mark = html.split('<div class="slide__brand slide__brand--client">')[1].split("</div>")[0]
        self.assertNotIn("<img", mark)
        self.assertIn("숭의여대", mark)

    def test_render_without_brand_byte_stable(self):
        """③ brand 없는 렌더에는 브랜드 마크업·CSS가 한 바이트도 없다."""
        with tempfile.TemporaryDirectory() as td:
            _rep, html = self._render(td, None)
        self.assertEqual(0, html.count("slide__brand"))

    def test_design_skins_resolution_priority(self):
        """④ _design_skins: CLI > design_brief.skin.skins, brand는 인라인 스킨으로 최후승."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            brief = {
                "schema_version": 1,
                "skin": {"pack": "core", "skins": ["pebble"]},
                "brand": {"client_name": "숭의여대", "client_logo": None,
                          "proposer_name": None, "proposer_logo": None,
                          "placement": {"client": "cover", "proposer": "all"}},
            }
            (run / "design_brief.json").write_text(
                json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")

            skins = proposal_pipeline._design_skins(run, SimpleNamespace(skins=None))
            self.assertEqual("pebble", skins[0])
            self.assertIsInstance(skins[-1], dict)
            self.assertEqual("숭의여대", skins[-1]["brand"]["client_name"])

            skins_cli = proposal_pipeline._design_skins(run, SimpleNamespace(skins="lecture-dark"))
            self.assertEqual("lecture-dark", skins_cli[0])
            self.assertIsInstance(skins_cli[-1], dict)
            self.assertEqual("숭의여대", skins_cli[-1]["brand"]["client_name"])


class W24ProgressBarSmoke(unittest.TestCase):
    """W24(결정 11 ①③ + 목표조정 6b): you-are-here 진행 바 — 결정론 위치 판정 + status 상단 노출."""

    @staticmethod
    def _cp(decision: bool = False, design: bool = False):
        return {
            "start": {"cleared_at": "2026-07-13T00:00:00"},
            "decision": {"cleared_at": "2026-07-13T00:00:01" if decision else None},
            "design": {"cleared_at": "2026-07-13T00:00:02" if design else None},
        }

    def test_progress_position_deterministic_mapping(self):
        pos = pipeline_state.progress_position
        st = lambda *names: {n: {"at": "2026-07-13T00:00:00"} for n in names}
        # [1] 기록 없음 / 내용 만들기 중(render·message_map)
        self.assertEqual("1", pos({}, self._cp()))
        self.assertEqual("1", pos(st("start", "message_map", "render"), self._cp()))
        # [3] decision 청산 후 다음 미기록 / wireframe_* 기록
        self.assertEqual("3", pos(st("render"), self._cp(decision=True)))
        self.assertEqual("3", pos(st("render", "wireframe_bundle"), self._cp(decision=True)))
        # [4] stage9·design_brief 계열
        self.assertEqual("4", pos(st("render", "design_brief"), self._cp(decision=True)))
        self.assertEqual("4", pos(st("render", "stage9_apply"), self._cp(decision=True)))
        # [4+] refine_* 있고 approve 없음
        self.assertEqual("4+", pos(st("render", "stage9_apply", "refine_collect"), self._cp(decision=True)))
        # [5] approve 또는 design 체크포인트 청산
        self.assertEqual("5", pos(st("render", "refine_collect", "approve"), self._cp(decision=True)))
        self.assertEqual("5", pos(st("render"), self._cp(decision=True, design=True)))

    def test_format_status_starts_with_progress_bar(self):
        view = {"run_id": "r", "mode": None, "input": None, "has_state_file": False,
                "stages": {"stage9_bundle": {"at": "2026-07-13T00:00:00", "source": "recorded"}},
                "checkpoints": self._cp(decision=True), "message_map": None, "warnings": [],
                "next": {"kind": "command", "why": "w", "command": "c"}}
        out = pipeline_state.format_status(view)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("공정 지도: [1]내용 만들기"))
        self.assertEqual("현재: ▶ [4] 디자인 입히기", lines[1])
        # resolve()가 계산한 progress가 있으면 그것을 우선한다
        view["progress"] = {"position": "4+", "label": "[4+] 디자인 고도화"}
        self.assertIn("현재: ▶ [4+] 디자인 고도화", pipeline_state.format_status(view))


class W25AnalysisDigestLocationSmoke(unittest.TestCase):
    """W25(NORTHSTAR 결정 13): 분석카드/프롬프트/digest를 workspace/로 통합.

    쓰기=새 위치만, 읽기=새 위치 우선 + 레거시(vendor) 폴백, start의 run/analysis 복제.
    """

    def test_save_card_writes_to_workspace_analysis(self):
        with tempfile.TemporaryDirectory() as td:
            analysis = Path(td) / "analysis"
            analyzer = SimpleNamespace(os=os, ANALYSIS_DIR=str(analysis))
            with mock.patch.object(server, "_load_analyzer", return_value=analyzer):
                saved = server.save_card("W25-CARD", "# 분석카드\nW25 내용")
            saved_path = Path(saved["path"])
            self.assertTrue(saved_path.is_file())
            self.assertEqual(analysis.resolve(), saved_path.parent.resolve())

    def test_find_analysis_file_falls_back_to_legacy(self):
        with tempfile.TemporaryDirectory() as td:
            new_dir = Path(td) / "new_analysis"
            legacy_dir = Path(td) / "legacy_analysis"
            new_dir.mkdir()
            legacy_dir.mkdir()
            legacy_card = legacy_dir / "W25-LEGACY_분석카드.md"
            legacy_card.write_text("# 레거시 카드", encoding="utf-8")
            with (
                mock.patch.object(server, "ANALYSIS", new_dir),
                mock.patch.object(server, "ANALYSIS_LEGACY", legacy_dir),
            ):
                found = server._find_analysis_file("W25-LEGACY_분석카드.md")
                self.assertEqual(legacy_card.resolve(), found.resolve())
                # 새 위치에 있으면 새 위치를 우선한다.
                new_card = new_dir / "W25-BOTH_분석카드.md"
                new_card.write_text("# 새 카드", encoding="utf-8")
                (legacy_dir / "W25-BOTH_분석카드.md").write_text("# 레거시 카드2", encoding="utf-8")
                found2 = server._find_analysis_file("W25-BOTH_분석카드.md")
                self.assertEqual(new_card.resolve(), found2.resolve())

    def test_start_copies_bid_analysis_assets_into_run(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            analysis_dir = root / "analysis"
            analysis_dir.mkdir()
            bid = "W25-START-001"
            (analysis_dir / f"{bid}_분석카드.md").write_text("# 카드", encoding="utf-8")
            (analysis_dir / f"{bid}_프롬프트.txt").write_text("프롬프트 본문", encoding="utf-8")
            run_dir = root / "run"
            run_dir.mkdir()
            with (
                mock.patch.object(proposal_pipeline, "ANALYSIS_DIR", analysis_dir),
                mock.patch.object(proposal_pipeline, "ANALYSIS_DIR_LEGACY", root / "no_such_legacy"),
            ):
                copied = proposal_pipeline._copy_bid_analysis_assets(run_dir, bid)
            self.assertEqual(2, len(copied))
            self.assertTrue((run_dir / "analysis" / f"{bid}_분석카드.md").is_file())
            self.assertTrue((run_dir / "analysis" / f"{bid}_프롬프트.txt").is_file())


class W26InstitutionResearchSmoke(unittest.TestCase):
    """W26(목표조정 8·9): 기관 공개 조사(문서 밖 근거) 검증·브랜드→스킨 변환·번들."""

    def test_validate_reports_missing_source_bad_hex_and_hook_source_warning(self):
        import institution_research as ir
        res = {
            "institution": "",
            "sources": [],
            "content_hooks": [{"claim": "출처 없는 훅", "use_in": "도입 직인용"}],
            "brand_tokens": {"colors": {"primary": "notahex"}},
        }
        v = ir.validate(res)
        joined_err = "\n".join(v["errors"])
        self.assertIn("institution", joined_err)
        self.assertIn("sources", joined_err)
        self.assertIn("hex", joined_err)
        self.assertTrue(any("source 없음" in w for w in v["warnings"]))

    def test_validate_passes_with_complete_hex_and_sourced_hook(self):
        import institution_research as ir
        res = {
            "institution": "테스트대학교",
            "sources": ["https://example.org/about"],
            "content_hooks": [{"claim": "훅", "use_in": "도입 직인용", "source": "https://example.org/news"}],
            "brand_tokens": {"colors": {"primary": "#123456"}},
        }
        v = ir.validate(res)
        self.assertEqual([], v["errors"])
        self.assertEqual([], v["warnings"])

    def test_to_skin_maps_primary_accent_and_brand(self):
        import institution_research as ir
        res = {
            "institution": "테스트대학교",
            "sources": ["https://example.org/about"],
            "brand_tokens": {
                "colors": {"primary": "#123456", "accent": "#ABCDEF"},
                "fonts": {"family": "Pretendard"},
                "logo": {"path": "logo.png"},
            },
        }
        skin = ir.to_skin(res, "test_inst")
        self.assertEqual("123456", skin["colors"]["navy"])
        self.assertEqual("ABCDEF", skin["colors"]["orange"])
        self.assertEqual("Pretendard", skin["fonts"]["family"])
        self.assertEqual("테스트대학교", skin["brand"]["client_name"])
        self.assertEqual("logo.png", skin["brand"]["client_logo"])
        self.assertEqual("test_inst", skin["_meta"]["name"])
        self.assertEqual("https://example.org/about", skin["_meta"]["provenance"])
        self.assertFalse(skin["_meta"]["self_contained"])

    def test_bundle_prompt_mentions_citation_and_source(self):
        import institution_research as ir
        prompt = ir.build_prompt("some_run", institution="테스트기관")
        self.assertIn("직인용", prompt)
        self.assertIn("출처", prompt)

    def test_apply_registers_skin_and_updates_design_brief(self):
        skin_id = f"w26_test_{uuid.uuid4().hex[:8]}"
        skin_path = proposal_pipeline.SKINS_DIR / f"{skin_id}.json"
        self.assertFalse(skin_path.exists(), "테스트 스킨 id 충돌 — 기존 파일이 이미 있음")
        try:
            with tempfile.TemporaryDirectory() as td:
                run = Path(td) / "run"
                run.mkdir()
                (run / "institution_research.json").write_text(
                    json.dumps({
                        "institution": "가상대학교",
                        "sources": ["https://example.org/about"],
                        "brand_tokens": {"colors": {"primary": "#123456"}},
                    }, ensure_ascii=False),
                    encoding="utf-8",
                )
                (run / "design_brief.json").write_text(
                    json.dumps({
                        "schema_version": 1,
                        "skin": {"pack": "core", "skins": []},
                        "brand": {"client_name": None, "client_logo": None},
                    }, ensure_ascii=False),
                    encoding="utf-8",
                )
                result = proposal_pipeline._research_apply(
                    run, SimpleNamespace(skin_id=skin_id),
                )
                self.assertEqual(skin_id, result["skin_id"])
                self.assertTrue(skin_path.is_file())
                skin = json.loads(skin_path.read_text(encoding="utf-8"))
                self.assertEqual("123456", skin["colors"]["navy"])

                brief = design_brief.load(run)
                self.assertIn(skin_id, brief["skin"]["skins"])
                self.assertEqual("가상대학교", brief["brand"]["client_name"])

                state = pipeline_state.load(run)
                self.assertIn("research_apply", state["stages"])
        finally:
            if skin_path.exists():
                skin_path.unlink()
            self.assertFalse(skin_path.exists())  # 스킨 레지스트리 오염 0 보장


class PieceForgeSmoke(unittest.TestCase):
    """조각 신설 부품 — bundle 핸드오프 프롬프트 자기완결성 · apply 스키마 검증.

    코드를 짓지 않는다(fabrication 회피): bundle은 텍스트만, validate_schema는 지어낸 값을
    통과시키지 않는다. 정본 = proposal_system/scripts/piece_forge.py.
    """

    def test_bundle_prompt_is_self_contained(self):
        """① bundle 프롬프트에 계약·pull지점·스키마 골격·렌더러 본보기·4산출물 체크리스트가 모두 든다."""
        gap = {"slide_id": "3", "need": "병렬 주장 원자 표현 부재", "why": "", "source": "wireframe"}
        prompt = piece_forge.build_bundle_prompt(run_name="scratch", gap=gap, layer="wireframe")
        # ① gap 원문 그대로(지어내지 않음)
        self.assertIn("병렬 주장 원자 표현 부재", prompt)
        # ② 계약 5항 핵심어
        self.assertIn("원전 주권", prompt)
        self.assertIn("색 격리", prompt)
        self.assertIn("requires", prompt)
        # ③ pull 지점(형태 layer=와이어프레임, 온디스크 미러)
        self.assertIn("ref/디자인지식/와이어프레임/", prompt)
        self.assertIn(r"D:\bookcap\peedori-insta-import\cards\와이어프레임", prompt)
        # ④ 채울 골격 + ⑤ 렌더러 본보기·체크리스트
        self.assertIn('"impl": "new"', prompt)
        self.assertIn("def p_pillar_card", prompt)
        self.assertIn("packs/core/catalog_previews/INDEX.md", prompt)

    def test_theme_layer_pulls_color_not_form_dir(self):
        """② layer=theme면 pull 폴더가 테마(색)로 바뀐다(색↔형태 폴더 격리)."""
        gap = {"slide_id": None, "need": "자유 서술", "why": "", "source": "(수동 --need)"}
        prompt = piece_forge.build_bundle_prompt(run_name="scratch", gap=gap, layer="theme")
        self.assertIn("ref/디자인지식/테마/", prompt)
        self.assertNotIn("ref/디자인지식/와이어프레임/", prompt)

    def test_validate_schema_rejects_fabricated_and_accepts_real(self):
        """③ 스키마 검증: 필수 키 누락·빈 source는 오류, 실제 pillar_card는 통과."""
        errs = piece_forge.validate_schema({"id": "x"})
        self.assertTrue(any("source" in e for e in errs))
        self.assertTrue(any("requires" in e or "sizes" in e or "impl" in e for e in errs))
        data = piece_forge.load_pieces()
        pillar = piece_forge.find_piece(data, "pillar_card")
        self.assertIsNotNone(pillar)
        self.assertEqual([], piece_forge.validate_schema(pillar))

    def test_apply_unknown_id_aborts_not_silent(self):
        """④ 없는 id로 apply = 중단·표면화(조용한 통과 금지)."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            run.mkdir()
            args = SimpleNamespace(run_dir=str(run), bundle=False, piece_apply=True,
                                   id="no_such_piece", gap=None, need=None, layer="wireframe")
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run):
                with self.assertRaises(proposal_pipeline.PipelineInputError):
                    proposal_pipeline.piece_cmd(args)


class KnowledgeGapsStatusSmoke(unittest.TestCase):
    """어휘 갭 로그 처리상태 갱신 — find/update_status(멱등·사람 편집 보존·매칭 정밀)."""

    GAPS = [
        {"slide_id": "3", "wanted": "pillar_card 부재 — 병렬 주장"},
        {"slide_id": "5", "wanted": "pillar_card 부재 — 동일"},
    ]

    def test_update_status_only_matched_slide(self):
        """① --gap slide_id는 그 slide만 신설함으로 갱신, 나머지는 미해결 보존."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            knowledge_gaps.record(run, self.GAPS, "wireframe")
            res = knowledge_gaps.update_status(run, "신설함", slide_id="3")
            self.assertEqual(1, res["updated"])
            data = json.loads((run / "knowledge_gaps.json").read_text(encoding="utf-8"))
            by_slide = {e["slide_id"]: e["status"] for e in data["entries"]}
            self.assertEqual("신설함", by_slide["3"])
            self.assertEqual(knowledge_gaps.DEFAULT_STATUS, by_slide["5"])

    def test_update_status_idempotent_and_no_match_is_noop(self):
        """② 재실행 멱등 + 매칭 0건이면 파일 무변경(조용한 신규 생성 없음)."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            knowledge_gaps.record(run, self.GAPS, "wireframe")
            knowledge_gaps.update_status(run, "신설함", slide_id="3")
            first = (run / "knowledge_gaps.json").read_text(encoding="utf-8")
            knowledge_gaps.update_status(run, "신설함", slide_id="3")
            self.assertEqual(first, (run / "knowledge_gaps.json").read_text(encoding="utf-8"))
            res = knowledge_gaps.update_status(run, "신설함", slide_id="999")
            self.assertEqual(0, res["updated"])

    def test_find_by_slide_and_need(self):
        """③ find는 slide_id·need로 회수(bundle --gap 경로). 없으면 빈 리스트."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            knowledge_gaps.record(run, self.GAPS, "wireframe")
            hits = knowledge_gaps.find(run, slide_id="3")
            self.assertEqual(1, len(hits))
            self.assertIn("병렬 주장", hits[0]["need"])
            self.assertEqual([], knowledge_gaps.find(run, slide_id="42"))

    def test_update_requires_a_filter(self):
        """④ slide_id·need 둘 다 없으면 무엇을 고칠지 모르므로 ValueError(지어내지 않는다)."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            knowledge_gaps.record(run, self.GAPS, "wireframe")
            with self.assertRaises(ValueError):
                knowledge_gaps.update_status(run, "신설함")


class CurateSmoke(unittest.TestCase):
    """큐레이션 생애주기 — 라이브러리 스캔 · register(싱크백) · 참고자료 반입(파일+링크).

    지어내지 않는다: 없는 자산 register는 중단, 반입 스캔은 시스템 프리뷰·예시 주석을
    사용자 자료로 세지 않는다. 정본 = proposal_system/scripts/curate.py (DESIGN_ASSETS_LANE §5-④-③).
    """

    def test_scan_library_reads_real_skins_and_guides_no_fabrication(self):
        """① 라이브러리 스캔이 실제 skins/·config 가이드를 필수 키와 함께 반환(지어내지 않음)."""
        entries = curate.scan_library()
        ids = {e["id"] for e in entries}
        # 실제 스킨(현 repo) — 존재를 지어내지 않고 실측
        self.assertTrue({"pebble", "lecture-dark", "sewu"} <= ids, ids)
        for e in entries:
            for k in ("kind", "id", "source_path", "exists", "registered"):
                self.assertIn(k, e)
            self.assertIn(e["kind"], ("skin", "guide"))

    def test_register_copies_into_assets_and_is_idempotent(self):
        """② register = design-assets/로 복사 + 매니페스트 registered 반영, 재실행 멱등."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            skins = base / "skins"
            skins.mkdir()
            (skins / "demo.json").write_text(
                json.dumps({"colors": {"navy": "112233"},
                            "_meta": {"name": "demo", "self_contained": True, "provenance": "unit"}},
                           ensure_ascii=False),
                encoding="utf-8",
            )
            assets = base / "design-assets"
            with (
                mock.patch.object(curate, "SKINS_DIR", skins),
                mock.patch.object(curate, "ASSETS_DIR", assets),
                mock.patch.object(curate, "ASSET_SKINS", assets / "skins"),
                mock.patch.object(curate, "ASSET_GUIDES", assets / "guides"),
                mock.patch.object(curate, "MANIFEST_JSON", assets / "curation_manifest.json"),
                mock.patch.object(curate, "MANIFEST_MD", assets / "curation_library.md"),
                mock.patch.object(curate, "scan_guides", lambda: []),
            ):
                res = curate.register("demo")
                self.assertEqual("demo", res["id"])
                self.assertTrue((assets / "skins" / "demo.json").is_file())
                mani = json.loads((assets / "curation_manifest.json").read_text(encoding="utf-8"))
                demo = next(e for e in mani["entries"] if e["id"] == "demo")
                self.assertTrue(demo["registered"])
                first = (assets / "skins" / "demo.json").read_text(encoding="utf-8")
                curate.register("demo")  # 멱등
                self.assertEqual(first, (assets / "skins" / "demo.json").read_text(encoding="utf-8"))

    def test_register_unknown_id_aborts_not_silent(self):
        """③ 없는 id register = ValueError(조용한 통과·지어내기 금지)."""
        with (
            mock.patch.object(curate, "scan_skins", lambda: []),
            mock.patch.object(curate, "scan_guides", lambda: []),
        ):
            with self.assertRaises(ValueError):
                curate.register("no_such_asset")

    def test_scan_intake_excludes_system_previews_and_example_links(self):
        """④ 반입 스캔: 사용자 파일만(시스템 프리뷰 제외) · 실제 링크만(주석 예시 제외)."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            refs = run / curate.REFS_DIRNAME
            refs.mkdir()
            (refs / "moodboard.png").write_bytes(b"user")          # 사용자 반입 파일
            (refs / "pillar_card.png").write_bytes(b"system")      # 시스템 프리뷰(매니페스트 등재)
            (refs / curate.REFS_MANIFEST).write_text(
                json.dumps({"per_slide": {"3": [{"file": "design_refs/pillar_card.png"}]}}),
                encoding="utf-8",
            )
            (refs / curate.REFS_NOTE).write_text(
                "링크:\nhttps://real.example/board  실제 링크\n"
                "<!-- 예시: https://example.com/ignore-me -->\n",
                encoding="utf-8",
            )
            scanned = curate.scan_intake(run)
            self.assertEqual(["moodboard.png"], scanned["files"])
            self.assertEqual(["https://real.example/board"], scanned["links"])

    def test_open_intake_preserves_human_edits(self):
        """⑤ refs.md가 이미 있으면 덮지 않는다(사람이 붙인 링크 보존)."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            note = curate.open_intake(run)
            note.write_text("https://my.link/keep\n", encoding="utf-8")
            curate.open_intake(run)  # 재호출
            self.assertEqual("https://my.link/keep\n", note.read_text(encoding="utf-8"))


class CheckpointAckApiSmoke(unittest.TestCase):
    """/api/ack는 검증된 run의 사람 관문 파일만 대시보드 provenance로 쓴다 (W27 P0)."""

    def test_ack_writes_dashboard_artifact(self):
        with tempfile.TemporaryDirectory() as td:
            runs = Path(td) / "runs"
            run = runs / "gen_demo"
            run.mkdir(parents=True)
            with mock.patch.object(server, "RUNS", runs):
                code, body = _post_json("/api/ack", {
                    "run_id": run.name, "gate": "design_refs", "decision": "confirm",
                })
            self.assertEqual(200, code)
            self.assertTrue(body["ok"])
            ack = pipeline_state.read_ack(run, "design_refs")
            self.assertEqual("confirm", ack["decision"])
            self.assertEqual("dashboard", ack["via"])

    def test_ack_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            runs = Path(td) / "runs"
            runs.mkdir()
            with mock.patch.object(server, "RUNS", runs):
                code, _ = _post_json("/api/ack", {
                    "run_id": "../outside", "gate": "design", "decision": "confirm",
                })
            self.assertEqual(400, code)

    def test_ack_rejects_unknown_gate(self):
        with tempfile.TemporaryDirectory() as td:
            runs = Path(td) / "runs"
            run = runs / "gen_demo"
            run.mkdir(parents=True)
            with mock.patch.object(server, "RUNS", runs):
                code, _ = _post_json("/api/ack", {
                    "run_id": run.name, "gate": "research", "decision": "confirm",
                })
            self.assertEqual(400, code)
            self.assertFalse((run / pipeline_state.ACK_DIR).exists())

    def test_skip_only_allowed_for_skippable_gates(self):
        with tempfile.TemporaryDirectory() as td:
            runs = Path(td) / "runs"
            run = runs / "gen_demo"
            run.mkdir(parents=True)
            with mock.patch.object(server, "RUNS", runs):
                decision_code, _ = _post_json("/api/ack", {
                    "run_id": run.name, "gate": "decision", "decision": "skip",
                })
                skeleton_code, body = _post_json("/api/ack", {
                    "run_id": run.name, "gate": "skeleton_review", "decision": "skip",
                })
        self.assertEqual(400, decision_code)
        self.assertEqual(200, skeleton_code)
        self.assertEqual("skip", body["ack"]["decision"])


class ImageWorkorderSmoke(unittest.TestCase):
    """검토 대기 카드의 이미지 분업 지시서 요약 (W27 P2 — design_spec.json → 카드)."""

    def test_workorder_routes_and_none_count(self):
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            (run / "design_spec.json").write_text(json.dumps({"slides": [
                {"slide_id": "s01", "image_kind": "evidence"},  # 기본값 → user_asset
                {"slide_id": "s02", "image_kind": "mood"},      # 기본값 → codex_gen
                {"slide_id": "s03", "image_kind": "conceptual", "source_route": "web_sample"},
                {"slide_id": "s04", "image_kind": "none", "none_reason": "텍스트 위계만으로 충분"},
            ]}, ensure_ascii=False), encoding="utf-8")
            wo = server._image_workorder(run)
            self.assertEqual(["s01"], wo["user_asset"])
            self.assertEqual(["s02"], wo["codex_gen"])
            self.assertEqual(["s03"], wo["web_sample"])
            self.assertEqual(1, wo["none"])

    def test_workorder_absent_when_no_spec(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertIsNone(server._image_workorder(Path(td)))


class OptionalCheckpointsSmoke(unittest.TestCase):
    """research는 optional 유지, design_refs·design은 대시보드 ack 전속 human 관문 (W27 P0).

    정주행에서 "절차 없이 그대로 넘어가는" 문제의 해결: 소프트 정지와 달리 `go`를 다시 쳐도
    자동으로 안 지나간다(implied-clear 없음). 정본 = pipeline_state (DESIGN_ASSETS_LANE §5-④, 결정 2026-07-14).
    """

    @staticmethod
    def _stg(t):
        return {"at": f"2026-07-14T00:{t:02d}:00"}

    @staticmethod
    def _write_ack(run, gate, decision="confirm", via="dashboard", at=None):
        path = pipeline_state.ack_path(run, gate)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "gate": gate, "decision": decision,
            "at": at or "2999-01-01T00:00:00+09:00", "via": via,
        }), encoding="utf-8")
        return path

    def _bid_run(self, td, **cps):
        run = Path(td) / "run"
        run.mkdir(parents=True)
        st = pipeline_state._blank(run)
        st["mode"] = "direct"
        st["input"] = {"kind": "bid"}
        for k, v in cps.items():
            st["checkpoints"][k] = {"cleared_at": v}
        pipeline_state.save(run, st)
        return run

    def _refine_phase(self, run):
        """refine_collect까지 끝난 [4+] 상태로 조립(design_refs 관문 도달 조건)."""
        st = pipeline_state.load(run)
        st["stages"] = {n: self._stg(t) for n, t in [
            ("render", 2), ("review_resolve", 2), ("wireframe_bundle", 2), ("wireframe_apply", 3),
            ("design_brief", 3), ("stage9_bundle", 4), ("stage9_apply", 5),
            ("refine_bundle", 6), ("refine_collect", 7)]}
        pipeline_state.save(run, st)
        for f in ("deck.json", "design_brief.json", "design_overrides.json",
                  "design_spec.json", "wireframe.json"):
            (run / f).write_text("{}", encoding="utf-8")

    def _skeleton_phase(self, run):
        """message_map 수거와 skeleton 역제안까지 끝난 스토리라인 생성 전 상태."""
        st = pipeline_state.load(run)
        st["stages"].update({
            "message_map": self._stg(1),
            "skeleton": self._stg(2),
        })
        pipeline_state.save(run, st)
        (run / "message_map.json").write_text("{}", encoding="utf-8")
        (run / "skeleton.json").write_text("{}", encoding="utf-8")
        (run / "deck.html").write_text("<html></html>", encoding="utf-8")

    def _wireframe_phase(self, run):
        """wireframe 적용까지 끝난 테마 입히기 전 상태."""
        st = pipeline_state.load(run)
        st["stages"].update({
            "render": self._stg(2),
            "review_resolve": self._stg(2),
            "wireframe_bundle": self._stg(3),
            "wireframe_apply": self._stg(4),
        })
        pipeline_state.save(run, st)
        (run / "deck.html").write_text("<html></html>", encoding="utf-8")
        (run / "wireframe.json").write_text("{}", encoding="utf-8")
        (run / "gating_report.json").write_text("{}", encoding="utf-8")

    def test_research_offered_for_bid_not_brief_and_autosatisfied_by_file(self):
        """① research: bid+start통과면 선택 관문, brief면 안 뜸, institution_research.json 있으면 자동 충족."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2026-07-14T00:00:00")
            n = pipeline_state.resolve(run)["next"]
            self.assertEqual("checkpoint", n["kind"])
            self.assertEqual("research", n["checkpoint"])
            self.assertTrue(n.get("optional"))
            # 조사 파일이 생기면 자동 충족(다음 단계로)
            (run / "institution_research.json").write_text("{}", encoding="utf-8")
            self.assertNotEqual("research", pipeline_state.resolve(run)["next"].get("checkpoint"))
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"; run.mkdir(parents=True)
            st = pipeline_state._blank(run); st["mode"] = "direct"; st["input"] = {"kind": "brief"}
            st["checkpoints"]["start"] = {"cleared_at": "2026-07-14T00:00:00"}
            pipeline_state.save(run, st)
            self.assertNotEqual("research", pipeline_state.resolve(run)["next"].get("checkpoint"))

    def test_design_refs_gates_handoff_until_confirm(self):
        """② design_refs: refine_collect 후 선택 관문 → 통과(clear)해야 refine_handoff로."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2026-07-14T00:00:00", decision="2026-07-14T00:01:00")
            self._refine_phase(run)
            n = pipeline_state.resolve(run)["next"]
            self.assertEqual("checkpoint", n["kind"])
            self.assertEqual("design_refs", n["checkpoint"])
            self.assertTrue(n.get("optional"))
            pipeline_state.clear_checkpoint(run, "design_refs")
            self.assertEqual("refine_handoff", pipeline_state.resolve(run)["next"].get("stage"))

    def test_optional_checkpoint_not_implied_by_downstream_stages(self):
        """③ 선택 관문은 산출물로 implied-clear 되지 않는다(에이전트가 밀고 지나가지 못함)."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2026-07-14T00:00:00", decision="2026-07-14T00:01:00")
            self._refine_phase(run)
            st = pipeline_state.load(run)
            st["stages"]["refine_handoff"] = self._stg(8)  # 하류 산출물이 있어도
            pipeline_state.save(run, st)
            eff = pipeline_state._effective_checkpoints(st["checkpoints"], st["stages"])
            self.assertIsNone(eff["design_refs"]["cleared_at"])  # design_refs는 여전히 미통과

    def test_human_commands_fail_without_ack(self):
        """① refine --handoff와 approve는 ack 없이는 main에서 비0 종료한다."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2026-07-14T00:00:00", decision="2026-07-14T00:01:00")
            self._refine_phase(run)
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run):
                with mock.patch.object(_sys, "argv", [
                    "proposal_pipeline.py", "refine", "--run", run.name, "--handoff",
                ]), mock.patch("sys.stderr", new=io.StringIO()):
                    self.assertNotEqual(0, proposal_pipeline.main())
                with mock.patch.object(_sys, "argv", [
                    "proposal_pipeline.py", "approve", "--run", run.name,
                ]), mock.patch("sys.stderr", new=io.StringIO()):
                    self.assertNotEqual(0, proposal_pipeline.main())

    def test_go_confirm_rejects_human_checkpoint(self):
        """② --confirm은 human 관문에 비0이며 안내를 stderr로 낸다."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2026-07-14T00:00:00", decision="2026-07-14T00:01:00")
            self._refine_phase(run)
            err = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run), \
                 mock.patch("sys.stderr", new=err):
                rc = proposal_pipeline.go_cmd(SimpleNamespace(run=run.name, confirm=True, json=False))
            self.assertNotEqual(0, rc)
            self.assertIn("[GO 거부]", err.getvalue())
            self.assertIn("--confirm은 이 관문에 무효", err.getvalue())

        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(
                td, start="2026-07-14T00:00:00", decision="2026-07-14T00:01:00"
            )
            self._wireframe_phase(run)
            err = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run), \
                 mock.patch("sys.stderr", new=err):
                rc = proposal_pipeline.go_cmd(SimpleNamespace(run=run.name, confirm=True, json=False))
            self.assertNotEqual(0, rc)
            self.assertIn("--confirm은 이 관문에 무효", err.getvalue())

    def test_dashboard_ack_is_consumed_and_cleared(self):
        """③ ack 배치 후 go가 통과하고 checkpoint cleared_at을 기록한다."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2026-07-14T00:00:00", decision="2026-07-14T00:01:00")
            self._refine_phase(run)
            self._write_ack(run, "design_refs")
            out = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run), \
                 mock.patch.object(proposal_pipeline, "_go_refine_handoff", return_value=True), \
                 mock.patch("sys.stdout", new=out):
                rc = proposal_pipeline.go_cmd(SimpleNamespace(run=run.name, confirm=False, json=False))
            self.assertEqual(0, rc)
            cleared = pipeline_state.load(run)["checkpoints"]["design_refs"]["cleared_at"]
            self.assertIsNotNone(cleared)
            self.assertIn("[GO] ack 확인: design_refs decision=confirm via=dashboard", out.getvalue())

        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(
                td, start="2026-07-14T00:00:00", decision="2026-07-14T00:01:00"
            )
            self._wireframe_phase(run)
            with mock.patch.object(server, "RUNS", Path(td)):
                code, body = _post_json("/api/ack", {
                    "run_id": run.name,
                    "gate": "wireframe_review",
                    "decision": "skip",
                })
            self.assertEqual(200, code)
            self.assertEqual("skip", body["ack"]["decision"])
            out = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run), \
                 mock.patch.object(proposal_pipeline, "_go_design_brief", return_value=True), \
                 mock.patch("sys.stdout", new=out):
                rc = proposal_pipeline.go_cmd(SimpleNamespace(run=run.name, confirm=False, json=False))
            self.assertEqual(0, rc)
            self.assertIsNotNone(
                pipeline_state.load(run)["checkpoints"]["wireframe_review"]["cleared_at"]
            )
            self.assertIn(
                "[GO] ack 확인: wireframe_review decision=skip via=dashboard",
                out.getvalue(),
            )

    def test_non_dashboard_ack_is_invalid(self):
        """④ via가 dashboard가 아니면 ack 무효이며 waiting_human 상태를 유지한다."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2026-07-14T00:00:00", decision="2026-07-14T00:01:00")
            self._refine_phase(run)
            self._write_ack(run, "design_refs", via="session")
            self.assertIsNone(pipeline_state.read_ack(run, "design_refs"))
            out = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run), \
                 mock.patch("sys.stdout", new=out):
                rc = proposal_pipeline.go_cmd(SimpleNamespace(run=run.name, confirm=False, json=False))
            self.assertEqual(0, rc)
            self.assertIsNone(pipeline_state.load(run)["checkpoints"]["design_refs"]["cleared_at"])
            self.assertIn("[GO 대기] waiting_human:design_refs", out.getvalue())

    def test_research_confirm_remains_optional(self):
        """⑤ research optional 관문은 기존처럼 go --confirm으로 통과한다."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2026-07-14T00:00:00")
            waiting = {"next": {"kind": "checkpoint", "checkpoint": "research"}}
            done = {"next": {"kind": "done"}}
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run), \
                 mock.patch.object(proposal_pipeline, "_run_state_view",
                                   side_effect=[waiting, done, done]), \
                 mock.patch.object(pipeline_state, "format_status", return_value="status"):
                rc = proposal_pipeline.go_cmd(SimpleNamespace(run=run.name, confirm=True, json=False))
            self.assertEqual(0, rc)
            self.assertIsNotNone(pipeline_state.load(run)["checkpoints"]["research"]["cleared_at"])

    def test_skeleton_review_gates_only_before_storyline_and_accepts_skip_ack(self):
        """① skeleton 완료 뒤 관문, 기존 storyline은 면제, dashboard skip ack는 소비된다."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2026-07-14T00:00:00", research="2026-07-14T00:00:01")
            self._skeleton_phase(run)
            nxt = pipeline_state.resolve(run)["next"]
            self.assertEqual("checkpoint", nxt["kind"])
            self.assertEqual("skeleton_review", nxt["checkpoint"])
            self.assertTrue(nxt["optional"])
            self.assertTrue(nxt["human"])
            legacy = run / "storyline.json"
            legacy.write_text("{}", encoding="utf-8")
            legacy_next = pipeline_state.resolve(run, render_input=legacy)["next"]
            self.assertNotEqual("skeleton_review", legacy_next.get("checkpoint"))

        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2026-07-14T00:00:00", research="2026-07-14T00:00:01")
            self._skeleton_phase(run)
            self._write_ack(run, "skeleton_review", decision="skip")
            out = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run):
                with mock.patch("sys.stdout", new=out):
                    rc = proposal_pipeline.go_cmd(SimpleNamespace(run=run.name, confirm=False, json=False))
            self.assertEqual(0, rc)
            self.assertIsNotNone(pipeline_state.load(run)["checkpoints"]["skeleton_review"]["cleared_at"])

    def test_decision_rejects_confirm_and_consumes_dashboard_ack(self):
        """② decision은 human 관문이며 --confirm 거부, dashboard ack만 clearance를 만든다."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2026-07-14T00:00:00")
            st = pipeline_state.load(run)
            st["stages"]["render"] = self._stg(2)
            pipeline_state.save(run, st)
            (run / "deck.html").write_text("<html></html>", encoding="utf-8")
            nxt = pipeline_state.resolve(run)["next"]
            self.assertEqual("decision", nxt["checkpoint"])
            self.assertIn(str(run / "storyline.json"), nxt["review"])
            self.assertIn(str(run / "message_map.json"), nxt["review"])
            err = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run):
                with mock.patch("sys.stderr", new=err):
                    rc = proposal_pipeline.go_cmd(SimpleNamespace(run=run.name, confirm=True, json=False))
            self.assertNotEqual(0, rc)
            self.assertIn("[GO 거부]", err.getvalue())
            self._write_ack(run, "decision")
            waiting = {"next": nxt}
            done = {"next": {"kind": "done", "why": "done", "command": "done"}}
            out = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run):
                with mock.patch.object(proposal_pipeline, "_run_state_view", side_effect=[waiting, done, done]):
                    with mock.patch.object(pipeline_state, "format_status", return_value="status"):
                        with mock.patch("sys.stdout", new=out):
                            rc = proposal_pipeline.go_cmd(SimpleNamespace(run=run.name, confirm=False, json=False))
            self.assertEqual(0, rc)
            self.assertIsNotNone(pipeline_state.load(run)["checkpoints"]["decision"]["cleared_at"])

    def test_recorded_decision_rearms_and_rejects_old_ack_then_accepts_new_ack(self):
        """③ 감시 파일 수정은 recorded clearance와 낡은 ack를 무효화하고 새 ack로 해소된다."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(td, start="2020-01-01T00:00:00", decision="2020-01-01T00:01:00")
            st = pipeline_state.load(run)
            st["stages"]["render"] = self._stg(2)
            pipeline_state.save(run, st)
            for filename in ("storyline.json", "message_map.json"):
                path = run / filename
                path.write_text("{}", encoding="utf-8")
                os.utime(path, (1_700_000_000, 1_700_000_000))
            nxt = pipeline_state.resolve(run)["next"]
            self.assertEqual("decision", nxt["checkpoint"])
            self.assertTrue(nxt["why"].startswith("[재무장]"))
            summary = server._run_status_summary(run)
            self.assertEqual("decision", summary["human_gate"])
            self.assertTrue(summary["human_label"].startswith("[재무장]"))
            self.assertFalse(summary["human_skippable"])
            old_cleared = pipeline_state.load(run)["checkpoints"]["decision"]["cleared_at"]
            self._write_ack(run, "decision", at="2021-01-01T00:00:00+09:00")
            out = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run):
                with mock.patch.object(proposal_pipeline, "_go_resolution_skeleton"):
                    with mock.patch("sys.stdout", new=out):
                        rc = proposal_pipeline.go_cmd(SimpleNamespace(run=run.name, confirm=False, json=False))
            self.assertEqual(0, rc)
            self.assertEqual(old_cleared, pipeline_state.load(run)["checkpoints"]["decision"]["cleared_at"])
            self.assertIn("ack가 산출물 변경보다 오래됨 - 재검토 필요", out.getvalue())
            self._write_ack(run, "decision", at="2024-01-01T00:00:00+09:00")
            out = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run):
                with mock.patch.object(proposal_pipeline, "_go_review_resolve", return_value=True):
                    with mock.patch.object(proposal_pipeline, "_go_resolution_skeleton"):
                        with mock.patch("sys.stdout", new=out):
                            rc = proposal_pipeline.go_cmd(SimpleNamespace(run=run.name, confirm=False, json=False))
            self.assertEqual(0, rc)
            self.assertNotEqual("decision", pipeline_state.resolve(run)["next"].get("checkpoint"))

    def test_implied_decision_clearance_is_not_rearmed(self):
        """④ 상태파일 없는 레거시 지문 clearance는 감시 산출물보다 오래돼도 재무장하지 않는다."""
        with tempfile.TemporaryDirectory() as td:
            run = Path(td)
            run.mkdir(exist_ok=True)
            for filename in ("manifest_render.json", "design_brief.json", "storyline.json", "message_map.json"):
                (run / filename).write_text("{}", encoding="utf-8")
            view = pipeline_state.resolve(run)
            self.assertEqual("inferred", view["checkpoints"]["decision"]["source"])
            self.assertNotEqual("decision", view["next"].get("checkpoint"))

    def test_approve_rejects_stale_design_clearance(self):
        """⑤ design clearance 뒤 deck.html 변경 시 approve는 새 사람 ack 전까지 비0이다."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(
                td, start="2020-01-01T00:00:00", decision="2020-01-01T00:01:00",
                design="2020-01-01T00:02:00",
            )
            deck_html = run / "deck.html"
            deck_html.write_text("<html></html>", encoding="utf-8")
            (run / "deck.json").write_text("{}", encoding="utf-8")
            os.utime(deck_html, (1_700_000_000, 1_700_000_000))
            err = io.StringIO()
            with mock.patch.object(proposal_pipeline, "_render_run_dir", return_value=run):
                with mock.patch.object(_sys, "argv", ["proposal_pipeline.py", "approve", "--run", run.name]):
                    with mock.patch("sys.stderr", new=err):
                        rc = proposal_pipeline.main()
            self.assertNotEqual(0, rc)
            self.assertIn("재검토 필요", err.getvalue())

    def test_wireframe_review_surface_legacy_guard_and_rearm(self):
        """wireframe_apply 후 정지, 레거시 최초 면제, recorded clearance 뒤 갱신 재무장."""
        with tempfile.TemporaryDirectory() as td:
            run = self._bid_run(
                td, start="2026-07-14T00:00:00", decision="2026-07-14T00:01:00"
            )
            self._wireframe_phase(run)
            nxt = pipeline_state.resolve(run)["next"]
            self.assertEqual("checkpoint", nxt["kind"])
            self.assertEqual("wireframe_review", nxt["checkpoint"])
            self.assertTrue(nxt["optional"])
            self.assertTrue(nxt["human"])
            self.assertEqual(
                [str(run / "deck.html"), str(run / "wireframe.json"),
                 str(run / "gating_report.json")],
                nxt["review"],
            )

            st = pipeline_state.load(run)
            st["stages"]["design_brief"] = self._stg(5)
            pipeline_state.save(run, st)
            (run / "design_brief.json").write_text("{}", encoding="utf-8")
            self.assertNotEqual(
                "wireframe_review", pipeline_state.resolve(run)["next"].get("checkpoint")
            )

            pipeline_state.clear_checkpoint(run, "wireframe_review")
            os.utime(run / "wireframe.json", (2_000_000_000, 2_000_000_000))
            nxt = pipeline_state.resolve(run)["next"]
            self.assertEqual("wireframe_review", nxt["checkpoint"])
            self.assertTrue(nxt["why"].startswith("[재무장]"))
            self.assertIn("wireframe.json", nxt["why"])
            summary = server._run_status_summary(run)
            self.assertEqual("wireframe_review", summary["human_gate"])
            self.assertTrue(summary["human_label"].startswith("[재무장]"))
            self.assertTrue(summary["human_skippable"])


class KnowledgeRefsSmoke(unittest.TestCase):
    """W27 P1a 레퍼런스 시각 채널 — 지식 카드(examples/source 링크) → ig 폴더 jpg 결정론 수집.

    정본 = design_spec.py의 _resolve_card/_collect_knowledge_refs(D1·D2, CONTEXT/DESIGN_KNOWLEDGE_TEETH.md
    §2·§3 P1a). 실제 D:\\bookcap에 의존하지 않고 tempfile로 가짜 카드 루트를 구성한다.
    """

    @staticmethod
    def _write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    @classmethod
    def _fake_images_root(cls, root: Path) -> Path:
        """카드 루트 + grouped-images 폴더를 갖춘 가짜 reference_images_root 구성."""
        # 카드A(와이어프레임) — examples 링크 있음 → 예시 카드 경유(resolved_via=examples).
        cls._write(root / "cards" / "와이어프레임" / "카드A.md", """---
name: 카드A
claim: 카드A 원칙 주장
type: principle
layer: wireframe
apply: proactive
source: peedori_ ig_999999
examples: [예시A]
---

본문.

**조작적 정의**
- 규칙 1
- 규칙 2

[[다른카드]]
""")
        # 예시A — 카드A가 인용하는 example 카드(source ig_111111).
        cls._write(root / "cards" / "examples" / "예시A.md", """---
name: 예시A
proves: 예시A 증명
type: example
kind: before_after
source: peedori_ ig_111111
---

**교정 규칙**: 이렇게 고친다.

[[카드A]]
""")
        # 카드B(테마) — examples 빈 리스트 → 폴백 = 자기 source(ig_222222).
        cls._write(root / "cards" / "테마" / "카드B.md", """---
name: 카드B
claim: 카드B 원칙 주장
type: principle
layer: theme
apply: proactive
source: peedori_ ig_222222
examples: []
---

본문 설명.
""")
        # 카드C(와이어프레임) — ig_333333에 이미지 10장(6장 상한 검증용).
        cls._write(root / "cards" / "와이어프레임" / "카드C.md", """---
name: 카드C
claim: 카드C 원칙 주장
type: principle
layer: wireframe
apply: proactive
source: peedori_ ig_333333
examples: []
---

본문.
""")

        for i in range(1, 3):
            img = root / "grouped-images" / "ig_111111" / f"0{i}.jpg"
            img.parent.mkdir(parents=True, exist_ok=True)
            img.write_bytes(b"fake-jpg")
        img = root / "grouped-images" / "ig_222222" / "01.jpg"
        img.parent.mkdir(parents=True, exist_ok=True)
        img.write_bytes(b"fake-jpg")
        for i in range(1, 11):
            img = root / "grouped-images" / "ig_333333" / f"{i:02d}.jpg"
            img.parent.mkdir(parents=True, exist_ok=True)
            img.write_bytes(b"fake-jpg")
        return root

    def test_wireframe_prompt_indexes_wireframe_cards_only(self):
        """와이어프레임 카드의 name·claim만 색인하고 테마·본문은 주입하지 않는다."""
        import design_spec
        import wireframe

        with tempfile.TemporaryDirectory() as td:
            images_root = self._fake_images_root(Path(td) / "img_root")
            with mock.patch.object(
                design_spec, "_reference_images_root", return_value=images_root
            ):
                prompt = wireframe.build_prompt(WireframeContractSmoke.DECK)

        self.assertIn("## 디자인지식 카드 색인 (형태 원칙 - 와이어프레임 층 전용)", prompt)
        self.assertIn("- 카드A: 카드A 원칙 주장", prompt)
        self.assertIn("- 카드C: 카드C 원칙 주장", prompt)
        self.assertNotIn("카드B 원칙 주장", prompt)
        self.assertNotIn("예시A 증명", prompt)
        self.assertNotIn("ig_999999", prompt)
        self.assertNotIn("규칙 1", prompt)
        self.assertIn('"knowledge_cards"', prompt)

    def test_wireframe_prompt_surfaces_missing_knowledge_root(self):
        """reference_images_root 부재는 하드 실패 없이 고정 문구로 표면화한다."""
        import design_spec
        import wireframe

        with mock.patch.object(design_spec, "_reference_images_root", return_value=None):
            prompt = wireframe.build_prompt(WireframeContractSmoke.DECK)
        self.assertIn(
            "(디자인지식 색인 없음 - config knowledge.reference_images_root 미설정)",
            prompt,
        )

    def test_examples_link_resolves_to_example_card_ig_folder(self):
        """① 카드A(examples: [예시A]) → 예시A의 source ig_111111 이미지로 해석된다."""
        import design_spec
        with tempfile.TemporaryDirectory() as td:
            images_root = self._fake_images_root(Path(td) / "img_root")
            cards_root = images_root / "cards"
            resolved = design_spec._resolve_card(cards_root, images_root, "카드A")
            self.assertIsNone(resolved["gap"])
            self.assertEqual("examples", resolved["resolved_via"])
            self.assertEqual(2, len(resolved["images"]))
            self.assertTrue(all(p.parent.name == "ig_111111" for p in resolved["images"]))
            self.assertIn("규칙 1", resolved["watch_for"])

    def test_empty_examples_falls_back_to_own_source(self):
        """② examples: [] 카드(카드B) → 자기 source(ig_222222)로 폴백, resolved_via=source."""
        import design_spec
        with tempfile.TemporaryDirectory() as td:
            images_root = self._fake_images_root(Path(td) / "img_root")
            cards_root = images_root / "cards"
            resolved = design_spec._resolve_card(cards_root, images_root, "카드B")
            self.assertIsNone(resolved["gap"])
            self.assertEqual("source", resolved["resolved_via"])
            self.assertEqual(1, len(resolved["images"]))
            self.assertEqual("ig_222222", resolved["images"][0].parent.name)

    def test_unknown_card_slug_surfaces_gap_without_crashing(self):
        """③ 미지 카드 슬러그 → 예외 없이 gap 사유가 채워진다(지어내지 않음)."""
        import design_spec
        with tempfile.TemporaryDirectory() as td:
            images_root = self._fake_images_root(Path(td) / "img_root")
            cards_root = images_root / "cards"
            resolved = design_spec._resolve_card(cards_root, images_root, "존재하지않는카드")
            self.assertEqual([], resolved["images"])
            self.assertIsNotNone(resolved["gap"])
            self.assertIn("존재하지않는카드", resolved["gap"])

    def test_missing_reference_images_root_skips_without_breaking_existing_collect(self):
        """④ reference_images_root 부재 → 경고만 찍고 스킵, 기존 form_needs collect 결과는 불변."""
        import design_spec
        spec = {
            "schema_version": 1, "run_id": "test", "generated_by": "llm:test",
            "slides": [
                {"slide_id": "1", "goal": "목표", "treatment": ["diagram"], "image_kind": "conceptual",
                 "form_needs": [{"kind": "piece", "id": "matrix_2x2", "why": "현위치 대비 목표"}],
                 "knowledge_cards": ["카드A"]},
            ],
            "catalog_gap": [],
        }
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            run.mkdir()
            with mock.patch.object(design_spec, "_reference_images_root", return_value=None):
                manifest = design_spec.collect_refs(run, spec)
            self.assertEqual([], manifest["knowledge_refs"])
            self.assertTrue((run / "design_refs" / "matrix_2x2.png").is_file())
            items = manifest["per_slide"]["1"]
            self.assertEqual("matrix_2x2", items[0]["id"])

    def test_per_card_limit_and_idempotent_recopy(self):
        """⑤ 카드당 최대 6장 상한 + 재실행 시 중복 복사 없음(멱등)."""
        import design_spec
        spec = {
            "schema_version": 1, "run_id": "test", "generated_by": "llm:test",
            "slides": [
                {"slide_id": "1", "goal": "목표", "treatment": ["diagram"], "image_kind": "conceptual",
                 "knowledge_cards": ["카드C"]},
            ],
            "catalog_gap": [],
        }
        with tempfile.TemporaryDirectory() as td:
            images_root = self._fake_images_root(Path(td) / "img_root")
            run = Path(td) / "run"
            run.mkdir()
            with mock.patch.object(design_spec, "_reference_images_root", return_value=images_root):
                manifest1 = design_spec.collect_refs(run, spec)
                dest_dir = run / "design_refs" / "knowledge" / "카드C"
                files1 = sorted(dest_dir.glob("*.jpg"))
                self.assertEqual(6, len(files1))
                mtimes1 = {p.name: p.stat().st_mtime_ns for p in files1}

                manifest2 = design_spec.collect_refs(run, spec)
                files2 = sorted(dest_dir.glob("*.jpg"))
                self.assertEqual(6, len(files2))
                mtimes2 = {p.name: p.stat().st_mtime_ns for p in files2}
                self.assertEqual(mtimes1, mtimes2)  # 재복사 없었음(멱등)

            kr1 = manifest1["knowledge_refs"][0]
            self.assertEqual(6, len(kr1["images"]))
            self.assertIsNone(kr1["gap"])
            kr2 = manifest2["knowledge_refs"][0]
            self.assertEqual(kr1["images"], kr2["images"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
