# 강의안 팩 — 템플릿 선택 규칙

## 적용 범위

`packs/lecture`는 제안자동화 강의안 덱(`D:\lecture\projects\제안자동화\decks\venue-강의안\storyline.json`) 전용 최소 카탈로그다(런북 §4 Phase1). 제안서 승리패턴이 아니라 **강의 전달 구조**(도입 → 시연 → 원리 → 안전장치 → 마무리)를 기준으로 템플릿을 골랐다. infomaster/mckinsey처럼 배점 대응 목적이 아니므로 `required_fields`는 전부 비웠다 — 강의 슬라이드는 `message`/`bullets`만으로 충분히 렌더되고, 없는 필드를 채우려다 지어내는 위험을 피한다.

## 템플릿 선택 규칙

| 템플릿 | 선택 조건 | 피할 조건 |
|---|---|---|
| `lecture_cover` | 표지 — 타이틀·대상·시간을 크게 | 본문 슬라이드 |
| `m0_intro` | 개념 설명 — 메시지 한 줄 + 불릿 3~4개(도입/지도/원리/진단) | 병렬 대비가 핵심인 경우 |
| `m0_cards` | 병렬 항목 2~4개를 카드로 대비(계산/판단/책임 등) | 항목이 1개뿐이거나 순서 중심 |
| `m1_generality` | 적용 범위·경계를 정직하게 설명 | — |
| `m2_pipeline` | 관문 시연 — 라이브 데모 + 스크린샷 폴백(evidence 슬롯) | — |
| `m3_gen_review` | 생성·검토 관문 시연 | — |
| `m4_asset` | 구조(3층 스택 등)를 카드로 | — |
| `m5_safety` | 여러 안전장치를 그리드로 회수 | — |
| `lecture_closing` | 마지막 장 — 요약 + 다음 안내 | — |

## 선택 절차

1. 슬라이드의 `section`(M0~M5, 마무리)을 보고 위 표에서 역할이 맞는 템플릿 하나를 고른다.
2. `storyline.json`의 각 슬라이드에 `template_id`를 명시한다(`app/adapt_storyline.py`의 `_existing_template_id`가 명시값을 우선하므로 휴리스틱 추론을 거치지 않는다).
3. 이미지가 필요한 관문 시연 슬라이드(M2·M3)는 템플릿과 별개로 `image_overrides.json`의 `image_slots`(role=evidence)로 스크린샷을 붙인다 — 템플릿 축과 이미지 축은 서로 무관하다(`_인계-튜토리얼강의.md` "🔧 배선 설계" 참조).
4. `required_fields`가 전부 비어 있으므로 `fields` 딕셔너리를 따로 채우지 않아도 된다. 나중에 정말 정량 데이터(차트 등)가 필요해지면 그때 개별 템플릿에 `required_fields`를 추가한다.
