"""The forecast: replay each person's own past weeks thousands of times, adjusted for the week
ahead, and read off when each commitment is done.

1. Base rates. A past week's finished items carry the load the person had then, so each is
   divided by that week's fuzzy focus, the share of the week available, and the share booked
   on delivery. What is left is what they finish in a full, focused, delivery-only week.
2. Each simulated week, a person's base rate is drawn from their own base rates (the team's
   pool if they have fewer than ``MIN_HISTORY``), times the week's planned availability, focus
   and delivery share. So context switching counts once: in the plan, not twice. Draws are a
   two-level bootstrap: each run resamples the history first, so a short history's uncertain
   average widens the range (measured: one level left the 85% date right 78.5% of the time).
3. Items split across the person's delivery accounts in proportion to share and burn down each
   commitment; scope uncertain between a low and a high count is drawn once per run.
4. Completion is fractional within a week. ``p50``, ``p85`` and ``p95`` are the dates by which
   that share of runs finished (None: not inside the horizon); ``p_on_time`` is the share of
   runs finished by the due date.
"""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
from pydantic import BaseModel, ConfigDict

from capacity_planner.inputs import days_available, delivery_share, planned_week
from capacity_planner.load import assess
from capacity_planner.model import SUPPORT, Person, Plan, Team, WeekRecord, monday

MIN_HISTORY = 4
PERCENTILES = (50, 85, 95)


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class AccountForecast(_Model):
    account: str
    due: date
    items_low: int
    items_high: int
    p_on_time: float
    p50: date | None
    p85: date | None
    p95: date | None


class PersonWeek(_Model):
    person: str
    week: date
    label: str
    score: float


class Forecast(_Model):
    runs: int
    seed: int
    start: date
    horizon_weeks: int
    accounts: list[AccountForecast]
    load: list[PersonWeek]
    pooled: list[str]


def ramp(person: Person, week: date) -> float:
    """0 before the start; then 25% in the first week rising evenly to 100% at the ramp's end."""
    if week + timedelta(days=4) < person.start:
        return 0.0
    if person.ramp_weeks <= 0:
        return 1.0
    k = (week - monday(person.start)).days // 7
    if person.ramp_weeks == 1:
        return 0.25 if k == 0 else 1.0
    return min(1.0, 0.25 + 0.75 * k / (person.ramp_weeks - 1))


def base_rates(history: list[WeekRecord]) -> dict[str, list[float]]:
    """Items per full, focused, delivery-only week, per person. Weeks with no days available or
    no delivery booked are skipped: there is nothing to divide by."""
    rates: dict[str, list[float]] = {}
    for r in history:
        share = delivery_share(r.allocation, r.support)
        if r.days <= 0.0 or r.accounts == 0 or share <= 0.0:
            continue
        focus = assess(r.allocation, r.accounts, r.support).focus
        rates.setdefault(r.person, []).append(r.items / (focus * (r.days / 5.0) * share))
    return rates


def person_week_factor(plan: Plan, person: str, week: date) -> float:
    """What share of a base rate the person delivers in ``week``: availability (days and ramp),
    planned focus, and delivery share."""
    who = next(p for p in plan.team.people if p.id == person)
    allocation, accounts, support = planned_week(plan.team, person, week)
    if accounts == 0:
        return 0.0
    available = days_available(plan.team, person, week) / 5.0 * ramp(who, week)
    focus = assess(allocation, accounts, support).focus
    return available * focus * delivery_share(allocation, support)


def _splits(team: Team, person: str, week: date) -> dict[str, float]:
    shares = {
        a.account: a.share
        for a in team.allocations
        if a.person == person and a.account != SUPPORT and a.active(week) and a.share > 0.0
    }
    total = sum(shares.values())
    return {account: share / total for account, share in shares.items()} if total else {}


