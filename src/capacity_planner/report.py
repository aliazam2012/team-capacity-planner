"""The report: one self-contained HTML page, and the two charts as SVG files for the README.

Charts are plain SVG drawn here, no chart library. Colors are tokens with light and dark
values (the load ramp is one blue hue, validated as an ordinal ramp against both surfaces);
every mark carries a hover title, and every chart has a table or list beside it. No output
shows how many items a person finished: load is shown, individual throughput never is.
"""

from __future__ import annotations

import html
from datetime import date, timedelta
from pathlib import Path

from capacity_planner.backtest import BY_P50, BY_P85, Calibration
from capacity_planner.model import Plan
from capacity_planner.scenarios import ScenarioResult, hire_case
from capacity_planner.simulate import Forecast

LABELS = ("light", "balanced", "busy", "overloaded")

TOKENS = """
  --text-1: #0b0b0b; --text-2: #52514e; --grid: #e4e3df; --surface: #fcfcfb;
  --bar: #2a78d6; --tick: #104281; --due: #0b0b0b;
  --load-light: #86b6ef; --load-balanced: #3987e5; --load-busy: #1c5cab; --load-overloaded: #0d366b;
"""
DARK_TOKENS = """
  --text-1: #f0efec; --text-2: #c3c2b7; --grid: #383835; --surface: #1a1a19;
  --bar: #3987e5; --tick: #b7d3f6; --due: #f0efec;
  --load-light: #184f95; --load-balanced: #2a78d6; --load-busy: #5598e7; --load-overloaded: #9ec5f4;
"""
SVG_STYLE = f"""<style>
svg.cp {{ {TOKENS} font-family: -apple-system, system-ui, "Segoe UI", Roboto, sans-serif; }}
@media (prefers-color-scheme: dark) {{ svg.cp {{ {DARK_TOKENS} }} }}
svg.cp text {{ fill: var(--text-1); font-size: 12px; }}
svg.cp .muted {{ fill: var(--text-2); }}
svg.cp .grid {{ stroke: var(--grid); stroke-width: 1; }}
svg.cp .bar {{ fill: var(--bar); }}
svg.cp .tick {{ stroke: var(--tick); stroke-width: 2; }}
svg.cp .due {{ stroke: var(--due); stroke-width: 2; stroke-dasharray: 3 3; }}
svg.cp .light {{ fill: var(--load-light); }} svg.cp .balanced {{ fill: var(--load-balanced); }}
svg.cp .busy {{ fill: var(--load-busy); }} svg.cp .overloaded {{ fill: var(--load-overloaded); }}
</style>"""


def _day(d: date) -> str:
    return f"{d:%b} {d.day}"


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def _e(text: str) -> str:
    return html.escape(text, quote=True)


def _months(start: date, end: date) -> list[date]:
    first = date(start.year, start.month, 1)
    months = []
    while first <= end:
        if first >= start:
            months.append(first)
        first = date(first.year + (first.month == 12), first.month % 12 + 1, 1)
    return months


