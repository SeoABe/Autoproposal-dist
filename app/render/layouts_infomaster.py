# -*- coding: utf-8 -*-
"""Infomaster layout plug-ins for the canonical HTML renderer."""
from __future__ import annotations

import html
from typing import Any


def _present(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {} and value != ()


def _esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _sequence(value: Any) -> list:
    return list(value) if isinstance(value, (list, tuple)) else []


def _pick(mapping: Any, *keys: str) -> Any:
    if not isinstance(mapping, dict):
        return None
    for key in keys:
        value = mapping.get(key)
        if _present(value):
            return value
    return None


def _display(value: Any) -> str:
    """Render arbitrary field content without admitting raw HTML."""
    if isinstance(value, dict):
        preferred = _pick(value, "label", "name", "title", "text", "value", "description")
        if _present(preferred):
            return _display(preferred)
        return "<br>".join(f"{_esc(k)}: {_display(v)}" for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return "<br>".join(_display(item) for item in value)
    return _esc(value)


def _body_items(slide: dict) -> list:
    body = slide.get("body")
    if isinstance(body, (list, tuple)):
        return list(body)
    return [body] if _present(body) else []


def _head(slide: dict) -> str:
    role = _esc(slide.get("role", ""))
    title = _esc(slide.get("title", ""))
    message = _esc(slide.get("key_message", ""))
    return (
        f'<div class="slide__eyebrow">{role}</div>'
        f'<h2 class="slide__title">{title}</h2>'
        + (f'<div class="slide__msg">{message}</div>' if message else "")
    )


def _fallback(slide: dict) -> str:
    items = "".join(f"<li>{_display(item)}</li>" for item in _body_items(slide))
    body = f'<div class="slide__body"><ul>{items}</ul></div>' if items else ""
    return _head(slide) + body


def _aligned(source: Any, index: int, key: Any, count: int) -> Any:
    if isinstance(source, dict):
        candidates = (key, str(key), index, str(index), index + 1, str(index + 1))
        for candidate in candidates:
            if candidate in source and _present(source[candidate]):
                return source[candidate]
        return None
    values = _sequence(source)
    if index < len(values) and _present(values[index]):
        return values[index]
    if count == 1 and _present(source) and not values:
        return source
    return None


def _timeline_streams(source: Any, units: list) -> list[tuple[Any, list]]:
    if isinstance(source, dict):
        streams = [{"label": label, "cells": cells} for label, cells in source.items()]
    else:
        streams = _sequence(source)

    rows: list[tuple[Any, list]] = []
    for stream in streams:
        if not isinstance(stream, dict):
            continue
        label = _pick(stream, "label", "name", "title", "workstream")
        raw_cells = _pick(stream, "cells", "schedule", "periods", "time_units")
        if isinstance(raw_cells, dict):
            cells = [_aligned(raw_cells, i, unit, len(units)) for i, unit in enumerate(units)]
        else:
            values = _sequence(raw_cells)
            cells = [values[i] if i < len(values) else None for i in range(len(units))]
        if _present(label) and any(_present(cell) for cell in cells):
            rows.append((label, cells))
    return rows


def _timeline_milestones(source: Any, units: list) -> tuple[list[list[str]], bool]:
    cells: list[list[str]] = [[] for _ in units]
    if isinstance(source, dict):
        for i, unit in enumerate(units):
            value = _aligned(source, i, unit, len(units))
            if _present(value):
                cells[i].append(_display(value))
    else:
        for milestone in _sequence(source):
            if not isinstance(milestone, dict):
                continue
            period = _pick(milestone, "time_unit", "period", "unit", "phase")
            label = _pick(milestone, "label", "name", "title", "milestone")
            if not (_present(period) and _present(label)):
                continue
            for i, unit in enumerate(units):
                if str(period) == str(unit):
                    cells[i].append(_display(label))
                    break
    return cells, any(cells)


def _timeline_cell(value: Any) -> str:
    if value is True:
        return "●"
    if value is False or value is None:
        return ""
    return _display(value)


def timeline_matrix(slide: dict, f: dict) -> str:
    units = _sequence(f.get("time_units"))
    rows = _timeline_streams(f.get("workstreams"), units) if units else []
    milestones, has_milestones = _timeline_milestones(f.get("milestones"), units) if units else ([], False)
    if not units or not rows or not has_milestones:
        return _fallback(slide)

    headers = "".join(f'<th scope="col">{_display(unit)}</th>' for unit in units)
    body_rows = ""
    for label, cells in rows:
        rendered = "".join(f"<td>{_timeline_cell(cell)}</td>" for cell in cells)
        body_rows += f'<tr><th scope="row">{_display(label)}</th>{rendered}</tr>'
    milestone_cells = "".join(f'<td class="is-accent">{"<br>".join(cell)}</td>' for cell in milestones)
    table = (
        '<div class="slide__body infomaster-timeline">'
        '<table class="infomaster-table">'
        f'<thead><tr><th scope="col">업무</th>{headers}</tr></thead>'
        f'<tbody>{body_rows}<tr class="infomaster-timeline__milestones">'
        f'<th scope="row">마일스톤</th>{milestone_cells}</tr></tbody>'
        "</table></div>"
    )
    return _head(slide) + table


def process_steps(slide: dict, f: dict) -> str:
    raw_steps = f.get("steps")
    outputs = f.get("outputs")
    if isinstance(raw_steps, dict):
        steps = [{"label": label, "description": description} for label, description in raw_steps.items()]
    else:
        steps = _sequence(raw_steps)
    if not steps or not _present(outputs):
        return _fallback(slide)

    cards = []
    for i, step in enumerate(steps):
        if isinstance(step, dict):
            label = _pick(step, "label", "name", "title", "step")
            detail = _pick(step, "description", "body", "detail")
            embedded_output = _pick(step, "output", "deliverable")
        else:
            label, detail, embedded_output = step, None, None
        output = _aligned(outputs, i, label, len(steps))
        if not _present(output):
            output = embedded_output
        if not _present(label):
            continue
        detail_html = f'<div class="infomaster-step__detail">{_display(detail)}</div>' if _present(detail) else ""
        output_html = f'<div class="infomaster-step__output"><b>산출물</b><br>{_display(output)}</div>' if _present(output) else ""
        cards.append(
            '<div class="card infomaster-step">'
            f'<div class="infomaster-step__number">STEP {i + 1}</div>'
            f"<h4>{_display(label)}</h4>{detail_html}{output_html}</div>"
        )
    if not cards:
        return _fallback(slide)
    return _head(slide) + f'<div class="cards infomaster-process">{"".join(cards)}</div>'


def _normalise_options(source: Any) -> list:
    if isinstance(source, dict):
        return [{"name": name, "values": values} for name, values in source.items()]
    return _sequence(source)


def _normalise_criteria(source: Any) -> list:
    if isinstance(source, dict):
        return [{"label": label, "values": values} for label, values in source.items()]
    return _sequence(source)


def _option_label(option: Any) -> Any:
    return _pick(option, "name", "label", "title", "option") if isinstance(option, dict) else option


def _criterion_label(criterion: Any) -> Any:
    return _pick(criterion, "name", "label", "title", "criterion") if isinstance(criterion, dict) else criterion


def _comparison_value(
    option: Any,
    option_index: int,
    option_label: Any,
    criterion: Any,
    criterion_index: int,
    criterion_label: Any,
    option_count: int,
    criterion_count: int,
) -> Any:
    if isinstance(criterion, dict):
        criterion_values = _pick(criterion, "values", "options", "scores")
        value = _aligned(criterion_values, option_index, option_label, option_count)
        if _present(value):
            return value
    if isinstance(option, dict):
        option_values = _pick(option, "criteria", "values", "scores", "details")
        value = _aligned(option_values, criterion_index, criterion_label, criterion_count)
        if _present(value):
            return value
        if criterion_label in option and _present(option[criterion_label]):
            return option[criterion_label]
    return None


def _comparison_table(slide: dict, f: dict) -> str:
    options = _normalise_options(f.get("options"))
    criteria = _normalise_criteria(f.get("criteria"))
    recommendation = f.get("recommendation")
    if not options or not criteria or not _present(recommendation):
        return _fallback(slide)

    option_labels = [_option_label(option) for option in options]
    if not all(_present(label) for label in option_labels):
        return _fallback(slide)
    headers = "".join(f'<th scope="col">{_display(label)}</th>' for label in option_labels)
    rows = []
    has_values = False
    for ci, criterion in enumerate(criteria):
        criterion_label = _criterion_label(criterion)
        if not _present(criterion_label):
            continue
        cells = []
        for oi, option in enumerate(options):
            value = _comparison_value(
                option,
                oi,
                option_labels[oi],
                criterion,
                ci,
                criterion_label,
                len(options),
                len(criteria),
            )
            has_values = has_values or _present(value)
            cells.append(f"<td>{_display(value)}</td>")
        rows.append(f'<tr><th scope="row">{_display(criterion_label)}</th>{"".join(cells)}</tr>')
    if not rows or not has_values:
        return _fallback(slide)
    return _head(slide) + (
        '<div class="slide__body infomaster-table-wrap"><table class="infomaster-table">'
        f'<thead><tr><th scope="col">기준</th>{headers}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>'
        f'<div class="infomaster-recommendation"><b>추천</b><br>{_display(recommendation)}</div></div>'
    )


def _risk_table(slide: dict, f: dict) -> str:
    raw_risks = f.get("risks")
    severities = f.get("severity")
    mitigations = f.get("mitigations")
    if isinstance(raw_risks, dict):
        risks = [{"name": name, "detail": detail} for name, detail in raw_risks.items()]
    else:
        risks = _sequence(raw_risks)
    if not risks or not _present(severities) or not _present(mitigations):
        return _fallback(slide)

    rows = []
    has_details = False
    for i, risk in enumerate(risks):
        if isinstance(risk, dict):
            label = _pick(risk, "name", "label", "title", "risk")
            detail = _pick(risk, "description", "detail", "body")
            embedded_severity = _pick(risk, "severity")
            embedded_mitigation = _pick(risk, "mitigation", "response")
        else:
            label, detail, embedded_severity, embedded_mitigation = risk, None, None, None
        if not _present(label):
            continue
        severity = _aligned(severities, i, label, len(risks))
        mitigation = _aligned(mitigations, i, label, len(risks))
        if not _present(severity):
            severity = embedded_severity
        if not _present(mitigation):
            mitigation = embedded_mitigation
        has_details = has_details or (_present(severity) and _present(mitigation))
        risk_text = _display(label)
        if _present(detail):
            risk_text += f"<br>{_display(detail)}"
        rows.append(
            f'<tr><th scope="row">{risk_text}</th>'
            f'<td class="is-accent">{_display(severity)}</td><td>{_display(mitigation)}</td></tr>'
        )
    if not rows or not has_details:
        return _fallback(slide)
    return _head(slide) + (
        '<div class="slide__body infomaster-table-wrap"><table class="infomaster-table">'
        '<thead><tr><th scope="col">리스크</th><th scope="col">심각도</th><th scope="col">대응</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
    )


def table_block(slide: dict, f: dict) -> str:
    role = slide.get("role")
    if role == "risk" or all(_present(f.get(key)) for key in ("risks", "severity", "mitigations")):
        return _risk_table(slide, f)
    if all(_present(f.get(key)) for key in ("options", "criteria", "recommendation")):
        return _comparison_table(slide, f)
    return _fallback(slide)


def org_chart(slide: dict, f: dict) -> str:
    lead = f.get("lead")
    raw_teams = f.get("teams")
    roles = f.get("roles")
    if isinstance(raw_teams, dict):
        teams = [{"name": name, "role": role} for name, role in raw_teams.items()]
    else:
        teams = _sequence(raw_teams)
    if not _present(lead) or not teams or not _present(roles):
        return _fallback(slide)

    children = []
    for i, team in enumerate(teams):
        if isinstance(team, dict):
            name = _pick(team, "name", "label", "title", "team")
            embedded_role = _pick(team, "role", "responsibility", "description")
        else:
            name, embedded_role = team, None
        role = _aligned(roles, i, name, len(teams))
        if not _present(role):
            role = embedded_role
        if not (_present(name) and _present(role)):
            continue
        children.append(f'<div class="card"><h4>{_display(name)}</h4>{_display(role)}</div>')
    if not children:
        return _fallback(slide)
    return _head(slide) + (
        '<div class="infomaster-org">'
        f'<div class="card infomaster-org__lead"><h4>책임자</h4>{_display(lead)}</div>'
        f'<div class="cards infomaster-org__teams">{"".join(children)}</div></div>'
    )


def portfolio_case(slide: dict, f: dict) -> str:
    raw_cases = f.get("cases")
    metrics = f.get("metrics")
    client_names = f.get("client_safe_names")
    if isinstance(raw_cases, dict):
        cases = [{"key": key, "description": value} for key, value in raw_cases.items()]
    else:
        cases = _sequence(raw_cases)
    if not cases or not _present(metrics) or not _present(client_names):
        return _fallback(slide)

    cards = []
    for i, case in enumerate(cases):
        if isinstance(case, dict):
            key = _pick(case, "key", "id", "name", "title", "case")
            description = _pick(case, "description", "detail", "body", "summary")
            embedded_metric = _pick(case, "metric", "result", "outcome")
            embedded_client = _pick(case, "client_safe_name", "client", "safe_name")
        else:
            key, description, embedded_metric, embedded_client = i, case, None, None
        metric = _aligned(metrics, i, key, len(cases))
        client = _aligned(client_names, i, key, len(cases))
        if not _present(metric):
            metric = embedded_metric
        if not _present(client):
            client = embedded_client
        if not (_present(description) and _present(metric) and _present(client)):
            continue
        cards.append(
            '<div class="card infomaster-case">'
            f'<h4>{_display(client)}</h4><div>{_display(description)}</div>'
            f'<div class="infomaster-case__metric">{_display(metric)}</div></div>'
        )
    if not cards:
        return _fallback(slide)
    return _head(slide) + f'<div class="cards infomaster-portfolio">{"".join(cards)}</div>'


LAYOUTS = {
    "timeline_matrix": timeline_matrix,
    "process_steps": process_steps,
    "table_block": table_block,
    "org_chart": org_chart,
    "portfolio_case": portfolio_case,
}


CSS = """
body.pack-infomaster .infomaster-table-wrap,
body.pack-infomaster .infomaster-timeline {
  display: flex;
  flex: 1;
  flex-direction: column;
  margin-top: var(--im-space-xs);
  min-height: 0;
}
body.pack-infomaster .infomaster-table {
  background: var(--c-white);
  border-collapse: collapse;
  font-size: var(--type-body);
  line-height: var(--im-line-body);
  table-layout: fixed;
  width: 100%;
}
body.pack-infomaster .infomaster-table th,
body.pack-infomaster .infomaster-table td {
  border: var(--im-rule) solid var(--c-gray-line);
  padding: var(--im-space-xs) var(--im-space-sm);
  text-align: left;
  vertical-align: middle;
}
body.pack-infomaster .infomaster-table thead th {
  background: var(--primary);
  color: var(--c-white);
  font-size: var(--type-small);
  font-weight: 700;
  letter-spacing: calc(var(--type-small) * .03);
  line-height: var(--im-line-small);
}
body.pack-infomaster .infomaster-table tbody th {
  background: var(--c-gray-bg);
  color: var(--primary);
  font-weight: 700;
}
body.pack-infomaster .infomaster-table .is-accent {
  color: var(--accent);
  font-weight: 700;
}
body.pack-infomaster .infomaster-timeline .infomaster-table th:not(:first-child),
body.pack-infomaster .infomaster-timeline .infomaster-table td {
  text-align: center;
}
body.pack-infomaster .infomaster-timeline .infomaster-table th:first-child {
  width: 22%;
}
body.pack-infomaster .infomaster-timeline__milestones th,
body.pack-infomaster .infomaster-timeline__milestones td {
  border-top: var(--im-rule-strong) solid var(--accent);
}
body.pack-infomaster .infomaster-process {
  align-items: stretch;
  flex: 1;
  margin-top: var(--im-space-sm);
}
body.pack-infomaster .infomaster-step {
  border-top: var(--im-rule-strong) solid var(--accent);
  display: flex;
  flex-direction: column;
}
body.pack-infomaster .infomaster-step__number {
  color: var(--accent);
  font-size: var(--type-small);
  font-weight: 700;
  letter-spacing: calc(var(--type-small) * .04);
  line-height: var(--im-line-small);
}
body.pack-infomaster .infomaster-step__detail {
  color: var(--c-gray-text);
  line-height: var(--im-line-body);
  margin-top: var(--im-space-xs);
}
body.pack-infomaster .infomaster-step__output {
  border-top: var(--im-rule) solid var(--c-gray-line);
  color: var(--c-gray-text);
  font-size: var(--type-small);
  line-height: var(--im-line-small);
  margin-top: auto;
  padding-top: var(--im-space-sm);
}
body.pack-infomaster .infomaster-recommendation,
body.pack-infomaster .infomaster-case__metric {
  border-left: var(--im-rule-strong) solid var(--accent);
  margin-top: var(--im-space-sm);
  padding: var(--im-space-xs) var(--im-space-sm);
}
body.pack-infomaster .infomaster-recommendation {
  color: var(--primary);
  font-size: calc(var(--type-body) * 1.08);
  line-height: var(--im-line-body);
}
body.pack-infomaster .infomaster-org {
  display: flex;
  flex: 1;
  flex-direction: column;
  justify-content: center;
  min-height: 0;
}
body.pack-infomaster .infomaster-org__lead {
  border-top: var(--im-rule-strong) solid var(--accent);
  margin: 0 auto var(--im-space-md);
  max-width: 44%;
  text-align: center;
}
body.pack-infomaster .infomaster-org__teams {
  align-items: stretch;
  margin-top: 0;
}
body.pack-infomaster .infomaster-org__teams .card {
  text-align: center;
}
body.pack-infomaster .infomaster-portfolio {
  align-items: stretch;
  flex: 1;
  margin-top: var(--im-space-sm);
}
body.pack-infomaster .infomaster-case {
  display: flex;
  flex-direction: column;
}
body.pack-infomaster .infomaster-case__metric {
  color: var(--primary);
  font-size: calc(var(--type-body) * 1.08);
  font-weight: 700;
  line-height: var(--im-line-body);
  margin-top: auto;
}


/* ===== 엔진 _base_css에서 이관(2026-07-12, W21-0 §7.5) — 하우스 위계·가이드 결정론은 플러그인 소유 ===== */
    /* infomaster 콘텐츠 위계 — 커버 및 다른 팩과 격리 */
    body.pack-infomaster .slide:not(.cover) {
      --im-rule: calc(var(--type-footer) / 10);
      --im-rule-strong: calc(var(--im-rule) * 4);
      --im-space-2xs: calc(var(--type-small) * .25);
      --im-space-xs: calc(var(--type-small) * .5);
      --im-space-sm: calc(var(--type-body) * .6);
      --im-space-md: calc(var(--type-body) * 1.05);
      --im-space-lg: calc(var(--type-section) * .65);
      --im-space-xl: calc(var(--type-section) * 1.05);
      --im-radius: calc(var(--type-small) * .6);
      --im-marker: calc(var(--type-section) * 1.05);
      --im-line-small: calc(var(--type-small) * 1.45);
      --im-line-body: calc(var(--type-body) * 1.55);
      --im-line-title: calc(var(--type-section) * 1.16);
      --im-data-height: calc(var(--type-title) * 4.5);
      padding: calc(var(--type-title) * .65) calc(var(--type-title) * 1.05);
    }
    body.pack-infomaster .slide:not(.cover) .slide__eyebrow {
      font-size: var(--type-small);
      line-height: var(--im-line-small);
      letter-spacing: calc(var(--type-small) * .06);
    }
    body.pack-infomaster .slide:not(.cover) .slide__title {
      line-height: var(--im-line-title);
      margin: var(--im-space-2xs) 0 var(--im-space-xs);
      max-width: 92%;
    }
    body.pack-infomaster .slide:not(.cover) .slide__msg {
      color: var(--c-gray-text);
      line-height: var(--im-line-body);
      margin-bottom: var(--im-space-lg);
      max-width: 88%;
    }
    body.pack-infomaster .slide:not(.cover) .slide__body {
      line-height: var(--im-line-body);
      min-height: 0;
    }
    body.pack-infomaster .slide:not(.cover) .slide__body li {
      margin: 0;
    }
    body.pack-infomaster .slide:not(.cover) .cards {
      gap: var(--im-space-md);
      margin-top: var(--im-space-sm);
    }
    body.pack-infomaster .slide:not(.cover) .card {
      background: var(--c-white);
      border: var(--im-rule) solid var(--c-gray-line);
      border-radius: var(--im-radius);
      line-height: var(--im-line-body);
      padding: var(--im-space-md);
    }
    body.pack-infomaster .slide:not(.cover) .card h4 {
      line-height: var(--im-line-body);
      margin: 0 0 var(--im-space-xs);
    }
    body.pack-infomaster .problem-layout {
      display: grid;
      flex: 1;
      gap: var(--im-space-md);
      grid-template-rows: auto 1fr;
      min-height: 0;
    }
    body.pack-infomaster .problem-layout__claim {
      border-left: var(--im-rule-strong) solid var(--accent);
      color: var(--primary);
      font-size: calc(var(--type-section) * .82);
      font-weight: 800;
      line-height: var(--im-line-title);
      margin: 0;
      max-width: 92%;
      padding-left: var(--im-space-md);
    }
    body.pack-infomaster .problem-layout__questions {
      display: grid;
      gap: var(--im-space-sm);
      list-style: none;
      margin: 0;
      padding: 0;
    }
    body.pack-infomaster .problem-layout__questions li {
      background: var(--c-white);
      border: var(--im-rule) solid var(--c-gray-line);
      border-radius: var(--im-radius);
      padding: var(--im-space-sm) var(--im-space-md);
    }
    body.pack-infomaster .summary-layout__claim {
      border-left: var(--im-rule-strong) solid var(--conclude);   /* B4: 결론 강조 = orange_deep */
      font-size: calc(var(--type-body) * 1.22);
      line-height: var(--im-line-body);
      margin: 0 0 var(--im-space-md);
      padding-left: var(--im-space-md);
    }
    body.pack-infomaster .summary-layout .card h4 {
      align-items: center;
      background: var(--accent);
      border-radius: 50%;
      color: var(--c-white);
      display: inline-flex;
      height: var(--im-marker);
      justify-content: center;
      width: var(--im-marker);
    }
    body.pack-infomaster .infomaster-data {
      align-items: stretch;
      display: grid;
      flex: 1;
      gap: var(--im-space-xl);
      grid-template-columns: minmax(0, 1.15fr) minmax(0, .85fr);
      margin-top: var(--im-space-xs);
      min-height: 0;
    }
    body.pack-infomaster .infomaster-data__caption {
      color: var(--c-gray-text);
      font-size: var(--type-small);
      font-weight: 700;
      letter-spacing: calc(var(--type-small) * .04);
      line-height: var(--im-line-small);
      margin-bottom: var(--im-space-sm);
    }
    body.pack-infomaster .infomaster-data .bars {
      border-bottom: var(--im-rule) solid var(--c-gray-line);
      gap: var(--im-space-lg);
      height: var(--im-data-height);
      padding: 0 var(--im-space-sm);
    }
    body.pack-infomaster .infomaster-data .bar {
      max-width: calc(var(--type-title) * 1.75);
    }
    body.pack-infomaster .infomaster-data .bar .val {
      font-size: calc(var(--type-section) * 1.08);
      line-height: var(--im-line-title);
      margin-bottom: var(--im-space-2xs);
    }
    body.pack-infomaster .infomaster-data .bar .fill {
      border-radius: var(--im-radius) var(--im-radius) 0 0;
      min-height: var(--im-space-xs);
    }
    body.pack-infomaster .infomaster-data .bar:first-child .fill {
      background: var(--c-gray-line);
    }
    body.pack-infomaster .infomaster-data .bar .lab {
      color: var(--c-gray-text);
      font-size: var(--type-small);
      line-height: var(--im-line-small);
      margin-top: var(--im-space-xs);
    }
    body.pack-infomaster .infomaster-data .interp,
    body.pack-infomaster .infomaster-data--text .interp {
      display: grid;
      gap: var(--im-space-sm);
      list-style: none;
      margin: 0;
      padding: 0;
    }
    body.pack-infomaster .infomaster-data .interp li,
    body.pack-infomaster .infomaster-data--text .interp li {
      border-left: var(--im-rule-strong) solid var(--accent);
      line-height: var(--im-line-body);
      margin: 0;
      padding: var(--im-space-xs) 0 var(--im-space-xs) var(--im-space-md);
    }

    /* ===== 우주의 조약돌 가이드 결정론 반영 (A-2 타이포·A-3 크롬·A-4 오렌지 규율) ===== */
    /* A-3 크롬: 좌상단 컬러 탭(82x31px 비율) + 우측 메타 라인 */
    /* 탭은 상단 여백 안에 작게(콘텐츠 밀어내지 않음 — 밀도 높은 장표 오버플로 회피) */
    body.pack-infomaster .slide__bar {
      width: 5.2vw; height: 2.6vh; top: 2vh; left: 4vw; border-radius: 2px;
      background: var(--accent);
    }
    body.pack-infomaster .slide__meta {
      position: absolute; top: 2.2vh; right: 4vw; white-space: nowrap;
      font-size: var(--type-caption); letter-spacing: .05em; color: var(--c-gray-text);
    }

    /* A-2 타이포 대비: 요약 카드 번호 = Thin 대형(가이드 "숫자 단독 = Thin").
       뱃지원 폐기, 번호-위 본문-아래 블록 배치(기존 마크업의 맨텍스트 노드가 플렉스에서 세로로
       쪼개지는 문제 회피 — 마크업 변경 없이 결정론 적용). */
    body.pack-infomaster .summary-layout .card h4 {
      background: none; border-radius: 0; color: var(--accent); display: block;
      font-weight: 200; font-size: calc(var(--type-section) * 1.4); letter-spacing: -.02em;
      height: auto; width: auto; line-height: .9; margin: 0 0 var(--im-space-xs);
    }
    /* A-2 결론 문장 = ExtraBold(가이드 "결론/키워드 = ExtraBold") */
    body.pack-infomaster .summary-layout__claim,
    body.pack-infomaster .summary-layout__claim b,
    body.pack-infomaster .problem-layout__claim { font-weight: 900; }

    /* A-4 오렌지 규율: 화이트 문서 모드 구조선 = 블루/그레이, 오렌지는 결론·번호·라벨만 */
    body.pack-infomaster .case-card { border-left-color: var(--primary); }
    body.pack-infomaster .target-card { border-top-color: var(--primary); }
    body.pack-infomaster .interp li,
    body.pack-infomaster .funnel-details li,
    body.pack-infomaster .org-details li { border-left-color: var(--c-gray-line); }
    /* (결론성 요소는 오렌지 유지: summary/problem claim, funnel-loop, recommendation) */
    /* ===== /가이드 결정론 반영 ===== */

"""
