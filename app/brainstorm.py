"""P3-2 Assisted 발산 스캐폴딩 — 프롬프트 생성 + inbox 수거·파싱 (환경무관).

Phase 3 발산 공정의 **Assisted 모드**(환경이 ultracode/Codex-deep을 못 받쳐줄 때의
자동 폴백). 대시보드 복붙 프롬프트 패턴과 대칭이다:

  1. generate_prompts(): 발산추천 슬라이드별로 `brainstorm/prompts/*.md` 생성.
     각 프롬프트는 관점 축(PERSPECTIVE_AXES) + 분석카드 근거 + 창작경계 + 출력 JSON
     계약을 내장 → 유저가 외부 LLM(ChatGPT/Claude/Gemini 등)에 복붙.
  2. 드롭 폴더 `brainstorm/inbox/`: 유저가 LLM 응답 md를 저장.
  3. collect_inbox(): inbox의 md에서 fenced ```json 블록을 결정론적으로 파싱해
     후보 슬라이드 세트(§9.5 계약: {title, message, bullets, fields?, template_id?})
     로 정규화. LLM 창작이 필요한 건 프롬프트 소비 쪽뿐 — 수거·파싱은 0토큰.

설계: QUALITY_PLAN §9.5(병합 계약)·§9.6-2·§9.7(관점 축 카탈로그).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Sequence

# ── 관점 축 카탈로그 (§9.7) ─────────────────────────────────────────────────
# 발산을 여러 렌즈로 다양화한다. 각 축은 서로 다른 각도의 후보를 최소 1개씩 낸다.
PERSPECTIVE_AXES: tuple[dict, ...] = (
    {
        "key": "evaluator",
        "name": "심사위원 렌즈",
        "lens": "평가위원이 배점표를 들고 본다. 어떤 주장이 '변별력 있는 우수 제안'으로 "
                "체크되는가? 정성평가 항목(전문성·이해도·창의성·실현가능성)에 직접 꽂히는 각도.",
    },
    {
        "key": "differentiation",
        "name": "차별화 렌즈",
        "lens": "경쟁사 대다수가 뻔하게 쓸 접근을 배제하고, 우리만/이 사업에서만 가능한 각도. "
                "'남들도 다 하는 말'이면 버린다.",
    },
    {
        "key": "client",
        "name": "발주처 렌즈",
        "lens": "발주기관의 숨은 니즈·정책 맥락·상위 목표(왜 이 사업을 발주했나). "
                "발주처가 '이 팀은 우리를 이해한다'고 느낄 각도.",
    },
    {
        "key": "contrarian",
        "name": "역발상 렌즈",
        "lens": "통념을 뒤집는다. 이 섹션의 표준적 프레임을 의심하고 반대/측면에서 재정의. "
                "리스크를 기회로, 제약을 무기로 재해석.",
    },
    {
        "key": "reference_style",
        "name": "레퍼런스 스타일 렌즈",
        "lens": "우수 제안서/캠페인이 즐겨 쓰는 서사 장치(스토리·수치 앵커·비주얼 메타포)를 "
                "이 주제에 이식. 형식의 힘을 빌린다.",
    },
)

_CREATION_BOUNDARY = (
    "【창작경계 — 반드시 준수】\n"
    "- 전략 방향·접근 아이디어·프레이밍은 '제안'이므로 자유롭게 발산해도 된다.\n"
    "- 그러나 **근거 없는 실적·고객사명·정량 수치·수상 이력은 지어내지 말 것**. "
    "분석카드에 없는 사실을 단정하면 안 된다.\n"
    "- 불가피하게 채워야 할 자리(예: 예시 수치)는 값 대신 `[확인필요]`로 두고 "
    "해당 후보의 `flags`에 무엇을 확인해야 하는지 적는다.\n"
    "- 사실 단정과 전략 제안을 구분하라. 전자는 flag, 후자는 허용."
)

# collect_inbox 파싱이 요구하는 후보 스키마 키
_CANDIDATE_KEYS = ("title", "message", "bullets", "fields", "template_id", "flags")


def _slide_by_id(deck: dict, slide_id: Any) -> dict | None:
    for slide in deck.get("slides") or []:
        if isinstance(slide, dict) and slide.get("slide_id") == slide_id:
            return slide
    return None


def _current_state_block(slide: dict) -> str:
    body = slide.get("body") or []
    bullets = "\n".join(f"  - {b}" for b in body) if body else "  (없음)"
    return (
        f"- slide_id(n): {slide.get('slide_id')}\n"
        f"- 섹션(role): {slide.get('role')}\n"
        f"- 현재 제목: {slide.get('title') or '(비어있음)'}\n"
        f"- 현재 핵심메시지: {slide.get('key_message') or '(비어있음)'}\n"
        f"- 현재 불릿:\n{bullets}"
    )


def _json_contract(slide: dict, template_ids: Sequence[str] | None = None) -> str:
    """수거·파싱(collect_inbox)이 요구하는 fenced JSON 출력 계약."""
    tid_comment = (
        '      "template_id": "(선택) 아래 허용 목록의 id 중 하나 또는 생략(임의 id 금지)",\n'
        if template_ids
        else '      "template_id": "(선택) 어울리는 템플릿 id, 모르면 생략",\n'
    )
    return (
        "```json\n"
        "{\n"
        f'  "target_slide": {slide.get("slide_id")!r},\n'
        f'  "section": {str(slide.get("role") or "")!r},\n'
        '  "candidates": [\n'
        '    {\n'
        '      "title": "슬라이드 제목",\n'
        '      "message": "한 문장 핵심 주장",\n'
        '      "bullets": ["근거/전개 1", "근거/전개 2", "근거/전개 3"],\n'
        f"{tid_comment}"
        '      "fields": {},\n'
        '      "flags": ["(있으면) 확인필요 항목"]\n'
        '    }\n'
        '  ]\n'
        "}\n"
        "```"
    )


def _template_id_guide(template_ids: Sequence[str] | None) -> str:
    """카탈로그 밖 template_id 조작을 막는 제약 블록(허용 목록 주입).

    비면 "" — 레거시(제약 없음) 동작. 채우면 후보의 template_id를 카탈로그로 강제해
    렌더 시 generic 폴백(카탈로그 밖 id → warning)을 원천 차단한다.
    """
    if not template_ids:
        return ""
    ids = ", ".join(f"`{t}`" for t in sorted(set(template_ids)))
    return (
        "\n## 템플릿 id 제약 (반드시 준수)\n"
        "- 후보의 `template_id`는 **아래 카탈로그 id 중 하나만** 쓴다. 새 id를 지어내지 말 것.\n"
        "- 어울리는 id가 없으면 **필드를 생략**한다(렌더러가 섹션 role로 자동 배치하니 안전).\n"
        f"- 허용 id: {ids}\n"
    )


def _mode_line(deepen: bool) -> str:
    return (
        "이번 요청은 **[발산 + 심화]**: 각 후보를 근거·논리·실행 디테일까지 한 단계 깊게 전개하라."
        if deepen
        else "이번 요청은 **[발산]**: 폭넓고 서로 다른 각도의 후보를 우선하라(깊이보다 다양성)."
    )


def build_brainstorm_prompt(
    slide: dict,
    card_text: str,
    *,
    target_count: int = 3,
    deepen: bool = False,
    template_ids: Sequence[str] | None = None,
) -> str:
    """발산추천 슬라이드 1장 → 외부 LLM용 복붙 프롬프트(md 문자열, 전 관점 축 통합)."""
    axes = "\n".join(
        f"{i}. **{ax['name']}** — {ax['lens']}"
        for i, ax in enumerate(PERSPECTIVE_AXES, 1)
    )
    mode_line = _mode_line(deepen)
    json_contract = _json_contract(slide, template_ids)
    return f"""# 🧠 발산 프롬프트 — slide {slide.get('slide_id')} ({slide.get('role')})