def forecast_svg(forecast: Forecast, names: dict[str, str] | None = None) -> str:
    """Per commitment: its name and odds on one line, then a bar from the 50% to the 95% date,
    a tick at 85%, and the due date dashed. Names sit above the bars so the bars get the width."""
    names = names or {}
    rows = forecast.accounts
    left, right, top, row_h = 4, 700, 30, 70
    marks = [d for a in rows for d in (a.p50, a.p95, a.due) if d is not None]
    horizon_end = forecast.start + timedelta(weeks=forecast.horizon_weeks)
    if not marks:
        marks = [forecast.start, horizon_end]
    # The axis frames the dates that matter: from the first of the month at least two weeks
    # before the earliest one (never before the plan starts) to two weeks after the latest.
    early = min(marks) - timedelta(weeks=2)
    start = max(forecast.start, date(early.year, early.month, 1))
    late = max(marks) + timedelta(weeks=2)
    end = horizon_end if any(a.p95 is None for a in rows) else late
    span = max((end - start).days, 1)

    def x(d: date) -> float:
        return left + (right - left) * (d - start).days / span

    height = top + row_h * len(rows) + 4
    out = [
        f'<svg class="cp" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 710 {height}" '
        f'width="100%" role="img" aria-label="Forecast ranges per commitment">',
        SVG_STYLE,
    ]
    for m in _months(start, end):
        if x(m) > right - 20:
            continue
        out.append(
            f'<line class="grid" x1="{x(m):.1f}" y1="{top - 8}" x2="{x(m):.1f}" '
            f'y2="{height - 4}"/><text class="muted" x="{x(m) + 3:.1f}" y="{top - 14}">'
            f"{m:%b}</text>"
        )
    for i, a in enumerate(rows):
        y = top + i * row_h + 14
        bar_y = y + 18
        label = names.get(a.account, a.account.title())
        out.append(
            f'<text x="{left}" y="{y}">{_e(label)}<tspan class="muted" dx="8">'
            f"{_pct(a.p_on_time)} chance on time</tspan></text>"
        )
        never = "beyond the horizon"
        tip = (
            f"{label}: 50% done by {_day(a.p50) if a.p50 else never}, "
            f"85% by {_day(a.p85) if a.p85 else never}, "
            f"95% by {_day(a.p95) if a.p95 else never}; due {_day(a.due)}; "
            f"{_pct(a.p_on_time)} chance on time"
        )
        if a.p50:
            hi = x(a.p95) if a.p95 else right
            lo = max(x(a.p50), left)
            out.append(
                f'<g><title>{_e(tip)}</title><rect class="bar" x="{lo:.1f}" '
                f'y="{bar_y - 5}" width="{max(hi - lo, 4):.1f}" height="10" rx="4"/>'
            )
            if a.p85:
                out.append(
                    f'<line class="tick" x1="{x(a.p85):.1f}" y1="{bar_y - 10}" '
                    f'x2="{x(a.p85):.1f}" y2="{bar_y + 10}"/>'
                )
            out.append("</g>")
        else:
            out.append(
                f'<text class="muted" x="{left}" y="{bar_y + 4}">'
                f"<title>{_e(tip)}</title>Not done inside the horizon</text>"
            )
        due_x = x(a.due)
        out.append(
            f'<line class="due" x1="{due_x:.1f}" y1="{bar_y - 14}" x2="{due_x:.1f}" '
            f'y2="{bar_y + 14}"><title>{_e(label)} due {_day(a.due)}</title></line>'
        )
        anchor = "end" if due_x > right - 80 else "start"
        offset = -4 if anchor == "end" else 4
        out.append(
            f'<text class="muted" text-anchor="{anchor}" x="{due_x + offset:.1f}" '
            f'y="{bar_y + 26}">due {_day(a.due)}</text>'
        )
    out.append("</svg>")
    return "\n".join(out)


def load_svg(forecast: Forecast, names: dict[str, str]) -> str:
    """People by weeks, each cell its load label: light to overloaded, one hue light to dark."""
    people = list(dict.fromkeys(row.person for row in forecast.load))
    weeks = sorted({row.week for row in forecast.load})
    left, top, cell, gap = 150, 34, 18, 2
    width = left + len(weeks) * (cell + gap) + 10
    height = top + len(people) * (cell + gap) + 44
    out = [
        f'<svg class="cp" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="100%" role="img" aria-label="Weekly load per person">',
        SVG_STYLE,
    ]
    col = {w: i for i, w in enumerate(weeks)}
    for w in weeks:
        if w.day <= 7:
            out.append(
                f'<text class="muted" x="{left + col[w] * (cell + gap)}" y="{top - 10}">'
                f"{w:%b}</text>"
            )
    for r, person in enumerate(people):
        y = top + r * (cell + gap)
        out.append(f'<text x="0" y="{y + 13}">{_e(names.get(person, person))}</text>')
    row_of = {p: i for i, p in enumerate(people)}
    for row in forecast.load:
        x = left + col[row.week] * (cell + gap)
        y = top + row_of[row.person] * (cell + gap)
        tip = f"{names.get(row.person, row.person)}, week of {_day(row.week)}: {row.label}"
        out.append(
            f'<rect class="{row.label}" x="{x}" y="{y}" width="{cell}" height="{cell}" '
            f'rx="2"><title>{_e(tip)}</title></rect>'
        )
    ly = top + len(people) * (cell + gap) + 16
    for i, label in enumerate(LABELS):
        lx = i * 96
        out.append(
            f'<rect class="{label}" x="{lx}" y="{ly}" width="12" height="12" rx="2"/>'
            f'<text class="muted" x="{lx + 18}" y="{ly + 11}">{label}</text>'
        )
    out.append("</svg>")
    return "\n".join(out)


PAGE_STYLE = f"""
:root {{ color-scheme: light dark; }}
body {{ margin: 0; background: var(--surface); color: var(--text-1); {TOKENS}
  font: 15px/1.55 -apple-system, system-ui, "Segoe UI", Roboto, sans-serif; }}
@media (prefers-color-scheme: dark) {{ body {{ {DARK_TOKENS} }} }}
main {{ max-width: 760px; margin: 0 auto; padding: 24px 16px 64px; }}
h1 {{ font-size: 26px; margin: 0 0 4px; }} h2 {{ font-size: 19px; margin: 36px 0 8px; }}
.muted {{ color: var(--text-2); }}
table {{ border-collapse: collapse; width: 100%; font-size: 14px;
  display: block; overflow-x: auto; }}
th, td {{ text-align: left; padding: 6px 10px 6px 0; border-bottom: 1px solid var(--grid); }}
td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
.case p {{ margin: 6px 0; }}
.chart {{ overflow-x: auto; -webkit-overflow-scrolling: touch; }}
.chart svg {{ min-width: 480px; display: block; }}
th, td {{ white-space: nowrap; }}
td.option {{ white-space: normal; min-width: 180px; }}
.case p:last-child {{ font-weight: 600; }}
"""


