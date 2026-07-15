# -*- coding: utf-8 -*-
"""McKinsey 노하우 팩 레이아웃 플러그인 (총 40종 완비).

계약 = plan.md "★ 레이아웃 플러그인 계약".
- 생산: Gemini, 검증: Claude
- 외부 의존 0, HTML 이스케이프 적용, CSS 변수 사용.
- 모든 하드코딩 색상 배제, tokens.json 연동 CSS 변수(--c-*) 사용.
"""
from __future__ import annotations

import html
import re
from typing import Any

def _esc(x: Any) -> str:
    return html.escape(str(x if x is not None else ""))

def _head(slide: dict) -> str:
    eye = _esc(slide.get("role", ""))
    title = _esc(slide.get("title", ""))
    msg = _esc(slide.get("key_message", ""))
    return (f'<div class="slide__eyebrow">{eye}</div>'
            f'<h2 class="slide__title">{title}</h2>'
            + (f'<div class="slide__msg">{msg}</div>' if msg else ""))

def _body_fallback(slide: dict) -> str:
    body = slide.get("body") or []
    items = "".join(f"<li>{_esc(b)}</li>" for b in (body if isinstance(body, list) else [body]))
    return f'<div class="slide__body"><ul>{items}</ul></div>' if items else ""


# --- 1. dark_navy_summary (임팩트 한줄) --------------------------------------

def r_dark_navy_summary(slide: dict, f: dict) -> str:
    body_str = f.get("body", "")
    if not body_str and slide.get("body"):
        body = slide.get("body")
        body_str = body[0] if isinstance(body, list) and body else str(body)
    if not body_str:
        body_str = slide.get("key_message", "")
        
    body_esc = _esc(body_str)
    
    # [Label]: Bold 처리
    match = re.match(r'^\[(.*?)\]:\s*(.*)', body_esc)
    if match:
        label, content = match.groups()
        body_html = f'<strong>[{label}]:</strong> {content}'
    else:
        body_html = body_esc
        
    eyebrow = _esc(f.get("eyebrow") or slide.get("role") or "")
    corner_text = _esc(f.get("corner_text", "McKinsey & Company"))
    
    return f"""
    <div class="mck-dark-navy-container">
        <div class="mck-dark-navy-eyebrow">{eyebrow}</div>
        <div class="mck-dark-navy-body">{body_html}</div>
        <div class="mck-dark-navy-corner">{corner_text}</div>
    </div>
    """


# --- 2. kpi_dashboard (KPI 타일) -------------------------------------------

def r_kpi_dashboard(slide: dict, f: dict) -> str:
    kpis = f.get("kpis")
    if not kpis or not isinstance(kpis, list):
        return _head(slide) + _body_fallback(slide)
        
    tiles = []
    for item in kpis:
        label = _esc(item.get("label", ""))
        value = _esc(item.get("value", ""))
        delta = item.get("delta", "")
        delta_dir = item.get("delta_dir", "flat")
        context = _esc(item.get("context", ""))
        
        delta_html = ""
        if delta:
            delta_esc = _esc(delta)
            if delta_dir == "up":
                delta_html = f'<span class="kpi-delta up">▲ {delta_esc}</span>'
            elif delta_dir == "down":
                delta_html = f'<span class="kpi-delta down">▼ {delta_esc}</span>'
            else:
                delta_html = f'<span class="kpi-delta flat">▬ {delta_esc}</span>'
                
        context_html = f'<div class="kpi-context">{context}</div>' if context else ""
        
        tiles.append(f"""
        <div class="kpi-tile">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-footer">
                {delta_html}
                {context_html}
            </div>
        </div>
        """)
        
    tiles_html = "".join(tiles)
    return _head(slide) + f'<div class="kpi-grid">{tiles_html}</div>'


# --- 3. comparison_table (Harvey-ball 비교) ---------------------------------

def r_comparison_table(slide: dict, f: dict) -> str:
    options = f.get("options")
    criteria = f.get("criteria")
    if not options or not criteria or not isinstance(options, list) or not isinstance(criteria, list):
        return _head(slide) + _body_fallback(slide)
        
    try:
        rec_idx = int(f.get("recommended_index")) if f.get("recommended_index") is not None else None
    except (ValueError, TypeError):
        rec_idx = None
        
    def get_harvey_ball(score: Any) -> str:
        if isinstance(score, str):
            s_lower = score.lower()
            if s_lower == "high":
                val = 4
            elif s_lower in ("med", "medium"):
                val = 2
            elif s_lower == "low":
                val = 1
            else:
                val = 0
        else:
            try:
                val = int(score)
            except Exception:
                val = 0
                
        if val >= 4:
            return '<svg class="harvey-ball" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" fill="var(--primary)" stroke="var(--primary)" stroke-width="2"/></svg>'
        elif val == 3:
            return '<svg class="harvey-ball" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" fill="none" stroke="var(--primary)" stroke-width="2"/><path d="M12,2 A10,10 0 1,1 2,12 L12,12 Z" fill="var(--primary)"/></svg>'
        elif val == 2:
            return '<svg class="harvey-ball" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" fill="none" stroke="var(--primary)" stroke-width="2"/><path d="M12,2 A10,10 0 0,1 12,22 Z" fill="var(--primary)"/></svg>'
        elif val == 1:
            return '<svg class="harvey-ball" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" fill="none" stroke="var(--primary)" stroke-width="2"/><path d="M12,2 A10,10 0 0,1 22,12 L12,12 Z" fill="var(--primary)"/></svg>'
        else:
            return '<svg class="harvey-ball" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" fill="none" stroke="var(--primary)" stroke-width="2"/></svg>'

    header_cols = []
    for idx, opt in enumerate(options):
        opt_esc = _esc(opt)
        is_rec = rec_idx is not None and rec_idx == idx
        rec_class = " recommended" if is_rec else ""
        rec_tag = '<div class="rec-badge">★ Recommended</div>' if is_rec else ""
        header_cols.append(f'<th class="comp-col{rec_class}">{rec_tag}{opt_esc}</th>')
        
    rows = []
    for crit in criteria:
        if not isinstance(crit, dict):
            continue
        crit_name = _esc(crit.get("name", ""))
        scores = crit.get("scores", [])
        notes = crit.get("notes", [])
        
        cols = [f'<td class="comp-crit">{crit_name}</td>']
        for idx, opt in enumerate(options):
            score = scores[idx] if idx < len(scores) else 0
            ball_html = get_harvey_ball(score)
            is_rec = rec_idx is not None and rec_idx == idx
            rec_class = " recommended" if is_rec else ""
            
            note_html = ""
            if notes and idx < len(notes) and notes[idx]:
                note_html = f'<div class="comp-note">{_esc(notes[idx])}</div>'
                
            cols.append(f'<td class="comp-val{rec_class}">{ball_html}{note_html}</td>')
            
        rows.append(f'<tr>{"".join(cols)}</tr>')
        
    table_html = f"""
    <table class="comp-table">
        <thead>
            <tr>
                <th class="comp-crit-header">Criteria</th>
                {"".join(header_cols)}
            </tr>
        </thead>
        <tbody>
            {"".join(rows)}
        </tbody>
    </table>
    """
    return _head(slide) + f'<div class="comp-container">{table_html}</div>'


# --- 4. process_flow_horizontal (가로 프로세스) -----------------------------

def r_process_flow_horizontal(slide: dict, f: dict) -> str:
    steps = f.get("steps")
    if not steps or not isinstance(steps, list):
        return _head(slide) + _body_fallback(slide)
        
    step_items = []
    for idx, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            continue
        name = _esc(step.get("name", ""))
        desc = _esc(step.get("description", ""))
        
        bg_color = "var(--primary)" if idx % 2 != 0 else "var(--accent)"
        
        step_items.append(f"""
        <div class="flow-step">
            <div class="flow-chevron" style="background: {bg_color}">
                <span class="flow-num">{idx:02d}</span>
                <span class="flow-name">{name}</span>
            </div>
            <div class="flow-desc">{desc}</div>
        </div>
        """)
        
    return _head(slide) + f'<div class="flow-container">{"".join(step_items)}</div>'


# --- 5. funnel (퍼널) ------------------------------------------------------

def r_funnel(slide: dict, f: dict) -> str:
    stages = f.get("stages")
    if not stages or not isinstance(stages, list):
        return _head(slide) + _body_fallback(slide)
        
    n_stages = len(stages)
    stage_items = []
    for idx, stage in enumerate(stages):
        if not isinstance(stage, dict):
            continue
        name = _esc(stage.get("name", ""))
        val = _esc(stage.get("value", ""))
        desc = _esc(stage.get("description", ""))
        
        width_pct = 100 - (idx * (45 / max(1, n_stages - 1))) if n_stages > 1 else 100
        
        color_mix_pct = int((idx / max(1, n_stages - 1)) * 100) if n_stages > 1 else 0
        bg_style = f"background: color-mix(in srgb, var(--accent) {color_mix_pct}%, var(--primary));"
        
        val_html = f'<span class="funnel-val">{val}</span>' if val else ""
        desc_html = f'<div class="funnel-desc">{desc}</div>' if desc else ""
        
        stage_items.append(f"""
        <div class="funnel-row">
            <div class="funnel-bar-wrapper" style="width: {width_pct}%;">
                <div class="funnel-bar" style="{bg_style}">
                    <span class="funnel-name">{name}</span>
                    {val_html}
                </div>
            </div>
            <div class="funnel-info">
                {desc_html}
            </div>
        </div>
        """)
        
    return _head(slide) + f'<div class="funnel-container">{"".join(stage_items)}</div>'


# --- 6. column_comparison (막대 비교) ---------------------------------------

def r_column_comparison(slide: dict, f: dict) -> str:
    categories = f.get("categories")
    values = f.get("values")
    if not categories or not values or not isinstance(categories, list) or not isinstance(values, list) or len(categories) != len(values):
        return _head(slide) + _body_fallback(slide)
        
    try:
        focus_idx = int(f.get("focus_index")) if f.get("focus_index") is not None else None
    except (ValueError, TypeError):
        focus_idx = None
        
    takeaways = f.get("takeaways", [])
    
    num_values = []
    for v in values:
        try:
            num_values.append(float(v))
        except (ValueError, TypeError):
            num_values.append(0.0)
            
    max_val = max(num_values) if num_values else 1.0
    
    bar_items = []
    for idx, (cat, raw_val, num_val) in enumerate(zip(categories, values, num_values)):
        cat_esc = _esc(cat)
        val_esc = _esc(raw_val)
        
        height_pct = int((num_val / max_val) * 100) if max_val > 0 else 0
        
        is_focus = focus_idx is not None and focus_idx == idx
        bar_class = "bar-fill focus" if is_focus else "bar-fill"
        val_class = "bar-val focus" if is_focus else "bar-val"
        
        bar_items.append(f"""
        <div class="mck-bar">
            <div class="{val_class}">{val_esc}</div>
            <div class="mck-bar-wrapper">
                <div class="{bar_class}" style="height: {height_pct}%;"></div>
            </div>
            <div class="bar-label">{cat_esc}</div>
        </div>
        """)
        
    chart_html = f'<div class="mck-chart">{"".join(bar_items)}</div>'
    
    if takeaways and isinstance(takeaways, list):
        takeaway_items = "".join(f"<li>{_esc(t)}</li>" for t in takeaways)
        right_html = f'<div class="mck-takeaways"><ul>{takeaway_items}</ul></div>'
        layout_html = f'<div class="mck-col-layout">{chart_html}{right_html}</div>'
    else:
        layout_html = f'<div class="mck-col-layout single">{chart_html}</div>'
        
    return _head(slide) + layout_html


# --- 7. executive_summary_takeaways (takeaways + bullets) -----------------

def r_executive_summary_takeaways(slide: dict, f: dict) -> str:
    sections = f.get("sections")
    if not sections or not isinstance(sections, list):
        return _head(slide) + _body_fallback(slide)
        
    section_htmls = []
    for sec in sections:
        if not isinstance(sec, dict):
            continue
        takeaway = _esc(sec.get("takeaway", ""))
        bullets = sec.get("bullets", [])
        
        bullets_html = "".join(f"<li>{_esc(b)}</li>" for b in bullets) if bullets else ""
        
        section_htmls.append(f"""
        <div class="summary-section">
            <h4 class="summary-takeaway">{takeaway}</h4>
            <ul class="summary-bullets">{bullets_html}</ul>
        </div>
        """)
        
    conclusion = f.get("final_conclusion")
    conclusion_html = f'<div class="summary-conclusion"><strong>Conclusion:</strong> {_esc(conclusion)}</div>' if conclusion else ""
    
    return _head(slide) + f"""
    <div class="summary-takeaways-container">
        <div class="summary-sections-grid">
            {"".join(section_htmls)}
        </div>
        {conclusion_html}
    </div>
    """


# --- 8. assessment_table (신호등 상태 테이블) ---------------------------------

def r_assessment_table(slide: dict, f: dict) -> str:
    categories = f.get("categories")
    if not categories or not isinstance(categories, list):
        return _head(slide) + _body_fallback(slide)
        
    cols = f.get("columns") or ("KPI", "Target", "Actual", "Status")
    col_headers = "".join(f"<th>{_esc(c)}</th>" for c in cols)
    
    table_rows = []
    for cat in categories:
        if not isinstance(cat, dict):
            continue
        cat_name = _esc(cat.get("name", ""))
        rows = cat.get("rows", [])
        
        table_rows.append(f'<tr class="assess-cat-row"><td colspan="{len(cols)}">{cat_name}</td></tr>')
        
        for row in rows:
            if not isinstance(row, dict):
                continue
            kpi = _esc(row.get("kpi", ""))
            target = _esc(row.get("target", ""))
            actual = _esc(row.get("actual", ""))
            status_label = _esc(row.get("status_label", ""))
            status = row.get("status", "flat")
            
            status_class = f"status-{status}"
            status_badge = f'<span class="status-badge {status_class}">{status_label}</span>' if status_label else ""
            
            table_rows.append(f"""
            <tr class="assess-data-row">
                <td class="assess-kpi">{kpi}</td>
                <td>{target}</td>
                <td>{actual}</td>
                <td>{status_badge}</td>
            </tr>
            """)
            
    return _head(slide) + f"""
    <div class="assess-container">
        <table class="assess-table">
            <thead>
                <tr>
                    {col_headers}
                </tr>
            </thead>
            <tbody>
                {"".join(table_rows)}
            </tbody>
        </table>
    </div>
    """


# --- 9. growth_share (BCG 매트릭스) -----------------------------------------

