"""P3-3 스토리라인 병합기 — 채택 발산案 → storyline 슬롯 교체/확장 + n 재번호.

발산(P3-2)에서 나온 후보案을 사람이 선별한 뒤, 그 채택분을 원본 storyline에
병합한다. 결정론 슬라이드는 불변, 발산 대상 슬롯만 교체(1:1)/확장(1:N)되고 전체
`n`이 연속 재번호된다. 산출물은 다시 정본 렌더 경로(P3-B에서 검증)로 증분 재렌더.

계약(§9.5):
  - 입력 chosen_sets = collect_inbox() 출력에서 **사람이 채택분만 남긴** 목록:
      [{target_slide, section?, candidates:[{title, message, bullets,
        fields?, template_id?, flags?}]}]
  - target_slide n=X 슬롯을 candidates로 치환. 여러 개면 그 자리에서 확장.
  - section 미지정 후보는 원본 슬라이드 section 상속. flags → storyline `flag`로 이월
    (확인필요 항목이 재번호 후에도 살아있어야 함).
  - 발산 대상 아닌 슬라이드는 내용 불변(재번호만).

설계: QUALITY_PLAN §9.5·§9.6-3. adapt_storyline 인접(같은 벤더 스키마).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class StorylineMergeError(ValueError):
    """병합 입력이 계약을 위반할 때."""


def _slides_of(doc: Any) -> list[dict]:
    if isinstance(doc, dict):
        slides = doc.get("slides")
    elif isinstance(doc, list):
        slides = doc
    else:
        raise StorylineMergeError("storyline root must be an object or slide array")
    if not isinstance(slides, list) or not slides:
        raise StorylineMergeError("storyline must contain a non-empty slides array")
    return slides


def _candidate_to_record(cand: dict, section: Any) -> dict:
    """발산 후보 → storyline 레코드(n은 재번호 단계에서 채움)."""
    record: dict = {
        "section": cand.get("section") or section or "",
        "title": cand.get("title") or "",
        "message": cand.get("message") or "",
        "bullets": list(cand.get("bullets") or []),
    }
    fields = cand.get("fields")
    if isinstance(fields, dict) and fields:
        record["fields"] = fields
    template_id = cand.get("template_id")
    if isinstance(template_id, str) and template_id.strip():
        record["template_id"] = template_id.strip()
    flags = cand.get("flags")
    if isinstance(flags, (list, tuple)) and flags:
        record["flag"] = [str(f) for f in flags if str(f).strip()]
    return record


def merge_selections(storyline: Any, chosen_sets: list[dict]) -> dict:
    """원본 storyline + 채택 발산 세트 → 새 storyline(dict, 재번호 완료).

    원본은 변형하지 않는다. 반환 doc은 항상 {meta, slides} 형태.
    미존재 target_slide는 조용히 스킵(report에 남기지 않음 — 결정론).
    """
    slides = _slides_of(storyline)
    meta = storyline.get("meta") if isinstance(storyline, dict) else None
    meta = dict(meta) if isinstance(meta, dict) else {}

    by_target: dict[Any, list[dict]] = {}
    for cset in chosen_sets or []:
        if not isinstance(cset, dict):
            continue
        target = cset.get("target_slide")
        cands = cset.get("candidates")
        if target is None or not isinstance(cands, list) or not cands:
            continue
        # section 힌트: 세트 레벨 section 우선(collect_inbox이 실어줌)
        for cand in cands:
            if isinstance(cand, dict):
                cand = dict(cand)
                cand.setdefault("section", cset.get("section"))
                by_target.setdefault(target, []).append(cand)

    out: list[dict] = []
    replaced = 0
    inserted = 0
    for original in slides:
        if not isinstance(original, dict):
            raise StorylineMergeError("each storyline slide must be an object")
        n = original.get("n")
        if n in by_target:
            section = original.get("section")
            for cand in by_target[n]:
                out.append(_candidate_to_record(cand, section))
            replaced += 1
            inserted += len(by_target[n])
        else:
            out.append({k: v for k, v in original.items() if k != "n"})

    for idx, record in enumerate(out, 1):
        record_with_n = {"n": idx}
        record_with_n.update(record)
        out[idx - 1] = record_with_n

    meta.setdefault("merge", {})
    meta["merge"] = {
        "slots_replaced": replaced,
        "candidates_inserted": inserted,
        "slides_before": len(slides),
        "slides_after": len(out),
    }
    return {"meta": meta, "slides": out}


# ── CLI ────────────────────────────────────────────────────────────────────
def _main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="P3-3 스토리라인 발산 병합기")
    parser.add_argument("--storyline", required=True, help="원본 storyline.json")
    parser.add_argument(
        "--selections", required=True,
        help="채택 발산 세트 JSON(collect_inbox 출력에서 채택분만 남긴 목록)",
    )
    parser.add_argument("--out", required=True, help="병합 결과 storyline.json 출력 경로")
    args = parser.parse_args(argv)

    storyline = json.loads(Path(args.storyline).read_text(encoding="utf-8"))
    chosen = json.loads(Path(args.selections).read_text(encoding="utf-8"))
    if isinstance(chosen, dict):
        chosen = chosen.get("sets") or chosen.get("selections") or [chosen]
    merged = merge_selections(storyline, chosen)
    Path(args.out).write_text(
        json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({"out": args.out, "merge": merged["meta"]["merge"]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