def _scenario_table(results: list[ScenarioResult]) -> str:
    accounts = [a.account for a in results[0].forecast.accounts]
    head = "".join(f'<th class="num">{_e(a.title())}</th>' for a in accounts)
    rows = []
    for r in results:
        odds = {a.account: a.p_on_time for a in r.forecast.accounts}
        cells = "".join(f'<td class="num">{_pct(odds[a])}</td>' for a in accounts)
        rows.append(
            f'<tr><td class="option">{_e(r.name)}</td>{cells}'
            f'<td class="num">{r.overloaded_weeks}</td></tr>'
        )
    return (
        f"<table><thead><tr><th>Option</th>{head}"
        f'<th class="num">Overloaded person-weeks</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def _forecast_table(forecast: Forecast) -> str:
    rows = []
    for a in forecast.accounts:
        dates = [_day(d) if d else "beyond horizon" for d in (a.p50, a.p85, a.p95)]
        rows.append(
            f"<tr><td>{_e(a.account.title())}</td>"
            f'<td class="num">{a.items_low} to {a.items_high}</td><td>{_day(a.due)}</td>'
            f'<td class="num">{_pct(a.p_on_time)}</td>'
            + "".join(f"<td>{d}</td>" for d in dates)
            + "</tr>"
        )
    return (
        '<table><thead><tr><th>Commitment</th><th class="num">Items</th><th>Due</th>'
        '<th class="num">Chance on time</th><th>50% by</th><th>85% by</th><th>95% by</th>'
        f"</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )


def _overload_list(forecast: Forecast, names: dict[str, str]) -> str:
    items = []
    for person, name in names.items():
        weeks = [r.week for r in forecast.load if r.person == person]
        heavy = [r.week for r in forecast.load if r.person == person and r.label == "overloaded"]
        if heavy:
            when = ", ".join(_day(w) for w in heavy)
            items.append(
                f"<li>{_e(name)}: overloaded in {len(heavy)} of {len(weeks)} weeks "
                f"(weeks of {when})</li>"
            )
    return f"<ul>{''.join(items)}</ul>" if items else "<p>Nobody is overloaded.</p>"


def write_report(
    plan: Plan, results: list[ScenarioResult], calibration: Calibration, out: Path
) -> Path:
    """Write ``index.html``, ``forecast.svg`` and ``load.svg`` to ``out``; return the page."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    baseline = results[0].forecast
    names = {p.id: p.name for p in plan.team.people}
    forecast_chart, load_chart = forecast_svg(baseline), load_svg(baseline, names)
    (out / "forecast.svg").write_text(forecast_chart, encoding="utf-8")
    (out / "load.svg").write_text(load_chart, encoding="utf-8")
    case = "".join(f"<p>{_e(line)}</p>" for line in hire_case(results).splitlines())
    verdict = "passed" if calibration.passed else "failed"
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Capacity plan</title><style>{PAGE_STYLE}</style></head>
<body><main>
<h1>Capacity plan</h1>
<p class="muted">A made-up team of {len(plan.team.people)} people. {baseline.runs:,} simulated
futures from {_day(plan.start)} {plan.start.year}, over {plan.horizon_weeks} weeks.</p>
<section id="summary"><h2>The case</h2><div class="case">{case}</div></section>
<section id="forecast"><h2>When each commitment is done</h2>
<p class="muted">Bar: from the date half the futures finish to the date 95% do. Tick: 85%.
Dashed: the due date.</p>
<div class="chart">{forecast_chart}</div>
{_forecast_table(baseline)}</section>
<section id="load"><h2>Who is overloaded, week by week</h2>
<p class="muted">Load from booked time, accounts juggled and support duty, read by fuzzy
rules. It protects people; it is not a score of their output.</p>
<div class="chart">{load_chart}</div>
{_overload_list(baseline, names)}</section>
<section id="scenarios"><h2>What-if options</h2>{_scenario_table(results)}</section>
<section id="method"><h2>How it works</h2>
<p>Each person's past weeks are adjusted for the load they carried then, replayed thousands of
times against the weeks ahead (time off, ramp-up, and this week's load), and summed per
commitment. Ranges come from the spread of those futures.</p>
<p>Calibration ({verdict}): on {calibration.cases} test cases drawn from a known process,
{_pct(calibration.by_p50)} finished by the 50% date (gate {_pct(BY_P50[0])} to
{_pct(BY_P50[1])}) and {_pct(calibration.by_p85)} by the 85% date (gate {_pct(BY_P85[0])} to
{_pct(BY_P85[1])}).</p></section>
</main></body></html>
"""
    path = out / "index.html"
    path.write_text(page, encoding="utf-8")
    return path