def r_growth_share(slide: dict, f: dict) -> str:
    bus = f.get("bus")
    if not bus or not isinstance(bus, list):
        return _head(slide) + _body_fallback(slide)
        
    try:
        x_max = float(f.get("x_max", 100.0))
    except (ValueError, TypeError):
        x_max = 100.0
        
    try:
        y_max = float(f.get("y_max", 50.0))
    except (ValueError, TypeError):
        y_max = 50.0
        
    bubbles = []
    for idx, bu in enumerate(bus):
        if not isinstance(bu, dict):
            continue
        name = _esc(bu.get("name", ""))
        
        try:
            x_val = float(bu.get("x", 0.0))
        except (ValueError, TypeError):
            x_val = 0.0
            
        try:
            y_val = float(bu.get("y", 0.0))
        except (ValueError, TypeError):
            y_val = 0.0
            
        try:
            size = float(bu.get("size", 1.0))
        except (ValueError, TypeError):
            size = 1.0
            
        left_pct = min(100.0, max(0.0, (x_val / x_max) * 100.0))
        top_pct = min(100.0, max(0.0, (1.0 - (y_val / y_max)) * 100.0))
        
        diam = min(90, max(24, int(24 + size * 8)))
        color_class = f"bcg-bubble-col-{idx % 4}"
        
        bubbles.append(f"""
        <div class="bcg-bubble {color_class}" style="left: {left_pct}%; top: {top_pct}%; width: {diam}px; height: {diam}px; margin-left: -{diam//2}px; margin-top: -{diam//2}px;">
            <span class="bcg-bubble-name">{name}</span>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="bcg-container">
        <div class="bcg-chart-area">
            <div class="bcg-quadrant q-top-left"><span class="bcg-quad-title">Question Marks</span></div>
            <div class="bcg-quadrant q-top-right"><span class="bcg-quad-title">Stars</span></div>
            <div class="bcg-quadrant q-bottom-left"><span class="bcg-quad-title">Dogs</span></div>
            <div class="bcg-quadrant q-bottom-right"><span class="bcg-quad-title">Cash Cows</span></div>
            
            <div class="bcg-line-h"></div>
            <div class="bcg-line-v"></div>
            
            {"".join(bubbles)}
        </div>
        <div class="bcg-axes-labels">
            <div class="bcg-axis-y">Market Growth Rate (%)</div>
            <div class="bcg-axis-x">Relative Market Share (%)</div>
        </div>
    </div>
    """


# --- 10. prioritization_matrix (3x3 매트릭스) --------------------------------

def r_prioritization_matrix(slide: dict, f: dict) -> str:
    items = f.get("items")
    if not items or not isinstance(items, list):
        return _head(slide) + _body_fallback(slide)
        
    cells = {(y, x): [] for y in range(3) for x in range(3)}
    for it in items:
        if not isinstance(it, dict):
            continue
        name = _esc(it.get("name", ""))
        try:
            x = int(it.get("x_band", 0))
            y = int(it.get("y_band", 0))
        except (ValueError, TypeError):
            x, y = 0, 0
            
        status = it.get("status", "flat")
        status_class = f"pri-status-{status}"
        
        cells[(y, x)].append(f'<span class="pri-chip {status_class}">{name}</span>')
        
    grid_html = []
    for y in range(3):
        for x in range(3):
            chips = "".join(cells[(y, x)])
            is_top_right = (y == 0 and x == 2)
            cell_class = "pri-cell hot-cell" if is_top_right else "pri-cell"
            grid_html.append(f'<div class="{cell_class}">{chips}</div>')
            
    return _head(slide) + f"""
    <div class="pri-matrix-container">
        <div class="pri-label-y">Time to Impact (Short → Long)</div>
        <div class="pri-grid-wrapper">
            <div class="pri-grid">
                {"".join(grid_html)}
            </div>
            <div class="pri-labels-x">
                <span>Low Impact</span>
                <span>Medium Impact</span>
                <span>High Impact</span>
            </div>
        </div>
    </div>
    """


# --- 11. issue_tree (이슈 트리) ---------------------------------------------

def r_issue_tree(slide: dict, f: dict) -> str:
    root = _esc(f.get("root", ""))
    main_drivers = f.get("main_drivers")
    if not main_drivers or not isinstance(main_drivers, list):
        return _head(slide) + _body_fallback(slide)
        
    branches = []
    for main in main_drivers:
        if not isinstance(main, dict):
            continue
        main_label = _esc(main.get("label", ""))
        secondaries = main.get("secondaries", [])
        
        sec_htmls = []
        for sec in secondaries:
            if not isinstance(sec, dict):
                continue
            sec_label = _esc(sec.get("label", ""))
            underlyings = sec.get("underlying", [])
            
            under_htmls = "".join(f'<div class="tree-under-node">{_esc(u)}</div>' for u in underlyings) if underlyings else ""
            
            sec_htmls.append(f"""
            <div class="tree-sec-branch">
                <div class="tree-sec-node">{sec_label}</div>
                <div class="tree-underlyings">{under_htmls}</div>
            </div>
            """)
            
        branches.append(f"""
        <div class="tree-main-branch">
            <div class="tree-main-node">{main_label}</div>
            <div class="tree-secondaries">
                {"".join(sec_htmls)}
            </div>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="tree-container">
        <div class="tree-root-wrapper">
            <div class="tree-root-node">{root}</div>
        </div>
        <div class="tree-branches-wrapper">
            {"".join(branches)}
        </div>
    </div>
    """


# --- 12. gantt_timeline (간트 차트) -----------------------------------------

def r_gantt_timeline(slide: dict, f: dict) -> str:
    weeks = f.get("weeks")
    workstreams = f.get("workstreams")
    if not weeks or not workstreams or not isinstance(weeks, list) or not isinstance(workstreams, list):
        return _head(slide) + _body_fallback(slide)
        
    milestones = f.get("milestones") or []
    w_map = {w: idx + 2 for idx, w in enumerate(weeks)}
    n_cols = len(weeks)
    
    headers = ['<div class="gantt-hdr">Workstream</div>']
    for w in weeks:
        headers.append(f'<div class="gantt-hdr">W{w}</div>')
        
    milestones_html = []
    if milestones:
        mile_cols = [""] * n_cols
        for ms in milestones:
            if not isinstance(ms, dict):
                continue
            w = ms.get("week")
            lbl = _esc(ms.get("label", ""))
            if w in w_map:
                col_idx = w_map[w] - 2
                mile_cols[col_idx] = f'<div class="gantt-milestone">◆ {lbl}</div>'
        
        milestones_html.append('<div class="gantt-cell-name font-small">Milestones</div>')
        for mc in mile_cols:
            milestones_html.append(f'<div class="gantt-cell-mile">{mc}</div>')
            
    rows = []
    for ws in workstreams:
        if not isinstance(ws, dict):
            continue
        name = _esc(ws.get("name", ""))
        s_w = ws.get("start_week")
        e_w = ws.get("end_week")
        color = ws.get("color", "blue_dark")
        
        color_class = f"gantt-bar-{color}"
        
        start_col = w_map.get(s_w, 2)
        end_col = w_map.get(e_w, 2) + 1
        
        if start_col > n_cols + 1: start_col = n_cols + 1
        if end_col > n_cols + 2: end_col = n_cols + 2
        if start_col >= end_col: end_col = start_col + 1
        
        rows.append(f"""
        <div class="gantt-cell-name">{name}</div>
        <div class="gantt-bar-row" style="grid-column: 2 / span {n_cols};">
            <div class="gantt-row-grid" style="grid-template-columns: repeat({n_cols}, 1fr);">
                {"".join('<div class="gantt-grid-line"></div>' for _ in range(n_cols))}
            </div>
            <div class="gantt-bar {color_class}" style="grid-column-start: {start_col - 1}; grid-column-end: {end_col - 1};"></div>
        </div>
        """)
        
    grid_style = f"grid-template-columns: 200px repeat({n_cols}, 1fr);"
    
    return _head(slide) + f"""
    <div class="gantt-container">
        <div class="gantt-grid" style="{grid_style}">
            {"".join(headers)}
            {"".join(milestones_html)}
            {"".join(rows)}
        </div>
    </div>
    """


# --- 13. executive_summary_paragraph (에세이형 요약) -----------------------

def r_executive_summary_paragraph(slide: dict, f: dict) -> str:
    paragraphs = f.get("paragraphs")
    if not paragraphs or not isinstance(paragraphs, list):
        return _head(slide) + _body_fallback(slide)
    sub = f.get("subtitle", "")
    sub_html = f'<div class="sum-para-subtitle">{_esc(sub)}</div>' if sub else ""
    paras = "".join(f'<p class="sum-para-text">{_esc(p)}</p>' for p in paragraphs)
    return _head(slide) + f"""
    <div class="sum-para-container">
        {sub_html}
        <div class="sum-para-content">
            {paras}
        </div>
    </div>
    """


# --- 14. bubble_chart (버블 차트 - 풀 캔버스) ---------------------------------

def r_bubble_chart(slide: dict, f: dict) -> str:
    bubbles = f.get("bubbles")
    if not bubbles or not isinstance(bubbles, list):
        return _head(slide) + _body_fallback(slide)
    
    x_vals = [float(b.get("x", 0)) for b in bubbles]
    y_vals = [float(b.get("y", 0)) for b in bubbles]
    x_max = float(f.get("x_max") or (max(x_vals) * 1.1 if x_vals else 100))
    y_max = float(f.get("y_max") or (max(y_vals) * 1.1 if y_vals else 100))
    if x_max <= 0: x_max = 100
    if y_max <= 0: y_max = 100
    
    x_label = _esc(f.get("x_label", ""))
    y_label = _esc(f.get("y_label", ""))
    
    w, h = 600, 320
    pad_l, pad_r, pad_t, pad_b = 60, 30, 20, 45
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    
    grid_html = []
    for i in range(1, 4):
        gx = pad_l + plot_w * i / 4
        gy = pad_t + plot_h * i / 4
        grid_html.append(f'<line x1="{gx}" y1="{pad_t}" x2="{gx}" y2="{pad_t+plot_h}" stroke="var(--c-grid-gray)" stroke-dasharray="2,2" stroke-width="1" />')
        grid_html.append(f'<line x1="{pad_l}" y1="{gy}" x2="{pad_l+plot_w}" y2="{gy}" stroke="var(--c-grid-gray)" stroke-dasharray="2,2" stroke-width="1" />')
        
    diag_html = ""
    if f.get("diagonal", True):
        diag_html = f'<line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{pad_l+plot_w}" y2="{pad_t}" stroke="var(--c-rule-gray, #999)" stroke-dasharray="4,4" stroke-width="1" />'
        
    bubble_svg = []
    color_map = {
        "blue_light": "var(--c-light-blue)",
        "blue_dark": "var(--c-mid-blue)",
        "blue_royal": "var(--primary)",
        "navy": "var(--c-dark-navy)"
    }
    
    for b in bubbles:
        bx = float(b.get("x", 0))
        by = float(b.get("y", 0))
        bs = float(b.get("size", 1))
        bg = b.get("group", "blue_dark")
        color = color_map.get(bg, "var(--primary)")
        label = _esc(b.get("label", ""))
        
        px = pad_l + (bx / x_max) * plot_w
        py = pad_t + plot_h - (by / y_max) * plot_h
        px = max(pad_l, min(pad_l + plot_w, px))
        py = max(pad_t, min(pad_t + plot_h, py))
        r = max(5, min(30, bs * 6))
        
        pos = b.get("label_pos", "right")
        tx, ty, anchor = px + r + 5, py + 4, "start"
        if pos == "left":
            tx, anchor = px - r - 5, "end"
        elif pos == "top":
            tx, ty, anchor = px, py - r - 6, "middle"
        elif pos == "bottom":
            tx, ty, anchor = px, py + r + 12, "middle"
            
        bubble_svg.append(f"""
        <circle cx="{px}" cy="{py}" r="{r}" fill="{color}" fill-opacity="0.75" stroke="var(--c-white, #fff)" stroke-width="1.5" />
        <text x="{tx}" y="{ty}" font-family="Arial" font-size="10" font-weight="700" fill="var(--c-text-dark)" text-anchor="{anchor}">{label}</text>
        """)
        
    axis_html = f"""
    <line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{pad_l+plot_w}" y2="{pad_t+plot_h}" stroke="var(--primary)" stroke-width="1.5" />
    <line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t+plot_h}" stroke="var(--primary)" stroke-width="1.5" />
    <text x="{pad_l + plot_w/2}" y="{h - 10}" text-anchor="middle" font-family="Arial" font-size="11" font-weight="700" fill="var(--primary)">{x_label}</text>
    <text x="15" y="{pad_t + plot_h/2}" text-anchor="middle" font-family="Arial" font-size="11" font-weight="700" fill="var(--primary)" transform="rotate(-90 15 {pad_t + plot_h/2})">{y_label}</text>
    <text x="{pad_l}" y="{pad_t+plot_h+15}" font-family="Arial" font-size="9" fill="var(--muted)">0</text>
    <text x="{pad_l+plot_w}" y="{pad_t+plot_h+15}" text-anchor="end" font-family="Arial" font-size="9" fill="var(--muted)">{x_max:g}</text>
    <text x="{pad_l-8}" y="{pad_t+plot_h}" text-anchor="end" font-family="Arial" font-size="9" fill="var(--muted)">0</text>
    <text x="{pad_l-8}" y="{pad_t+8}" text-anchor="end" font-family="Arial" font-size="9" fill="var(--muted)">{y_max:g}</text>
    """
    
    quad_html = []
    tl = f.get("state_top_left")
    br = f.get("state_bottom_right")
    if tl:
        quad_html.append(f'<text x="{pad_l+10}" y="{pad_t+20}" font-family="Arial" font-size="10" font-style="italic" fill="var(--muted)">{_esc(tl)}</text>')
    if br:
        quad_html.append(f'<text x="{pad_l+plot_w-10}" y="{pad_t+plot_h-10}" text-anchor="end" font-family="Arial" font-size="10" font-style="italic" fill="var(--muted)">{_esc(br)}</text>')
        
    return _head(slide) + f"""
    <div class="bubble-chart-container">
        <svg viewBox="0 0 {w} {h}" class="bubble-chart-svg">
            {"".join(grid_html)}
            {diag_html}
            {"".join(quad_html)}
            {axis_html}
            {"".join(bubble_svg)}
        </svg>
    </div>
    """


# --- 15. bubble_chart_takeaways (버블 차트 + 요약 설명) ---------------------

def r_bubble_chart_takeaways(slide: dict, f: dict) -> str:
    bubbles = f.get("bubbles")
    takeaways = f.get("takeaways")
    if not bubbles or not takeaways or not isinstance(bubbles, list) or not isinstance(takeaways, list):
        return _head(slide) + _body_fallback(slide)
        
    x_vals = [float(b.get("x", 0)) for b in bubbles]
    y_vals = [float(b.get("y", 0)) for b in bubbles]
    x_max = float(f.get("x_max") or (max(x_vals) * 1.1 if x_vals else 100))
    y_max = float(f.get("y_max") or (max(y_vals) * 1.1 if y_vals else 100))
    if x_max <= 0: x_max = 100
    if y_max <= 0: y_max = 100
    
    x_label = _esc(f.get("x_label", ""))
    y_label = _esc(f.get("y_label", ""))
    
    w, h = 420, 320
    pad_l, pad_r, pad_t, pad_b = 60, 20, 20, 45
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    
    grid_html = []
    for i in range(1, 4):
        gx = pad_l + plot_w * i / 4
        gy = pad_t + plot_h * i / 4
        grid_html.append(f'<line x1="{gx}" y1="{pad_t}" x2="{gx}" y2="{pad_t+plot_h}" stroke="var(--c-grid-gray)" stroke-dasharray="2,2" stroke-width="1" />')
        grid_html.append(f'<line x1="{pad_l}" y1="{gy}" x2="{pad_l+plot_w}" y2="{gy}" stroke="var(--c-grid-gray)" stroke-dasharray="2,2" stroke-width="1" />')
        
    diag_html = ""
    if f.get("diagonal", True):
        diag_html = f'<line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{pad_l+plot_w}" y2="{pad_t}" stroke="var(--c-rule-gray, #999)" stroke-dasharray="4,4" stroke-width="1" />'
        
    bubble_svg = []
    color_map = {
        "blue_light": "var(--c-light-blue)",
        "blue_dark": "var(--c-mid-blue)",
        "blue_royal": "var(--primary)",
        "navy": "var(--c-dark-navy)"
    }
    for b in bubbles:
        bx = float(b.get("x", 0))
        by = float(b.get("y", 0))
        bs = float(b.get("size", 1))
        bg = b.get("group", "blue_dark")
        color = color_map.get(bg, "var(--primary)")
        label = _esc(b.get("label", ""))
        
        px = pad_l + (bx / x_max) * plot_w
        py = pad_t + plot_h - (by / y_max) * plot_h
        px = max(pad_l, min(pad_l + plot_w, px))
        py = max(pad_t, min(pad_t + plot_h, py))
        r = max(4, min(24, bs * 5))
        
        pos = b.get("label_pos", "right")
        tx, ty, anchor = px + r + 4, py + 3, "start"
        if pos == "left":
            tx, anchor = px - r - 4, "end"
        elif pos == "top":
            tx, ty, anchor = px, py - r - 5, "middle"
        elif pos == "bottom":
            tx, ty, anchor = px, py + r + 11, "middle"
            
        bubble_svg.append(f"""
        <circle cx="{px}" cy="{py}" r="{r}" fill="{color}" fill-opacity="0.75" stroke="var(--c-white, #fff)" stroke-width="1.2" />
        <text x="{tx}" y="{ty}" font-family="Arial" font-size="9" font-weight="700" fill="var(--c-text-dark)" text-anchor="{anchor}">{label}</text>
        """)
        
    axis_html = f"""
    <line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{pad_l+plot_w}" y2="{pad_t+plot_h}" stroke="var(--primary)" stroke-width="1.5" />
    <line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t+plot_h}" stroke="var(--primary)" stroke-width="1.5" />
    <text x="{pad_l + plot_w/2}" y="{h - 10}" text-anchor="middle" font-family="Arial" font-size="10" font-weight="700" fill="var(--primary)">{x_label}</text>
    <text x="15" y="{pad_t + plot_h/2}" text-anchor="middle" font-family="Arial" font-size="10" font-weight="700" fill="var(--primary)" transform="rotate(-90 15 {pad_t + plot_h/2})">{y_label}</text>
    <text x="{pad_l}" y="{pad_t+plot_h+12}" font-family="Arial" font-size="8" fill="var(--muted)">0</text>
    <text x="{pad_l+plot_w}" y="{pad_t+plot_h+12}" text-anchor="end" font-family="Arial" font-size="8" fill="var(--muted)">{x_max:g}</text>
    <text x="{pad_l-6}" y="{pad_t+plot_h}" text-anchor="end" font-family="Arial" font-size="8" fill="var(--muted)">0</text>
    <text x="{pad_l-6}" y="{pad_t+8}" text-anchor="end" font-family="Arial" font-size="8" fill="var(--muted)">{y_max:g}</text>
    """
    
    takeaway_html = "".join(f"<li>{_esc(t)}</li>" for t in takeaways)
    
    return _head(slide) + f"""
    <div class="bubble-takeaway-container">
        <div class="bubble-takeaway-chart">
            <svg viewBox="0 0 {w} {h}" style="width:100%; height:auto;">
                {"".join(grid_html)}
                {diag_html}
                {axis_html}
                {"".join(bubble_svg)}
            </svg>
        </div>
        <div class="bubble-takeaway-pane">
            <div class="takeaway-pane-header">Key Takeaways</div>
            <ul>
                {takeaway_html}
            </ul>
        </div>
    </div>
    """


# --- 16. column_simple_growth (단일 성장률 세로막대) -------------------------

def r_column_simple_growth(slide: dict, f: dict) -> str:
    categories = f.get("categories")
    values = f.get("values")
    growth = f.get("growth_pct")
    if not categories or not values or not isinstance(categories, list) or not isinstance(values, list) or len(categories) != len(values):
        return _head(slide) + _body_fallback(slide)
        
    takeaways = f.get("takeaways")
    
    w, h = 500, 250
    pad_l, pad_r, pad_t, pad_b = 40, 20, 45, 30
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    
    n = len(categories)
    bar_w = (plot_w / n) * 0.6
    gap = (plot_w / n) * 0.4
    
    max_val = max(values) * 1.15 if values else 100
    if max_val <= 0: max_val = 100
    
    bars_html = []
    labels_html = []
    
    for i, (cat, val) in enumerate(zip(categories, values)):
        bx = pad_l + i * (bar_w + gap) + gap/2
        bh = (val / max_val) * plot_h
        by = pad_t + plot_h - bh
        
        bars_html.append(f"""
        <rect x="{bx}" y="{by}" width="{bar_w}" height="{bh}" fill="var(--primary)" rx="2" />
        <text x="{bx+bar_w/2}" y="{by-6}" text-anchor="middle" font-family="Arial" font-size="9" font-weight="700" fill="var(--c-text-dark)">{val:g}</text>
        """)
        
        labels_html.append(f"""
        <text x="{bx+bar_w/2}" y="{pad_t+plot_h+16}" text-anchor="middle" font-family="Arial" font-size="9" fill="var(--muted)">{_esc(cat)}</text>
        """)
        
    arrow_html = ""
    if growth and n >= 2:
        x1 = pad_l + gap/2 + bar_w/2
        y1 = pad_t + plot_h - (values[0] / max_val) * plot_h - 22
        x2 = pad_l + (n-1) * (bar_w + gap) + gap/2 + bar_w/2
        y2 = pad_t + plot_h - (values[-1] / max_val) * plot_h - 22
        cx = (x1 + x2) / 2
        cy = min(y1, y2) - 20
        
        arrow_html = f"""
        <path d="M {x1} {y1+10} Q {cx} {cy} {x2} {y2+10}" fill="none" stroke="var(--accent)" stroke-dasharray="3,3" stroke-width="1.5" />
        <path d="M {x2-6} {y2+16} L {x2} {y2+10} L {x2-1} {y2+18} Z" fill="var(--accent)" />
        <rect x="{cx-30}" y="{cy-8}" width="60" height="16" rx="8" fill="var(--accent)" />
        <text x="{cx}" y="{cy+4}" text-anchor="middle" font-family="Arial" font-size="9" font-weight="700" fill="var(--c-white, #fff)">{_esc(growth)}</text>
        """
        
    chart_svg = f"""
    <svg viewBox="0 0 {w} {h}" class="growth-chart-svg">
        <line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{pad_l+plot_w}" y2="{pad_t+plot_h}" stroke="var(--primary)" stroke-width="1.2" />
        {"".join(bars_html)}
        {"".join(labels_html)}
        {arrow_html}
    </svg>
    """
    
    if takeaways and isinstance(takeaways, list):
        takeaway_html = "".join(f"<li>{_esc(t)}</li>" for t in takeaways)
        return _head(slide) + f"""
        <div class="col-growth-container">
            <div class="col-growth-chart">{chart_svg}</div>
            <div class="col-growth-pane">
                <div class="takeaway-pane-header">Key Takeaways</div>
                <ul>{takeaway_html}</ul>
            </div>
        </div>
        """
    else:
        return _head(slide) + f"""
        <div class="col-growth-container full-canvas">
            <div class="col-growth-chart">{chart_svg}</div>
        </div>
        """


# --- 17. column_split_growth (이중 성장률 세로막대) -------------------------

def r_column_split_growth(slide: dict, f: dict) -> str:
    categories = f.get("categories")
    values = f.get("values")
    split_idx = f.get("split_index")
    g1 = f.get("growth_pct_first")
    g2 = f.get("growth_pct_second")
    if not categories or not values or not isinstance(categories, list) or not isinstance(values, list) or split_idx is None:
        return _head(slide) + _body_fallback(slide)
        
    n = len(categories)
    split_idx = int(split_idx)
    if split_idx <= 0 or split_idx >= n - 1:
        f["growth_pct"] = g1 or g2
        return r_column_simple_growth(slide, f)
        
    w, h = 540, 250
    pad_l, pad_r, pad_t, pad_b = 40, 20, 50, 30
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    
    bar_w = (plot_w / n) * 0.6
    gap = (plot_w / n) * 0.4
    max_val = max(values) * 1.2 if values else 100
    if max_val <= 0: max_val = 100
    
    bars_html = []
    labels_html = []
    
    for i, (cat, val) in enumerate(zip(categories, values)):
        bx = pad_l + i * (bar_w + gap) + gap/2
        bh = (val / max_val) * plot_h
        by = pad_t + plot_h - bh
        
        bars_html.append(f"""
        <rect x="{bx}" y="{by}" width="{bar_w}" height="{bh}" fill="var(--primary)" rx="2" />
        <text x="{bx+bar_w/2}" y="{by-6}" text-anchor="middle" font-family="Arial" font-size="9" font-weight="700" fill="var(--c-text-dark)">{val:g}</text>
        """)
        
        labels_html.append(f"""
        <text x="{bx+bar_w/2}" y="{pad_t+plot_h+16}" text-anchor="middle" font-family="Arial" font-size="9" fill="var(--muted)">{_esc(cat)}</text>
        """)
        
    arrow1 = ""
    if g1:
        x1 = pad_l + gap/2 + bar_w/2
        y1 = pad_t + plot_h - (values[0] / max_val) * plot_h - 22
        x2 = pad_l + split_idx * (bar_w + gap) + gap/2 + bar_w/2
        y2 = pad_t + plot_h - (values[split_idx] / max_val) * plot_h - 22
        cx = (x1 + x2) / 2
        cy = min(y1, y2) - 15
        arrow1 = f"""
        <path d="M {x1} {y1+10} Q {cx} {cy} {x2} {y2+10}" fill="none" stroke="var(--c-mid-blue)" stroke-dasharray="3,3" stroke-width="1.2" />
        <path d="M {x2-5} {y2+15} L {x2} {y2+10} L {x2-1} {y2+17} Z" fill="var(--c-mid-blue)" />
        <rect x="{cx-24}" y="{cy-7}" width="48" height="14" rx="7" fill="var(--c-mid-blue)" />
        <text x="{cx}" y="{cy+3}" text-anchor="middle" font-family="Arial" font-size="8" font-weight="700" fill="var(--c-white, #fff)">{_esc(g1)}</text>
        """
        
    arrow2 = ""
    if g2:
        x1 = pad_l + split_idx * (bar_w + gap) + gap/2 + bar_w/2
        y1 = pad_t + plot_h - (values[split_idx] / max_val) * plot_h - 22
        x2 = pad_l + (n-1) * (bar_w + gap) + gap/2 + bar_w/2
        y2 = pad_t + plot_h - (values[-1] / max_val) * plot_h - 22
        cx = (x1 + x2) / 2
        cy = min(y1, y2) - 15
        arrow2 = f"""
        <path d="M {x1} {y1+10} Q {cx} {cy} {x2} {y2+10}" fill="none" stroke="var(--accent)" stroke-dasharray="3,3" stroke-width="1.2" />
        <path d="M {x2-5} {y2+15} L {x2} {y2+10} L {x2-1} {y2+17} Z" fill="var(--accent)" />
        <rect x="{cx-24}" y="{cy-7}" width="48" height="14" rx="7" fill="var(--accent)" />
        <text x="{cx}" y="{cy+3}" text-anchor="middle" font-family="Arial" font-size="8" font-weight="700" fill="var(--c-white, #fff)">{_esc(g2)}</text>
        """
        
    chart_svg = f"""
    <svg viewBox="0 0 {w} {h}" class="growth-chart-svg">
        <line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{pad_l+plot_w}" y2="{pad_t+plot_h}" stroke="var(--primary)" stroke-width="1.2" />
        {"".join(bars_html)}
        {"".join(labels_html)}
        {arrow1}
        {arrow2}
    </svg>
    """
    
    return _head(slide) + f"""
    <div class="col-growth-container full-canvas">
        <div class="col-growth-chart">{chart_svg}</div>
    </div>
    """


# --- 18. column_historic_forecast (실적 vs 전망 세로막대) ------------------

def r_column_historic_forecast(slide: dict, f: dict) -> str:
    categories = f.get("categories")
    values = f.get("values")
    fc_idx = f.get("forecast_from_index")
    h_growth = f.get("historic_growth")
    f_growth = f.get("forecast_growth")
    if not categories or not values or not isinstance(categories, list) or not isinstance(values, list) or fc_idx is None:
        return _head(slide) + _body_fallback(slide)
        
    n = len(categories)
    fc_idx = int(fc_idx)
    if fc_idx <= 0 or fc_idx >= n:
        f["growth_pct"] = h_growth or f_growth
        return r_column_simple_growth(slide, f)
        
    w, h = 540, 250
    pad_l, pad_r, pad_t, pad_b = 40, 20, 50, 30
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    
    bar_w = (plot_w / n) * 0.6
    gap = (plot_w / n) * 0.4
    max_val = max(values) * 1.2 if values else 100
    if max_val <= 0: max_val = 100
    
    bars_html = []
    labels_html = []
    
    for i, (cat, val) in enumerate(zip(categories, values)):
        bx = pad_l + i * (bar_w + gap) + gap/2
        bh = (val / max_val) * plot_h
        by = pad_t + plot_h - bh
        color = "var(--c-bright-blue)" if i >= fc_idx else "var(--primary)"
        
        bars_html.append(f"""
        <rect x="{bx}" y="{by}" width="{bar_w}" height="{bh}" fill="{color}" rx="2" />
        <text x="{bx+bar_w/2}" y="{by-6}" text-anchor="middle" font-family="Arial" font-size="9" font-weight="700" fill="var(--c-text-dark)">{val:g}</text>
        """)
        
        labels_html.append(f"""
        <text x="{bx+bar_w/2}" y="{pad_t+plot_h+16}" text-anchor="middle" font-family="Arial" font-size="9" fill="var(--muted)">{_esc(cat)}</text>
        """)
        
    arrow1 = ""
    if h_growth and fc_idx > 1:
        x1 = pad_l + gap/2 + bar_w/2
        y1 = pad_t + plot_h - (values[0] / max_val) * plot_h - 22
        x2 = pad_l + (fc_idx - 1) * (bar_w + gap) + gap/2 + bar_w/2
        y2 = pad_t + plot_h - (values[fc_idx - 1] / max_val) * plot_h - 22
        cx = (x1 + x2) / 2
        cy = min(y1, y2) - 15
        arrow1 = f"""
        <path d="M {x1} {y1+10} Q {cx} {cy} {x2} {y2+10}" fill="none" stroke="var(--primary)" stroke-dasharray="3,3" stroke-width="1.2" />
        <path d="M {x2-5} {y2+15} L {x2} {y2+10} L {x2-1} {y2+17} Z" fill="var(--primary)" />
        <rect x="{cx-24}" y="{cy-7}" width="48" height="14" rx="7" fill="var(--primary)" />
        <text x="{cx}" y="{cy+3}" text-anchor="middle" font-family="Arial" font-size="8" font-weight="700" fill="var(--c-white, #fff)">{_esc(h_growth)}</text>
        """
        
    arrow2 = ""
    if f_growth and fc_idx < n:
        x1 = pad_l + (fc_idx - 1) * (bar_w + gap) + gap/2 + bar_w/2
        y1 = pad_t + plot_h - (values[fc_idx - 1] / max_val) * plot_h - 22
        x2 = pad_l + (n - 1) * (bar_w + gap) + gap/2 + bar_w/2
        y2 = pad_t + plot_h - (values[-1] / max_val) * plot_h - 22
        cx = (x1 + x2) / 2
        cy = min(y1, y2) - 15
        arrow2 = f"""
        <path d="M {x1} {y1+10} Q {cx} {cy} {x2} {y2+10}" fill="none" stroke="var(--c-bright-blue)" stroke-dasharray="3,3" stroke-width="1.2" />
        <path d="M {x2-5} {y2+15} L {x2} {y2+10} L {x2-1} {y2+17} Z" fill="var(--c-bright-blue)" />
        <rect x="{cx-24}" y="{cy-7}" width="48" height="14" rx="7" fill="var(--c-bright-blue)" />
        <text x="{cx}" y="{cy+3}" text-anchor="middle" font-family="Arial" font-size="8" font-weight="700" fill="var(--c-white, #fff)">{_esc(f_growth)}</text>
        """
        
    chart_svg = f"""
    <svg viewBox="0 0 {w} {h}" class="growth-chart-svg">
        <line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{pad_l+plot_w}" y2="{pad_t+plot_h}" stroke="var(--primary)" stroke-width="1.2" />
        {"".join(bars_html)}
        {"".join(labels_html)}
        {arrow1}
        {arrow2}
    </svg>
    """
    
    return _head(slide) + f"""
    <div class="col-growth-container full-canvas">
        <div class="col-growth-chart">{chart_svg}</div>
    </div>
    """


# --- 19. three_trends_icons (아이콘형 3종 트렌드) ---------------------------

def r_three_trends_icons(slide: dict, f: dict) -> str:
    trends = f.get("trends")
    if not trends or not isinstance(trends, list):
        return _head(slide) + _body_fallback(slide)
        
    cards = []
    for t in trends:
        lbl = _esc(t.get("label", ""))
        icon = _esc(t.get("icon", "💡"))
        bullets = t.get("bullets") or []
        bullet_html = "".join(f"<li>{_esc(b)}</li>" for b in bullets)
        
        cards.append(f"""
        <div class="trend-card">
            <div class="trend-icon-circle">{icon}</div>
            <div class="trend-card-label">{lbl}</div>
            <ul class="trend-card-bullets">
                {bullet_html}
            </ul>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="trends-icons-container">
        {"".join(cards)}
    </div>
    """


# --- 20. three_trends_table (설명/사례 테이블형 트렌드) ---------------------

def r_three_trends_table(slide: dict, f: dict) -> str:
    trends = f.get("trends")
    if not trends or not isinstance(trends, list):
        return _head(slide) + _body_fallback(slide)
        
    rows = []
    for t in trends:
        name = _esc(t.get("name", ""))
        desc = t.get("description") or []
        exs = t.get("examples") or []
        desc_html = "".join(f"<li>{_esc(d)}</li>" for d in desc)
        exs_html = "".join(f"<li>{_esc(e)}</li>" for e in exs)
        
        rows.append(f"""
        <div class="trend-table-row">
            <div class="trend-table-cell-name">
                <span class="trend-name-pill">{name}</span>
            </div>
            <div class="trend-table-cell-desc">
                <ul>{desc_html}</ul>
            </div>
            <div class="trend-table-cell-exs">
                <ul>{exs_html}</ul>
            </div>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="trends-table-container">
        <div class="trends-table-header">
            <div class="trend-hdr-cell">Trend</div>
            <div class="trend-hdr-cell">Key Drivers & Implications</div>
            <div class="trend-hdr-cell">Concrete Examples</div>
        </div>
        {"".join(rows)}
    </div>
    """


# --- 21. three_trends_numbered (번호 강조형 3종 트렌드) ---------------------

def r_three_trends_numbered(slide: dict, f: dict) -> str:
    trends = f.get("trends")
    if not trends or not isinstance(trends, list):
        return _head(slide) + _body_fallback(slide)
        
    cards = []
    for i, t in enumerate(trends):
        lbl = _esc(t.get("label", ""))
        bullets = t.get("bullets") or []
        bullet_html = "".join(f"<li>{_esc(b)}</li>" for b in bullets)
        num_str = f"0{i+1}"
        
        cards.append(f"""
        <div class="trend-card-num">
            <div class="trend-num-bg">{num_str}</div>
            <div class="trend-card-label-num">
                <span class="trend-num-badge">{num_str}</span>
                {lbl}
            </div>
            <ul class="trend-card-bullets-num">
                {bullet_html}
            </ul>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="trends-num-container">
        {"".join(cards)}
    </div>
    """


# --- 22. five_key_areas (5대 핵심 영역 리스트) ------------------------------

def r_five_key_areas(slide: dict, f: dict) -> str:
    areas = f.get("areas")
    if not areas or not isinstance(areas, list):
        return _head(slide) + _body_fallback(slide)
        
    rows = []
    for i, a in enumerate(areas):
        name = _esc(a.get("name", ""))
        desc = _esc(a.get("description", ""))
        zebra = "zebra-light" if i % 2 == 1 else ""
        
        rows.append(f"""
        <div class="five-areas-row {zebra}">
            <div class="five-areas-name">
                <span class="five-areas-pill">{name}</span>
            </div>
            <div class="five-areas-arrow">→</div>
            <div class="five-areas-desc">{desc}</div>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="five-areas-container">
        {"".join(rows)}
    </div>
    """


# --- 23. overview_areas (세로형 카드 리스트) --------------------------------

def r_overview_areas(slide: dict, f: dict) -> str:
    areas = f.get("areas")
    if not areas or not isinstance(areas, list):
        return _head(slide) + _body_fallback(slide)
        
    cards = []
    for i, a in enumerate(areas):
        name = _esc(a.get("name", ""))
        bullets = a.get("bullets") or []
        bullet_html = "".join(f"<li>{_esc(b)}</li>" for b in bullets)
        letter = chr(65 + i)
        
        cards.append(f"""
        <div class="overview-area-card">
            <div class="overview-area-header">
                <span class="overview-area-letter">{letter}</span>
                <span class="overview-area-name">{name}</span>
            </div>
            <ul class="overview-area-bullets">
                {bullet_html}
            </ul>
        </div>
        """)
        
    co = f.get("call_out")
    co_html = f'<div class="overview-callout-tag">{_esc(co)}</div>' if co else ""
    
    return _head(slide) + f"""
    <div class="overview-areas-layout">
        <div class="overview-areas-grid">
            {"".join(cards)}
        </div>
        {co_html}
    </div>
    """


# --- 24. org_chart (조직도) --------------------------------------------------

def r_org_chart(slide: dict, f: dict) -> str:
    ceo = f.get("ceo")
    branches = f.get("branches")
    if not ceo or not branches or not isinstance(branches, list):
        return _head(slide) + _body_fallback(slide)
        
    branch_html = []
    for br in branches:
        head = _esc(br.get("head", ""))
        reports = br.get("reports") or []
        reports_html = "".join(f'<div class="org-report-node">{_esc(r)}</div>' for r in reports)
        
        branch_html.append(f"""
        <div class="org-branch">
            <div class="org-head-node">{head}</div>
            <div class="org-reports-container">
                {reports_html}
            </div>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="org-chart-container">
        <div class="org-ceo-row">
            <div class="org-ceo-node">{_esc(ceo)}</div>
        </div>
        <div class="org-ceo-connector"></div>
        <div class="org-branches-row">
            {"".join(branch_html)}
        </div>
    </div>
    """


# --- 25. project_team_circles (리더/멤버 원형 프로필) -----------------------

def r_project_team_circles(slide: dict, f: dict) -> str:
    leader = f.get("leader")
    members = f.get("members")
    if not leader or not members or not isinstance(members, list):
        return _head(slide) + _body_fallback(slide)
        
    l_name = _esc(leader.get("name", ""))
    l_desc = _esc(leader.get("description", ""))
    l_icon = _esc(leader.get("icon", "👤"))
    
    members_html = []
    for m in members:
        m_name = _esc(m.get("name", ""))
        m_desc = _esc(m.get("description", ""))
        m_icon = _esc(m.get("icon", "👤"))
        
        members_html.append(f"""
        <div class="team-member-circle-card">
            <div class="team-member-icon-circle">{m_icon}</div>
            <div class="team-member-name">{m_name}</div>
            <div class="team-member-desc">{m_desc}</div>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="team-circles-container">
        <div class="team-leader-pane">
            <div class="team-leader-icon-circle">{l_icon}</div>
            <div class="team-leader-info">
                <div class="team-leader-label">Project Leader</div>
                <div class="team-leader-name">{l_name}</div>
                <div class="team-leader-desc">{l_desc}</div>
            </div>
        </div>
        <div class="team-members-pane">
            {"".join(members_html)}
        </div>
    </div>
    """


# --- 26. team_chart (직무/역할 그리드) --------------------------------------

def r_team_chart(slide: dict, f: dict) -> str:
    p_name = _esc(f.get("project_name", ""))
    functions = f.get("functions")
    if not functions or not isinstance(functions, list):
        return _head(slide) + _body_fallback(slide)
        
    cols = []
    for fn in functions:
        name = _esc(fn.get("name", ""))
        desc = _esc(fn.get("description", ""))
        roles = fn.get("roles") or []
        
        roles_html = []
        for r in roles:
            r_name = _esc(r.get("name", ""))
            kind = r.get("kind", "outline")
            dot_class = "dot-filled" if kind == "filled" else "dot-outline"
            roles_html.append(f"""
            <div class="team-chart-role-row">
                <span class="team-chart-dot {dot_class}"></span>
                <span class="team-chart-role-name">{r_name}</span>
            </div>
            """)
            
        cols.append(f"""
        <div class="team-chart-col">
            <div class="team-chart-col-hdr">{name}</div>
            <div class="team-chart-col-desc">{desc}</div>
            <div class="team-chart-col-body">
                {"".join(roles_html)}
            </div>
        </div>
        """)
        
    project_hdr = f'<div class="team-chart-project-hdr">Project: {p_name}</div>' if p_name else ""
    
    return _head(slide) + f"""
    <div class="team-chart-container">
        {project_hdr}
        <div class="team-chart-grid">
            {"".join(cols)}
        </div>
    </div>
    """


# --- 27. phases_chevron_3 (3단계 셰브론 타임라인) ---------------------------

def r_phases_chevron_3(slide: dict, f: dict) -> str:
    phases = f.get("phases")
    if not phases or not isinstance(phases, list) or len(phases) != 3:
        return _head(slide) + _body_fallback(slide)
        
    chevrons = []
    content_blocks = []
    for i, p in enumerate(phases):
        label = _esc(p.get("label", ""))
        tf = _esc(p.get("timeframe", ""))
        delivs = p.get("deliverables") or []
        people = p.get("people") or []
        
        deliv_html = "".join(f"<li>{_esc(d)}</li>" for d in delivs)
        people_html = ", ".join(_esc(peo) for peo in people)
        
        active_class = f"chevron-p-{i+1}"
        
        chevrons.append(f"""
        <div class="phase-chevron-arrow {active_class}">
            <div class="phase-chevron-label">Phase 0{i+1}</div>
            <div class="phase-chevron-title">{label}</div>
        </div>
        """)
        
        content_blocks.append(f"""
        <div class="phase-content-card">
            <div class="phase-content-timeframe">Timeframe: {tf}</div>
            <div class="phase-content-section-title">Key Deliverables</div>
            <ul class="phase-content-bullets">
                {deliv_html}
            </ul>
            <div class="phase-content-people">
                <strong>Team:</strong> {people_html}
            </div>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="phases-chevron-container">
        <div class="phases-chevron-header">
            {"".join(chevrons)}
        </div>
        <div class="phases-chevron-body">
            {"".join(content_blocks)}
        </div>
    </div>
    """


# --- 28. phases_table_4 (4단계 상세 업무 테이블) ---------------------------

def r_phases_table_4(slide: dict, f: dict) -> str:
    phases = f.get("phases")
    if not phases or not isinstance(phases, list):
        return _head(slide) + _body_fallback(slide)
        
    cols = []
    for i, p in enumerate(phases):
        name = _esc(p.get("name", ""))
        desc = _esc(p.get("description", ""))
        acts = p.get("activities") or []
        outs = p.get("outcomes") or []
        acts_html = "".join(f"<li>{_esc(a)}</li>" for a in acts)
        outs_html = "".join(f"<li>{_esc(o)}</li>" for o in outs)
        
        cols.append(f"""
        <div class="phase-table-col">
            <div class="phase-table-hdr">Phase {i+1}: {name}</div>
            <div class="phase-table-desc">{desc}</div>
            <div class="phase-table-section">
                <div class="phase-table-section-title">Key Activities</div>
                <ul>{acts_html}</ul>
            </div>
            <div class="phase-table-section section-outcomes">
                <div class="phase-table-section-title">Outcomes</div>
                <ul>{outs_html}</ul>
            </div>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="phases-table-container">
        {"".join(cols)}
    </div>
    """


# --- 29. waves_timeline_4 (단일 화살표 4대 웨이브) ---------------------------

def r_waves_timeline_4(slide: dict, f: dict) -> str:
    waves = f.get("waves")
    if not waves or not isinstance(waves, list):
        return _head(slide) + _body_fallback(slide)
        
    nodes = []
    details = []
    for i, w in enumerate(waves):
        name = _esc(w.get("name", ""))
        head = _esc(w.get("headline", ""))
        tf = _esc(w.get("timeframe", ""))
        acts = w.get("activities") or []
        delivs = w.get("deliverables") or []
        acts_html = "".join(f"<li>{_esc(a)}</li>" for a in acts)
        delivs_html = "".join(f"<li>{_esc(d)}</li>" for d in delivs)
        
        nodes.append(f"""
        <div class="wave-timeline-node">
            <div class="wave-node-dot"></div>
            <div class="wave-node-name">{name}</div>
            <div class="wave-node-tf">{tf}</div>
        </div>
        """)
        
        details.append(f"""
        <div class="wave-detail-card">
            <div class="wave-detail-header">{head}</div>
            <div class="wave-detail-section">
                <strong>Activities:</strong>
                <ul>{acts_html}</ul>
            </div>
            <div class="wave-detail-section">
                <strong>Deliverables:</strong>
                <ul>{delivs_html}</ul>
            </div>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="wave-timeline-container">
        <div class="wave-timeline-axis-row">
            <div class="wave-timeline-line"></div>
            <div class="wave-timeline-nodes-grid">
                {"".join(nodes)}
            </div>
        </div>
        <div class="wave-details-grid">
            {"".join(details)}
        </div>
    </div>
    """


# --- 30. process_activities (타임블록 단위 프로세스 표) ---------------------

def r_process_activities(slide: dict, f: dict) -> str:
    steps = f.get("steps")
    if not steps or not isinstance(steps, list):
        return _head(slide) + _body_fallback(slide)
        
    rows = []
    for s in steps:
        name = _esc(s.get("name", ""))
        sub = _esc(s.get("subtitle", ""))
        acts = s.get("activities") or []
        inter = s.get("interaction")
        deliv = s.get("deliverable")
        
        acts_html = "".join(f"<li>{_esc(a)}</li>" for a in acts)
        inter_html = f'<div class="proc-act-item">◆ <strong>Mgmt:</strong> {_esc(inter)}</div>' if inter else ""
        deliv_html = f'<div class="proc-act-item">◆ <strong>Deliv:</strong> {_esc(deliv)}</div>' if deliv else ""
        
        rows.append(f"""
        <div class="proc-act-row">
            <div class="proc-act-col-step">
                <div class="proc-act-step-name">{name}</div>
                <div class="proc-act-step-sub">{sub}</div>
            </div>
            <div class="proc-act-col-bullets">
                <ul>{acts_html}</ul>
            </div>
            <div class="proc-act-col-milestones">
                {inter_html}
                {deliv_html}
            </div>
        </div>
        """)
        
    return _head(slide) + f"""
    <div class="proc-activities-container">
        <div class="proc-activities-hdr">
            <div class="proc-act-hdr-cell">Time Block</div>
            <div class="proc-act-hdr-cell">Activities & Key Focus</div>
            <div class="proc-act-hdr-cell">Milestones & Touchpoints</div>
        </div>
        {"".join(rows)}
    </div>
    """


# --- 31. cover_slide (표지 슬라이드) -----------------------------------------

def r_cover_slide(slide: dict, f: dict) -> str:
    title = _esc(f.get("title") or slide.get("title") or "Strategy Assessment")
    sub = _esc(f.get("subtitle", ""))
    client = _esc(f.get("client", ""))
    date = _esc(f.get("date", ""))
    conf = _esc(f.get("confidentiality") or "CONFIDENTIAL")
    
    sub_html = f'<div class="cover-subtitle">{sub}</div>' if sub else ""
    client_html = f'<div class="cover-client">Prepared for: {client}</div>' if client else ""
    date_html = f'<div class="cover-date">{date}</div>' if date else ""
    conf_html = f'<div class="cover-confidential">{conf}</div>' if conf else ""
    
    return f"""
    <div class="cover-slide-container">
        {conf_html}
        <div class="cover-main-content">
            <h1 class="cover-title">{title}</h1>
            {sub_html}
        </div>
        <div class="cover-footer">
            {client_html}
            {date_html}
        </div>
        <div class="cover-side-stripe"></div>
    </div>
    """


# --- 32. section_divider (대제목 장 분할 슬라이드) --------------------------

def r_section_divider(slide: dict, f: dict) -> str:
    num = _esc(f.get("section_number", "01"))
    title = _esc(f.get("section_title", ""))
    sub = _esc(f.get("subtitle", ""))
    
    sub_html = f'<div class="sec-div-subtitle">{sub}</div>' if sub else ""
    
    return f"""
    <div class="sec-div-container">
        <div class="sec-div-left-panel">
            <div class="sec-div-number">{num}</div>
        </div>
        <div class="sec-div-right-panel">
            <div class="sec-div-accent-line"></div>
            <h2 class="sec-div-title">{title}</h2>
            {sub_html}
        </div>
    </div>
    """


# --- 33. agenda (목차 슬라이드) ----------------------------------------------

def r_agenda(slide: dict, f: dict) -> str:
    items = f.get("items")
    if not items or not isinstance(items, list):
        return _head(slide) + _body_fallback(slide)
        
    title = _esc(f.get("title", "Agenda"))
    active_idx = f.get("active_index")
    if active_idx is not None: active_idx = int(active_idx)
    
    rows = []
    for i, item in enumerate(items):
        num_str = f"0{i+1}"
        active_class = "active-row" if i == active_idx else ""
        rows.append(f"""
        <div class="agenda-row {active_class}">
            <span class="agenda-num">{num_str}</span>
            <span class="agenda-item-text">{_esc(item)}</span>
        </div>
        """)
        
    return f"""
    <div class="agenda-slide-container">
        <div class="agenda-eyebrow">Contents</div>
        <h2 class="agenda-title">{title}</h2>
        <div class="agenda-rows-list">
            {"".join(rows)}
        </div>
    </div>
    """


# --- 34. stat_hero (빅넘버 강조 슬라이드) ------------------------------------

def r_stat_hero(slide: dict, f: dict) -> str:
    stat = _esc(f.get("stat", ""))
    lbl = _esc(f.get("stat_label", ""))
    ctx = _esc(f.get("context", ""))
    src = _esc(f.get("source_text", ""))
    
    ctx_html = f'<p class="stat-hero-context">{ctx}</p>' if ctx else ""
    src_html = f'<div class="stat-hero-source">Source: {src}</div>' if src else ""
    
    return _head(slide) + f"""
    <div class="stat-hero-container">
        <div class="stat-hero-main">
            <div class="stat-hero-number">{stat}</div>
            <div class="stat-hero-label">{lbl}</div>
        </div>
        {ctx_html}
        {src_html}
    </div>
    """


# --- 35. quote_slide (인용구 슬라이드) ---------------------------------------

def r_quote_slide(slide: dict, f: dict) -> str:
    quote = _esc(f.get("quote", ""))
    author = _esc(f.get("author", ""))
    a_title = _esc(f.get("author_title", ""))
    
    title_html = f'<div class="quote-author-title">, {a_title}</div>' if a_title else ""
    
    return _head(slide) + f"""
    <div class="quote-slide-container">
        <div class="quote-mark">“</div>
        <blockquote class="quote-body-text">{quote}</blockquote>
        <div class="quote-divider-line"></div>
        <div class="quote-attribution">
            <span class="quote-author-name">{author}</span>
            {title_html}
        </div>
    </div>
    """


# --- 36. pros_cons (장단점 분석) ---------------------------------------------

def r_pros_cons(slide: dict, f: dict) -> str:
    pros = f.get("pros")
    cons = f.get("cons")
    if not pros or not cons or not isinstance(pros, list) or not isinstance(cons, list):
        return _head(slide) + _body_fallback(slide)
        
    p_lbl = _esc(f.get("pros_label", "Pros"))
    c_lbl = _esc(f.get("cons_label", "Cons"))
    
    pros_html = "".join(f'<li><span class="pro-check">✓</span> {_esc(p)}</li>' for p in pros)
    cons_html = "".join(f'<li><span class="con-cross">✗</span> {_esc(c)}</li>' for c in cons)
    
    return _head(slide) + f"""
    <div class="pros-cons-container">
        <div class="pros-pane">
            <div class="pros-pane-header">{p_lbl}</div>
            <ul class="pros-list">
                {pros_html}
            </ul>
        </div>
        <div class="cons-pane">
            <div class="cons-pane-header">{c_lbl}</div>
            <ul class="cons-list">
                {cons_html}
            </ul>
        </div>
    </div>
    """


# --- 37. two_column_compare (2열 대비 및 전환) ------------------------------

def r_two_column_compare(slide: dict, f: dict) -> str:
    left_lbl = _esc(f.get("left_label", ""))
    right_lbl = _esc(f.get("right_label", ""))
    left_items = f.get("left_items") or []
    right_items = f.get("right_items") or []
    
    if not left_items and not right_items:
        return _head(slide) + _body_fallback(slide)
        
    l_color = f.get("left_color", "gray")
    r_color = f.get("right_color", "blue")
    
    l_items_html = "".join(f"<li>{_esc(li)}</li>" for li in left_items)
    r_items_html = "".join(f"<li>{_esc(ri)}</li>" for ri in right_items)
    
    arrow_html = ""
    if f.get("show_arrow", True):
        arrow_html = '<div class="compare-center-arrow">→</div>'
        
    return _head(slide) + f"""
    <div class="compare-columns-container">
        <div class="compare-card compare-card-{l_color}">
            <div class="compare-card-hdr">{left_lbl}</div>
            <ul class="compare-card-body">
                {l_items_html}
            </ul>
        </div>
        {arrow_html}
        <div class="compare-card compare-card-{r_color}">
            <div class="compare-card-hdr">{right_lbl}</div>
            <ul class="compare-card-body">
                {r_items_html}
            </ul>
        </div>
    </div>
    """


# --- 38. stacked_column_chart (누적 세로막대 차트) --------------------------

def r_stacked_column_chart(slide: dict, f: dict) -> str:
    categories = f.get("categories")
    series = f.get("series")
    if not categories or not series or not isinstance(categories, list) or not isinstance(series, list):
        return _head(slide) + _body_fallback(slide)
        
    takeaways = f.get("takeaways")
    
    w, h = 500, 250
    pad_l, pad_r, pad_t, pad_b = 40, 20, 35, 30
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    
    n_cats = len(categories)
    n_series = len(series)
    
    bar_w = (plot_w / n_cats) * 0.6
    gap = (plot_w / n_cats) * 0.4
    
    totals = [0.0] * n_cats
    for s in series:
        vals = s.get("values") or []
        for idx, val in enumerate(vals):
            if idx < n_cats:
                totals[idx] += float(val)
                
    max_total = max(totals) * 1.15 if totals else 100
    if max_total <= 0: max_total = 100
    
    colors = [
        "var(--primary)",
        "var(--c-bright-blue)",
        "var(--c-mid-blue)",
        "var(--c-light-blue)",
        "var(--c-rule-gray)"
    ]
    
    bars_html = []
    labels_html = []
    
    for c_idx in range(n_cats):
        bx = pad_l + c_idx * (bar_w + gap) + gap/2
        current_y = pad_t + plot_h
        
        for s_idx, s in enumerate(series):
            vals = s.get("values") or []
            val = float(vals[c_idx]) if c_idx < len(vals) else 0.0
            if val <= 0:
                continue
                
            bh = (val / max_total) * plot_h
            by = current_y - bh
            color = colors[s_idx % len(colors)]
            
            bars_html.append(f"""
            <rect x="{bx}" y="{by}" width="{bar_w}" height="{bh}" fill="{color}" />
            <text x="{bx+bar_w/2}" y="{by+bh/2+4}" text-anchor="middle" font-family="Arial" font-size="8" font-weight="700" fill="var(--c-white, #fff)">{val:g}</text>
            """)
            current_y = by
            
        tot = totals[c_idx]
        if f.get("show_totals", True) and tot > 0:
            bars_html.append(f"""
            <text x="{bx+bar_w/2}" y="{current_y-6}" text-anchor="middle" font-family="Arial" font-size="9" font-weight="700" fill="var(--c-text-dark)">{tot:g}</text>
            """)
            
        labels_html.append(f"""
        <text x="{bx+bar_w/2}" y="{pad_t+plot_h+16}" text-anchor="middle" font-family="Arial" font-size="9" fill="var(--muted)">{_esc(categories[c_idx])}</text>
        """)
        
    legend_html = []
    for s_idx, s in enumerate(series):
        color = colors[s_idx % len(colors)]
        name = _esc(s.get("name", ""))
        legend_html.append(f"""
        <span class="chart-legend-item">
            <span class="chart-legend-color" style="background: {color};"></span>
            <span class="chart-legend-label">{name}</span>
        </span>
        """)
        
    chart_svg = f"""
    <svg viewBox="0 0 {w} {h}" class="growth-chart-svg">
        <line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{pad_l+plot_w}" y2="{pad_t+plot_h}" stroke="var(--primary)" stroke-width="1.2" />
        {"".join(bars_html)}
        {"".join(labels_html)}
    </svg>
    """
    
    legend_div = f'<div class="chart-legend-row">{"".join(legend_html)}</div>'
    
    if takeaways and isinstance(takeaways, list):
        takeaway_html = "".join(f"<li>{_esc(t)}</li>" for t in takeaways)
        return _head(slide) + f"""
        <div class="col-growth-container">
            <div class="col-growth-chart">
                {chart_svg}
                {legend_div}
            </div>
            <div class="col-growth-pane">
                <div class="takeaway-pane-header">Key Takeaways</div>
                <ul>{takeaway_html}</ul>
            </div>
        </div>
        """
    else:
        return _head(slide) + f"""
        <div class="col-growth-container full-canvas">
            <div class="col-growth-chart">
                {chart_svg}
                {legend_div}
            </div>
        </div>
        """


# --- 39. grouped_column_chart (그룹 세로막대 차트) --------------------------

def r_grouped_column_chart(slide: dict, f: dict) -> str:
    categories = f.get("categories")
    series = f.get("series")
    if not categories or not series or not isinstance(categories, list) or not isinstance(series, list):
        return _head(slide) + _body_fallback(slide)
        
    w, h = 500, 250
    pad_l, pad_r, pad_t, pad_b = 40, 20, 35, 30
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    
    n_cats = len(categories)
    n_series = len(series)
    
    group_w = (plot_w / n_cats) * 0.8
    gap = (plot_w / n_cats) * 0.2
    bar_w = group_w / n_series
    
    all_vals = []
    for s in series:
        all_vals.extend([float(v) for v in (s.get("values") or [])])
    max_val = max(all_vals) * 1.15 if all_vals else 100
    if max_val <= 0: max_val = 100
    
    colors = [
        "var(--primary)",
        "var(--c-bright-blue)",
        "var(--c-mid-blue)",
        "var(--c-light-blue)",
        "var(--c-rule-gray)"
    ]
    
    bars_html = []
    labels_html = []
    
    for c_idx in range(n_cats):
        gx = pad_l + c_idx * (group_w + gap) + gap/2
        
        for s_idx, s in enumerate(series):
            vals = s.get("values") or []
            val = float(vals[c_idx]) if c_idx < len(vals) else 0.0
            
            bx = gx + s_idx * bar_w
            bh = (val / max_val) * plot_h
            by = pad_t + plot_h - bh
            color = colors[s_idx % len(colors)]
            
            bars_html.append(f"""
            <rect x="{bx}" y="{by}" width="{bar_w-1}" height="{bh}" fill="{color}" rx="1" />
            <text x="{bx+(bar_w-1)/2}" y="{by-4}" text-anchor="middle" font-family="Arial" font-size="7" font-weight="700" fill="var(--c-text-dark)">{val:g}</text>
            """)
            
        labels_html.append(f"""
        <text x="{gx+group_w/2}" y="{pad_t+plot_h+16}" text-anchor="middle" font-family="Arial" font-size="9" fill="var(--muted)">{_esc(categories[c_idx])}</text>
        """)
        
    legend_html = []
    for s_idx, s in enumerate(series):
        color = colors[s_idx % len(colors)]
        name = _esc(s.get("name", ""))
        legend_html.append(f"""
        <span class="chart-legend-item">
            <span class="chart-legend-color" style="background: {color};"></span>
            <span class="chart-legend-label">{name}</span>
        </span>
        """)
        
    chart_svg = f"""
    <svg viewBox="0 0 {w} {h}" class="growth-chart-svg">
        <line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{pad_l+plot_w}" y2="{pad_t+plot_h}" stroke="var(--primary)" stroke-width="1.2" />
        {"".join(bars_html)}
        {"".join(labels_html)}
    </svg>
    """
    
    return _head(slide) + f"""
    <div class="col-growth-container full-canvas">
        <div class="col-growth-chart">
            {chart_svg}
            <div class="chart-legend-row">
                {"".join(legend_html)}
            </div>
        </div>
    </div>
    """


# --- 40. line_chart (꺾은선 차트) --------------------------------------------

def r_line_chart(slide: dict, f: dict) -> str:
    categories = f.get("categories")
    series = f.get("series")
    if not categories or not series or not isinstance(categories, list) or not isinstance(series, list):
        return _head(slide) + _body_fallback(slide)
        
    w, h = 500, 250
    pad_l, pad_r, pad_t, pad_b = 45, 25, 35, 30
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    
    n_pts = len(categories)
    
    all_vals = []
    for s in series:
        all_vals.extend([float(v) for v in (s.get("values") or [])])
    max_val = max(all_vals) * 1.15 if all_vals else 100
    if max_val <= 0: max_val = 100
    
    color_map = {
        "navy": "var(--primary)",
        "blue": "var(--c-bright-blue)",
        "mid_blue": "var(--c-mid-blue)",
        "light_blue": "var(--c-light-blue)",
        "royal": "var(--primary)",
        "amber": "var(--c-status-amber)",
        "green": "var(--c-status-green)",
        "red": "var(--c-status-red)"
    }
    
    default_colors = [
        "var(--primary)",
        "var(--c-bright-blue)",
        "var(--c-mid-blue)",
        "var(--c-light-blue)",
        "var(--c-status-amber)"
    ]
    
    lines_html = []
    markers_html = []
    labels_html = []
    legend_html = []
    
    show_markers = f.get("show_markers", True)
    val_series_show = f.get("show_values_for") or []
    
    for s_idx, s in enumerate(series):
        name = _esc(s.get("name", ""))
        vals = s.get("values") or []
        s_color_key = s.get("color")
        color = color_map.get(s_color_key, default_colors[s_idx % len(default_colors)])
        
        pts = []
        for i, val in enumerate(vals):
            if i >= n_pts:
                break
            px = pad_l + i * (plot_w / (n_pts - 1 if n_pts > 1 else 1))
            py = pad_t + plot_h - (float(val) / max_val) * plot_h
            pts.append((px, py, float(val)))
            
        path_d = " ".join(f"{'M' if idx==0 else 'L'} {px} {py}" for idx, (px, py, _) in enumerate(pts))
        if path_d:
            lines_html.append(f'<path d="{path_d}" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />')
            
        for i, (px, py, val) in enumerate(pts):
            if show_markers:
                markers_html.append(f'<circle cx="{px}" cy="{py}" r="3.5" fill="{color}" stroke="var(--c-white, #fff)" stroke-width="1" />')
            if name in val_series_show or not val_series_show:
                markers_html.append(f'<text x="{px}" y="{py-6}" text-anchor="middle" font-family="Arial" font-size="7.5" font-weight="700" fill="var(--c-text-dark)">{val:g}</text>')
                
        legend_html.append(f"""
        <span class="chart-legend-item">
            <span class="chart-legend-color" style="height:3px; width:15px; border-radius:0; background: {color}; display:inline-block; vertical-align:middle; margin-right:5px;"></span>
            <span class="chart-legend-label">{name}</span>
        </span>
        """)
        
    for i, cat in enumerate(categories):
        px = pad_l + i * (plot_w / (n_pts - 1 if n_pts > 1 else 1))
        labels_html.append(f'<text x="{px}" y="{pad_t+plot_h+16}" text-anchor="middle" font-family="Arial" font-size="9" fill="var(--muted)">{_esc(cat)}</text>')
        
    chart_svg = f"""
    <svg viewBox="0 0 {w} {h}" class="growth-chart-svg">
        <line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{pad_l+plot_w}" y2="{pad_t+plot_h}" stroke="var(--primary)" stroke-width="1.2" />
        {"".join(lines_html)}
        {"".join(markers_html)}
        {"".join(labels_html)}
    </svg>
    """
    
    return _head(slide) + f"""
    <div class="col-growth-container full-canvas">
        <div class="col-growth-chart">
            {chart_svg}
            <div class="chart-legend-row">
                {"".join(legend_html)}
            </div>
        </div>
    </div>
    """


# --- Export ---------------------------------------------------------------

LAYOUTS = {
    # 스타터 6종 (LO-1)
    "dark_navy_summary": r_dark_navy_summary,
    "kpi_dashboard": r_kpi_dashboard,
    "comparison_table": r_comparison_table,
    "comparison_table_mck": r_comparison_table,
    "process_flow_horizontal": r_process_flow_horizontal,
    "funnel": r_funnel,
    "column_comparison": r_column_comparison,
    
    # 추가 6종 (LO-2)
    "executive_summary_takeaways": r_executive_summary_takeaways,
    "assessment_table": r_assessment_table,
    "growth_share": r_growth_share,
    "prioritization_matrix": r_prioritization_matrix,
    "issue_tree": r_issue_tree,
    "gantt_timeline": r_gantt_timeline,
    
    # 신규 28종 (LO-4)
    "executive_summary_paragraph": r_executive_summary_paragraph,
    "bubble_chart": r_bubble_chart,
    "bubble_chart_takeaways": r_bubble_chart_takeaways,
    "column_simple_growth": r_column_simple_growth,
    "column_split_growth": r_column_split_growth,
    "column_historic_forecast": r_column_historic_forecast,
    "three_trends_icons": r_three_trends_icons,
    "three_trends_table": r_three_trends_table,
    "three_trends_numbered": r_three_trends_numbered,
    "five_key_areas": r_five_key_areas,
    "overview_areas": r_overview_areas,
    "org_chart": r_org_chart,
    "project_team_circles": r_project_team_circles,
    "team_chart": r_team_chart,
    "phases_chevron_3": r_phases_chevron_3,
    "phases_table_4": r_phases_table_4,
    "waves_timeline_4": r_waves_timeline_4,
    "process_activities": r_process_activities,
    "cover_slide": r_cover_slide,
    "cover": r_cover_slide,
    "section_divider": r_section_divider,
    "agenda": r_agenda,
    "stat_hero": r_stat_hero,
    "big_number": r_stat_hero,
    "quote_slide": r_quote_slide,
    "quote": r_quote_slide,
    "option_compare": r_comparison_table,
    "pros_cons": r_pros_cons,
    "two_column_compare": r_two_column_compare,
    "before_after": r_two_column_compare,
    "stacked_column_chart": r_stacked_column_chart,
    "stacked_column": r_stacked_column_chart,
    "grouped_column_chart": r_grouped_column_chart,
    "grouped_column": r_grouped_column_chart,
    "line_chart": r_line_chart
}

CSS = """
/* McKinsey Custom layouts CSS */

/* 1. Dark navy cover overrides */
.mck-dark-navy-container {
    position: absolute;
    top: 0;
    left: 0;
    width: 100vw;
    height: 100vh;
    background: var(--c-section-cover, var(--c-deep-navy));
    color: var(--c-white, #fff);
    padding: 8vh 8vw;
    display: flex;
    flex-direction: column;
    justify-content: center;
    box-sizing: border-box;
    z-index: 10;
}
.mck-dark-navy-eyebrow {
    position: absolute;
    top: 5vh;
    right: 6vw;
    font-size: var(--type-small);
    color: var(--accent);
    font-weight: 700;
    letter-spacing: 0.05em;
    text-transform: uppercase;
}
.mck-dark-navy-body {
    font-size: calc(var(--type-title) * 0.7);
    font-weight: 800;
    line-height: 1.45;
    max-width: 85%;
}
.mck-dark-navy-body strong {
    color: var(--accent);
    font-weight: 900;
}
.mck-dark-navy-corner {
    position: absolute;
    bottom: 3vh;
    left: 6vw;
    font-size: var(--type-footer);
    color: var(--c-gray-line, #ccc);
    opacity: 0.7;
}

/* 2. KPI Dashboard grid */
.kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 1.5vw;
    margin-top: 2vh;
}
.kpi-tile {
    background: var(--c-soft-gray);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 1.5em;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 4px 10px rgba(0, 0, 0, 0.02);
}
.kpi-label {
    font-size: var(--type-small);
    color: var(--muted);
    font-weight: 700;
    margin-bottom: 0.5em;
}
.kpi-value {
    font-size: calc(var(--type-section) * 1.1);
    font-weight: 800;
    color: var(--primary);
    margin-bottom: 0.3em;
}
.kpi-footer {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: var(--type-small);
    margin-top: auto;
}
.kpi-delta {
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 4px;
    font-size: 11px;
}
.kpi-delta.up { color: var(--c-status-green); background: color-mix(in srgb, var(--c-status-green) 10%, var(--paper)); }
.kpi-delta.down { color: var(--c-status-red); background: color-mix(in srgb, var(--c-status-red) 10%, var(--paper)); }
.kpi-delta.flat { color: var(--muted); background: rgba(0, 0, 0, 0.05); }
.kpi-context {
    color: var(--muted);
    font-size: 11px;
}

/* 3. Comparison table */
.comp-container {
    margin-top: 2vh;
    width: 100%;
    overflow-x: auto;
}
.comp-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
}
.comp-table th, .comp-table td {
    padding: 10px;
    border: 1px solid var(--line);
    text-align: center;
}
.comp-crit-header, .comp-crit {
    font-weight: 700;
    text-align: left !important;
    background: var(--c-soft-gray);
    width: 25%;
}
.comp-col.recommended, .comp-val.recommended {
    background: rgba(46, 155, 214, 0.05);
    border-left: 2px solid var(--c-bright-blue);
    border-right: 2px solid var(--c-bright-blue);
}
.rec-badge {
    background: var(--c-bright-blue);
    color: var(--c-white, #fff);
    font-size: 9px;
    padding: 2px 6px;
    border-radius: 4px;
    display: inline-block;
    margin-bottom: 5px;
    font-weight: 700;
}
.harvey-ball {
    width: 18px;
    height: 18px;
    vertical-align: middle;
}
.comp-note {
    font-size: 10px;
    color: var(--muted);
    margin-top: 4px;
}

/* 4. Process flow horizontal */
.flow-container {
    display: flex;
    gap: 1vw;
    margin-top: 3vh;
}
.flow-step {
    flex: 1;
    display: flex;
    flex-direction: column;
}
.flow-chevron {
    color: var(--c-white, #fff);
    padding: 12px;
    font-weight: 700;
    border-radius: 4px;
    display: flex;
    flex-direction: column;
    gap: 4px;
    box-shadow: 0 4px 6px rgba(0,0,0,0.05);
}
.flow-num {
    font-size: 10px;
    text-transform: uppercase;
    opacity: 0.8;
}
.flow-name {
    font-size: var(--type-small);
}
.flow-desc {
    margin-top: 10px;
    font-size: 11px;
    color: var(--ink);
    line-height: 1.4;
}

/* 5. Funnel */
.funnel-container {
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin-top: 3vh;
}
.funnel-row {
    display: flex;
    align-items: center;
    width: 100%;
}
.funnel-bar-wrapper {
    display: flex;
    justify-content: center;
}
.funnel-bar {
    color: var(--c-white, #fff);
    padding: 10px 20px;
    border-radius: 4px;
    font-weight: 700;
    display: flex;
    justify-content: space-between;
    align-items: center;
    width: 100%;
    box-shadow: 0 2px 5px rgba(0,0,0,0.05);
}
.funnel-name {
    font-size: var(--type-small);
}
.funnel-val {
    font-size: var(--type-small);
    background: rgba(255, 255, 255, 0.2);
    padding: 2px 8px;
    border-radius: 4px;
}
.funnel-info {
    flex: 1;
    padding-left: 20px;
}
.funnel-desc {
    font-size: var(--type-body);
    color: var(--ink);
}

/* 6. Column comparison */
.mck-col-layout {
    display: flex;
    gap: 2vw;
    margin-top: 2vh;
}
.mck-col-layout.single {
    display: block;
}
.mck-chart {
    flex: 7;
    height: 40vh;
    display: flex;
    align-items: flex-end;
    gap: 1.5vw;
    border-bottom: 2px solid var(--primary);
    padding-bottom: 5px;
}
.mck-col-layout.single .mck-chart {
    max-width: 600px;
    margin: 0 auto;
}
.mck-bar {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    height: 100%;
    justify-content: flex-end;
}
.mck-bar-wrapper {
    width: 100%;
    height: 80%;
    display: flex;
    align-items: flex-end;
    background: var(--c-soft-gray);
    border-radius: 4px 4px 0 0;
}
.bar-fill {
    width: 100%;
    background: var(--primary);
    border-radius: 2px 2px 0 0;
    transition: height 0.3s ease;
}
.bar-fill.focus {
    background: var(--c-bright-blue);
}
.bar-val {
    font-size: 11px;
    font-weight: 700;
    margin-bottom: 5px;
    color: var(--muted);
}
.bar-val.focus {
    color: var(--c-bright-blue);
}
.bar-label {
    font-size: 11px;
    margin-top: 8px;
    color: var(--ink);
    text-align: center;
}
.mck-takeaways {
    flex: 3;
    background: var(--paper);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 1.5em;
}
.mck-takeaways ul {
    margin: 0;
    padding-left: 1.2em;
}
.mck-takeaways li {
    font-size: 12px;
    color: var(--ink);
    line-height: 1.5;
    margin-bottom: 0.8em;
}

/* 7. Executive summary takeaways */
.summary-takeaways-container {
    margin-top: 2vh;
}
.summary-sections-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
    gap: 2vw;
}
.summary-section {
    background: var(--paper);
    border-top: 3px solid var(--primary);
    padding: 1em 0;
}
.summary-takeaway {
    font-size: var(--type-small);
    font-weight: 800;
    color: var(--primary);
    margin: 0 0 10px 0;
}
.summary-bullets {
    margin: 0;
    padding-left: 1.2em;
}
.summary-bullets li {
    font-size: 11px;
    line-height: 1.5;
    color: var(--ink);
    margin-bottom: 6px;
}
.summary-conclusion {
    margin-top: 3vh;
    padding: 1em;
    background: color-mix(in srgb, var(--accent) 8%, var(--paper));
    border: 1px solid var(--accent);
    border-radius: 6px;
    font-size: var(--type-body);
    color: var(--primary);
}

/* 8. Assessment table */
.assess-container {
    margin-top: 2vh;
}
.assess-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 11px;
}
.assess-table th, .assess-table td {
    padding: 8px 10px;
    border-bottom: 1px solid var(--line);
    text-align: left;
}
.assess-table th {
    background: var(--primary);
    color: var(--paper);
    font-weight: 700;
}
.assess-cat-row td {
    font-weight: 800;
    background: var(--c-soft-gray);
    color: var(--primary);
    font-size: 12px;
}
.assess-kpi {
    font-weight: 700;
}
.status-badge {
    display: inline-block;
    padding: 4px 10px;
    border-radius: 4px;
    font-size: 11px;
    font-weight: 700;
    color: var(--paper);
    text-align: center;
    min-width: 60px;
}
.status-badge.status-green { background: var(--c-status-green); }
.status-badge.status-amber { background: var(--c-status-amber); }
.status-badge.status-red { background: var(--c-status-red); }

/* 9. BCG Growth Share Matrix */
.bcg-container {
    margin-top: 1.5vh;
    height: 46vh;
    display: flex;
    flex-direction: column;
}
.bcg-chart-area {
    flex: 1;
    position: relative;
    border: 2px solid var(--primary);
    background: var(--paper);
}
.bcg-quadrant {
    position: absolute;
    width: 50%;
    height: 50%;
    display: flex;
    align-items: flex-start;
    padding: 10px;
    box-sizing: border-box;
}
.q-top-left { top: 0; left: 0; }
.q-top-right { top: 0; left: 50%; }
.q-bottom-left { top: 50%; left: 0; }
.q-bottom-right { top: 50%; left: 50%; }
.bcg-quad-title {
    font-size: 9px;
    font-weight: 800;
    text-transform: uppercase;
    color: var(--c-grid-gray);
}
.bcg-line-h {
    position: absolute;
    top: 50%;
    left: 0;
    width: 100%;
    height: 1px;
    background: var(--c-grid-gray);
}
.bcg-line-v {
    position: absolute;
    left: 50%;
    top: 0;
    width: 1px;
    height: 100%;
    background: var(--c-grid-gray);
}
.bcg-bubble {
    position: absolute;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--paper);
    font-weight: 700;
    box-shadow: 0 4px 8px rgba(0,0,0,0.15);
    z-index: 2;
    transform: translate(0, 0);
    text-align: center;
}
.bcg-bubble-col-0 { background: var(--primary); }
.bcg-bubble-col-1 { background: var(--accent); }
.bcg-bubble-col-2 { background: var(--c-bright-blue); }
.bcg-bubble-col-3 { background: var(--c-mid-blue); }
.bcg-bubble-name {
    font-size: 10px;
    padding: 4px;
}
.bcg-axes-labels {
    display: flex;
    justify-content: space-between;
    font-size: 10px;
    font-weight: 700;
    margin-top: 8px;
    color: var(--primary);
}
.bcg-axis-y {
    transform: rotate(-90deg) translate(-100px, -400px);
    transform-origin: left top;
    position: absolute;
}

/* 10. Prioritization Matrix */
.pri-matrix-container {
    margin-top: 1.5vh;
    display: flex;
    align-items: stretch;
    gap: 1.5vw;
}
.pri-label-y {
    writing-mode: vertical-lr;
    transform: rotate(180deg);
    text-align: center;
    font-size: 10px;
    font-weight: 700;
    color: var(--primary);
}
.pri-grid-wrapper {
    flex: 1;
}
.pri-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    grid-template-rows: repeat(3, 90px);
    gap: 4px;
    background: var(--c-grid-gray);
    padding: 4px;
    border-radius: 4px;
}
.pri-cell {
    background: var(--paper);
    padding: 8px;
    display: flex;
    flex-wrap: wrap;
    align-content: flex-start;
    gap: 4px;
    overflow-y: auto;
}
.pri-cell.hot-cell {
    background: color-mix(in srgb, var(--accent) 8%, var(--paper));
    border: 2px solid var(--accent);
}
.pri-chip {
    padding: 3px 8px;
    border-radius: 20px;
    font-size: 10px;
    font-weight: 700;
    color: var(--paper);
    box-shadow: 0 2px 4px rgba(0,0,0,0.04);
}
.pri-status-green { background: var(--c-status-green); }
.pri-status-amber { background: var(--c-status-amber); }
.pri-status-red { background: var(--c-status-red); }

.pri-labels-x {
    display: flex;
    justify-content: space-around;
    padding-top: 8px;
    font-weight: 700;
    font-size: 10px;
    color: var(--primary);
}

/* 11. Issue Tree */
.tree-container {
    margin-top: 2vh;
    display: flex;
    align-items: center;
    gap: 2vw;
}
.tree-root-wrapper {
    flex: 1.5;
}
.tree-root-node {
    background: var(--primary);
    color: var(--paper);
    padding: 12px;
    border-radius: 6px;
    font-weight: 800;
    font-size: 12px;
    text-align: center;
    box-shadow: 0 4px 8px rgba(0,0,0,0.05);
}
.tree-branches-wrapper {
    flex: 8.5;
    display: flex;
    flex-direction: column;
    gap: 1.5vh;
    border-left: 2px solid var(--primary);
    padding-left: 1.5vw;
}
.tree-main-branch {
    display: flex;
    align-items: center;
    gap: 1.5vw;
}
.tree-main-node {
    background: var(--c-bright-blue);
    color: var(--paper);
    padding: 8px 14px;
    border-radius: 4px;
    font-weight: 700;
    font-size: 11px;
    white-space: nowrap;
    box-shadow: 0 2px 5px rgba(0,0,0,0.03);
}
.tree-secondaries {
    display: flex;
    flex-direction: column;
    gap: 1.5vh;
    border-left: 1.5px dashed var(--line);
    padding-left: 1.5vw;
}
.tree-sec-branch {
    display: flex;
    align-items: center;
    gap: 1vw;
}
.tree-sec-node {
    background: var(--paper);
    border: 1px solid var(--line);
    color: var(--ink);
    padding: 0.6em 1em;
    border-radius: 4px;
    font-weight: 600;
    font-size: 12px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.02);
    white-space: nowrap;
}
.tree-underlyings {
    display: flex;
    flex-direction: column;
    gap: 4px;
}
.tree-under-node {
    font-size: 11px;
    color: var(--muted);
    background: var(--c-soft-gray);
    padding: 2px 8px;
    border-radius: 2px;
    white-space: nowrap;
}

/* 12. Gantt Timeline */
.gantt-container {
    margin-top: 1.5vh;
    width: 100%;
    overflow-x: auto;
}
.gantt-grid {
    display: grid;
    gap: 6px;
    align-items: center;
}
.gantt-hdr {
    background: var(--primary);
    color: var(--paper);
    font-weight: 700;
    padding: 0.6em;
    text-align: center;
    font-size: var(--type-small);
}
.gantt-hdr:first-child {
    text-align: left;
}
.gantt-cell-name {
    font-weight: 700;
    color: var(--primary);
    font-size: var(--type-small);
    padding-right: 10px;
    white-space: nowrap;
}
.gantt-cell-name.font-small {
    font-size: 11px;
}
.gantt-cell-mile {
    display: flex;
    justify-content: center;
}
.gantt-milestone {
    color: var(--accent);
    font-weight: 800;
    font-size: 11px;
    white-space: nowrap;
    background: color-mix(in srgb, var(--accent) 8%, var(--paper));
    padding: 3px 6px;
    border-radius: 4px;
    border: 1px solid var(--accent);
}
.gantt-bar-row {
    position: relative;
    height: 30px;
    display: flex;
    align-items: center;
}
.gantt-row-grid {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    display: grid;
    pointer-events: none;
}
.gantt-grid-line {
    border-right: 1px solid color-mix(in srgb, var(--ink) 5%, transparent);
    height: 100%;
}
.gantt-bar {
    height: 16px;
    border-radius: 8px;
    z-index: 2;
    box-shadow: 0 2px 4px rgba(0,0,0,0.08);
}
.gantt-bar-blue_light { background: var(--c-light-blue); }
.gantt-bar-blue_dark { background: var(--c-mid-blue); }
.gantt-bar-royal { background: var(--primary); }

/* 13. Executive Summary Paragraph */
.sum-para-container {
    margin-top: 2vh;
    padding: 1.5em;
    border: 1px dashed var(--line);
    border-radius: 6px;
    background: var(--c-soft-gray);
}
.sum-para-subtitle {
    font-size: var(--type-small);
    font-weight: 700;
    color: var(--primary);
    margin-bottom: 1em;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}
.sum-para-text {
    font-size: var(--type-body);
    line-height: 1.6;
    color: var(--ink);
    margin-bottom: 0.8em;
}
.sum-para-text:last-child {
    margin-bottom: 0;
}

/* 14. Bubble Chart */
.bubble-chart-container {
    margin-top: 1.5vh;
    width: 100%;
    display: flex;
    justify-content: center;
}
.bubble-chart-svg {
    width: 90%;
    max-width: 680px;
    height: auto;
}

/* 15. Bubble Chart Takeaways */
.bubble-takeaway-container {
    margin-top: 1.5vh;
    display: flex;
    gap: 2vw;
    align-items: flex-start;
}
.bubble-takeaway-chart {
    flex: 7;
}
.bubble-takeaway-pane {
    flex: 3;
    background: var(--c-soft-gray);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 1.2em;
    box-shadow: 0 4px 8px rgba(0,0,0,0.01);
}
.takeaway-pane-header {
    font-size: 11px;
    font-weight: 800;
    text-transform: uppercase;
    color: var(--primary);
    margin-bottom: 0.8em;
    border-bottom: 1px solid var(--line);
    padding-bottom: 4px;
}
.bubble-takeaway-pane ul {
    margin: 0;
    padding-left: 1.2em;
}
.bubble-takeaway-pane li {
    font-size: 11px;
    line-height: 1.5;
    color: var(--ink);
    margin-bottom: 0.6em;
}

/* 16. Column Charts with Growth Arrows */
.col-growth-container {
    margin-top: 1.5vh;
    display: flex;
    gap: 2vw;
    align-items: flex-start;
}
.col-growth-container.full-canvas {
    display: block;
}
.col-growth-chart {
    flex: 7;
}
.col-growth-container.full-canvas .col-growth-chart {
    max-width: 600px;
    margin: 0 auto;
}
.col-growth-pane {
    flex: 3;
    background: var(--c-soft-gray);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 1.2em;
}
.col-growth-pane ul {
    margin: 0;
    padding-left: 1.2em;
}
.col-growth-pane li {
    font-size: 11px;
    line-height: 1.5;
    color: var(--ink);
    margin-bottom: 0.6em;
}
.growth-chart-svg {
    width: 100%;
    height: auto;
}
.chart-legend-row {
    display: flex;
    justify-content: center;
    gap: 1.5vw;
    margin-top: 10px;
}
.chart-legend-item {
    display: flex;
    align-items: center;
    gap: 6px;
}
.chart-legend-color {
    width: 10px;
    height: 10px;
    border-radius: 2px;
}
.chart-legend-label {
    font-size: 9px;
    font-weight: 700;
    color: var(--muted);
}

/* 17. Three Trends Icons */
.trends-icons-container {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 2vw;
    margin-top: 3vh;
}
.trend-card {
    background: var(--paper);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 1.5em;
    box-shadow: 0 4px 10px rgba(0,0,0,0.02);
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
}
.trend-icon-circle {
    width: 50px;
    height: 50px;
    border-radius: 50%;
    background: color-mix(in srgb, var(--primary) 8%, var(--paper));
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: var(--type-section);
    margin-bottom: 1em;
}
.trend-card-label {
    font-size: var(--type-body);
    font-weight: 800;
    color: var(--primary);
    margin-bottom: 1em;
}
.trend-card-bullets {
    text-align: left;
    margin: 0;
    padding-left: 1.2em;
    width: 100%;
}
.trend-card-bullets li {
    font-size: 11px;
    line-height: 1.5;
    color: var(--ink);
    margin-bottom: 0.5em;
}

/* 18. Three Trends Table */
.trends-table-container {
    margin-top: 2.5vh;
    border: 1px solid var(--line);
    border-radius: 6px;
    overflow: hidden;
}
.trends-table-header {
    display: grid;
    grid-template-columns: 150px 1fr 1fr;
    background: var(--primary);
    color: var(--paper);
    font-weight: 700;
    font-size: var(--type-small);
}
.trend-hdr-cell {
    padding: 0.8em 1.2em;
}
.trend-table-row {
    display: grid;
    grid-template-columns: 150px 1fr 1fr;
    border-bottom: 1px solid var(--line);
    background: var(--paper);
}
.trend-table-row:last-child {
    border-bottom: none;
}
.trend-table-cell-name {
    padding: 1.2em;
    display: flex;
    align-items: center;
}
.trend-name-pill {
    background: var(--c-bright-blue);
    color: var(--paper);
    padding: 4px 10px;
    border-radius: 20px;
    font-size: 11px;
    font-weight: 700;
    text-align: center;
    width: 100%;
}
.trend-table-cell-desc, .trend-table-cell-exs {
    padding: 1.2em;
}
.trend-table-cell-desc ul, .trend-table-cell-exs ul {
    margin: 0;
    padding-left: 1.2em;
}
.trend-table-cell-desc li, .trend-table-cell-exs li {
    font-size: 11px;
    line-height: 1.5;
    color: var(--ink);
    margin-bottom: 0.4em;
}

/* 19. Three Trends Numbered */
.trends-num-container {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 2vw;
    margin-top: 3vh;
}
.trend-card-num {
    position: relative;
    background: var(--paper);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 1.8em;
    overflow: hidden;
}
.trend-num-bg {
    position: absolute;
    top: -10px;
    right: -10px;
    font-size: 80px;
    font-weight: 900;
    color: color-mix(in srgb, var(--ink) 3%, transparent);
    line-height: 1;
    pointer-events: none;
}
.trend-card-label-num {
    font-size: var(--type-body);
    font-weight: 800;
    color: var(--primary);
    margin-bottom: 1.2em;
    display: flex;
    align-items: center;
    gap: 8px;
}
.trend-num-badge {
    background: var(--c-bright-blue);
    color: var(--paper);
    font-size: 10px;
    font-weight: 800;
    padding: 2px 6px;
    border-radius: 4px;
}
.trend-card-bullets-num {
    margin: 0;
    padding-left: 1.2em;
}
.trend-card-bullets-num li {
    font-size: 11px;
    line-height: 1.5;
    color: var(--ink);
    margin-bottom: 0.5em;
}

/* 20. Five Key Areas */
.five-areas-container {
    margin-top: 2.5vh;
    border: 1px solid var(--line);
    border-radius: 6px;
    overflow: hidden;
}
.five-areas-row {
    display: grid;
    grid-template-columns: 180px 40px 1fr;
    align-items: center;
    padding: 0.8em 1.5em;
    background: var(--paper);
}
.five-areas-row.zebra-light {
    background: var(--c-soft-gray);
}
.five-areas-name {
    display: flex;
}
.five-areas-pill {
    background: var(--primary);
    color: var(--paper);
    padding: 4px 12px;
    border-radius: 4px;
    font-size: 11px;
    font-weight: 700;
    white-space: nowrap;
}
.five-areas-arrow {
    color: var(--c-bright-blue);
    font-weight: 700;
    font-size: var(--type-section);
}
.five-areas-desc {
    font-size: 11px;
    color: var(--ink);
}

/* 21. Overview Areas */
.overview-areas-layout {
    margin-top: 2vh;
    display: flex;
    flex-direction: column;
    gap: 2vh;
}
.overview-areas-grid {
    display: flex;
    gap: 1vw;
    width: 100%;
}
.overview-area-card {
    flex: 1;
    background: var(--paper);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 1em;
    box-shadow: 0 2px 5px color-mix(in srgb, var(--ink) 1%, transparent);
}
.overview-area-header {
    display: flex;
    align-items: center;
    gap: 6px;
    border-bottom: 1.5px solid var(--primary);
    padding-bottom: 6px;
    margin-bottom: 8px;
}
.overview-area-letter {
    background: var(--c-bright-blue);
    color: var(--paper);
    width: 18px;
    height: 18px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 10px;
    font-weight: 800;
}
.overview-area-name {
    font-size: 11px;
    font-weight: 800;
    color: var(--primary);
}
.overview-area-bullets {
    margin: 0;
    padding-left: 1.1em;
}
.overview-area-bullets li {
    font-size: 10.5px;
    line-height: 1.45;
    color: var(--ink);
    margin-bottom: 0.4em;
}
.overview-callout-tag {
    align-self: flex-start;
    background: var(--c-bright-blue);
    color: var(--paper);
    font-size: 10px;
    font-weight: 800;
    padding: 4px 10px;
    border-radius: 2px;
    text-transform: uppercase;
}

/* 22. Org Chart */
.org-chart-container {
    margin-top: 2.5vh;
    display: flex;
    flex-direction: column;
    align-items: center;
}
.org-ceo-row {
    margin-bottom: 12px;
}
.org-ceo-node {
    background: var(--primary);
    color: var(--paper);
    padding: 8px 20px;
    border-radius: 6px;
    font-weight: 700;
    font-size: var(--type-small);
    box-shadow: 0 4px 6px rgba(0,0,0,0.05);
}
.org-ceo-connector {
    width: 2px;
    height: 18px;
    background: var(--c-grid-gray);
    margin-bottom: 12px;
}
.org-branches-row {
    display: flex;
    gap: 1.5vw;
    justify-content: center;
    width: 100%;
}
.org-branch {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    border-top: 2px solid var(--c-grid-gray);
    padding-top: 12px;
}
.org-head-node {
    background: var(--c-bright-blue);
    color: var(--paper);
    padding: 6px 14px;
    border-radius: 4px;
    font-weight: 700;
    font-size: 11px;
    margin-bottom: 10px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.03);
}
.org-reports-container {
    display: flex;
    flex-direction: column;
    gap: 6px;
    width: 100%;
    align-items: center;
}
.org-report-node {
    background: var(--paper);
    border: 1px solid var(--line);
    color: var(--ink);
    padding: 4px 10px;
    border-radius: 2px;
    font-size: 10px;
    text-align: center;
    width: 90%;
    max-width: 120px;
}

/* 23. Project Team Circles */
.team-circles-container {
    margin-top: 2.5vh;
    display: flex;
    gap: 3vw;
    background: var(--c-soft-gray);
    border-radius: 8px;
    padding: 1.8em;
    align-items: center;
}
.team-leader-pane {
    flex: 3;
    display: flex;
    flex-direction: column;
    align-items: center;
    background: var(--paper);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 1.5em;
    text-align: center;
    box-shadow: 0 4px 8px rgba(0,0,0,0.03);
}
.team-leader-icon-circle {
    width: 60px;
    height: 60px;
    border-radius: 50%;
    background: var(--primary);
    color: var(--paper);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 24px;
    margin-bottom: 0.8em;
}
.team-leader-label {
    font-size: 9px;
    font-weight: 800;
    color: var(--c-bright-blue);
    text-transform: uppercase;
    margin-bottom: 4px;
}
.team-leader-name {
    font-size: var(--type-small);
    font-weight: 800;
    color: var(--primary);
}
.team-leader-desc {
    font-size: 11px;
    color: var(--muted);
    margin-top: 4px;
}
.team-members-pane {
    flex: 7;
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 1vw;
}
.team-member-circle-card {
    background: var(--paper);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 1em;
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
}
.team-member-icon-circle {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    background: var(--c-bright-blue);
    color: var(--paper);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 16px;
    margin-bottom: 6px;
}
.team-member-name {
    font-size: 11px;
    font-weight: 800;
    color: var(--primary);
}
.team-member-desc {
    font-size: 9.5px;
    color: var(--muted);
    margin-top: 2px;
}

/* 24. Team Chart */
.team-chart-container {
    margin-top: 2vh;
}
.team-chart-project-hdr {
    font-size: var(--type-small);
    font-weight: 800;
    color: var(--primary);
    margin-bottom: 12px;
    text-transform: uppercase;
}
.team-chart-grid {
    display: flex;
    gap: 1vw;
}
.team-chart-col {
    flex: 1;
    background: var(--paper);
    border: 1px solid var(--line);
    border-radius: 6px;
    overflow: hidden;
}
.team-chart-col-hdr {
    background: var(--primary);
    color: var(--paper);
    font-weight: 700;
    font-size: 11px;
    padding: 6px 10px;
    text-align: center;
}
.team-chart-col-desc {
    background: var(--c-soft-gray);
    font-size: 9.5px;
    color: var(--muted);
    padding: 4px 8px;
    text-align: center;
    border-bottom: 1px solid var(--line);
}
.team-chart-col-body {
    padding: 10px;
    display: flex;
    flex-direction: column;
    gap: 6px;
}
.team-chart-role-row {
    display: flex;
    align-items: center;
    gap: 6px;
}
.team-chart-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
}
.team-chart-dot.dot-filled {
    background: var(--c-bright-blue);
}
.team-chart-dot.dot-outline {
    border: 1.5px solid var(--c-bright-blue);
    background: transparent;
}
.team-chart-role-name {
    font-size: 10.5px;
    color: var(--ink);
}

/* 25. Phases Chevron 3 */
.phases-chevron-container {
    margin-top: 2.5vh;
}
.phases-chevron-header {
    display: flex;
    gap: 6px;
    margin-bottom: 12px;
}
.phase-chevron-arrow {
    flex: 1;
    position: relative;
    padding: 10px 10px 10px 24px;
    color: var(--paper);
    font-weight: 700;
}
.phase-chevron-arrow::after {
    content: "";
    position: absolute;
    right: -12px;
    top: 0;
    width: 0;
    height: 0;
    border-top: 25px solid transparent;
    border-bottom: 25px solid transparent;
    border-left: 12px solid transparent;
    z-index: 5;
}
.phase-chevron-arrow::before {
    content: "";
    position: absolute;
    left: 0;
    top: 0;
    width: 0;
    height: 0;
    border-top: 25px solid transparent;
    border-bottom: 25px solid transparent;
    border-left: 12px solid var(--paper);
    z-index: 4;
}
.phase-chevron-arrow:first-child::before {
    display: none;
}
.chevron-p-1 { background: var(--primary); }
.chevron-p-1::after { border-left-color: var(--primary); }
.chevron-p-2 { background: var(--c-bright-blue); }
.chevron-p-2::after { border-left-color: var(--c-bright-blue); }
.chevron-p-3 { background: var(--c-mid-blue); }
.chevron-p-3::after { border-left-color: var(--c-mid-blue); }

.phase-chevron-label {
    font-size: 9px;
    text-transform: uppercase;
    opacity: 0.9;
}
.phase-chevron-title {
    font-size: var(--type-small);
}

.phases-chevron-body {
    display: flex;
    gap: 1vw;
}
.phase-content-card {
    flex: 1;
    background: var(--paper);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 1.2em;
    box-shadow: 0 4px 6px rgba(0,0,0,0.01);
}
.phase-content-timeframe {
    font-size: 10.5px;
    font-weight: 800;
    color: var(--primary);
    margin-bottom: 8px;
}
.phase-content-section-title {
    font-size: 10px;
    text-transform: uppercase;
    color: var(--muted);
    font-weight: 800;
    margin-bottom: 4px;
}
.phase-content-bullets {
    margin: 0 0 12px 0;
    padding-left: 1.2em;
}
.phase-content-bullets li {
    font-size: 11px;
    line-height: 1.45;
    color: var(--ink);
    margin-bottom: 0.4em;
}
.phase-content-people {
    font-size: 10px;
    border-top: 1px solid var(--line);
    padding-top: 6px;
    color: var(--muted);
}

/* 26. Phases Table 4 */
.phases-table-container {
    display: flex;
    gap: 1vw;
    margin-top: 2.5vh;
}
.phase-table-col {
    flex: 1;
    background: var(--c-white, #fff);
    border: 1px solid var(--line);
    border-radius: 6px;
    overflow: hidden;
}
.phase-table-hdr {
    background: var(--primary);
    color: var(--c-white, #fff);
    font-weight: 700;
    font-size: 11px;
    padding: 8px;
    text-align: center;
}
.phase-table-desc {
    background: var(--c-soft-gray);
    font-size: 10px;
    color: var(--muted);
    padding: 6px 10px;
    border-bottom: 1px solid var(--line);
}
.phase-table-section {
    padding: 10px;
}
.phase-table-section-title {
    font-size: 9px;
    font-weight: 800;
    text-transform: uppercase;
    color: var(--primary);
    border-bottom: 1px solid var(--line);
    padding-bottom: 2px;
    margin-bottom: 6px;
}
.phase-table-col ul {
    margin: 0;
    padding-left: 1.1em;
}
.phase-table-col li {
    font-size: 10px;
    line-height: 1.4;
    color: var(--ink);
    margin-bottom: 0.3em;
}
.section-outcomes {
    border-top: 1px dashed var(--line);
}

/* 27. Waves Timeline 4 */
.wave-timeline-container {
    margin-top: 3vh;
}
.wave-timeline-axis-row {
    position: relative;
    height: 60px;
    margin-bottom: 20px;
}
.wave-timeline-line {
    position: absolute;
    top: 10px;
    left: 10%;
    width: 80%;
    height: 4px;
    background: var(--primary);
    z-index: 1;
}
.wave-timeline-line::after {
    content: "";
    position: absolute;
    right: -12px;
    top: -5px;
    width: 0;
    height: 0;
    border-top: 7px solid transparent;
    border-bottom: 7px solid transparent;
    border-left: 12px solid var(--primary);
}
.wave-timeline-nodes-grid {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    z-index: 2;
}
.wave-timeline-node {
    display: flex;
    flex-direction: column;
    align-items: center;
}
.wave-node-dot {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: var(--c-bright-blue);
    border: 4px solid var(--c-white, #fff);
    box-shadow: 0 2px 5px rgba(0,0,0,0.15);
    margin-bottom: 6px;
}
.wave-node-name {
    font-size: 11px;
    font-weight: 800;
    color: var(--primary);
}
.wave-node-tf {
    font-size: 9.5px;
    color: var(--muted);
}
.wave-details-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 1vw;
}
.wave-detail-card {
    background: var(--c-white, #fff);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 1em;
    box-shadow: 0 4px 6px rgba(0,0,0,0.01);
}
.wave-detail-header {
    font-size: 10.5px;
    font-weight: 800;
    color: var(--primary);
    margin-bottom: 8px;
    border-bottom: 1.5px solid var(--c-bright-blue);
    padding-bottom: 4px;
}
.wave-detail-section {
    font-size: 9.5px;
    margin-bottom: 8px;
}
.wave-detail-section:last-child {
    margin-bottom: 0;
}
.wave-detail-section ul {
    margin: 4px 0 0 0;
    padding-left: 1.1em;
}
.wave-detail-section li {
    font-size: 9.5px;
    line-height: 1.4;
    color: var(--ink);
    margin-bottom: 0.2em;
}

/* 28. Process Activities Table */
.proc-activities-container {
    margin-top: 2.5vh;
    border: 1px solid var(--line);
    border-radius: 6px;
    overflow: hidden;
}
.proc-activities-hdr {
    display: grid;
    grid-template-columns: 140px 1fr 180px;
    background: var(--primary);
    color: var(--c-white, #fff);
    font-weight: 700;
    font-size: var(--type-small);
}
.proc-act-hdr-cell {
    padding: 0.8em 1.2em;
}
.proc-act-row {
    display: grid;
    grid-template-columns: 140px 1fr 180px;
    border-bottom: 1px solid var(--line);
    background: var(--c-white, #fff);
    align-items: stretch;
}
.proc-act-row:last-child {
    border-bottom: none;
}
.proc-act-col-step {
    background: var(--c-soft-gray);
    padding: 1.2em;
    display: flex;
    flex-direction: column;
    justify-content: center;
}
.proc-act-step-name {
    font-size: var(--type-body);
    font-weight: 800;
    color: var(--primary);
}
.proc-act-step-sub {
    font-size: 10px;
    color: var(--muted);
    margin-top: 2px;
}
.proc-act-col-bullets {
    padding: 1.2em;
}
.proc-act-col-bullets ul {
    margin: 0;
    padding-left: 1.2em;
}
.proc-act-col-bullets li {
    font-size: 11px;
    line-height: 1.5;
    color: var(--ink);
    margin-bottom: 0.4em;
}
.proc-act-col-milestones {
    padding: 1.2em;
    border-left: 1px dashed var(--line);
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 8px;
}
.proc-act-item {
    font-size: 10px;
    color: var(--ink);
    line-height: 1.35;
}
.proc-act-item strong {
    color: var(--primary);
}

/* 29. Cover Slide */
.cover-slide-container {
    position: absolute;
    top: 0;
    left: 0;
    width: 100vw;
    height: 100vh;
    background: var(--paper);
    padding: 10vh 10vw;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    z-index: 10;
}
.cover-confidential {
    font-size: var(--type-small);
    font-weight: 800;
    color: var(--accent);
    letter-spacing: 0.08em;
}
.cover-main-content {
    margin-top: auto;
    margin-bottom: auto;
    max-width: 75%;
}
.cover-title {
    font-size: calc(var(--type-title) * 1.5);
    font-weight: 800;
    color: var(--primary);
    line-height: 1.25;
    margin: 0 0 10px 0;
}
.cover-subtitle {
    font-size: var(--type-section);
    color: var(--muted);
    font-weight: 400;
}
.cover-footer {
    border-top: 1.5px solid var(--line);
    padding-top: 15px;
    display: flex;
    justify-content: space-between;
    font-size: var(--type-body);
    font-weight: 700;
    color: var(--primary);
}
.cover-side-stripe {
    position: absolute;
    top: 0;
    right: 0;
    width: 2.5vw;
    height: 100%;
    background: var(--primary);
}

/* 30. Section Divider */
.sec-div-container {
    position: absolute;
    top: 0;
    left: 0;
    width: 100vw;
    height: 100vh;
    background: var(--paper);
    display: flex;
    z-index: 10;
}
.sec-div-left-panel {
    width: 30vw;
    height: 100%;
    background: var(--primary);
    display: flex;
    align-items: center;
    justify-content: center;
}
.sec-div-number {
    font-size: 100px;
    font-weight: 900;
    color: var(--c-white, #fff);
}
.sec-div-right-panel {
    width: 70vw;
    height: 100%;
    padding: 10vh 8vw;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    justify-content: center;
}
.sec-div-accent-line {
    width: 80px;
    height: 4px;
    background: var(--accent);
    margin-bottom: 1.5em;
}
.sec-div-title {
    font-size: calc(var(--type-title) * 1.3);
    font-weight: 800;
    color: var(--primary);
    margin: 0 0 8px 0;
    line-height: 1.3;
}
.sec-div-subtitle {
    font-size: var(--type-section);
    color: var(--muted);
}

/* 31. Agenda */
.agenda-slide-container {
    padding-top: 4vh;
}
.agenda-eyebrow {
    font-size: var(--type-small);
    font-weight: 800;
    color: var(--c-bright-blue);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin-bottom: 4px;
}
.agenda-title {
    font-size: var(--type-title);
    font-weight: 800;
    color: var(--primary);
    margin: 0 0 4vh 0;
}
.agenda-rows-list {
    display: flex;
    flex-direction: column;
    gap: 1.5vh;
    max-width: 60%;
}
.agenda-row {
    display: flex;
    align-items: center;
    gap: 1.5vw;
    padding: 10px 15px;
    border-radius: 4px;
    background: transparent;
    transition: all 0.2s ease;
}
.agenda-row.active-row {
    background: var(--c-soft-gray);
}
.agenda-num {
    font-size: var(--type-small);
    font-weight: 800;
    color: var(--c-bright-blue);
}
.agenda-row.active-row .agenda-num {
    color: var(--primary);
}
.agenda-item-text {
    font-size: var(--type-body);
    font-weight: 700;
    color: var(--muted);
}
.agenda-row.active-row .agenda-item-text {
    color: var(--primary);
}

/* 32. Stat Hero */
.stat-hero-container {
    margin-top: 4vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
}
.stat-hero-main {
    margin-bottom: 2vh;
}
.stat-hero-number {
    font-size: 80px;
    font-weight: 900;
    color: var(--primary);
    line-height: 1;
}
.stat-hero-label {
    font-size: var(--type-section);
    font-weight: 800;
    color: var(--c-bright-blue);
    margin-top: 8px;
}
.stat-hero-context {
    font-size: var(--type-body);
    line-height: 1.6;
    color: var(--ink);
    max-width: 60%;
    margin: 0 0 2vh 0;
}
.stat-hero-source {
    font-size: var(--type-footer);
    color: var(--muted);
}

/* 33. Quote Slide */
.quote-slide-container {
    margin-top: 4vh;
    position: relative;
    padding: 0 3vw;
}
.quote-mark {
    position: absolute;
    top: -40px;
    left: 0;
    font-size: 100px;
    font-family: Georgia, serif;
    font-weight: 900;
    color: rgba(0, 0, 0, 0.05);
    line-height: 1;
    user-select: none;
}
.quote-body-text {
    font-size: calc(var(--type-body) * 1.3);
    font-style: italic;
    line-height: 1.55;
    color: var(--primary);
    margin: 0 0 1.5em 0;
}
.quote-divider-line {
    width: 60px;
    height: 2px;
    background: var(--accent);
    margin-bottom: 1em;
}
.quote-attribution {
    display: flex;
    align-items: baseline;
    font-size: 11px;
}
.quote-author-name {
    font-weight: 800;
    color: var(--primary);
}
.quote-author-title {
    color: var(--muted);
}

/* 34. Pros and Cons */
.pros-cons-container {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 3vw;
    margin-top: 2.5vh;
}
.pros-pane, .cons-pane {
    background: var(--c-white, #fff);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 1.5em;
    box-shadow: 0 4px 6px rgba(0,0,0,0.01);
}
.pros-pane-header {
    font-size: var(--type-small);
    font-weight: 800;
    color: var(--c-status-green);
    border-bottom: 2px solid var(--c-status-green);
    padding-bottom: 6px;
    margin-bottom: 12px;
}
.cons-pane-header {
    font-size: var(--type-small);
    font-weight: 800;
    color: var(--c-status-red);
    border-bottom: 2px solid var(--c-status-red);
    padding-bottom: 6px;
    margin-bottom: 12px;
}
.pros-list, .cons-list {
    margin: 0;
    padding: 0;
    list-style: none;
}
.pros-list li, .cons-list li {
    font-size: 11px;
    line-height: 1.5;
    color: var(--ink);
    margin-bottom: 0.6em;
    display: flex;
    align-items: flex-start;
    gap: 8px;
}
.pro-check {
    color: var(--c-status-green);
    font-weight: 900;
}
.con-cross {
    color: var(--c-status-red);
    font-weight: 900;
}

/* 35. Option Compare (Two Column Compare) */
.compare-columns-container {
    display: flex;
    align-items: center;
    gap: 2vw;
    margin-top: 2.5vh;
}
.compare-card {
    flex: 1;
    background: var(--c-white, #fff);
    border: 1.5px solid var(--line);
    border-radius: 8px;
    overflow: hidden;
    box-shadow: 0 4px 10px rgba(0,0,0,0.02);
}
.compare-card-hdr {
    color: var(--c-white, #fff);
    font-weight: 700;
    font-size: var(--type-small);
    padding: 8px 15px;
    text-align: center;
}
.compare-card-navy .compare-card-hdr { background: var(--primary); }
.compare-card-blue .compare-card-hdr { background: var(--c-bright-blue); }
.compare-card-gray .compare-card-hdr { background: var(--c-rule-gray); }
.compare-card-amber .compare-card-hdr { background: var(--c-status-amber); }

.compare-card-body {
    padding: 1.5em;
    margin: 0;
    padding-left: 2em;
}
.compare-card-body li {
    font-size: 11px;
    line-height: 1.5;
    color: var(--ink);
    margin-bottom: 0.6em;
}
.compare-center-arrow {
    font-size: 32px;
    font-weight: 900;
    color: var(--c-bright-blue);
    user-select: none;
}
"""
