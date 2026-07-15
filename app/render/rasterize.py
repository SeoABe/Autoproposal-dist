# -*- coding: utf-8 -*-
"""HTML→PNG 래스터라이저 (Phase 2, C 모드용) — 선택 의존성.

§8.2 결정: PPTX는 A(네이티브) 기본 + C(HTML→이미지)를 옵션/폴백으로. C 모드는
슬라이드 HTML 조각을 PNG로 구워 `pptx_primitives.add_picture`로 임베드한다.

브라우저 엔진(playwright/chromium)이 필요하므로 **선택 의존성**으로 둔다:
- 미설치 시 `available()` → False. dispatch가 native로 폴백(경고 기록, 무음 실패 금지).
- 설치 시(`pip install playwright && playwright install chromium`) 활성화.

의존성 추가는 사용자 결정 사항(네이티브 A는 의존성 0). 이 모듈은 그 결정 전까지
inert하게 존재하며, 결정되면 여기 `html_to_png`만 채우면 배선이 닫힌다.
"""
from __future__ import annotations

from pathlib import Path


def available() -> bool:
    """HTML→PNG 래스터라이저 사용 가능 여부(playwright 설치 + chromium)."""
    try:
        import playwright  # noqa: F401
        return True
    except Exception:
        return False


def html_to_png(html: str, out_png: str | Path, *, width_px: int = 1280,
                height_px: int = 720) -> Path:
    """HTML 문자열 → PNG 파일. playwright(chromium) 사용. 미설치 시 RuntimeError.

    C 모드가 슬라이드 조각 HTML을 렌더할 때 호출. 호출 전 `available()`로 가드할 것.
    """
    if not available():
        raise RuntimeError(
            "html_to_png requires playwright. Install: "
            "pip install playwright && playwright install chromium"
        )
    from playwright.sync_api import sync_playwright

    out = Path(out_png)
    out.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": width_px, "height": height_px})
        page.set_content(html, wait_until="networkidle")
        page.screenshot(path=str(out), clip={"x": 0, "y": 0, "width": width_px, "height": height_px})
        browser.close()
    return out


def html_to_slide_pngs(html_path: str | Path, out_dir: str | Path, *,
                        selector: str = "section.slide",
                        width_px: int = 1280, height_px: int = 720) -> list[Path]:
    """승인된 병합 HTML(`deck.html`/`manual_layer.html`) → 슬라이드 요소별 PNG.

    W4(S6-2 본체): "HTML을 진실로 삼고 PPTX는 그 사진"의 카메라. `add_specs`처럼
    deck.json에서 HTML을 다시 만들지 않는다 — 디스크의 승인된 HTML 파일을 그대로
    열어(`file://`, 상대경로 자산·override CSS 보존) 슬라이드 경계(요소 캡처)로 분할한다.
    슬라이드는 `.slide { width:100vw; height:100vh }`(vw/vh)라 뷰포트 크기가 곧 출력 해상도다.
    """
    if not available():
        raise RuntimeError(
            "html_to_slide_pngs requires playwright. Install: "
            "pip install playwright && playwright install chromium"
        )
    from playwright.sync_api import sync_playwright

    src = Path(html_path).resolve()
    if not src.exists():
        raise FileNotFoundError(str(src))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    paths: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": width_px, "height": height_px})
        page.goto(src.as_uri())
        page.wait_for_load_state("networkidle")
        locator = page.locator(selector)
        count = locator.count()
        if count == 0:
            browser.close()
            raise RuntimeError(f"슬라이드 셀렉터({selector!r})가 {src}에서 0건 매치 — 병합 HTML이 맞는지 확인")
        for i in range(count):
            png = out / f"slide-{i + 1:02d}.png"
            locator.nth(i).screenshot(path=str(png))
            paths.append(png)
        browser.close()
    return paths
