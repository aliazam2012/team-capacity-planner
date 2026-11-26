"""Read a plan from plain files, check that its parts agree, and describe one person's week.

A plan directory holds ``team.yaml``, ``history.csv``, ``demand.yaml`` and, optionally,
``scenarios.yaml``. Every problem is reported with the file part and the name that is wrong.
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

from capacity_planner.model import SUPPORT, Commitment, Plan, Scenario, Team, WeekRecord


def _yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None


def _check(plan: Plan) -> None:
    people = {p.id for p in plan.team.people}
    accounts = {a.account for a in plan.team.allocations if a.account != SUPPORT}
    for a in plan.team.allocations:
        if a.person not in people:
            raise ValueError(f"allocations: unknown person '{a.person}'")
    for leave in plan.team.leave:
        if leave.person not in people:
            raise ValueError(f"leave: unknown person '{leave.person}'")
    if plan.team.rotation:
        for person in plan.team.rotation.people:
            if person not in people:
                raise ValueError(f"rotation: unknown person '{person}'")
    for record in plan.history:
        if record.person not in people:
            raise ValueError(f"history: unknown person '{record.person}'")
    for c in plan.demand:
        if c.account not in accounts:
            raise ValueError(f"demand: unknown account '{c.account}'")


def load_plan(directory: Path, start: date | None = None) -> Plan:
    """The plan in ``directory``. ``start`` defaults to the Monday after the last history week."""
    directory = Path(directory)
    team_data = _yaml(directory / "team.yaml") or {}
    horizon = team_data.pop("horizon_weeks", 26)
    team = Team.model_validate(team_data)
    with open(directory / "history.csv", newline="", encoding="utf-8") as f:
        history = [WeekRecord.model_validate(row) for row in csv.DictReader(f)]
    demand = [
        Commitment.model_validate(c)
        for c in (_yaml(directory / "demand.yaml") or {}).get("commitments", [])
    ]
    scenarios = [Scenario.model_validate(s) for s in (_yaml(directory / "scenarios.yaml") or [])]
    if start is None:
        if not history:
            raise ValueError("start: no history to start after; give a start date")
        start = max(r.week for r in history) + timedelta(days=7)
    plan = Plan(
        team=team,
        history=history,
        demand=demand,
        scenarios=scenarios,
        start=start,
        horizon_weeks=horizon,
    )
    _check(plan)
    return plan


def delivery_share(allocation: float, support: float) -> float:
    """The share of a full week booked on delivery, capped at one: overbooking adds no output."""
    return min(max(allocation - support, 0.0), 1.0)


def planned_week(team: Team, person: str, week: date) -> tuple[float, int, float]:
    """(allocation including support, delivery accounts, support share) for one person-week."""
    active = [a for a in team.allocations if a.person == person and a.active(week)]
    delivery = [a for a in active if a.account != SUPPORT and a.share > 0.0]
    support = sum(a.share for a in active if a.account == SUPPORT)
    started = {p.id for p in team.people if p.start <= week + timedelta(days=4)}
    if team.rotation and team.rotation.on_duty(week, started) == person:
        support += team.rotation.share
    allocation = sum(a.share for a in delivery) + support
    return round(allocation, 4), len(delivery), round(support, 4)


def days_available(team: Team, person: str, week: date) -> float:
    """Working days (Monday to Friday) the person is employed and not on leave or a holiday."""
    who = next(p for p in team.people if p.id == person)
    holidays = set(team.holidays)
    leave = [(lv.start, lv.end) for lv in team.leave if lv.person == person]
    days = 0
    for offset in range(5):
        day = week + timedelta(days=offset)
        if day < who.start or day in holidays or any(s <= day <= e for s, e in leave):
            continue
        days += 1
    return float(days)