당신은 정부·공공 제안서 전략가다. 아래 **한 슬라이드**에 대해, 분석카드 근거 위에서
**서로 다른 각도의 후보 슬라이드 {target_count}개 이상**을 브레인스토밍한다.

{mode_line}

## 대상 슬라이드 (현재 상태 — 밋밋해서 발산 대상으로 추천됨)
{_current_state_block(slide)}

## 관점 축 (각 축에서 최소 1개 후보를 뽑아 다양화)
{axes}

## 근거 = 분석카드 (여기 있는 사실만 인용 가능)
---
{card_text.strip()}
---

{_CREATION_BOUNDARY}

## 출력 형식 (반드시 이 JSON 하나만, 코드펜스로 감싸서)
- 아래 스키마의 **fenced ```json 블록 정확히 1개**만 출력한다(설명 산문 금지).
- `candidates`는 {target_count}개 이상. 각 후보는 어느 관점 축에서 나왔는지 title/message에서
  드러나게. `bullets`는 2~5개. `fields`·`template_id`·`flags`는 선택(없으면 빈 값/생략).
{_template_id_guide(template_ids)}
{json_contract}
"""


def build_axis_prompt(
    slide: dict,
    card_text: str,
    axis: dict,
    *,
    target_count: int = 2,
    deepen: bool = False,
    template_ids: Sequence[str] | None = None,
) -> str:
    """단일 관점 축 렌즈로만 발산하는 프롬프트(Auto 팬아웃의 에이전트 1개 몫).

    build_brainstorm_prompt가 전 축을 한 LLM에 통합한다면, 이건 한 축=한 에이전트로
    관점을 다양화한다(perspective diversification). 같은 카드근거·창작경계·JSON 계약을
    공유해 collect/parse 경로가 동일하게 동작한다.
    """
    return f"""# 🧠 발산(단일 관점) — slide {slide.get('slide_id')} · {axis['name']}

당신은 정부·공공 제안서 전략가다. **오직 다음 한 관점 축**에서만 아래 슬라이드의
후보 슬라이드 {target_count}개 이상을 발산한다. 다른 축은 신경 쓰지 마라.

## 관점 축 (이 렌즈만 사용)
**{axis['name']}** — {axis['lens']}

{_mode_line(deepen)}

## 대상 슬라이드 (현재 상태)
{_current_state_block(slide)}

## 근거 = 분석카드 (여기 있는 사실만 인용 가능)
---
{card_text.strip()}
---

{_CREATION_BOUNDARY}

## 출력 형식 (반드시 이 JSON 하나만, 코드펜스로 감싸서)
- **fenced ```json 블록 정확히 1개**만(설명 산문 금지). `candidates` {target_count}개 이상,
  전부 이 관점 축에서 나온 것. `bullets` 2~5개. `fields`·`template_id`·`flags`는 선택.
{_template_id_guide(template_ids)}
{_json_contract(slide, template_ids)}
"""


def build_judge_prompt(
    slide: dict, card_text: str, *, keep: int = 3,
    template_ids: Sequence[str] | None = None,
) -> str:
    """축별 에이전트가 낸 후보들을 심사·랭킹·정제하는 judge 에이전트 프롬프트.

    Auto 팬아웃에서 관점 에이전트들의 candidates를 모아 이 프롬프트에 붙여 판단 →
    상위 {keep}개로 정제된 동일 스키마를 반환받는다(collect 경로 재사용).
    후보 목록 자체는 실행 시점에 주입하므로 여기선 심사 기준·계약만 고정한다.
    """
    return f"""# ⚖️ 발산案 심사(judge) — slide {slide.get('slide_id')} ({slide.get('role')})

