"""조각(piece) 신설 부품 — Tier1 gap(조각 없지만 지식 있음)을 반복 가능한 커맨드로.

배경(DESIGN_ASSETS_LANE §3 Tier1 · §5-④): 지금까지 조각 신설은 앵커가 매번 수동 위임했다
(지식 pull → pieces.json 항목 + compose 렌더러 + 프리뷰 + INDEX). 이 모듈은 그 레시피를
`piece --bundle`(핸드오프 프롬프트) · `piece --apply`(검증·등록·gap갱신)의 두 부품으로 승격한다.

**성격**: 조각 신설은 *어휘*(pieces.json·compose = 전역) 변경이지 특정 run 덱 변경이 아니다.
사람이 특정 gap에 대해 `piece --bundle`을 실행하는 행위 자체가 승인이다(별도 체크포인트 없음).

**엄수**: 렌더러/조각을 **자동 생성하지 않는다** — bundle은 사람/LLM이 채우는 핸드오프 텍스트만
만든다(fabrication 회피). apply는 검증·등록·gap갱신만 한다(코드를 짓지 않는다).

이 모듈은 순수 텍스트·검증 헬퍼다(파일 쓰기·서브프로세스는 호출부 proposal_pipeline.piece_cmd).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PIECES_JSON = REPO_ROOT / "packs" / "core" / "pieces.json"
COMPOSE_PY = REPO_ROOT / "app" / "render" / "compose.py"
PREVIEW_DIR = REPO_ROOT / "packs" / "core" / "catalog_previews"

# layer(형태=wireframe / 색=theme) → 지식 pull 폴더. 온디스크 미러는 Korean 폴더명(실측).
LAYER_DIRS = {"wireframe": "와이어프레임", "theme": "테마"}
VAULT_BASE = "ref/디자인지식"
DISK_BASE = r"D:\bookcap\peedori-insta-import\cards"

# 스키마 필수 키(신설 조각) — 기존 25조각 실측 공통(id/group/source/requires/sizes/impl).
REQUIRED_KEYS = ["id", "group", "source", "requires", "sizes", "impl"]

# bundle 프롬프트에 실을 표준 예시 조각(pillar_card=신설 본보기·agenda=optional+built_in·stat_card=reuse).
EXAMPLE_IDS = ["pillar_card", "agenda", "stat_card"]


def load_pieces() -> dict:
    return json.loads(PIECES_JSON.read_text(encoding="utf-8"))


def piece_ids(data: dict) -> list[str]:
    return [p.get("id") for p in data.get("pieces") or []]


def find_piece(data: dict, piece_id: str) -> "dict | None":
    for p in data.get("pieces") or []:
        if p.get("id") == piece_id:
            return p
    return None


def validate_schema(piece: dict) -> list[str]:
    """신설 조각의 스키마 유효성 — 오류 목록(빈 리스트=통과). 지어내지 않는다(빈 값도 오류)."""
    errors: list[str] = []
    for k in REQUIRED_KEYS:
        if k not in piece:
            errors.append(f"필수 키 없음: {k}")
    pid = piece.get("id")
    if "id" in piece and (not isinstance(pid, str) or not pid.strip()):
        errors.append("id는 비어 있지 않은 문자열이어야 한다")
    if "requires" in piece and not isinstance(piece.get("requires"), list):
        errors.append("requires는 리스트여야 한다(정직성 게이트가 소비)")
    if "sizes" in piece and (not isinstance(piece.get("sizes"), dict) or not piece.get("sizes")):
        errors.append("sizes는 비어 있지 않은 dict여야 한다(반응 변형)")
    src = piece.get("source")
    if "source" in piece and (not isinstance(src, str) or not src.strip()):
        errors.append("source는 비어 있지 않은 원전 앵커 문자열이어야 한다(어휘 주권=원전, 결정 12)")
    if "impl" in piece and not str(piece.get("impl") or "").strip():
        errors.append("impl은 구현원 표기가 필요하다(new/reuse/port)")
    return errors


def extract_renderer_source(name: str = "p_pillar_card") -> "str | None":
    """compose.py에서 렌더러 함수 소스를 발췌(bundle 프롬프트의 ⑤ 패턴 본보기). 없으면 None."""
    if not COMPOSE_PY.is_file():
        return None
    text = COMPOSE_PY.read_text(encoding="utf-8")
    lines = text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith(f"def {name}("):
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("def ") or (lines[j] and not lines[j][0].isspace() and not lines[j].startswith("#")):
            end = j
            break
    return "\n".join(lines[start:end]).rstrip()


def _example_block(data: dict) -> str:
    out = []
    for pid in EXAMPLE_IDS:
        p = find_piece(data, pid)
        if p is not None:
            out.append(json.dumps(p, ensure_ascii=False, indent=2))
    return "\n\n".join(out)


def _skeleton_block(gap: dict, layer: str) -> str:
    """채울 골격 — impl=new 고정, source는 placeholder(원전 앵커로 사람이 채운다)."""
    sid = gap.get("slide_id")
    hint = f"slide {sid} 요청" if sid not in (None, "") else "요청"
    skel = {
        "id": "<snake_case_id>",
        "group": "<구조|비교|숫자|의무|…(기존 group 재사용 우선)>",
        "source": "<원전 표현원칙 앵커 — 예: '표현원칙 P?.? … (CONTEXT/research/…:줄)'. 지어내기 금지>",
        "requires": ["<정직성 게이트가 소비할 필수 필드…>"],
        "optional": ["<선택 필드…(없으면 이 키 생략)>"],
        "built_in_rules": [
            f"<원전 규칙 — {hint}의 need를 형태로: 개수·크기 상한은 원전이 이김>",
            "<R6 동류 베이스라인 해당 시 내장 (margin-top:auto 하단선 정렬 등)>",
        ],
        "sizes": {"full": "<가득>", "half": "<압축>"},
        "impl": "new",
    }
    return json.dumps(skel, ensure_ascii=False, indent=2)


def build_bundle_prompt(*, run_name: str, gap: dict, layer: str) -> str:
    """자기완결 핸드오프 프롬프트(사람/LLM이 이걸로 조각을 만든다). LLM 미호출 — 텍스트만.

    gap = {"slide_id", "need", "why", "source"}(source·why는 비어 있을 수 있다). layer∈{wireframe,theme}.
    """
    data = load_pieces()
    layer = layer if layer in LAYER_DIRS else "wireframe"
    layer_dir = LAYER_DIRS[layer]
    vault_path = f"{VAULT_BASE}/{layer_dir}/"
    disk_path = f"{DISK_BASE}\\{layer_dir}\\"
    sid = gap.get("slide_id")
    need = gap.get("need") or ""
    why = gap.get("why") or ""
    source = gap.get("source") or ""
    renderer = extract_renderer_source("p_pillar_card") or "(compose.py에서 p_pillar_card를 직접 참조)"

    is_form = layer == "wireframe"
    pull_note = (
        "이 layer=**wireframe(형태)**. 관련 카드의 *조작적 정의*를 당겨 **형태(구획·정렬·위계·개수)**를 "
        "유도하라. 색은 여기서 당기지 않는다 — 색 격리(아래 계약)."
        if is_form else
        "이 layer=**theme(색)**. 색 토큰·팔레트 관점만. **form 조각에는 색을 당기지 않는다**(격리)."
    )

    lines = [
        f"# 조각(piece) 신설 핸드오프 — {run_name} · layer={layer}",
        "",
        "> 이 문서는 자기완결 핸드오프다. 실행자(사람/Claude Design)가 이걸로 **어휘(pieces.json·compose)**를 "
        "확장한다. `piece --bundle` 실행 자체가 승인이다(별도 체크포인트 없음, DESIGN_ASSETS_LANE §3 Tier1). "
        "완성 후 회수: `piece --apply --run <run> --id <새 piece_id>"
        + (f" --gap {sid}" if sid not in (None, "") else "") + "`.",
        "",
        "## ① gap — 무엇이 왜 필요한가 (원본 그대로, 지어내지 않음)",
        f"- **slide**: {sid if sid not in (None, '') else '(자유 --need)'}",
        f"- **need**: {need}",
        f"- **why**: {why or '(기록 없음)'}",
        f"- **source(로그)**: {source or '(로그 없음)'}",
        "",
        "## ② 계약 (엄수 — 조각은 원전 주권을 따르는 어휘다)",
        "1. **원전 주권 / 지어내기 금지**: `source`는 반드시 **원전 표현원칙 앵커**여야 한다(어휘 주권=원전, "
        "결정 12). 없는 원칙을 만들지 말 것 — 근거 없는 형태는 조각이 아니다.",
        "2. **개수·크기 상한은 원전이 형태 카드를 이긴다**: peedori 형태 카드가 '3~5'를 권해도 원전 실측이 "
        "'2~4'면 원전이 이긴다. 상·하한 초과는 조용히 자르지 말고 **검토요망으로 표면화**(정직성). "
        "(본보기: pillar_card는 형태 카드 3~5가 아니라 원전 P2.3 실측 **2~4**로 교정됨.)",
        "3. **색 격리 (form 조각 = 색 하드코딩 0)**: 색은 조각에 굽지 않는다 — **skin 토큰 `var(--*)`만**. "
        "형태 카드(wireframe)만 당기고 색(theme)은 당기지 않는다(폴더로 강제).",
        "4. **정직성 = requires**: `requires`는 정직성 게이트가 소비한다(빈 슬롯 억지 채움 금지 R2, "
        "출처 없는 수치 딱지 R4). 필수 필드를 requires로 선언하라.",
        "5. **R6 동류 베이스라인**: 병렬 슬롯이면 같은 줄수·하단선 정렬(margin-top:auto 등)을 조각 구조에 "
        "내장하라(해당 시).",
        "",
        f"## ③ 지식 pull 지점 (형태를 유도할 원재료 — {layer})",
        f"- **vault**: `{vault_path}` (search-first: 관련 카드 1개만 read, 통독 금지)",
        f"- **온디스크 미러**: `{disk_path}`",
        f"- {pull_note}",
        "- 카드의 *조작적 정의*(판단규칙·조건·나쁨/좋음 예)를 형태 규칙(built_in_rules)으로 옮겨라. "
        "형태만 — 색은 skin.",
        "",
        "## ④ pieces.json — 스키마 + 기존 조각 예시 + 채울 골격",
        "**스키마**(정본 주석 = packs/core/pieces.json `_note`): "
        "`id`(snake_case) · `group`(기존 재사용 우선) · `source`(원전 앵커) · "
        "`requires`(정직성 게이트 소비) · `optional`(선택) · `built_in_rules`(원전 규칙 내장) · "
        "`sizes`(반응 변형 dict) · `impl`(new/reuse/port).",
        "",
        "**기존 조각 예시(2~3):**",
        "```json",
        _example_block(data),
        "```",
        "",
        "**채울 골격(pieces.json `pieces` 배열에 append):**",
        "```json",
        _skeleton_block(gap, layer),
        "```",
        "",
        "## ⑤ compose 렌더러 패턴 + 4산출물 체크리스트",
        "렌더러는 `app/render/compose.py`에 `p_<id>(d: dict) -> str`로 짓고 `PIECES` 레지스트리에 등록한다. "
        "**색 하드코딩 0** — `var(--*)`만. 필수 누락·상한 초과는 `_review(...)`로 표면화(조용한 폴백 금지).",
        "",
        "**본보기 = p_pillar_card (원전 P2.3 · R6 내장 · 색 0):**",
        "```python",
        renderer,
        "```",
        "",
        "**4산출물 체크리스트(넷 다 채워야 `piece --apply`가 통과):**",
        "- [ ] `packs/core/pieces.json` — 조각 항목 append(위 골격)",
        "- [ ] `app/render/compose.py` — `p_<id>` 렌더러 + `PIECES` 등록",
        "- [ ] 프리뷰 — `piece --apply`가 `tools/piece_catalog.py`로 재생성(픽스처는 "
        "`dashboard/test_smoke.py`의 `PIECE_FIXTURES`와 `tools/piece_catalog.py` 사본 **양쪽**에 추가)",
        "- [ ] `packs/core/catalog_previews/INDEX.md` — `piece --apply`가 갱신",
        "",
        "> ⚠️ 스모크(`python dashboard/test_smoke.py` ComposeEngineSmoke⑥)가 계약-구현-픽스처 완전성을 "
        "강제한다 — pieces.json에 조각을 넣고 렌더러/픽스처를 안 채우면 apply가 스모크에서 막힌다.",
        "",
    ]
    return "\n".join(lines) + "\n"
