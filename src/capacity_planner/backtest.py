"""The calibration gate: do the forecast's ranges mean what they say?

Each case builds a random team with known true rates, draws 12 weeks of history from the known
process (``demo.draw_items``: Poisson at rate times focus times availability), forecasts one
commitment from that history alone, then draws the actual future from the same process. Over
many cases, the share finished by the forecast's 50th percentile should be about half, and by
its 85th percentile about 85%. One-sided, because "85% likely done by" is the claim made.

This proves the method is honest on data from the process it assumes. A real team should also
backtest its own history.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
from pydantic import BaseModel, ConfigDict

from capacity_planner.demo import draw_items
from capacity_planner.inputs import days_available, delivery_share, planned_week
from capacity_planner.load import assess
from capacity_planner.model import (
    Allocation,
    Commitment,
    Person,
    Plan,
    Rotation,
    Team,
    WeekRecord,
)
from capacity_planner.simulate import (
    _splits,
    account_times,
    base_rates,
    completion_times,
    person_week_factor,
)

HISTORY_END = date(2026, 1, 5)
HISTORY_WEEKS = 12
HORIZON_WEEKS = 40
BY_P50 = (0.45, 0.55)
BY_P85 = (0.80, 0.90)
ACCOUNTS = ("a", "b", "c")


class Calibration(BaseModel):
    model_config = ConfigDict(frozen=True)

    cases: int
    by_p50: float
    by_p85: float
    passed: bool


def synthetic_history(
    seed: int, people: int, weeks: int
) -> tuple[Team, list[WeekRecord], dict[str, float]]:
    """A random team, its true rates, and ``weeks`` of history drawn from the known process."""
    rng = np.random.default_rng(seed)
    ids = [f"p{i}" for i in range(people)]
    allocations = []
    for pid in ids:
        k = int(rng.integers(1, 4))
        scale = float(rng.choice([0.8, 1.0, 1.2]))
        for account in rng.choice(ACCOUNTS, size=k, replace=False):
            allocations.append(Allocation(person=pid, account=str(account), share=scale / k))
    first = HISTORY_END - timedelta(weeks=weeks - 1)
    team = Team(
        people=[Person(id=pid, name=pid.upper(), start=date(2020, 1, 6)) for pid in ids],
        allocations=allocations,
        rotation=Rotation(people=ids[: max(1, people // 2)], share=0.3, start=first),
    )
    rates = {pid: float(rng.uniform(3.0, 6.0)) for pid in ids}
    history = []
    for w in range(weeks):
        week = first + timedelta(weeks=w)
        for pid in ids:
            allocation, accounts, support = planned_week(team, pid, week)
            days = days_available(team, pid, week)
            focus = assess(allocation, accounts, support).focus
            available = days / 5.0 * delivery_share(allocation, support)
            items = draw_items(rng, rates[pid], focus, available) if accounts else 0
            history.append(
                WeekRecord(
                    week=week,
                    person=pid,
                    items=items,
                    allocation=allocation,
                    accounts=accounts,
                    support=support,
                    days=days,
                )
            )
    return team, history, rates


def _actual_weekly(
    plan: Plan, account: str, rates: dict[str, float], rng: np.random.Generator
) -> np.ndarray:
    """One draw of the real future: each person's Poisson items, split to ``account``."""
    weeks = plan.weeks()
    weekly = np.zeros(len(weeks))
    for person in plan.team.people:
        for i, week in enumerate(weeks):
            part = _splits(plan.team, person.id, week).get(account, 0.0)
            if part:
                factor = person_week_factor(plan, person.id, week)
                weekly[i] += int(rng.poisson(rates[person.id] * factor)) * part
    return weekly


def calibrate(seed: int = 11, cases: int = 400, runs: int = 2_000) -> Calibration:
    by_p50 = by_p85 = 0
    for case in range(cases):
        rng = np.random.default_rng([seed, case])
        people = int(rng.integers(3, 9))
        team, history, rates = synthetic_history(int(rng.integers(2**31)), people, HISTORY_WEEKS)
        start = max(r.week for r in history) + timedelta(weeks=1)
        probe = Plan(
            team=team, history=history, demand=[], start=start, horizon_weeks=HORIZON_WEEKS
        )
        account = str(rng.choice(sorted({a.account for a in team.allocations})))
        per_week = sum(
            rates[p.id] * person_week_factor(probe, p.id, start)
            * _splits(team, p.id, start).get(account, 0.0)
            for p in team.people
        )  # fmt: skip
        scope = max(1, round(per_week * float(rng.uniform(2.0, 12.0))))
        commitment = Commitment(
            account=account,
            items_low=scope,
            items_high=scope,
            due=start + timedelta(weeks=HORIZON_WEEKS),
        )
        plan = probe.model_copy(update={"demand": [commitment]})
        forecast, _ = account_times(plan, runs, rng, base_rates(history))
        p50, p85 = np.percentile(forecast[0], [50, 85], method="inverted_cdf")
        weekly = _actual_weekly(plan, account, rates, rng)[None, :]
        actual = completion_times(np.cumsum(weekly, axis=1), weekly, np.array([float(scope)]))[0]
        by_p50 += int(actual <= p50)
        by_p85 += int(actual <= p85)
    share50, share85 = by_p50 / cases, by_p85 / cases
    passed = BY_P50[0] <= share50 <= BY_P50[1] and BY_P85[0] <= share85 <= BY_P85[1]
    return Calibration(
        cases=cases, by_p50=round(share50, 4), by_p85=round(share85, 4), passed=passed
    )
