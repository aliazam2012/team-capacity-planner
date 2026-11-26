"""The Monte Carlo forecast over fuzzy-adjusted base rates."""

from datetime import date, timedelta
from pathlib import Path

import pytest

from capacity_planner.inputs import load_plan
from capacity_planner.model import Allocation, Commitment, Person, Plan, Team, WeekRecord
from capacity_planner.simulate import base_rates, person_week_factor, simulate

START = date(2026, 3, 2)


def _history(
    person: str,
    items: int,
    weeks: int = 8,
    accounts: int = 1,
    days: float = 5.0,
    allocation: float = 1.0,
) -> list[WeekRecord]:
    return [
        WeekRecord(
            week=START - timedelta(weeks=w + 1),
            person=person,
            items=items,
            allocation=allocation,
            accounts=accounts,
            support=0.0,
            days=days,
        )
        for w in range(weeks)
    ]


def _plan(
    people: list[Person],
    allocations: list[Allocation],
    history: list[WeekRecord],
    demand: list[Commitment],
    horizon: int = 26,
) -> Plan:
    team = Team(people=people, allocations=allocations)
    return Plan(team=team, history=history, demand=demand, start=START, horizon_weeks=horizon)


ANA = Person(id="ana", name="Ana", start=date(2025, 1, 6))


def test_same_seed_same_forecast(northwind: Path) -> None:
    plan = load_plan(northwind)
    assert simulate(plan, runs=500, seed=3) == simulate(plan, runs=500, seed=3)
    assert simulate(plan, runs=500, seed=3) != simulate(plan, runs=500, seed=4)


def test_constant_history_gives_exact_date() -> None:
    plan = _plan(
        [ANA],
        [Allocation(person="ana", account="x", share=1.0)],
        _history("ana", 4),
        [Commitment(account="x", items_low=40, items_high=40, due=date(2026, 6, 1))],
    )
    acct = simulate(plan, runs=200).accounts[0]
    friday_of_week_ten = START + timedelta(weeks=9, days=4)
    assert acct.p50 == acct.p85 == acct.p95 == friday_of_week_ten
    assert acct.p_on_time == 1.0


def test_context_switching_counted_once() -> None:
    allocations = [Allocation(person="ana", account=a, share=1 / 3) for a in ("x", "y", "z")]
    plan = _plan([ANA], allocations, _history("ana", 6, accounts=3), [])
    assert person_week_factor(plan, "ana", START) * base_rates(plan.history)["ana"][0] == (
        pytest.approx(6.0, rel=0.02)
    )


def test_new_hire_uses_pool_and_ramp() -> None:
    new = Person(id="ben", name="Ben", start=START, ramp_weeks=4)
    allocations = [Allocation(person=p, account="x", share=1.0) for p in ("ana", "ben")]
    plan = _plan(
        [ANA, new],
        allocations,
        _history("ana", 4),
        [Commitment(account="x", items_low=10, items_high=10, due=date(2026, 6, 1))],
    )
    assert simulate(plan, runs=100).pooled == ["ben"]
    assert person_week_factor(plan, "ben", START) == pytest.approx(0.25)
    assert person_week_factor(plan, "ben", START + timedelta(weeks=3)) == pytest.approx(1.0)
    assert person_week_factor(plan, "ben", START - timedelta(weeks=1)) == 0.0


def test_leave_week_skipped() -> None:
    rates = base_rates([*_history("ana", 4, weeks=5), *_history("ana", 0, weeks=1, days=0.0)])
    assert rates["ana"] == [4.0] * 5


def test_thin_history_falls_back_to_pool() -> None:
    cara = Person(id="cara", name="Cara", start=date(2025, 1, 6))
    allocations = [Allocation(person=p, account="x", share=1.0) for p in ("ana", "cara")]
    history = [*_history("ana", 4), *_history("cara", 9, weeks=3)]
    plan = _plan(
        [ANA, cara],
        allocations,
        history,
        [Commitment(account="x", items_low=10, items_high=10, due=date(2026, 6, 1))],
    )
    assert simulate(plan, runs=100).pooled == ["cara"]


def test_unreachable_backlog_is_beyond_horizon() -> None:
    plan = _plan(
        [ANA],
        [Allocation(person="ana", account="x", share=1.0)],
        _history("ana", 4),
        [Commitment(account="x", items_low=900, items_high=900, due=date(2026, 6, 1))],
        horizon=10,
    )
    acct = simulate(plan, runs=100).accounts[0]
    assert (acct.p50, acct.p85, acct.p95, acct.p_on_time) == (None, None, None, 0.0)


def test_zero_items_and_past_due() -> None:
    demand = [
        Commitment(account="x", items_low=0, items_high=0, due=date(2026, 1, 1)),
        Commitment(account="x", items_low=5, items_high=5, due=date(2026, 1, 1)),
    ]
    plan = _plan(
        [ANA], [Allocation(person="ana", account="x", share=1.0)], _history("ana", 4), demand
    )
    done, late = simulate(plan, runs=100).accounts
    assert (done.p_on_time, done.p50) == (1.0, START)
    assert late.p_on_time == 0.0
    assert late.p50 is not None


def test_half_booked_person_delivers_half() -> None:
    plan = _plan([ANA], [Allocation(person="ana", account="x", share=0.5)], _history("ana", 4), [])
    assert person_week_factor(plan, "ana", START) == pytest.approx(0.5)


def test_load_has_one_row_per_person_week(northwind: Path) -> None:
    plan = load_plan(northwind)
    forecast = simulate(plan, runs=100)
    keys = {(row.person, row.week) for row in forecast.load}
    assert len(keys) == len(forecast.load) == len(plan.team.people) * plan.horizon_weeks
