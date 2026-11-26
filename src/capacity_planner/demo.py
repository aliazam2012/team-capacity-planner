"""Northwind: the made-up team every example, test and report uses.

Names, accounts, rates and dates are invented. The history is drawn, week by week, from a
known process: Poisson items at a person's true rate, times their fuzzy focus that week, times
the share of the week they were available. The calibration gate draws from the same process,
so the demo and the gate agree on what "true" means.
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import yaml

from capacity_planner.inputs import days_available, delivery_share, planned_week
from capacity_planner.load import assess
from capacity_planner.model import Team

HISTORY_END = date(2026, 11, 23)  # the last Monday of history; the plan starts a week later
HISTORY_WEEKS = 26

PEOPLE = [
    ("avery", "Avery Stone"),
    ("bea", "Bea Lindqvist"),
    ("cal", "Cal Moreno"),
    ("dana", "Dana Okafor"),
    ("eli", "Eli Park"),
    ("fern", "Fern Ito"),
    ("gus", "Gus Halvorsen"),
    ("hana", "Hana Rios"),
]
ALLOCATIONS = [
    ("avery", "harbor", 0.6), ("avery", "juniper", 0.4),
    ("bea", "harbor", 1.0),
    ("cal", "juniper", 0.5), ("cal", "lumen", 0.5),
    ("dana", "juniper", 0.4), ("dana", "lumen", 0.3), ("dana", "harbor", 0.3),
    ("eli", "lumen", 1.0),
    ("fern", "harbor", 0.5), ("fern", "juniper", 0.5),
    ("gus", "juniper", 0.7), ("gus", "lumen", 0.4),
    ("hana", "lumen", 0.6), ("hana", "harbor", 0.4),
]  # fmt: skip
ROTATION = ["avery", "cal", "dana", "gus"]
HOLIDAYS = [
    "2026-07-03", "2026-09-07", "2026-11-26", "2026-11-27", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-05-31",
]  # fmt: skip
LEAVE = [
    ("bea", "2026-08-10", "2026-08-21"),
    ("cal", "2026-10-05", "2026-10-09"),
    ("eli", "2026-12-21", "2027-01-01"),
    ("fern", "2027-02-08", "2027-02-12"),
    ("hana", "2027-03-15", "2027-03-19"),
]
DEMAND = [
    ("harbor", 136, 150, "2027-02-26"),
    ("juniper", 92, 104, "2027-03-12"),
    ("lumen", 132, 146, "2027-03-31"),
]
SCENARIOS = [
    {
        "name": (
            "One hire on 2027-01-04 for Juniper, 8-week ramp; "
            "Dana leaves Juniper; the hire joins support"
        ),
        "add_people": [
            {"id": "iris", "name": "Iris Novak", "start": "2027-01-04", "ramp_weeks": 8}
        ],
        "add_allocations": [
            {"person": "iris", "account": "juniper", "share": 0.7},
            {"person": "dana", "account": "harbor", "share": 0.5},
            {"person": "dana", "account": "lumen", "share": 0.5},
        ],
        "remove_allocations": [["dana", "harbor"], ["dana", "lumen"], ["dana", "juniper"]],
        "rotation": {"people": [*ROTATION, "iris"], "share": 0.3, "start": "2026-06-01"},
    },
    {
        "name": "Rebalance: Dana works on Juniper only",
        "remove_allocations": [["dana", "harbor"], ["dana", "lumen"], ["dana", "juniper"]],
        "add_allocations": [{"person": "dana", "account": "juniper", "share": 1.0}],
    },
]


def draw_items(rng: np.random.Generator, rate: float, focus: float, available: float) -> int:
    """One person-week of finished items under the known process."""
    return int(rng.poisson(rate * focus * available))


def _team_data() -> dict[str, object]:
    first = HISTORY_END - timedelta(weeks=HISTORY_WEEKS - 1)
    return {
        "horizon_weeks": 26,
        "people": [{"id": i, "name": n, "start": "2025-06-02", "ramp_weeks": 0} for i, n in PEOPLE],
        "allocations": [{"person": p, "account": a, "share": s} for p, a, s in ALLOCATIONS],
        "rotation": {"people": ROTATION, "share": 0.3, "start": first.isoformat()},
        "leave": [{"person": p, "start": s, "end": e} for p, s, e in LEAVE],
        "holidays": HOLIDAYS,
    }


def _dump(data: object) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=False)


def write_demo(directory: Path, seed: int = 7) -> None:
    """Write the Northwind plan files to ``directory``."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    team_data = _team_data()
    team = Team.model_validate({k: v for k, v in team_data.items() if k != "horizon_weeks"})
    rng = np.random.default_rng(seed)
    rates = {pid: round(float(rng.uniform(3.0, 6.0)), 2) for pid, _ in PEOPLE}
    rows = []
    for back in range(HISTORY_WEEKS - 1, -1, -1):
        week = HISTORY_END - timedelta(weeks=back)
        for pid, _ in PEOPLE:
            allocation, accounts, support = planned_week(team, pid, week)
            days = days_available(team, pid, week)
            focus = assess(allocation, accounts, support).focus
            available = days / 5.0 * delivery_share(allocation, support)
            items = draw_items(rng, rates[pid], focus, available)
            rows.append([week.isoformat(), pid, items, allocation, accounts, support, days])
    with open(directory / "history.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["week", "person", "items", "allocation", "accounts", "support", "days"])
        writer.writerows(rows)
    (directory / "team.yaml").write_text(_dump(team_data), encoding="utf-8")
    demand = {
        "commitments": [
            {"account": a, "items_low": lo, "items_high": hi, "due": due}
            for a, lo, hi, due in DEMAND
        ]
    }
    (directory / "demand.yaml").write_text(_dump(demand), encoding="utf-8")
    (directory / "scenarios.yaml").write_text(_dump(SCENARIOS), encoding="utf-8")


if __name__ == "__main__":
    write_demo(Path(__file__).resolve().parents[2] / "examples" / "northwind")
