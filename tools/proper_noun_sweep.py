# -*- coding: utf-8 -*-
"""N7-2: 고유명사 표면 스윕 — 결정론·0토큰.

repo에 커밋된 엔진 자산(skins/packs/strategy_lib/docs)에서 용어사전(tools/proper_noun_glossary.txt)의
고유명사가 노출되는 표면을 찾는다. 대상은 산출물(run/)이 아니라 엔진 자산 — 실 콘텐츠에 스며든
클라이언트·캠페인명이 렌더러·팩·스킨 등에 박제돼 있는지가 관심사(pebble.json._meta 사례가 전형).

사용:
    python tools/proper_noun_sweep.py            # 사람이 읽는 표(stdout)
    python tools/proper_noun_sweep.py --json out.json
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
GLOSSARY_PATH = Path(__file__).with_name("proper_noun_glossary.txt")

# repo-relative 스캔 대상(N7-2 지시 = skins/packs/strategy_lib/docs).
TARGET_ROOTS = [
    "skins",
    "packs",
    "packs_excluded",  # 격리 하우스 자산도 커밋 대상이므로 용어 스윕은 유지
    "proposal_system/vendor/proposal_core/strategy_lib",
    "docs",
]


def load_glossary(path: Path = GLOSSARY_PATH) -> list[str]:
    terms = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        terms.append(line)
    return terms


def _tracked_files(root: str) -> list[str]:
    """git 커밋 파일만 대상(작업트리의 임시·무관 파일은 제외)."""
    proc = subprocess.run(
        ["git", "ls-files", "-z", "--", root],
        cwd=ROOT, capture_output=True, check=True,
    )
    raw = proc.stdout.decode("utf-8")
    return [p for p in raw.split("\0") if p]


def sweep(terms: list[str] | None = None, roots: list[str] | None = None) -> dict:
    terms = terms or load_glossary()
    roots = roots or TARGET_ROOTS
    hits = []
    scanned = 0
    for root in roots:
        for rel_path in _tracked_files(root):
            path = ROOT / rel_path
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue  # 바이너리·읽기불가 파일은 스킵(텍스트 자산만 대상)
            scanned += 1
            for line_no, line in enumerate(text.splitlines(), 1):
                for term in terms:
                    if term in line:
                        hits.append({
                            "term": term,
                            "file": rel_path,
                            "line": line_no,
                            "text": line.strip()[:200],
                        })
    return {
        "glossary_terms": len(terms),
        "roots": roots,
        "files_scanned": scanned,
        "hits_total": len(hits),
        "hits": hits,
    }


def _print_report(report: dict) -> None:
    print(f"[SWEEP] terms={report['glossary_terms']} roots={report['roots']} "
          f"files_scanned={report['files_scanned']} hits={report['hits_total']}")
    for h in report["hits"]:
        print(f"  [{h['term']}] {h['file']}:{h['line']}  {h['text']}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", help="결과를 JSON 파일로도 저장")
    args = ap.parse_args()

    report = sweep()
    _print_report(report)
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[SWEEP] json → {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
