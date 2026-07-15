# VS Code / IDE에서 작업하기 — 어디를 보나

> 처음 오는 사람 기준 한 장. IDE(VS Code 등)로 이 프로젝트를 열고 작업할 때 **어느 폴더를 보면 되는지**만 딱.

## 0. 열 폴더는 하나 — `D:\Autoproposal` (루트)

이 프로젝트는 **단일 홈(SSOT)** 구조라 모든 게 이 폴더 안에 있다. VS Code에서 **이 루트 하나만 워크스페이스로 열면 된다** — 여러 폴더를 오갈 필요 없다.

## 1. "이럴 땐 여기 본다"

| 하려는 것 | 볼 폴더 |
|---|---|
| **결과물·현황 보기** (제안 만드는 중) | `proposal_system/workspace/runs/<run>/` ← 핵심 |
| **참고자료 넣기** (파일·링크) | `proposal_system/workspace/runs/<run>/design_refs/` |
| 코드 고치기 — 엔진(렌더) | `app/` |
| 코드 고치기 — 파이프라인·명령어 | `proposal_system/scripts/` |
| 대시보드 손보기 | `dashboard/` |
| 디자인 자산 창고 (스킨·가이드) | `design-assets/` |
| 뭐가 뭔지 파악 | `README.md` → `MANUAL.md` |

## 2. 실제로 제안 만들 때 주로 보는 곳

**`proposal_system/workspace/runs/<run>/`** — 한 제안(run)의 모든 게 여기 자립적으로 모인다:

- `deck.html` — 완성 덱 (열어서 미리보기)
- `deck.json` — 정본 내용(사실·수치). *이게 원본이라 디자인·정련이 이걸 못 바꾼다.*
- `design_refs/` — 참고자료 넣는 곳 (파일은 폴더에, 링크는 그 안 `refs.md`에)
- `knowledge_gaps.md` — 아직 못 만든 형태(어휘 갭) 기록
- `gating_report.json` — 품질·검사 실측

> `<run>`은 제안마다 다르다(예: `gen_R26BK01623020-000`). 시작하면 이름이 화면에 찍힌다.

## 3. 팁

- **덱 미리보기**: `deck.html`을 VS Code **Live Preview** 확장으로 열면 저장할 때마다 자동 갱신.
- **시작은 대시보드**: 새 제안은 터미널에서 `python dashboard/server.py` → 브라우저 `http://127.0.0.1:8754` 로 시작하고, 이후 진행은 터미널(CLI)에서. (자세히 = `MANUAL.md` §4)
- **경로는 항상 루트 기준 상대경로**로 이해하면 편하다 (예: `proposal_system/workspace/runs/...`).
