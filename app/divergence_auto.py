"""P3-4 (결정론 파트) — 환경 판별기 + 발산 팬아웃 직전 플랜 조립.

Phase 3 발산의 **Auto 모드** 중, 에이전트 실행 이전까지의 결정론 골격만 담는다.
실제 ultracode 팬아웃/Codex-deep 호출은 여기서 하지 않는다(사용자 명시 트리거 시
오케스트레이터가 이 플랜을 소비해 실행).

두 조각:
  1. detect_mode(): Auto 가능 여부 판별 → 못 받쳐주면 Assisted 자동 폴백
     (대시보드 포트 폴백과 같은 사고). Python에서 확인 가능한 신호만 사용하고,
     harness Workflow(ultracode) 가용 여부는 호출자(오케스트레이터)가 아는 값이라
     workflow_available 인자로 받는다(None=미상=보수적으로 Auto 불가).
  2. build_divergence_plan(): 발산추천(또는 지정) 슬라이드별로
       · axes[]  = 관점 축마다 에이전트 1개 몫 프롬프트 (perspective diversification)
       · judge_prompt = 후보 심사·정제 프롬프트
       · assisted_prompt = 단일 LLM 통합 프롬프트 (Assisted/폴백용, P3-2)
     을 조립한 **엔진-무관 구조**를 반환. "팬아웃 직전"까지 = 실행 X.

설계: QUALITY_PLAN §9.3(2모드)·§9.6-4·§9.7(환경 판별 신호).
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any, Sequence

import brainstorm

REPO_ROOT = Path(__file__).resolve().parents[1]

# 발산 후보의 template_id를 이 팩들의 카탈로그 id로 제약(카탈로그 밖 id → 렌더 폴백 방지).
_DEFAULT_PACKS = ("infomaster", "mckinsey")


def load_catalog_ids(packs: Sequence[str] = _DEFAULT_PACKS) -> list[str]:
    """지정 팩들의 templates.json에서 유효 template id 합집합(순서 보존·중복 제거).

    파일 부재/불량은 조용히 스킵(결정론). 발산 프롬프트의 template_id 제약 목록으로 쓴다.
    """
    ids: list[str] = []
    seen: set[str] = set()
    for pack in packs:
        path = REPO_ROOT / "packs" / pack / "templates.json"
        if not path.exists():
            # 격리 하우스 팩 폴백 — --pack 명시 시만(결정 11·12, 정본: app/pack_paths.py)
            path = REPO_ROOT / "packs_excluded" / pack / "templates.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        entries = data if isinstance(data, list) else (data.get("templates") or [])
        for t in entries:
            tid = t.get("id") if isinstance(t, dict) else None
            if isinstance(tid, str) and tid and tid not in seen:
                seen.add(tid)
                ids.append(tid)
    return ids

REPO_ROOT = Path(__file__).resolve().parents[1]
_COLLAB_STATE = REPO_ROOT / "CONTEXT" / "collab_state.json"

_VALID_MODES = ("auto", "assisted")


def _read_collab_tier(path: Path) -> int:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        tier = data.get("tier")
        return int(tier) if isinstance(tier, (int, float)) else 0
    except Exception:
        return 0


def detect_mode(
    *,
    workflow_available: bool | None = None,
    collab_state_path: str | Path | None = None,
    env: dict | None = None,
) -> dict:
    """발산 실행 모드 판별. 반환 {mode, engine, reason, signals}.

    우선순위:
      1) 환경변수 AUTOPROPOSAL_DIVERGENCE_MODE = auto|assisted (강제 override)
      2) workflow_available=True → Auto (engine=ultracode)
      3) codex CLI 존재 + collab tier>=2 → Auto (engine=codex-deep)
      4) 그 외 → Assisted 자동 폴백
    """
    env = os.environ if env is None else env
    tier = _read_collab_tier(Path(collab_state_path) if collab_state_path else _COLLAB_STATE)
    codex_cli = shutil.which("codex") is not None
    signals = {
        "workflow_available": workflow_available,
        "codex_cli": codex_cli,
        "collab_tier": tier,
        "env_override": env.get("AUTOPROPOSAL_DIVERGENCE_MODE"),
    }

    override = (env.get("AUTOPROPOSAL_DIVERGENCE_MODE") or "").strip().lower()
    if override in _VALID_MODES:
        engine = "ultracode" if override == "auto" else None
        return {"mode": override, "engine": engine,
                "reason": f"env override AUTOPROPOSAL_DIVERGENCE_MODE={override}",
                "signals": signals}

    if workflow_available:
        return {"mode": "auto", "engine": "ultracode",
                "reason": "Workflow(ultracode) 가용", "signals": signals}
    if codex_cli and tier >= 2:
        return {"mode": "auto", "engine": "codex-deep",
                "reason": f"codex CLI + collab tier={tier}(>=2)", "signals": signals}

    reason = "Auto 신호 없음 → Assisted 폴백"
    if workflow_available is None and not codex_cli:
        reason = "Workflow 미상·codex CLI 없음 → Assisted 폴백"
    elif codex_cli and tier < 2:
        reason = f"codex CLI 있으나 collab tier={tier}(<2) → Assisted 폴백"
    return {"mode": "assisted", "engine": None, "reason": reason, "signals": signals}


def _slide_by_id(deck: dict, slide_id: Any) -> dict | None:
    for slide in deck.get("slides") or []:
        if isinstance(slide, dict) and slide.get("slide_id") == slide_id:
            return slide
    return None


def build_divergence_plan(
    deck: dict,
    review_badges: dict,
    card_text: str,
    *,
    slide_ids: list[Any] | None = None,
    target_count: int = 3,
    deepen: bool = False,
    keep: int = 3,
    mode_info: dict | None = None,
    template_ids: Sequence[str] | None = None,
) -> dict:
    """발산추천(또는 지정) 슬라이드별 팬아웃 직전 플랜을 조립(실행 X).

    slide_ids=None이면 review_badges['divergence_candidates'] 사용(§9.2 유저 확인 후엔
    부분집합 명시). mode_info 없으면 detect_mode()로 채운다.
    template_ids=None이면 카탈로그(infomaster+mckinsey) id를 로드해 후보 template_id를
    제약(카탈로그 밖 id 조작 → 렌더 폴백 warning 방지). []를 명시하면 제약 해제(레거시).
    """
    mode_info = mode_info or detect_mode()
    if template_ids is None:
        template_ids = load_catalog_ids()
    targets = slide_ids if slide_ids is not None else review_badges.get("divergence_candidates", [])
    axis_target = max(1, target_count // 2 or 1)  # 축당 후보 수(합쳐서 target_count 이상)

    slides_plan: list[dict] = []
    for sid in targets:
        slide = _slide_by_id(deck, sid)
        if slide is None:
            continue
        axes = [
            {
                "key": ax["key"],
                "name": ax["name"],
                "prompt": brainstorm.build_axis_prompt(
                    slide, card_text, ax, target_count=axis_target, deepen=deepen,
                    template_ids=template_ids,
                ),
            }
            for ax in brainstorm.PERSPECTIVE_AXES
        ]
        slides_plan.append(
            {
                "slide_id": sid,
                "section": slide.get("role"),
                "axes": axes,
                "judge_prompt": brainstorm.build_judge_prompt(
                    slide, card_text, keep=keep, template_ids=template_ids,
                ),
                "assisted_prompt": brainstorm.build_brainstorm_prompt(
                    slide, card_text, target_count=target_count, deepen=deepen,
                    template_ids=template_ids,
                ),
            }
        )

    return {
        "mode": mode_info["mode"],
        "engine": mode_info.get("engine"),
        "mode_reason": mode_info.get("reason"),
        "deepen": deepen,
        "target_count": target_count,
        "keep": keep,
        "axes_per_slide": len(brainstorm.PERSPECTIVE_AXES),
        "slides": slides_plan,
        "note": (
            "팬아웃 직전 플랜(실행 X). Auto: 각 slide의 axes[].prompt를 병렬 에이전트로 → "
            "결과 candidates를 judge_prompt의 <<CANDIDATES>>에 주입해 정제 → collect 스키마. "
            "Assisted/폴백: assisted_prompt를 brainstorm/prompts/로 써서 사용자 복붙."
        ),
    }


# ── CLI ────────────────────────────────────────────────────────────────────
def _main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="P3-4 환경 판별 + 발산 플랜(실행 X)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_mode = sub.add_parser("mode", help="Auto/Assisted 판별만 출력")
    p_mode.add_argument("--workflow-available", choices=["true", "false"], default=None)

    p_plan = sub.add_parser("plan", help="팬아웃 직전 발산 플랜 조립(JSON)")
    p_plan.add_argument("--deck", required=True)
    p_plan.add_argument("--gating", required=True, help="review_badges 포함 gating_report.json")
    p_plan.add_argument("--card", required=True)
    p_plan.add_argument("--slides", default="")
    p_plan.add_argument("--count", type=int, default=3)
    p_plan.add_argument("--keep", type=int, default=3)
    p_plan.add_argument("--deepen", action="store_true")
    p_plan.add_argument("--workflow-available", choices=["true", "false"], default=None)
    p_plan.add_argument("--out", default="", help="플랜 JSON 출력 경로(비우면 stdout)")

    args = parser.parse_args(argv)
    wf = {"true": True, "false": False}.get(getattr(args, "workflow_available", None), None)

    if args.cmd == "mode":
        print(json.dumps(detect_mode(workflow_available=wf), ensure_ascii=False, indent=2))
        return 0

    deck = json.loads(Path(args.deck).read_text(encoding="utf-8"))
    badges = json.loads(Path(args.gating).read_text(encoding="utf-8")).get("review_badges", {})
    card = Path(args.card).read_text(encoding="utf-8")
    slide_ids: list[Any] | None = None
    if args.slides.strip():
        slide_ids = [int(s) if s.strip().lstrip("-").isdigit() else s.strip()
                     for s in args.slides.split(",") if s.strip()]
    plan = build_divergence_plan(
        deck, badges, card, slide_ids=slide_ids, target_count=args.count,
        deepen=args.deepen, keep=args.keep, mode_info=detect_mode(workflow_available=wf),
    )
    if args.out.strip():
        Path(args.out).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"out": args.out, "mode": plan["mode"], "engine": plan["engine"],
                          "slides": len(plan["slides"])}, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