여러 관점 축 에이전트가 낸 후보案들을 아래에 이어붙여 준다. 당신은 심사위원으로서
그것들을 평가·중복제거·랭킹하고 **상위 {keep}개**로 정제한다.

## 심사 기준
1. 변별력(뻔한 주장 제거) · 2. 분석카드 근거 정합(사실 왜곡·창작 배제) ·
3. 발주처 적합성 · 4. 슬라이드 1장으로 성립하는 완결성 · 5. 서로 다른 각도의 다양성 보존.

## 대상 슬라이드 (현재 상태)
{_current_state_block(slide)}

## 근거 = 분석카드
---
{card_text.strip()}
---

{_CREATION_BOUNDARY}

## 심사할 후보案 (실행 시 주입)
<<CANDIDATES>>

## 출력 형식
- 정제한 상위 {keep}개를 아래 스키마 **fenced ```json 1개**로만. 근거 없는 수치·실적은
  값 대신 `[확인필요]` + `flags`에 명시. 심사 사유 산문은 출력하지 말 것.
{_template_id_guide(template_ids)}
{_json_contract(slide, template_ids)}
"""


def generate_prompts(
    deck: dict,
    review_badges: dict,
    card_text: str,
    out_dir: str | Path,
    *,
    slide_ids: list[Any] | None = None,
    target_count: int = 3,
    deepen: bool = False,
    template_ids: Sequence[str] | None = None,
) -> list[Path]:
    """발산추천(또는 지정) 슬라이드별로 프롬프트 md를 out_dir에 쓴다.

    slide_ids=None이면 review_badges['divergence_candidates']를 사용(유저 확인 후엔
    부분집합/추가분을 명시적으로 넘긴다 — §9.2 '전량 발산 아님').
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    targets = slide_ids if slide_ids is not None else review_badges.get("divergence_candidates", [])
    written: list[Path] = []
    for sid in targets:
        slide = _slide_by_id(deck, sid)
        if slide is None:
            continue
        prompt = build_brainstorm_prompt(
            slide, card_text, target_count=target_count, deepen=deepen,
            template_ids=template_ids,
        )
        path = out / f"slide_{sid}.md"
        path.write_text(prompt, encoding="utf-8")
        written.append(path)
    return written


# ── 수거·파싱 ──────────────────────────────────────────────────────────────
_JSON_FENCE = re.compile(r"```(?:json)?\s*\n(.*?)```", re.DOTALL)


def _coerce_candidate(raw: Any) -> dict | None:
    if not isinstance(raw, dict):
        return None
    title = raw.get("title")
    message = raw.get("message")
    if not (isinstance(title, str) and title.strip()) and not (
        isinstance(message, str) and message.strip()
    ):
        return None  # 최소한 제목이나 메시지는 있어야 후보로 인정
    bullets = raw.get("bullets")
    bullets = [str(b) for b in bullets if str(b).strip()] if isinstance(bullets, (list, tuple)) else []
    flags = raw.get("flags")
    flags = [str(f) for f in flags if str(f).strip()] if isinstance(flags, (list, tuple)) else []
    fields = raw.get("fields")
    fields = fields if isinstance(fields, dict) else {}
    template_id = raw.get("template_id")
    template_id = template_id if isinstance(template_id, str) and template_id.strip() else None
    return {
        "title": (title or "").strip() if isinstance(title, str) else "",
        "message": (message or "").strip() if isinstance(message, str) else "",
        "bullets": bullets,
        "fields": fields,
        "template_id": template_id,
        "flags": flags,
    }


def _parse_one(text: str, source: str) -> list[dict]:
    """한 md 텍스트에서 fenced json 블록들을 파싱해 발산 세트 목록으로."""
    results: list[dict] = []
    for block in _JSON_FENCE.findall(text):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        raw_candidates = data.get("candidates")
        if not isinstance(raw_candidates, list):
            continue
        candidates = [c for c in (_coerce_candidate(rc) for rc in raw_candidates) if c]
        if not candidates:
            continue
        results.append(
            {
                "target_slide": data.get("target_slide"),
                "section": data.get("section"),
                "candidates": candidates,
                "source": source,
            }
        )
    return results


def collect_inbox(inbox_dir: str | Path) -> list[dict]:
    """`brainstorm/inbox/*.md`를 수거해 발산 세트 목록으로 파싱(결정론·0토큰).

    반환: [{target_slide, section, candidates:[{title,message,bullets,fields,
    template_id,flags}], source}]. 파싱 실패/빈 블록은 조용히 스킵.
    """
    inbox = Path(inbox_dir)
    if not inbox.exists():
        return []
    collected: list[dict] = []
    for md in sorted(inbox.glob("*.md")):
        try:
            text = md.read_text(encoding="utf-8")
        except OSError:
            continue
        collected.extend(_parse_one(text, source=md.name))
    return collected


# ── CLI ────────────────────────────────────────────────────────────────────
def _main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="P3-2 Assisted 발산 스캐폴딩")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_gen = sub.add_parser("prompts", help="발산추천 슬라이드 → 프롬프트 md 생성")
    p_gen.add_argument("--deck", required=True, help="정본 deck.json 경로")
    p_gen.add_argument("--gating", required=True, help="gating_report.json 경로(review_badges 포함)")
    p_gen.add_argument("--card", required=True, help="분석카드 md 경로(근거)")
    p_gen.add_argument("--out", default="brainstorm/prompts", help="프롬프트 출력 폴더")
    p_gen.add_argument("--slides", default="", help="쉼표구분 slide_id(비우면 divergence_candidates 전량)")
    p_gen.add_argument("--count", type=int, default=3, help="후보 목표 개수")
    p_gen.add_argument("--deepen", action="store_true", help="[발산+심화] 모드")

    p_col = sub.add_parser("collect", help="inbox md 수거·파싱 → JSON")
    p_col.add_argument("--inbox", default="brainstorm/inbox", help="드롭 폴더")

    args = parser.parse_args(argv)

    if args.cmd == "prompts":
        deck = json.loads(Path(args.deck).read_text(encoding="utf-8"))
        badges = json.loads(Path(args.gating).read_text(encoding="utf-8")).get("review_badges", {})
        card = Path(args.card).read_text(encoding="utf-8")
        slide_ids: list[Any] | None = None
        if args.slides.strip():
            slide_ids = [int(s) if s.strip().lstrip("-").isdigit() else s.strip()
                         for s in args.slides.split(",") if s.strip()]
        written = generate_prompts(
            deck, badges, card, args.out,
            slide_ids=slide_ids, target_count=args.count, deepen=args.deepen,
        )
        print(json.dumps({"written": [str(p) for p in written]}, ensure_ascii=False, indent=2))
    elif args.cmd == "collect":
        result = collect_inbox(args.inbox)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
