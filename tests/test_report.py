"""The HTML report: every section, readable charts, and no individual output numbers."""

import re
from pathlib import Path

from capacity_planner.backtest import Calibration
from capacity_planner.inputs import load_plan
from capacity_planner.report import write_report
from capacity_planner.scenarios import compare, hire_case

CAL = Calibration(cases=400, by_p50=0.52, by_p85=0.8275, passed=True)


def test_report_has_every_section_and_no_throughput(northwind: Path, tmp_path: Path) -> None:
    plan = load_plan(northwind)
    results = compare(plan, runs=500)
    page = write_report(plan, results, CAL, tmp_path).read_text()
    for section in ("summary", "forecast", "load", "scenarios", "method"):
        assert f'id="{section}"' in page
    for account in ("Harbor", "Juniper", "Lumen"):
        assert account in page
    for person in plan.team.people:
        assert person.name in page
    assert hire_case(results).splitlines()[-1].replace('"', "&quot;") in page
    names = "|".join(re.escape(p.name) for p in plan.team.people)
    assert not re.search(rf"(?:{names})[^<]{{0,60}}\d+(?:\.\d+)? items", page)
    assert "82.75%" in page or "83%" in page  # the calibration result is shown


def test_report_writes_readme_charts(northwind: Path, tmp_path: Path) -> None:
    plan = load_plan(northwind)
    write_report(plan, compare(plan, runs=200), CAL, tmp_path)
    for name in ("forecast.svg", "load.svg"):
        svg = (tmp_path / name).read_text()
        assert svg.startswith("<svg")
        assert "prefers-color-scheme: dark" in svg


def test_charts_stay_legible_on_a_phone(northwind: Path, tmp_path: Path) -> None:
    plan = load_plan(northwind)
    page = write_report(plan, compare(plan, runs=200), CAL, tmp_path).read_text()
    assert page.count('<div class="chart">') == 2  # each chart scrolls inside its own box
    assert ".chart svg" in page
    assert "min-width" in page


def test_forecast_axis_ends_soon_after_the_last_date(northwind: Path, tmp_path: Path) -> None:
    plan = load_plan(northwind)
    write_report(plan, compare(plan, runs=500), CAL, tmp_path)
    svg = (tmp_path / "forecast.svg").read_text()
    assert ">Apr<" in svg  # Lumen's 95% date is in April
    assert ">May<" not in svg  # the horizon runs to May, but nothing happens there
    assert ">Dec<" not in svg  # nor in December
