"""팩 경로 해석 정본 — 활성(packs/) 우선, 격리(packs_excluded/) 폴백.

packs_excluded/ = 배제된 하우스 자산(NORTHSTAR 결정 11·12 — 어휘·지식 재활용 금지).
자동 열거(예: htmlgen의 팩 스캔)는 활성 packs/만 대상이며, 격리 팩은
`--pack <name>` 명시(레거시 재현·플러그인 예제)에서만 이 폴백으로 로드된다.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTIVE = ROOT / "packs"
EXCLUDED = ROOT / "packs_excluded"


def pack_dir(pack: str) -> Path:
    """활성 팩 우선, 없으면 격리 팩. 둘 다 없으면 활성 경로를 반환해 기존 오류 표면을 유지한다."""
    active = ACTIVE / str(pack)
    if active.is_dir():
        return active
    excluded = EXCLUDED / str(pack)
    if excluded.is_dir():
        return excluded
    return active
