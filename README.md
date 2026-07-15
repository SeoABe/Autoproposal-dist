# Autoproposal — 독립 배포판 (여기부터)

**요구사항(브리프 또는 나라장터 공고) → 잘 디자인된 HTML 덱**을 만드는 반자동 시스템.
이 폴더는 **어디에 두든 그대로 실행되는 자립 사본**입니다(경로 하드코딩 없음 — 원하는 위치로 옮겨도 됩니다).

- 1차 산출물 = **HTML 덱**. PPTX·시네마틱은 승인된 HTML의 파생물(선택).
- 시스템 전체를 파악하려면 → **[`MANUAL.md`](MANUAL.md)** (공정·아키텍처·문서 인덱스가 한 곳에).
- 구조 도식 → [`docs/architecture.svg`](docs/architecture.svg)

> ⚙️ 이 폴더는 개발 원본에서 **자동 생성된 사본**입니다. 코드를 직접 고치지 말고 원본에서 고친 뒤 다시 생성하세요.
> (당신이 채우는 `pull-knowledge/` 지식카드는 재생성해도 보존됩니다.)

---

## 1. 설치 (한 번)

Python 3.10+ 필요.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
# (선택) 스크린샷 기반 디자인 실측·이미지 PPTX를 쓸 때만
python -m playwright install chromium
```

> playwright가 없어도 3단계 데모는 돕니다 — 스크린샷 점검만 "unmeasured"로 건너뜁니다.

## 2. 잘 됐는지 확인

```powershell
python dashboard/test_smoke.py     # 회귀 스모크 (네트워크 0). house팩 의존 테스트는 skip으로 표시됨.
```

## 3. 60초 실행 — 동사 3개

```powershell
python proposal_system/scripts/proposal_pipeline.py start --brief <요구사항.md> --mode direct
python proposal_system/scripts/proposal_pipeline.py go --run <run>
python proposal_system/scripts/proposal_pipeline.py status --run <run>   # 현재 위치·다음 한 줄
python proposal_system/scripts/proposal_pipeline.py ship --run <run> [--pptx] [--cinematic]
```

- **모드**: `direct` = 세션 LLM이 관통 / `secure` = LLM 왕복을 복사-붙여넣기(내부 데이터 미노출).
- 대시보드(secure 표면, 나라장터 선별): `python dashboard/server.py` → [`QUICKSTART.md`](QUICKSTART.md)

## 4. 지식 채우기 (당신 몫)

이 시스템은 기획·디자인 지식을 **자동 주입하지 않고 검색해서 당겨(pull)** 씁니다.
[`pull-knowledge/`](pull-knowledge/) 폴더에 당신의 카드를 넣으세요.

- **지금(3단계=와이어프레임까지 데모)**: [`pull-knowledge/기획지식/`](pull-knowledge/기획지식/)에 기획·전략·메시지 노하우 카드만 넣으면 됩니다.
- 위치는 config 1점화: `proposal_system/config/pipeline.config.json` → `knowledge.pull_knowledge_dir`.
- 자세한 규칙(층 격리·나중에 디자인지식 추가) → [`pull-knowledge/README.md`](pull-knowledge/README.md)

## 5. 이 배포판에 든 것 / 빠진 것

**포함(최소 실행 코어)**: `app/`(엔진) · `proposal_system/{scripts,config,catalogs,knowledge,vendor}` ·
`packs/`(core·lecture) · `skins`·`dashboard`·`design-assets`·`tools` · `pull-knowledge/`(당신이 채움)

**의도적으로 뺀 것**(개발 원본에만): `_source/`(대용량 실험실) · `packs_excluded/`(배제 하우스 자산) ·
빌드된 `site/`·mkdocs `docs/` · `CONTEXT/`·`scheduler/`·`monitor/`(오케스트레이션·친구협업) ·
친구/에이전트 부트스트랩(AGENTS/GEMINI/CLAUDE.md) · run 산출물

> 이들은 혼자(SOLO) 쓰는 실행에 필요 없습니다. MANUAL 본문이 이들을 언급하면 원본 환경 이야기입니다.

## 6. 원칙 (짧게)

- **HTML이 정본.** `deck.json`의 텍스트·수치는 어떤 파생·정련도 못 바꿉니다(SSOT 가드).
- **실적 이미지 자동 생성 금지**(가짜 실적 방지). 검토요망 태그는 사람의 명시 해소 기록이 있을 때만 제거.
- **숫자가 갑자기 좋아지면 의심하라.** 자기보고 대신 코드/로그/스모크로 검증.
