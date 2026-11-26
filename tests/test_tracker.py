"""The weekly tracker: one row per person-week, filled from the plan."""

import shutil
from datetime import date, timedelta
from pathlib import Path

import pytest

from capacity_planner.inputs import load_plan, planned_week
from capacity_planner.tracker import log_week


@pytest.fixture
def team_dir(northwind: Path, tmp_path: Path) -> Path:
    d = tmp_path / "team"
    shutil.copytree(northwind, d)
    return d


def test_log_week_appends_filled_row(team_dir: Path) -> None:
    plan = load_plan(team_dir)
    week = plan.start
    record = log_week(team_dir, week, "avery", 4)
    assert (record.allocation, record.accounts, record.support) == planned_week(
        plan.team, "avery", week
    )
    assert record.days == 5.0
    after = load_plan(team_dir)
    assert after.history[-1] == record
    assert after.start == week + timedelta(days=7)


def test_log_week_refuses_duplicate(team_dir: Path) -> None:
    week = load_plan(team_dir).history[-1].week
    with pytest.raises(ValueError, match="already logged"):
        log_week(team_dir, week, "avery", 3)


def test_log_week_refuses_non_monday(team_dir: Path) -> None:
    with pytest.raises(ValueError, match="Monday"):
        log_week(team_dir, date(2026, 12, 1), "avery", 3)


def test_log_week_refuses_unknown_person(team_dir: Path) -> None:
    with pytest.raises(ValueError, match="unknown person 'zed'"):
        log_week(team_dir, load_plan(team_dir).start, "zed", 3)


def test_log_week_after_a_hand_edit_without_final_newline(team_dir: Path) -> None:
    history = team_dir / "history.csv"
    history.write_text(history.read_text().rstrip("\n"))
    plan = load_plan(team_dir)
    log_week(team_dir, plan.start, "bea", 5)
    after = load_plan(team_dir)
    assert len(after.history) == len(plan.history) + 1
    assert after.history[-1].person == "bea"