def _workday(start: date, t: float) -> date:
    """The working day on which fractional week ``t`` (counted from ``start``) is reached."""
    k = max(math.ceil(round(t * 5.0, 9)) - 1, 0)
    return monday(start) + timedelta(days=7 * (k // 5) + k % 5)


def completion_times(cumulative: np.ndarray, weekly: np.ndarray, scope: np.ndarray) -> np.ndarray:
    """Fractional weeks to reach each run's scope; inf if never; 0 for an empty scope."""
    reached = cumulative >= scope[:, None]
    ever = reached.any(axis=1)
    w = np.argmax(reached, axis=1)
    rows = np.arange(len(scope))
    before = np.where(w > 0, cumulative[rows, np.maximum(w - 1, 0)], 0.0)
    this = weekly[rows, w]
    with np.errstate(divide="ignore", invalid="ignore"):
        frac = np.where(this > 0, (scope - before) / this, 1.0)
    t = np.where(ever, w + frac, np.inf)
    return np.where(scope <= 0, 0.0, t)


def _two_level_draws(
    source: np.ndarray, runs: int, weeks: int, rng: np.random.Generator
) -> np.ndarray:
    """Weekly base rates for every run. Each run first resamples the history it believes in
    (a bootstrap replicate), then draws its weeks from that replicate, so the uncertainty in a
    person's average from a short history widens the range instead of being taken as known."""
    n = len(source)
    replicate = rng.integers(0, n, size=(runs, n))
    picks = rng.integers(0, n, size=(runs, weeks))
    return source[np.take_along_axis(replicate, picks, axis=1)]


def account_times(
    plan: Plan, runs: int, rng: np.random.Generator, rates: dict[str, list[float]]
) -> tuple[list[np.ndarray], list[str]]:
    """Fractional weeks to finish each commitment in every run, and who drew from the pool."""
    weeks = plan.weeks()
    pool = np.array([r for values in rates.values() for r in values]) if rates else np.zeros(1)
    accounts = sorted({c.account for c in plan.demand})
    per_account = {a: np.zeros((runs, len(weeks))) for a in accounts}
    pooled = []
    for person in plan.team.people:
        own = rates.get(person.id, [])
        if len(own) < MIN_HISTORY:
            pooled.append(person.id)
        source = np.array(own) if len(own) >= MIN_HISTORY else pool
        draws = _two_level_draws(source, runs, len(weeks), rng)
        factors = np.array([person_week_factor(plan, person.id, w) for w in weeks])
        items = draws * factors
        for i, week in enumerate(weeks):
            for account, part in _splits(plan.team, person.id, week).items():
                if account in per_account:
                    per_account[account][:, i] += items[:, i] * part
    times = []
    for c in plan.demand:
        weekly = per_account[c.account]
        scope = rng.integers(c.items_low, c.items_high + 1, size=runs).astype(float)
        times.append(completion_times(np.cumsum(weekly, axis=1), weekly, scope))
    return times, pooled


def simulate(plan: Plan, runs: int = 10_000, seed: int = 7) -> Forecast:
    rng = np.random.default_rng(seed)
    times, pooled = account_times(plan, runs, rng, base_rates(plan.history))
    results = []
    for c, t in zip(plan.demand, times, strict=True):
        finished = [_workday(plan.start, x) if np.isfinite(x) else None for x in t]
        on_time = sum(1 for x, d in zip(t, finished, strict=True) if x == 0.0 or (d and d <= c.due))
        marks = np.percentile(t, PERCENTILES, method="inverted_cdf")
        p50, p85, p95 = (_workday(plan.start, m) if np.isfinite(m) else None for m in marks)
        results.append(AccountForecast(
            account=c.account, due=c.due, items_low=c.items_low, items_high=c.items_high,
            p_on_time=round(on_time / runs, 4), p50=p50, p85=p85, p95=p95,
        ))  # fmt: skip
    load = []
    for person in plan.team.people:
        for week in plan.weeks():
            if ramp(person, week) == 0.0:
                continue
            a = assess(*planned_week(plan.team, person.id, week))
            load.append(PersonWeek(person=person.id, week=week, label=a.label, score=a.score))
    return Forecast(
        runs=runs,
        seed=seed,
        start=plan.start,
        horizon_weeks=plan.horizon_weeks,
        accounts=results,
        load=load,
        pooled=pooled,
    )
