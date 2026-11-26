"""The weekly tracker: log what each person finished, with the week's facts filled from the plan.

A lead types one number per person per week; allocation, accounts, support duty and days
available come from ``team.yaml``, so the history always carries what the forecast needs.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import yaml

from capacity_planner.inputs import days_available, planned_week
from capacity_planner.model import Team, WeekRecord

FIELDS = ["week", "person", "items", "allocation", "accounts", "support", "days"]


def log_week(
    directory: Path, week: date, person: str, items: int, days: float | None = None
) -> WeekRecord:
    """Append one person-week to ``history.csv``. ``days`` defaults to the working days the
    plan says the person was available (holidays and leave taken out)."""
    directory = Path(directory)
    data = yaml.safe_load((directory / "team.yaml").read_text(encoding="utf-8")) or {}
    data.pop("horizon_weeks", None)
    team = Team.model_validate(data)
    if person not in {p.id for p in team.people}:
        raise ValueError(f"log-week: unknown person '{person}'")
    if week.weekday() != 0:
        raise ValueError(f"log-week: week {week} is not a Monday")
    history = directory / "history.csv"
    with open(history, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["week"] == week.isoformat() and row["person"] == person:
                raise ValueError(f"log-week: {person} is already logged for {week}")
    allocation, accounts, support = planned_week(team, person, week)
    record = WeekRecord(
        week=week,
        person=person,
        items=items,
        allocation=allocation,
        accounts=accounts,
        support=support,
        days=days_available(team, person, week) if days is None else days,
    )
    text = history.read_text(encoding="utf-8")
    with open(history, "a", newline="", encoding="utf-8") as f:
        if text and not text.endswith("\n"):
            f.write("\n")  # a hand-edited file may have lost its last line break
        csv.writer(f, lineterminator="\n").writerow(
            [week.isoformat(), person, items, allocation, accounts, support, record.days]
        )
    return record
