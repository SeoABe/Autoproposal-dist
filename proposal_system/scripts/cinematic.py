# -*- coding: utf-8 -*-
"""W3c 시네마틱 파생 — `run/deck.cinematic.html` (approve 이후 **선택** 단계).

NORTHSTAR_REDESIGN §N6-2: **문서형 덱이 정본, 시네마틱은 파생물.**
  - 텍스트·수치는 `deck.json`에서만 온다(SSOT 불변). 이 모듈은 **문자열을 만들지 않는다** —
    고르기만 한다(`title` / `key_message` / `body[0]` 중 하나). 검증기 `text_provenance()`가
    파생본의 모든 텍스트가 원본 슬라이드의 문자열과 **정확히 일치**함을 확인한다.
  - 정본(`deck.json`·`deck.html`)은 절대 쓰지 않는다. 출력은 별 파일 하나.

**기존 자산 재사용**(중복 발명 금지):
  - 템플릿: `cover_cinematic`(packs/core/templates.json, renderer=`cover`) — 큰 화면 + 한 문장.
  - 어휘: `design_brief.output_mode`(document|cinematic) = `tools/port_design_guide.py`의
    "문서형 검토 모드 vs 시네마틱 피칭 모드" 구분 그대로.
  - 이미지: `design_overrides.json`의 `image_slots`만 넘긴다(디렉터 css/append_html은 문서형
    레이아웃 전제라 파생본에 옮기지 않는다). **새 이미지를 생성하지 않는다** — ship은 LLM/codex를
    부르지 않는다. 자산이 없는 슬롯은 placeholder로 정직하게 남는다.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

CINEMATIC_NAME = "deck.cinematic.html"
CINEMATIC_TEMPLATE = "cover_cinematic"

# 파생본이 슬라이드마다 고를 수 있는 원본 텍스트 필드(우선순위 순). 이 밖의 문자열은 못 쓴다.
_SENTENCE_SOURCES = ("key_message", "title")


def output_path(run: Path) -> Path:
    return Path(run) / CINEMATIC_NAME


def _first_body(slide: dict) -> str | None:
    for b in slide.get("body") or []:
        if isinstance(b, str) and b.strip():
            return b
    return None


def _one_sentence(slide: dict) -> tuple[str, str]:
    """큰 이미지 + **한 문장**. 원본 문자열 하나를 고른다(합성·요약 금지)."""
    for key in _SENTENCE_SOURCES:
        v = slide.get(key)
        if isinstance(v, str) and v.strip():
            return v, key
    b = _first_body(slide)
    if b:
        return b, "body[0]"
    return "", "(없음)"


def _visual_subject(slide: dict) -> tuple[str, str]:
    """표지 상단 eyebrow. 원본 fields.visual_subject → role 순(둘 다 원본 문자열)."""
    vs = (slide.get("fields") or {}).get("visual_subject")
    if isinstance(vs, str) and vs.strip():
        return vs, "fields.visual_subject"
    role = slide.get("role")
    if isinstance(role, str) and role.strip():
        return role, "role"
    return "", "(없음)"


def derive_deck(deck: dict) -> tuple[dict, list[dict]]:
    """문서형 deck.json → 시네마틱 파생 deck(메모리). 원본 dict는 건드리지 않는다."""
    slides_out: list[dict] = []
    notes: list[dict] = []
    for s in deck.get("slides") or []:
        if not isinstance(s, dict):
            continue
        sentence, src = _one_sentence(s)
        subject, subj_src = _visual_subject(s)
        title = s.get("title") if isinstance(s.get("title"), str) else ""
        slides_out.append({
            "slide_id": s.get("slide_id"),
            "role": s.get("role"),
            "template_id": CINEMATIC_TEMPLATE,
            "title": title,
            "key_message": sentence,
            # body는 싣지 않는다 — 시네마틱은 한 문장이다(정보 손실은 의도이며, 정본이 보존한다).
            "fields": {"project_title": title, "concept_message": sentence, "visual_subject": subject},
            # 검토요망/미결은 숨기지 않는다(정직성): 정본이 들고 있는 플래그는 파생본도 표시한다.
            "review_needed": list(s.get("review_needed") or []),
            "open_questions": list(s.get("open_questions") or []),
        })
        notes.append({
            "slide_id": s.get("slide_id"),
            "sentence_from": src,
            "visual_subject_from": subj_src,
            "body_dropped": len(s.get("body") or []),
        })
    return {"meta": dict(deck.get("meta") or {}), "slides": slides_out}, notes


# ── SSOT 검증 (숫자가 좋아지면 의심하라 계열: 파생이 원본을 넘지 못하게) ─────────

def _strings(obj: Any) -> set[str]:
    out: set[str] = set()
    if isinstance(obj, str):
        if obj.strip():
            out.add(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            out |= _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            out |= _strings(v)
    return out


_CHECKED_FIELDS = ("title", "key_message")


def text_provenance(original: dict, derived: dict) -> list[str]:
    """파생본의 모든 가시 텍스트가 **원본 같은 슬라이드**의 문자열과 정확히 일치하는지 검증.

    반환 = 위반 목록(빈 리스트 = SSOT 무유출). `template_id`처럼 렌더 어휘는 텍스트가 아니다.
    """
    orig = {str(s.get("slide_id")): s for s in (original.get("slides") or []) if isinstance(s, dict)}
    errs: list[str] = []
    for d in derived.get("slides") or []:
        key = str(d.get("slide_id"))
        src = orig.get(key)
        if src is None:
            errs.append(f"slide {key}: 원본에 없는 슬라이드")
            continue
        allowed = _strings(src)
        candidates = [d.get(f) for f in _CHECKED_FIELDS]
        candidates += list((d.get("fields") or {}).values())
        for text in candidates:
            if isinstance(text, str) and text.strip() and text not in allowed:
                errs.append(f"slide {key}: 원본에 없는 텍스트 — {text[:40]!r}")
    return errs


def slots_only_overrides(overrides: dict | None) -> dict:
    """override에서 `image_slots`만 추출(디렉터 css/class/append_html은 문서형 전제 — 옮기지 않음)."""
    out: dict[str, Any] = {"version": 1, "slides": {}}
    for key, entry in ((overrides or {}).get("slides") or {}).items():
        if isinstance(entry, dict) and entry.get("image_slots"):
            out["slides"][str(key)] = {"image_slots": entry["image_slots"]}
    return out


def summary(notes: list[dict], rep: dict) -> str:
    from_counts: dict[str, int] = {}
    for n in notes:
        from_counts[n["sentence_from"]] = from_counts.get(n["sentence_from"], 0) + 1
    dropped = sum(n["body_dropped"] for n in notes)
    return (f"slides={rep['slides']} bytes={rep['bytes']} "
            f"sentence_from={{{', '.join(f'{k}:{v}' for k, v in sorted(from_counts.items()))}}} "
            f"body_items_dropped={dropped}")
