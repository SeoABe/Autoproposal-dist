"""P3-4E — 발산 팬아웃 **실행 배선** (plan → candidates).

divergence_auto.build_divergence_plan()이 낸 "팬아웃 직전 플랜"을 실제로 실행해
정제 candidates를 collect_inbox()와 **동일 스키마**로 반환한다. 뒷단(사람 선별 →
storyline_merge.merge_selections → 증분 재렌더)은 신규 구현 0으로 재사용된다.

핵심 설계 = **엔진-무관 실행 코어**:
  이 모듈은 순수 Python이라 harness Workflow(ultracode)를 직접 호출할 수 없다. 대신
  러너 콜러블 `runner(prompt, meta) -> str`(에이전트 원문 텍스트)을 **주입**받아 실행한다.
    · Auto/ultracode : 오케스트레이터(Claude)가 Workflow parallel 에이전트를 감싼 러너를 넘김.
    · Auto/codex-deep: make_codex_runner()가 codex CLI subprocess 러너를 만든다(테스트 경로).
    · 테스트         : 결정론 가짜 러너를 넘겨 배선을 0토큰으로 코드검증.

흐름(슬라이드 1장):
  axes[].prompt 를 관점 축마다 러너로 실행 → 각 원문에서 후보 파싱(brainstorm 계약)
  → 합쳐 dedup → judge_prompt의 <<CANDIDATES>>에 주입해 judge 러너 1회 → 정제 후보 파싱.
  judge_runner 없으면 축 후보를 그대로(정제 없이) 반환.

반환: [{target_slide, section, candidates:[{title,message,bullets,fields,template_id,flags}],
        source}]  ← collect_inbox()와 동일.

설계: QUALITY_PLAN §9 · RESUME "P3-4E 진입점".
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

import brainstorm

REPO_ROOT = Path(__file__).resolve().parents[1]

# runner(prompt, meta) -> 에이전트 원문 텍스트(fenced json 계약을 담은).
Runner = Callable[[str, dict], str]

_CANDIDATES_PLACEHOLDER = "<<CANDIDATES>>"


# ── 파싱·정규화 (brainstorm 계약 재사용) ─────────────────────────────────────
def parse_candidates(text: str, *, source: str = "agent") -> list[dict]:
    """에이전트 원문(fenced json 담긴)에서 후보들을 파싱해 평탄화한 목록으로.

    brainstorm._parse_one을 재사용하므로 collect_inbox와 파싱 규칙이 100% 동일하다
    (불량/빈 블록은 조용히 스킵). 여러 블록이 있으면 candidates를 이어붙인다.
    """
    flat: list[dict] = []
    for cset in brainstorm._parse_one(text or "", source=source):
        flat.extend(cset.get("candidates") or [])
    return flat


def _candidate_key(cand: dict) -> str:
    """dedup 키 — 제목+메시지 정규화(공백·대소문자 무시)."""
    title = (cand.get("title") or "").strip().lower()
    message = (cand.get("message") or "").strip().lower()
    return f"{title}{message}"


def dedup_candidates(cands: list[dict]) -> list[dict]:
    """제목+메시지 기준 결정론 dedup(먼저 온 것 보존, 순서 유지)."""
    seen: set[str] = set()
    out: list[dict] = []
    for c in cands:
        key = _candidate_key(c)
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def _render_candidates_block(cands: list[dict]) -> str:
    """judge 프롬프트 <<CANDIDATES>> 자리에 주입할 후보 목록 텍스트.

    judge도 fenced json 계약으로 다시 파싱하므로, 후보들을 하나의 json으로 감싸 준다.
    """
    payload = {"candidates": cands}
    return "```json\n" + json.dumps(payload, ensure_ascii=False, indent=2) + "\n```"


def inject_candidates(judge_prompt: str, cands: list[dict]) -> str:
    """judge_prompt의 <<CANDIDATES>> 자리에 후보 목록을 주입."""
    block = _render_candidates_block(cands)
    if _CANDIDATES_PLACEHOLDER in judge_prompt:
        return judge_prompt.replace(_CANDIDATES_PLACEHOLDER, block)
    # 방어: 자리표시자 없으면 말미에 붙인다.
    return f"{judge_prompt}\n\n{block}"


# ── 실행 코어(엔진-무관) ─────────────────────────────────────────────────────
def run_slide(
    slide_plan: dict,
    axis_runner: Runner,
    *,
    judge_runner: Runner | None = None,
    dedup: bool = True,
    source: str = "auto",
) -> dict:
    """플랜의 슬라이드 1장을 실행해 collect 스키마 1건 반환.

    axis_runner를 축마다 호출 → 후보 수집·dedup → judge_runner 있으면 정제.
    judge가 후보를 하나도 못 내면(파싱 실패 등) 축 후보로 안전 폴백.
    """
    target = slide_plan.get("slide_id")
    section = slide_plan.get("section")

    axis_cands: list[dict] = []
    for ax in slide_plan.get("axes") or []:
        meta = {"stage": "axis", "slide_id": target, "axis": ax.get("key")}
        text = axis_runner(ax["prompt"], meta)
        axis_cands.extend(parse_candidates(text, source=f"axis:{ax.get('key')}"))
    if dedup:
        axis_cands = dedup_candidates(axis_cands)

    candidates = axis_cands
    if judge_runner is not None and axis_cands:
        judge_prompt = inject_candidates(slide_plan.get("judge_prompt") or "", axis_cands)
        meta = {"stage": "judge", "slide_id": target}
        judged = parse_candidates(judge_runner(judge_prompt, meta), source="judge")
        if judged:  # judge가 실제로 정제해냈을 때만 교체(빈 결과는 폴백)
            candidates = judged

    return {
        "target_slide": target,
        "section": section,
        "candidates": candidates,
        "source": source,
    }


def run_plan(
    plan: dict,
    axis_runner: Runner,
    *,
    judge_runner: Runner | None = None,
    dedup: bool = True,
) -> list[dict]:
    """플랜 전체를 실행 → collect 스키마 목록(merge_selections 입력으로 바로 사용)."""
    src = f"auto:{plan.get('engine') or 'unknown'}"
    out: list[dict] = []
    for slide_plan in plan.get("slides") or []:
        out.append(
            run_slide(
                slide_plan, axis_runner,
                judge_runner=judge_runner, dedup=dedup, source=src,
            )
        )
    return out


# ── codex-deep 러너(테스트 경로, 실 subprocess) ──────────────────────────────
def make_codex_runner(
    *,
    model: str = "gpt-5.5",
    effort: str = "high",
    cwd: str | Path | None = None,
    timeout: int = 600,
    codex_exe: str = "codex",
) -> Runner:
    """codex CLI(exec)를 subprocess로 호출하는 러너. CONTROL.md 실호출 규약 준수.

    `--ignore-user-config`(service_tier 거부 우회) + ephemeral + full-access.
    실패(비정상 종료/타임아웃)면 빈 문자열 반환 → parse_candidates가 안전 스킵.

    ⚠️ Windows: npm 전역 codex는 `codex.CMD`라 subprocess(CreateProcess)가 PATHEXT를
    적용 못 해 이름만으론 못 찾는다 → shutil.which로 실행가능 경로를 해석한다.
    ⚠️ 프롬프트는 **stdin으로 전달**한다(`exec -` = stdin에서 읽기). npm codex.CMD는
    cmd.exe 셔임이라 argv로 넘기면 명령줄 8191자 한계에 걸린다(judge 프롬프트처럼 후보를
    주입하면 쉽게 초과). stdin 경로는 이 한계를 전면 우회한다.
    최종 에이전트 메시지(fenced json 포함)는 stdout, 배너·전사는 stderr로 나온다.
    ⚠️ codex stderr(배너)는 Windows ANSI(cp949)로 나올 수 있어 엄격 utf-8 디코딩이
    리더 스레드에서 크래시한다 → errors="replace"로 무해화(stdout JSON은 전체읽기
    후 1회 디코딩이라 멀티바이트 안전).
    """
    root = str(cwd or REPO_ROOT)
    exe = shutil.which(codex_exe) or codex_exe

    def _run(prompt: str, meta: dict) -> str:
        cmd = [
            exe, "exec", "--ignore-user-config",
            "-c", f'model="{model}"', "-c", f'model_reasoning_effort="{effort}"',
            "--skip-git-repo-check", "--ephemeral",
            "--sandbox", "danger-full-access", "--cd", root, "-",
        ]
        try:
            proc = subprocess.run(
                cmd, input=prompt, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=timeout,
            )
        except (subprocess.TimeoutExpired, OSError):
            return ""
        if proc.returncode != 0:
            return ""
        return proc.stdout or ""

    return _run


def run_plan_codex_deep(plan: dict, **runner_kwargs: Any) -> list[dict]:
    """Auto/codex-deep 경로: 축·judge 모두 codex CLI 러너로 실행."""
    runner = make_codex_runner(**runner_kwargs)
    return run_plan(plan, runner, judge_runner=runner)


# ── CLI ──────────────────────────────────────────────────────────────────────
def _load_plan(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="P3-4E 발산 팬아웃 실행(plan→candidates)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # codex-deep 실행 경로
    p_run = sub.add_parser("run-codex", help="Auto/codex-deep 팬아웃 실행")
    p_run.add_argument("--plan", required=True, help="build_divergence_plan 산출 JSON")
    p_run.add_argument("--out", default="", help="candidates 출력(비우면 stdout)")
    p_run.add_argument("--no-judge", action="store_true", help="judge 정제 생략(축 후보 그대로)")

    # ultracode 글루: judge 입력 프롬프트 조립(오케스트레이터가 축 에이전트를 돌린 뒤)
    p_ji = sub.add_parser("judge-input", help="축 원문들 → judge 프롬프트(<<CANDIDATES>> 주입)")
    p_ji.add_argument("--plan", required=True)
    p_ji.add_argument("--slide", required=True, help="target slide_id")
    p_ji.add_argument("--axis-out", nargs="+", required=True, help="축 에이전트 원문 파일들")

    # ultracode 글루: 원문(축 또는 judge) → collect 스키마 1건
    p_fin = sub.add_parser("finalize", help="원문 파일(들) → collect 스키마 JSON 1건")
    p_fin.add_argument("--plan", required=True)
    p_fin.add_argument("--slide", required=True)
    p_fin.add_argument("--from", dest="from_files", nargs="+", required=True,
                       help="정제된 judge 원문(권장 1개) 또는 축 원문들")
    p_fin.add_argument("--no-dedup", action="store_true")

    args = parser.parse_args(argv)

    if args.cmd == "run-codex":
        plan = _load_plan(args.plan)
        runner = make_codex_runner()
        result = run_plan(plan, runner, judge_runner=None if args.no_judge else runner)
        payload = json.dumps(result, ensure_ascii=False, indent=2)
        if args.out.strip():
            Path(args.out).write_text(payload, encoding="utf-8")
            print(json.dumps({"out": args.out, "sets": len(result),
                              "total_candidates": sum(len(r["candidates"]) for r in result)},
                             ensure_ascii=False, indent=2))
        else:
            print(payload)
        return 0

    plan = _load_plan(args.plan)
    sid = int(args.slide) if args.slide.lstrip("-").isdigit() else args.slide
    slide_plan = next(
        (s for s in plan.get("slides") or [] if s.get("slide_id") == sid), None
    )
    if slide_plan is None:
        print(json.dumps({"error": f"slide {sid} not in plan"}, ensure_ascii=False))
        return 1

    if args.cmd == "judge-input":
        cands: list[dict] = []
        for f in args.axis_out:
            cands.extend(parse_candidates(Path(f).read_text(encoding="utf-8")))
        cands = dedup_candidates(cands)
        print(inject_candidates(slide_plan.get("judge_prompt") or "", cands))
        return 0

    if args.cmd == "finalize":
        cands = []
        for f in args.from_files:
            cands.extend(parse_candidates(Path(f).read_text(encoding="utf-8")))
        if not args.no_dedup:
            cands = dedup_candidates(cands)
        out = {
            "target_slide": slide_plan.get("slide_id"),
            "section": slide_plan.get("section"),
            "candidates": cands,
            "source": f"auto:{plan.get('engine') or 'unknown'}",
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
