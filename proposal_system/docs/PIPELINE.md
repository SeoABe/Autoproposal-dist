# 실무용 5~8단계 파이프라인

## 왜 새 단계가 필요한가

기존 1~5단계는 제안서 초안을 빠르게 만든다. 하지만 결과물은 대체로 다음 한계를 가진다.

- 본문이 요약형이라 실제 제안서처럼 풍성하지 않다.
- 레이아웃 선택 이유가 기록되지 않아 피드백 루프가 약하다.
- 레퍼런스 디자인을 적용하면 원본 주제 이미지까지 따라가는 경향이 있다.
- 이미지 생성, 도형 활용, 비정형 디자인 팁이 체계적으로 반영되지 않는다.

그래서 6~8단계를 분리한다.

## 단계별 산출물

| 단계 | 입력 | 출력 | 사람 체크 |
|---|---|---|---|
| 5 구조 초안 | storyline.json | `_초안.pptx` | 검토요망 확인 |
| 6 내용 확장 | 분석카드, 전략브리프, 수주작 패턴 | `stage6_content_prompt.md`, 이후 `slide_content_draft.json` | 주장/근거/빈칸 확인 |
| 7 레이아웃 설계 | 내용 초안, 템플릿 카탈로그 | `stage7_layout_prompt.md`, 이후 `layout_plan.json` | 템플릿 선택 이유 확인 |
| 8 디자인화 | 레이아웃, 디자인 가이드, 팁 MD | `stage8_design_prompt.md`, 이후 `design_plan.json` | 레퍼런스 과적합 확인 |

## 운영 방식

1. `proposal_pipeline.py run5`로 기존 5단계 본체를 실행한다.
2. `proposal_pipeline.py build-bundles`로 6~8단계 AI 작업 번들을 만든다.
3. 사람이 6단계 결과를 확인한다.
4. 확인된 6단계 결과를 7단계 입력으로 넣는다.
5. 확인된 7단계 결과를 8단계 입력으로 넣는다.
6. 최종 디자인 계획을 PPTX/HTML 렌더러에 연결한다.

## 앞으로 붙일 자동화

- `slide_content_draft.json` 자동 반영 렌더러
- `layout_plan.json` 기반 PPTX 빌더
- `design_plan.json` 기반 HTML/PPTX 디자인 렌더러
- PowerPoint/브라우저 렌더 후 텍스트 넘침 검사
- `pj_pt` 익명화/ops 재생과 연결한 외부 디자인 루프

