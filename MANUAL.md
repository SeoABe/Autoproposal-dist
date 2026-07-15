# Autoproposal — 전체 매뉴얼 (어떤 에이전트든 여기부터)

> 📦 **이 폴더는 독립 배포판입니다.** 개발 원본에서 **실행에 필요한 최소 코어만** 떼어낸 자립 사본이에요.
> - 설치·첫 실행은 먼저 [`README.md`](README.md)를 보세요.
> - 아래 본문 중 **§6 오케스트레이션·친구협업 · §7 재사용 도구 · §9의 역사 기록(RESUME/plan/state)** 및 `CONTEXT/`·`_source/`·`scheduler/` 관련 서술은
>   개발 원본 환경의 이야기라 **이 사본에는 포함되지 않습니다.** 혼자(SOLO) 쓰는 데 아무 지장 없습니다.
> - 디자인·기획 지식은 자동 주입되지 않고 [`pull-knowledge/`](pull-knowledge/)에서 검색해 당겨 씁니다(직접 채우는 폴더).


> 이 폴더에 새로 들어온 에이전트(Claude/Codex/Gemini/사람 누구든)가 **시스템 전체를 한 번에 파악**하도록 쓴 단일 매뉴얼.
> 최종 갱신 2026-07-12 (W20 반영: 기본 팩 = `core` 중립 코어·무채, 하우스 팩은 `--pack` 명시 시만 — NORTHSTAR 결정 11. 이전 2026-07-08: 공정 재정의 완주 — 동사 3개 `start/go/ship`·상태머신·두 루프·승인 전 평가·이미지 PPTX·secure 익명화. 설계 정본 = `CONTEXT/NORTHSTAR_REDESIGN.md`).

> 🗺 **전체 구조 한눈 도식 → [`docs/architecture.svg`](docs/architecture.svg)**

---

## 0. 한 줄 정의

**요구사항(브리프 또는 나라장터 공고) → 장표 내용 → 레이아웃 → 디자인 → 잘 디자인된 HTML 덱**을 만드는 반자동 시스템. 단일 홈 `D:\Autoproposal`(SSOT).

- **1차 목표 = 잘 디자인된 HTML 덱.** PPTX·시네마틱은 승인된 HTML의 **파생물**(선택).
- **나라장터는 입구 어댑터의 한 구현**이지 시스템의 정의가 아니다(범용 브리프 입구 동급).

## 1. 60초 실행 — 기억할 동사는 3개뿐

```powershell
# 시작: 입력(공고번호 or 브리프) + 모드만 확정
python proposal_system/scripts/proposal_pipeline.py start --bid <공고번호> --mode direct
python proposal_system/scripts/proposal_pipeline.py start --brief <요구사항.md> --mode secure

# 진행: 다음 체크포인트까지 알아서. 몇 번을 쳐도 안전(멱등). 멈추면 이유+할 일을 말해준다.
python proposal_system/scripts/proposal_pipeline.py go --run <run>
python proposal_system/scripts/proposal_pipeline.py go --run <run> --confirm   # optional 관문 통과(human 관문은 무효 - 대시보드 ack만)

# 확정: 승인 + (선택) 파생물
python proposal_system/scripts/proposal_pipeline.py ship --run <run> [--pptx --pptx-mode image|native] [--cinematic]

# 길을 잃었으면 언제든: 코드가 현재 위치·다음 한 줄을 답한다 (문서 고고학 불필요)
python proposal_system/scripts/proposal_pipeline.py status --run <run>

python dashboard/test_smoke.py        # 회귀 스모크 29/29 (네트워크 0)
python dashboard/server.py            # 대시보드 :8754 (secure 모드 표면·나라장터 선별)
```

- **모드**: `secure` = LLM 왕복이 복사-붙여넣기(외부 미노출 + **익명화 자동 왕복**: 나가는 프롬프트의 고유명사 치환→수거물 복원, `app/anonymization.config.json` enabled 시) / `direct` = 세션 LLM·Codex가 관통.
- 기존 세부 커맨드(render/stage9/approve/…)는 전부 살아 있으나 **go가 호출하는 부품**이다. 새 기능은 새 커맨드를 만들지 못한다(동사 3개의 내부 단계로만 편입 — NORTHSTAR §3.0 규칙).

## 2. 공정 — 두 루프 + 사람 체크포인트 3개

