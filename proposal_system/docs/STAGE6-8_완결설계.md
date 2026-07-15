# 6~8단계 완결 설계 (루프 닫기)

> 작성 2026-06-27 · 목적: PT_DESIGN에서 미완결로 남은 6~8단계의 **출력→ingest→다음단계→렌더** 왕복을 닫는 설계.
> 구현 전 **데이터 계약·인터페이스·갈림길**만 확정한다(작업원칙 #3). 본 문서 합의 후 구현 착수.

## 1. 현재 상태 (사실)

- `build_bundles`가 6·7·8 **프롬프트(.md)를 한 번에** 생성하고 멈춤.
- 단계 연결: **stage8만** `--layout-plan` 입력 훅 존재. stage6→stage7 연결 없음.
- **없는 것**: ① AI 출력(JSON) 검증·수용(ingest) ② stage6 출력의 stage7 반영 ③ 렌더러(PPTX/HTML) ④ 텍스트 넘침 QA ⑤ 익명화/ops 디자인 루프 연결.
- AI 출력 스키마는 프롬프트에 **이미 정의됨**(아래 §3). 즉 계약의 절반은 있고, 수용·렌더 쪽이 비었다.

## 2. 목표 데이터 흐름 (닫힌 루프)

```
stage5_drafts/*.pptx (구조 초안)
   │
[6] prompt ─→ (AI) ─→ slide_content_draft.json ─[ingest:검증]→ ★사람 확인(review_needed)
   │                                                          │
[7] prompt(=storyline + 6출력) ─→ (AI) ─→ layout_plan.json ─[ingest]→ ★사람 확인(missing_inputs)
   │                                                          │
[8] prompt(=7출력) ─→ (AI) ─→ design_plan.json ─[ingest]→ ★사람 확인(anti_patterns)
   │
[render] layout_plan → PPTX(builders.py) · design_plan → HTML 미리보기 · content → PPTX 반영
   │
[QA] 텍스트 넘침 검사 → overflow_report.md
   │
[보안] 외부 작업물 → anonymize_pptx/op_replay 재생(변주 B/D)
```

## 3. 데이터 계약 (config/schemas/ 로 고정 — 신규)

각 단계 AI 출력의 JSON Schema를 파일로 고정해 ingest가 검증한다(프롬프트 스키마에서 도출).

| 단계 | 정본 파일명(run 내) | 스키마 | 핵심 필드(검증 대상) |
|---|---|---|---|
| 6 내용 | `stage6_content/slide_content_draft.json` | `schemas/stage6.schema.json` | `slides[].slide_id` 연속성, `evidence[].confidence∈{high,medium,low}`, `review_needed` |
| 7 레이아웃 | `stage7_layout/layout_plan.json` | `schemas/stage7.schema.json` | `selected_template_id ∈ 카탈로그 id`, `content_density∈{low,medium,high}`, `missing_inputs` |
| 8 디자인 | `stage8_design/design_plan.json` | `schemas/stage8.schema.json` | `image_prompt.needed:bool`, `slide_id`로 7과 1:1 |

> 계약 불변식: **세 단계의 `slide_id` 집합이 일치**해야 한다(슬라이드 누락/추가 감지). ingest가 교차검증.

## 4. 인터페이스 설계 (CLI 신규 명령)

기존: `status` · `run5` · `build-bundles` · `copy-demo-assets`. 아래를 추가.

| 명령 | 입력 | 동작 | 출력 |
|---|---|---|---|
| `ingest --stage {6,7,8} --file X.json --run R` | AI가 돌려준 JSON | 스키마 검증 + slide_id 교차검증 + 정본 파일명으로 run에 저장 | 정본 JSON + `ingest_report.md`(review_needed/missing 합계) |
| `build-bundles --stage 7 --content-draft …` | 6 정본 | **stage7 프롬프트에 6 출력 임베드**(현재 빠진 연결) | stage7_prompt.md |
| `build-bundles --stage 8 --layout-plan …` | 7 정본 | (훅 존재) 8 프롬프트에 7 임베드 | stage8_prompt.md |
| `render --from layout --run R` | layout_plan.json | 템플릿 id→`vendor/pj_pt/builders.py` 빌더 호출 | `render/layout_<id>.pptx` |
| `render --from design --run R` | design_plan.json | HTML 미리보기 생성(빠른 검토) | `render/design_preview.html` |
| `render --from content --run R` | content_draft + stage5 | 본문을 PPTX에 반영 | `render/content_applied.pptx` |
| `qa-overflow --pptx X` | 렌더 PPTX | 도형 텍스트 넘침 검사 | `render/overflow_report.md` |

> **게이트 원칙**: `ingest`가 매 단계 끝에서 `review_needed`·`missing_inputs`·`open_questions`를 콘솔에 요약 → 사람 Go 후 다음 `build-bundles`. (마스터플랜 "사람 체크포인트 2회"의 6~8 확장판)

## 5. 갈림길 (결정 필요) — 추천안 포함

| # | 갈림길 | 옵션 | 추천 |
|---|---|---|---|
| A | 단계 연결 방식 | A1 일괄 3번들(현재) / **A2 게이트형 순차**(6확인→7번들…) | **A2** — 설계의 "단계별 사람 확인"과 일치 |
| B | AI 호출 위치 | **B1 파일 드롭(수동/세션 내)** / B2 API 자동 호출 | **B1 먼저** — ingest는 파일만 받게(B2는 나중에 같은 ingest 재사용). 계획.md M2 ⏳ 해소 |
| C | 렌더 타깃 | C1 PPTX만 / C2 HTML만 / **C3 레이아웃→PPTX + 디자인→HTML 미리보기** | **C3** — PPTX는 builders.py 재사용, HTML은 빠른 디자인 검토(기존 strategy_deck_html.html 자산) |
| D | 6단계 반영 방식 | D1 stage5 PPTX 직접 수정 / **D2 content+storyline로 새 PPTX 생성** | **D2** — stage5는 구조 전용 유지, 드리프트 방지 |
| E | 템플릿↔빌더 매핑 | 카탈로그 15개 id ↔ builders.py 빌더 | **매핑표 1개 + 미지원 id는 fallback 레이아웃 + 검토요망** (과설계 금지) |

## 6. 구현 마일스톤 (합의 후)

- **N1 계약**: `config/schemas/stage{6,7,8}.schema.json` + `ingest` 명령(검증·교차검증·리포트). → AI 출력을 받을 수 있게 됨.
- **N2 연결**: `bundle_stage7`에 `--content-draft` 추가(6→7 연결 폐색).
- **N3 렌더**: `render --from layout`(builders.py) → `qa-overflow`. → 처음으로 자동 PPTX 산출.
- **N4 디자인**: `render --from design`(HTML) + 익명화/ops 훅.

## 7. 리스크

- 템플릿 id ↔ builders.py 빌더 **커버리지 불일치**(15개 중 미구현 빌더) → N3에서 매핑표로 먼저 확인, fallback.
- AI 출력 스키마 위반(필드 누락) → ingest가 거르고 검토요망. "못 받으면 비운다" 원칙.
- slide_id 불일치(단계마다 슬라이드 수 달라짐) → 교차검증으로 조기 차단.
