"""Plan files: loading, cross-checks, and what one person's week looks like."""

from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

from capacity_planner.inputs import load_plan, planned_week
from capacity_planner.model import Allocation, Commitment, Person, Rotation, Team, WeekRecord


def test_load_plan_reads_northwind(northwind: Path) -> None:
    plan = load_plan(northwind)
    people = {p.id for p in plan.team.people}
    assert len(people) >= 6
    accounts = {a.account for a in plan.team.allocations}
    assert {"harbor", "juniper", "lumen"} <= accounts
    weeks = {}
    for record in plan.history:
        weeks.setdefault(record.person, set()).add(record.week)
    assert all(len(w) == 26 for w in weeks.values())
    last = max(r.week for r in plan.history)
    assert plan.start == last + timedelta(days=7)
    assert plan.demand
    assert plan.scenarios


def test_overbooked_allocation_accepted() -> None:
    team = Team(
        people=[Person(id="a", name="A", start=date(2026, 1, 5))],
        allocations=[
            Allocation(person="a", account="x", share=0.8),
            Allocation(person="a", account="y", share=0.5),
        ],
    )
    assert planned_week(team, "a", date(2026, 3, 2)) == (1.3, 2, 0.0)


def _copy(northwind: Path, tmp_path: Path) -> Path:
    for f in northwind.iterdir():
        (tmp_path / f.name).write_text(f.read_text())
    return tmp_path


def _edit(path: Path, change) -> None:  # type: ignore[no-untyped-def]
    data = yaml.safe_load(path.read_text())
    change(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False))


def test_negative_share_names_the_field() -> None:
    with pytest.raises(ValueError, match="share"):
        Allocation(person="a", account="x", share=-0.1)


def test_unknown_person_in_allocation_refused(northwind: Path, tmp_path: Path) -> None:
    d = _copy(northwind, tmp_path)
    _edit(
        d / "team.yaml",
        lambda t: t["allocations"].append({"person": "nobody", "account": "harbor", "share": 0.5}),
    )
    with pytest.raises(ValueError, match="allocations: unknown person 'nobody'"):
        load_plan(d)


def test_unknown_account_in_demand_refused(northwind: Path, tmp_path: Path) -> None:
    d = _copy(northwind, tmp_path)
    _edit(
        d / "demand.yaml",
        lambda m: m["commitments"].append(
            {"account": "atlantis", "items_low": 1, "items_high": 2, "due": "2027-03-01"}
        ),
    )
    with pytest.raises(ValueError, match="demand: unknown account 'atlantis'"):
        load_plan(d)


def test_low_above_high_refused() -> None:
    with pytest.raises(ValueError, match="items_low"):
        Commitment(account="x", items_low=9, items_high=5, due=date(2027, 1, 1))


def test_history_week_must_be_a_monday() -> None:
    with pytest.raises(ValueError, match="week"):
        WeekRecord(
            week=date(2026, 3, 3), person="a", items=1, allocation=1, accounts=1, support=0, days=5
        )


def test_planned_week_respects_allocation_dates_and_rotation() -> None:
    team = Team(
        people=[Person(id=p, name=p.upper(), start=date(2026, 1, 5)) for p in ("a", "b")],
        allocations=[
            Allocation(person="a", account="x", share=0.6),
            Allocation(person="a", account="y", share=0.4, start=date(2026, 3, 9)),
        ],
        rotation=Rotation(people=["a", "b"], share=0.3, start=date(2026, 3, 2)),
    )
    assert planned_week(team, "a", date(2026, 3, 2)) == (0.9, 1, 0.3)  # on support, y not begun
    assert planned_week(team, "a", date(2026, 3, 9)) == (1.0, 2, 0.0)  # b on support
    assert planned_week(team, "b", date(2026, 3, 9)) == (0.3, 0, 0.3)


def test_rotation_skips_people_not_yet_started() -> None:
    team = Team(
        people=[
            Person(id="a", name="A", start=date(2026, 1, 5)),
            Person(id="b", name="B", start=date(2026, 3, 16)),
        ],
        allocations=[],
        rotation=Rotation(people=["a", "b"], share=0.3, start=date(2026, 3, 2)),
    )
    assert planned_week(team, "a", date(2026, 3, 2))[2] == 0.3
    assert planned_week(team, "a", date(2026, 3, 9))[2] == 0.3  # b has not started
    assert planned_week(team, "b", date(2026, 3, 9))[2] == 0.0
