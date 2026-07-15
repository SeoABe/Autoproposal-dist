#!/usr/bin/env bash
# Proposal Automation - 5 stages (macOS/Linux 버전, run_all.bat 의 포팅)
# 콕핏 server.js 가 'nopause' 인자로 호출 → 마지막 일시정지를 건너뜀.
set -u
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8

# 이 스크립트가 있는 폴더로 이동 (cmd 의 cd /d "%~dp0" 대응)
cd "$(dirname "$0")" || exit 1

# python3 우선, 없으면 python. PYTHON_BIN 으로 강제 지정 가능.
PY="${PYTHON_BIN:-}"
if [ -z "$PY" ]; then
  if command -v python3 >/dev/null 2>&1; then PY=python3; else PY=python; fi
fi

echo "============================================"
echo "  Proposal Automation - 5 stages (LIVE)"
echo "============================================"
echo

echo "[1/5] Collect - Narajangteo bid API..."
"$PY" collector.py
echo

echo "[2/5] Normalize - attach download + parse (HWP/HWPX/PDF)..."
echo "       live: download_attach.py / hwp_parser.py  (demo: cached text in data/)"
echo

echo "[3/5] Judge - 8-section analysis card (Go/No-Go)..."
echo "       analyzer.py builds prompt; card = session/cache (analysis/)"
echo

echo "[4/5] Generate - storyline -> proposal draft PPTX (3 types)..."
echo "  - public bid (PR campaign)"
"$PY" make_pptx.py draft/public_storyline.json
echo "  - private deal (PR)"
"$PY" make_pptx.py draft/private_storyline.json
echo "  - internal plan"
"$PY" make_pptx.py draft/internal_storyline.json
echo

echo "[5/5] Review - [evidence] / [review-needed] flags (human)"
echo

echo "============================================"
echo "  [DONE] proposal draft PPTX created - see draft folder"
echo "============================================"
echo

# 콕핏은 'nopause' 인자로 호출 → 일시정지 건너뜀. 직접 실행 시에만 멈춤.
if [ "${1:-}" != "nopause" ]; then
  read -r -p "Press Enter to close..." _
fi
