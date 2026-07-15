@echo off
chcp 65001 >nul
set PYTHONUTF8=1
title Proposal Automation - 5 stages
cd /d "%~dp0"

echo ============================================
echo   Proposal Automation - 5 stages (LIVE)
echo ============================================
echo.

echo [1/5] Collect - Narajangteo bid API...
python collector.py
echo.

echo [2/5] Normalize - attach download + parse (HWP/HWPX/PDF)...
echo        live: download_attach.py / hwp_parser.py  (demo: cached text in data/)
echo.

echo [3/5] Judge - 8-section analysis card (Go/No-Go)...
echo        analyzer.py builds prompt; card = session/cache (analysis/)
echo.

echo [4/5] Generate - storyline -^> proposal draft PPTX (3 types)...
echo   - public bid (PR campaign)
python make_pptx.py draft/public_storyline.json
echo   - private deal (PR)
python make_pptx.py draft/private_storyline.json
echo   - internal plan
python make_pptx.py draft/internal_storyline.json
echo.

echo [5/5] Review - [evidence] / [review-needed] flags (human)
echo.

echo ============================================
echo   [DONE] proposal draft PPTX created - see draft folder
echo ============================================
echo.

REM cockpit calls with 'nopause' arg to skip pause
if not "%1"=="nopause" pause