```
탐색 루프 (싸고 빠르게 여러 번)                 디벨롭 루프 (내용+디자인 동시 디벨롭 — ✋② 후 go가 자동 진입)
분석→message_map→스토리라인→렌더→배지→반복 →✋②→ [3]와이어프레임(W21·무채) → [4]stage9 정련 → [4+]고도화
        ↑✋①               (핵심 주장1+전략축2~4  bundle→결정기(LLM)→apply(병합·무채 재렌더)      │
       start              +근거 슬롯 · 결정 9①)  (frame×piece 결정·R1~R9 검증·재게이트)   → 디자인 고도화(refine ④+:
                          ※[3]·[4+]는 이제 go 자동 오케스트레이션 편입          목표 명세→레퍼런스→✋검토정지→실행 핸드오프)
                                                                  │
                                                            ✋③ 디자인 게이트 ─ 승인 / Claude Design 편집 / 반려
                                                                  │
                                                                ship ─ approve → (선택) PPTX(이미지=승인 HTML의 사진
                                                                        · native=편집용) / 시네마틱 파생(deck.cinematic.html)
```

사람이 서는 곳은 ①시작 결정(입력+모드 — **공고 확정은 사람 전속**: 대시보드 Go/Hold/Skip 선별 또는 `start --selected-by user`로 명시 지정. LLM은 후보 요약·추천까지만, `agent`/`unspecified` 출처는 결정 8에 따라 경고로 표면화된다) ②의사결정 게이트(`message_map.json`[핵심 주장1+전략축2~4+근거 슬롯 — 결정 9①]·스토리라인 확정+`design_brief.json`+`review_resolutions.json` 검토요망 해소) ③디자인 게이트(덱+평가 리포트 보고 승인/편집/반려) — **의무는 셋뿐**. 나머지는 `go`가 진행하고 LLM 산출물이 필요한 지점에서 핸드오프(secure=복붙 경로 안내 / direct=세션 지시)로 멈춘다.
> **⚠ human 관문 = 대시보드 ack 전속(W27 P0·P3, 2026-07-15)**: `skeleton_review`(스켈레톤 역제안 검토 — 스토리라인 생성 전, 건너뛰기 가능)·`decision`(✋②)·`design_refs`(명세 검토, 건너뛰기 가능)·`design`(✋③)은 **`go --confirm`이 무효**(비0 종료) — 대시보드(:8754) 카드의 [검토 완료]/[건너뛰기] 버튼만이 열쇠다(ack 파일=대시보드 전속, 세션·코드는 못 씀). **재무장**: 확정 이후 감시 산출물(skeleton.json / storyline.json·message_map.json / design_spec.json / deck.html)이 수정되면 관문이 다시 뜬다 — "리뷰→수정→재검토"가 불변식(수정하고 그냥 넘어가는 정주행 차단). 낡은 ack는 소비되지 않는다. 레거시(상태파일 없는 지문 추론) run은 재무장 면제. 정본 = `pipeline_state.HUMAN_CHECKPOINTS`·`HUMAN_CHECKPOINT_WATCH`.
> **선택 관문(의무 아님 · 결정 2026-07-14 "B")**: **⒜발주처 조사**([1], bid에서만) — `go`가 그 자리에서 한 번 멈춰 "할래? 건너뛰려면 `go --confirm`"으로 **의식적 선택**을 받는다(연구는 여전히 --confirm 가능한 optional). ⒝디자인 레퍼런스 넣기([4+])는 W27 P0에서 human 관문으로 승격됨(위 참조). 조사를 이미 했으면(institution_research.json) ⒜는 자동 충족. 정본 = `pipeline_state.OPTIONAL_CHECKPOINTS`.

- 분석([1]) 단계의 선택 서브스텝으로 `research --bundle`/`--apply`가 있다 — RFP 첨부 밖의 발주기관 공개 정보(홈페이지·건학이념·특성화)를 조사해 직인용 훅(P1.3)과 브랜드 토큰(대표색→스킨)을 함께 확보한다(§9.7, W26, 목표조정 8·9).
- **디자인지식 pull (search-first · 기계주입 아님)**: 형태·시각 노하우는 vault `ref/디자인지식/`에서 **당겨** 쓴다 — 파이프라인 자동주입이 아니다(확정 결정: pull이라 오작동 위험 0. 디자인 쪽 기계배선은 조용한 오보를 낸 전례가 있어 기각 — memory `peedori-design-knowledge-rebuild`·`avoid-speculative-coverage`). **층 격리 = 검색 폴더로 강제**: [3] 와이어프레임은 `와이어프레임/`(44)만, [4]/[4+] 테마·디자인은 `테마/`(22)만 조회(색·폰트가 형태 단계로 누수 금지 — 사용자 우려). `examples/`(36)는 카드 `examples:` 링크로만 도달(직접검색X). vault MCP 불가 시 온디스크 미러 `D:\bookcap\peedori-insta-import\cards\`. 상세=§9.5·§9.6, 지도=vault `ref/디자인지식/_MOC`.
- **상태 정본 = `run/pipeline_state.json`** (각 커맨드가 완료 시 자기 단계 기록). 레거시 run은 산출물 지문으로 역추론하되 `[추론]` 표시(모르는 걸 아는 척하지 않음).
- **관측 정본 = `run/gating_report.json`**: `applied_axes`(경로별 실제 적용 축)·`design_checks`(결정론 이상치 탐지)·`anonymization`(실측 applied)·`review_resolution`(해소 이력 — 해소지 파싱 실측)·`pptx_raster`·`cinematic`. 전부 **실측**이지 자기보고가 아니다.
- **원칙**: HTML이 정본. `deck.json` 텍스트·수치는 어떤 파생·정련도 못 바꾼다(SSOT 가드). **검토요망 태그 제거는 사람의 명시 resolution 기록이 있을 때만**(창작금지의 대칭 — 코드는 태그를 임의로 지우지 않는다). 잔존 태그는 `ship`을 차단하지 않고 경고로 표면화한다. 숫자가 좋아지면 의심하라.
- **금지 두 체제 분리(W27 D5·D6, 2026-07-15)**: **저작권 동기 금지는 완화** — 웹 검색 이미지 임베드(`web_sample`, 출처 URL 기록)·발주처 자산 다운로드·레퍼런스 모사 허용. **정직성 동기 금지는 유지** — 내용 불변·창작 금지·검토요망 계약. evidence 이미지는 **생성 허용 + 가시 딱지 "AI 생성 예시"**(`generated:true` 영속, 딱지 제거는 사람의 `generated_resolved` 기록만 — 검토요망 대칭). 잔존 딱지·웹 수급 자산은 `ship`이 경고로 표면화(차단 아님), 관측 = `gating_report.image_provenance`.

## 3. 아키텍처 — 3계층 (노하우 분리)

| 계층 | 위치 | 역할 |
|---|---|---|
| **엔진** | `app/` | SlideModel 바인딩·렌더(HTML/PPTX)·design_checks·익명화 훅. **도메인 노하우 0.** |
| **노하우 팩** | `packs/<name>/` | 주입식 디자인/템플릿 팩. **기본 = `core`(중립 코어·무채, W20 — 어휘 계약 frames/pieces.json)**. `lecture`=강의 트랙 전용 |
| **⛔ 격리 팩** | `packs_excluded/` | 배제 하우스 자산(`infomaster`·`mckinsey` — 결정 11·12). **새 작업 참조 금지**, `--pack` 명시(레거시 재현·플러그인 예제) 시만 폴백 로드. 규칙 = 폴더 README |
| **데이터** | `proposal_system/workspace/runs/` | run 산출물(state·deck·리포트·브리핑·평가·파생물) |

운용 본체 = `proposal_system/`(파이프라인+상태머신+동사 3개, vendor 스냅샷으로 자기완결).

### 3.5 렌더 구조도 (3축 분리 + 디스패치 + 폴백 가시화)

정본 SlideModel(`deck.json`)이 어떻게 그림이 되는가. **엔진 노하우 0** — 색/폰트/틀은 전부 팩·스킨·카탈로그에서 주입.

```
                        정본 SlideModel (deck.json)
                          slides[ {template_id, role, fields, ...} ]
                                        │
      ┌──── 3축 주입 (독립·조합, CSS처럼 캐스케이드) ──────────────────────┐
      │  ① 패턴셋 (무엇을 논증)   stage6 strategy_pattern_sets            │
      │  ② 카탈로그 (어떤 틀·공유) catalogs/layout_templates.json         │
      │  ③ 스킨 (어떻게 보임)     packs/<p>/tokens.json + skins/*.json     │
      │      + 규칙층: 디자인 가이드(md·비전 판단 기준) + design_brief     │
      └───────────────────────────────┬──────────────────────────────────┘
                                       ▼
                 app/render/dispatch.py  Deck(pack, skins=[...], mode=)
                                       │  슬라이드마다: REGISTRY(renderer명→role→generic 폴백)
             ┌─────────────────────────┼──────────────────────────────┐
             ▼ (HTML 정본)              ▼ (PPTX native — render/ship)   ▼ (PPTX image — ship 전용)
   app/render/htmlgen.py       app/render/renderers.py 11종     rasterize.html_to_slide_pngs()
   55 렌더러(SVG 리치)          (편집가능 도형/표/차트)            = 승인된 deck.html의 사진
             │                          │                        (override·이미지 그대로. 편집불가)
             ▼                          ▼                              ▼
        deck.html  ─ stage9 정련 ─→ deck.pptx(초안용)            deck.pptx(확정본)
             폴백 가시화: 필드 불일치→generic 폴백은 warnings로 보고(조용한 폴백 금지)
```

- **핵심 원리**: 같은 정본 덱 + 다른 축 = 다른 산출. 렌더러는 `fields`만 읽고 색은 tokens에서(하드코딩 금지).
- **PPTX 두 경로의 용도**: `native`(render 시점 가능) = 편집 가능한 초안·나라장터 제출용 / `image`(ship 전용) = **디자인 확정본** — stage9 정련·이미지가 픽셀 그대로. 후자가 "HTML이 정본"의 귀결.

## 4. 표면 2개 — 대시보드(정문) + CLI(진행). 모드(direct/secure)는 별개 축.

**핵심(오해 금지)**: **대시보드 = 시작의 정문**이지 "secure 전용"이 아니다. **표면(대시보드 vs CLI)과 모드(direct vs secure)는 다른 축**이다 — 대시보드로 시작해도 모드는 `direct`(세션 LLM 관통)일 수 있다. 시동어 "제안 시작" = 대시보드로 출발(CLAUDE.md). 같은 공정 지도를 두 표면이 공유한다.

- **대시보드(:8754) = 전체 공정의 1급 진입 표면**: 나라장터 검색→Go/Hold/Skip 선별→공고 확정→분석카드→(secure면)스토리라인 프롬프트 복붙→렌더→리뷰배지·발산 정제. **run 시작 후엔 카드가 현황(다음 단계)+이어가기 CLI 명령을 표면**해 자연스럽게 CLI로 넘긴다(2026-07-15).
- **모드 = `start`에서 정한다**(대시보드 진입과 무관): `direct`=세션 LLM/Codex가 분석·스토리라인·정련을 관통(복붙 없음) / `secure`=외부 LLM 복붙 왕복(내부 데이터 미노출). **대시보드의 복붙 UI는 secure일 때의 경로**일 뿐, 대시보드가 secure를 강제하지 않는다.

- 반자동화의 정의: 무인이 아니라 — LLM이 산출물을 만들고 **사람은 관문에서 검수·Go**만 한다.
- **대시보드→CLI 핸드오프(2026-07-15)**: 공고 카드에 상태머신 **현황**(다음 단계 라벨)과 **이어가기 CLI 명령**(복사 버튼)을 노출한다 — 대시보드에서 시작해 자연스럽게 CLI로 넘어가고, 이후 대시보드는 현황을 보여주는 흐름(선택 관문 2개는 CLI `go`에만 — 사용자 결정). 정본 = `dashboard/server._run_status_summary`(pipeline_state.resolve 재사용, 엔진 신규 0).
- 대시보드 백로그(비차단): 레퍼런스 선택 UI, ~~status/next 시각화(N4)~~ → **기본 완료**(카드 현황+핸드오프), run_render의 --skins/--pptx-mode 노출.

## 5. 디렉터리 지도

| 경로 | 용도 |
|---|---|
| `app/` | 렌더 엔진 + design_checks + anonymize_hook(엔진계층) |
| `packs/` | core(중립 코어·기본)·lecture 활성 팩 — 격리 하우스는 `packs_excluded/`(참조 금지) |
| `proposal_system/scripts/` | **파이프라인 본체**: proposal_pipeline.py(동사 3개)·pipeline_state.py·design_brief.py·deck_review.py·cinematic.py·storyline_prompt.py |
| `proposal_system/workspace/runs/` | run 산출물(gitignore) |
| `dashboard/` | secure 표면·나라장터 선별 UI(:8754) + test_smoke.py(29종) |
| `scheduler/` | 무인 정기수집(collect_job.py)·친구 워처(watch.py) |
| `tools/` | port_design_guide.py(가이드 임포터)·proper_noun_sweep.py(고유명사 스윕) |
| `skins/` | 결정론 tokens 스킨(`_meta.provenance`=기록용·`self_contained` 명시) |
| `CONTEXT/` | 오케스트레이션 레이어(§6) |
| `_source/` | 원본 실험실(heavy). **인덱스만, 전체 훑기 금지.** |

## 6. 오케스트레이션 / 친구 협업 레이어 (`CONTEXT/`)

- **공정 안내는 문서가 아니라 `status --run`이 한다.** RESUME/plan/state는 역사 기록(§9).
- `agents/<codex|gemini>/{inbox,outbox}.md` — 친구 메시지 버스. `agents/CONTROL.md` — 친구 제어 정본.
- ⚠️ **협업은 단계 다이얼**: `CONTEXT/collab_state.json` tier. **0 SOLO**(기본)=Claude 단독 · **2 ACTIVE** · **3 UNATTENDED**. 단발 위임(예: Codex 이미지 생성)은 다이얼 무관. 변경은 사용자만. 정본 = `CONTEXT/COLLAB_TIERS.md`.

## 7. 재사용 도구 (이 프로젝트 밖)

범용 협업 도구는 **`D:\Reuse\agent-collab\`**(독립 git): trim_outbox.py·watch.py·monitor/. 모니터는 공통 런처 — `monitor_start.bat "D:\Autoproposal\CONTEXT\agents"` / `monitor_stop.bat`, `.port` reuse.

## 8. 현재 상태·정책 (2026-07-08 공정 재정의 완주)

- ✅ **트랙 ①길·②덱·③출력 전부 완료** (W1~W4·W-anon, 커밋 `0a07f5c`→`7973f93`, main 병합됨): 상태머신+동사 3개, 브리프 입구, 디자인 브리핑, Codex 이미지 공급, design_checks, 승인 전 LLM 평가, 시네마틱 파생, secure 익명화 왕복, 이미지 PPTX. **스모크 29/29.**
- 설계 정본 = `CONTEXT/NORTHSTAR_REDESIGN.md`(북극성·진단·결정 기록). 세션 인계 기록 = `D:\lecture\projects\제안자동화\_인계-autoproposal-공정정리.md`.
- ⚠️ **"스모크 통과"가 "UI 경로 검증"은 아니다**: 스모크는 모듈 단위만 돈다. 종단 주장을 하려면 실제 관문을 밟아라. 같은 원리 — **산출물이 없으면 실행된 것이 아니다**(W4 교훈).
- 남은 후속(비차단): 실전 공고 1건 start→go→ship 완전 종단 · design_checks 임계값 사람 대조 · 시네마틱 모드별 임계값 · 대시보드 status 뷰 개조(N4).
- 친구 협업 기본 tier 0 SOLO. 공유뇌(Obsidian) 유지. 검증 원칙: **자기보고 불신 → 코드/로그/테스트로 검증.**

## 9. 문서 인덱스 — 살아있는 문서 vs 역사 기록

**살아있는 문서 (여기만 보면 된다):**

| 목적 | 문서 |
|---|---|
| **여기부터(트리거)** | `README.md` |
| **전체 매뉴얼** | `MANUAL.md` (이 문서) |
| **지금 공정 위치·다음 할 일** | ~~문서 아님~~ → `status --run <run>` (코드가 답한다) |
| **공정 설계 정본·결정 기록** | `CONTEXT/NORTHSTAR_REDESIGN.md` |
| 디자인 디렉터(stage9) 스펙 | `CONTEXT/DESIGN_DIRECTOR_PASS.md` |
| 대시보드 사용법 | `QUICKSTART.md` |
| 스킨 추가 | `SKIN_INTEGRATION.md` (내부: `DESIGN_GUIDE_PORTING.md`) |
| 친구 제어 | `CONTEXT/agents/CONTROL.md` · 협업 다이얼 `CONTEXT/COLLAB_TIERS.md` |
| 에이전트 부트스트랩 | `CLAUDE.md` · `AGENTS.md` · `GEMINI.md` |
| 튜토리얼(7관문 정주행) | `docs/`(mkdocs) |

**역사 기록 (콜드스타트 진입점 아님 — 과거 결정의 근거를 찾을 때만):**

| 문서 | 성격 |
|---|---|
| `CONTEXT/RESUME.md` | 2026-06~07 세션 인계 카드 누적(공정 서사는 status로 대체됨) |
| `CONTEXT/QUALITY_PLAN.md` | Phase 1~3 품질개선 설계·실측 기록 |
| `CONTEXT/plan.md` · `state.md` | M1 계약·상세 로그 |
| `proposal_system/docs/PIPELINE.md` | 1~8단계 원 설계 |

## 9.5 와이어프레임 루프 (W21, 결정 10 [3]·결정 12 — `go` 자동 편입: ✋② 후 자동 진입)

**형태 결정 = 원전 표현원칙의 몫** (하우스 지식 아님). 내용 동결(✋②) 후, 테마(stage9) 전.
**go 자동 오케스트레이션 편입**: ✋② 통과 후 `go`가 `wireframe_bundle`(프롬프트→정지·핸드오프)→[결정기 LLM이 `wireframe.json` 수거]→`wireframe_apply`(검증·병합·무채 재렌더)를 자동 진행한다. `decision` 체크포인트가 게이트 — 동결 전 탐색 루프에선 wireframe이 `go`의 next로 뜨지 않는다. 서브커맨드(`wireframe --bundle/--apply`)는 그대로 살아 있다(수동 루프·재적용용).

- `wireframe --run <run> --bundle` → `run/wireframe_prompt/prompt.md`(동결 내용+어휘 frame 7·piece 25+R1~R9+스키마, 자기완결). 결정기(LLM)가 장별 메시지 유형(수치/비교/구조/성과/서사)을 판별해 frame×piece를 결정한 `wireframe.json`을 run 루트에 쓴다. **내용 불변**(binds/기존 값 재배열만), 없는 형태는 `catalog_gap` 선언.
- `wireframe --run <run> --apply` → 계약 검증(오류=중단·SSOT 안전 / R1·R2·R9·requires=경고 표면화) → deck.json 병합(`deck.pre_wireframe.json` 백업) → **무채 core 재렌더** → 재게이트(`gating_report.wireframe` 블록: selected_by·조합 통계·layout_groups·갭 / `applied_axes.html.wireframe` / design_checks·리듬 재실측).
- 루프 = 결정기 재실행+재적용(싸게 반복). [4] 테마의 조정권은 T1(토큰)/T2(파라미터·rendition)/T3(구조=이 루프 재진입만) — `CONTEXT/W21_CATALOG_REBUILD.md` §4.5.
- **지식 색인 동봉(W27 P4, 2026-07-15 — pull의 배선 강화)**: `wireframe --bundle` 프롬프트에 **와이어프레임 층 카드 색인(name+claim 한 줄×44)이 결정론으로 실린다**(pull을 세션 기억에 맡기지 않음 — 루트=config `knowledge.reference_images_root`, 부재 시 "색인 없음" 명시). **`테마/`(색·폰트)는 절대 미포함**(누수 차단). 결정기는 장별 적용 카드를 `knowledge_cards`로 인용하고, apply가 `gating_report.wireframe.applied_knowledge`에 기록한다(적용 관측 가능).
- **✋ wireframe_review human 관문(W27 P4)**: `wireframe --apply`(무채 재조판) 후·design_brief 전 정지 — 대시보드 [검토 완료]/[건너뛰기]만 통과(--confirm 무효). **재무장 감시 = wireframe.json** — 결정기 재실행·T3 재진입 등 뼈대가 갱신될 때마다 관문이 다시 뜬다(업데이트마다 정지). design_brief가 이미 있는 레거시 run엔 첫 표면화가 뜨지 않는다.

## 9.6 디자인 고도화 루프 (W23, 결정 15·16·17 — ④ 기본 디자인 후·`go` 자동 편입)

**다짜고짜 디자인하지 않는다.** ④ 기본 디자인(stage9) 후·평가(deck_review) 전 위치. 정본 = `app/render/design_spec.py`(wireframe.py의 자매 — 같은 문법: 오류=계약 위반·SSOT 안전 / 경고=표면화·catalog_gap).

- **(a) 목표 명세** `refine --run <run> --bundle` → `run/refine_prompt/prompt.md`(deck.json 현행 형태+design_brief 요약+frame 7·piece 25 어휘+스키마, 자기완결). 명세자(LLM)가 **장표별 디자인 목표를 텍스트로 먼저** 쓴다(무엇을·왜=`goal`, `treatment`, `image_kind`[evidence|mood|conceptual|none — **none은 `none_reason` 필수·none 아니면 `source_route` 수급처**(W27 P2)], `knowledge_cards`[적용할 디자인지식 카드 슬러그 — W27 P1a], `form_needs`[형태 축 질의 — 의미 범주 아님], `content_gap`[디자인이 내용을 더 요구하면 여기, 임의 창작 금지])을 `design_spec.json`으로 run 루트에 수거.
- **(b+) 레퍼런스 실물 수집(W27 P1a)**: `--collect`가 `knowledge_cards` → 카드 `examples:` 링크 → (비면) 카드 자신 `source:` 순으로 **레퍼런스 jpg를 `run/design_refs/knowledge/`에 복사**(카드당 6장·멱등, 루트=config `knowledge.reference_images_root`). `refs_manifest.knowledge_refs`에 claim·조작적정의(`watch_for`)·갭 기록. 핸드오프 번들에 "레퍼런스 실물 (반드시 보고 작업)" 섹션으로 실린다 — 텍스트 claim만으로는 시각 정보가 0비트라는 실증(배경 네모상자 사건) 후속.
- **(b) 레퍼런스 결정론 수집** `refine --run <run> --collect` → design_spec.json 검증(오류=중단) → `form_needs`의 (kind,id)를 형태 축으로 조회해 `run/design_refs/`에 piece 프리뷰 png 복사(frame은 정의 요약만, file=null) + `refs_manifest.json`(레퍼런스↔장표 목적 추적성). 미지 형태는 지어내지 않고 `catalog_gap`으로 표면화.
- **[사람 체크포인트]** design_spec.json + design_refs/를 검토·조정 — 완성 디자인보다 **먼저, 값싸게** 고친다.
- **(c) 실행 핸드오프** `refine --run <run> --handoff` → `run/refine_handoff/prompt.md`(계약 5조: 내용 불변·정직성 장치 보존·evidence 생성 시 딱지 필수(W27 D6)·산출물 회수 2택·content_gap 임의보강 금지). **⚠ human 관문(W27 P0)**: `design_refs` ack(대시보드 검토/건너뛰기 버튼) 없이는 `--handoff`가 비0 종료 — `go --confirm`도 무효. `design` 게이트(approve/ship)도 동일. 실행자(Claude Design 등)의 산출물 회수는 **기존 채널 재사용**: (A) `design_overrides.json` 확장 → `stage9 --apply`로 검증·병합(권장) 또는 (B) 완성 HTML → `approve --ingest`로 diff 심판·freeze.
- **지식 pull(§2, 층 격리 유지)**: 명세자가 목표를 쓸 때 **필드별로 조회 폴더를 가른다** — `form_needs`(형태 축)는 `ref/디자인지식/와이어프레임/`, `treatment`·`image_kind`(색·이미지·장식)는 `ref/디자인지식/테마/`(22)만. `examples/`는 링크로만. 한 단계에 두 층을 다뤄도 **필드↔폴더 매핑**으로 색↔형태 격리가 산다. 자동주입 아님(pull).
- **go 자동 오케스트레이션 편입**(와이어프레임과 같은 위치): stage9(④) 적용 후·평가(deck_review) 전 `go`가 `refine_bundle`(프롬프트→정지·핸드오프)→[명세자 LLM이 `design_spec.json` 수거]→`refine_collect`(검증·레퍼런스 수집→**사람 검토 1회 정지**)→`refine_handoff`(실행 핸드오프→정지)를 자동 진행한다. `design` 게이트가 게이트 — 이미 승인된 run엔 소급 요구하지 않는다. 핸드오프는 선택적 정련이라 산출물 없이 `go`를 다시 쳐도 평가로 진행한다. 서브커맨드(`refine --bundle/--collect/--handoff`)는 그대로 살아 있다.

## 9.7 기관 조사 서브스텝 (W26, 목표조정 8·9 — 분석[1] 안의 선택지)

**같은 조사 1소스에서 내용과 형태가 함께 나온다.** RFP 첨부 파싱만으로는 발주기관의 미션·건학이념·특성화 같은 "문서 밖 근거"(P1.3: 발주처의 숨은 관심사는 문서 밖에서 수집해 도입에 직인용)를 모을 수 없다. 정본 = `app/render/institution_research.py`(wireframe.py·design_spec.py의 자매).

- `research --run <run> --bundle [--institution <이름>]` → `run/research_prompt/prompt.md`(조사자 LLM/사람에게 발주기관 공개 조사를 지시 — 미션·건학이념·특성화·직인용 후보·브랜드 토큰[대표색 hex·서체·로고 소재 URL, 다운로드 금지]). 기관명 미지정 시 분석카드의 발주처 행에서 추정. 결과는 `institution_research.json`으로 run 루트에 수거.
- `research --run <run> --apply [--skin-id <id>]` → 검증(오류=중단: institution·sources 없으면 직인용 불가 / 경고: content_hooks의 source 없음=출처요망) → `brand_tokens.colors.primary` 있으면 `skins/<id>.json` 등록(대표색→렌더러 navy·accent→orange 어휘 승격) + `design_brief.skin.skins`/`brand.client_name` 자동 승계.
- 직인용 훅 요약은 message_map/storyline 핸드오프 번들에 자동 동봉(design_brief 동봉과 같은 패턴) — 도입 직인용·홍보 축 정합에 바로 쓰인다.
- 웹 조사 자체는 이 서브스텝의 몫이 아니다(LLM/사람) — 파이프라인은 프롬프트 번들·검증·스킨 생성만 한다(결정론). **의무화는 아니지만 이제 `go`가 [1]에서 선택 관문으로 한 번 제안한다**(bid 모드·조사 전, 결정 2026-07-14 "B" — §2 선택 관문 ⒜). institution_research.json이 있으면 자동 충족. 건너뛰기 = `go --confirm`.

## 10. 종장 공정 상세 — stage9 · 평가 · 파생 (전부 `go`/`ship` 내부)

**stage9 = 렌더 후 비전 정련** (표준 공정, 옵션 아님). `deck.json` 본문(사실·수치·검토게이트) 불변, override는 append-only+css(SSOT 가드).

- **입력 4원천**: deck.json + 디자인 가이드(규칙층) + **스크린샷**(`stage9` 번들이 `deck.html`을 래스터해 `<run>/assets/slides/slide-NN.png`로 굽고 경로를 실첨부 — direct=세션이 Read / secure=사람이 첨부. playwright 없으면 "스크린샷 없음 — 텍스트만으로 판단 중"을 번들에 명시) + **design_brief.json**(의사결정 게이트 산출물 — 출력모드·스킨·리듬·이미지 슬롯 계획. 사람이 파일을 직접 수정하는 게 편집 UI).
- **디자인 게이트 2계층**(`gating_report.design_checks`): 정적 파싱(렌더 매회) + **브라우저 실측**(`design_checks.browser` — `stage9 --apply`·평가 직전에만. 오버플로 px·슬롯↔본문 겹침. playwright 없으면 `unmeasured` — 가짜 pass 없음).
- **이미지 슬롯**: `mood|conceptual|evidence` Codex 생성(`--fill-images`, 단발 위임 가능 — tier 무관). **생성된 evidence는 가시 딱지 "AI 생성 예시"**(W27 D6: 금지→표시 전환 2026-07-15) — 실자산 교체 또는 사람의 `generated_resolved` 기록 전까지 딱지가 남고 ship이 잔존 수를 표면화한다. 수급 route = `codex_gen|user_asset|client_asset|web_sample`(design_spec `source_route`, web_sample은 출처 URL 기록).
- **승인 전 LLM 평가**: stage9 후 평가 번들 → `deck_review.md` 수거(계약 검증 통과 필수 — 파일 존재≠평가) → 디자인 게이트의 판단 자료.
- **`ship` 파생물**: `--pptx --pptx-mode image`(승인 HTML의 슬라이드 사진 — 편집불가·확정본) / `native`(편집용) / `--cinematic`(피칭 변주 `deck.cinematic.html` — 텍스트 무생성, deck.json 원문만 선택).
- **테마 라벨**: **기본=`core`(중립 코어·무채 — go/render/stage9의 `--pack` 기본값, NORTHSTAR 결정 11·W20)** · 격리 하우스(`packs_excluded/` — 명시 시만 폴백 로드, 참조 금지): 공공홍보=`infomaster` · 컨설팅=`mckinsey` · 스킨: 오렌지=`pebble`/`cosmic_pebble`(가이드) · 강의=`lecture`+`lecture-dark`. 새 하우스 스타일 추가 = `add-skin --source <ref.pptx|pdf> --id <id>` (`SKIN_INTEGRATION.md`).
- **브랜드 크롬(W22)**: 스킨/design_brief의 `brand`(클라이언트·제안사 로고 — 실자산 필수·생성 금지)를 렌더러 `_frame`이 매 장 크롬으로 삽입. 디자인 적용(stage9/wireframe --apply)이 design_brief.skin+brand를 자동 승계.
