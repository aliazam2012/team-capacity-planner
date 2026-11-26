"""Each person's weekly load, from three plain facts about their week.

Inputs: total allocation (share of a full week booked, support included; above 1.0 is
overbooked), the number of delivery accounts they work across, and the share of the week on
support or on-call duty.

Both outputs come from full rule tables (one rule per combination of bands) read by
Takagi-Sugeno inference, so each output never decreases as load rises and lands exactly on a
table value at a band's peak:

- a load score from 0 to 100 and its label (light, balanced, busy, overloaded), for the team
  health view;
- a focus factor from 0.25 to 1.0, the share of a person's normal output they keep this week.
  With no support duty, one account keeps everything, two keep 80% and four 40%: the
  context-switching figures attributed to Gerald Weinberg (Quality Software Management,
  Volume 1, 1992) as quoted by Johanna Rothman (Computerworld, 2004). Three accounts (60%) and
  five or more (25%) are filled in between and beyond those two quoted points. Support duty
  takes focus off further, because interruptions fragment a week the way extra projects do.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, ConfigDict

from capacity_planner.fuzzy import Rule, Term, Variable, infer

Label = Literal["light", "balanced", "busy", "overloaded"]

ALLOCATION = Variable(
    "allocation",
    0.0,
    1.5,
    (
        Term("under", (0.0, 0.0, 0.5, 0.75)),
        Term("healthy", (0.5, 0.75, 0.95, 1.05)),
        Term("stretched", (0.95, 1.05, 1.1, 1.25)),
        Term("over", (1.1, 1.25, 1.5, 1.5)),
    ),
)
ACCOUNTS = Variable(
    "accounts",
    1.0,
    5.0,
    (
        Term("one", (1, 1, 1, 2)),
        Term("two", (1, 2, 2, 3)),
        Term("three", (2, 3, 3, 4)),
        Term("four", (3, 4, 4, 5)),
        Term("five", (4, 5, 5, 5)),
    ),
)
SUPPORT = Variable(
    "support",
    0.0,
    0.5,
    (
        Term("none", (0.0, 0.0, 0.0, 0.1)),
        Term("some", (0.0, 0.1, 0.2, 0.3)),
        Term("heavy", (0.2, 0.3, 0.5, 0.5)),
    ),
)
INPUTS = {v.name: v for v in (ALLOCATION, ACCOUNTS, SUPPORT)}

LOAD = Variable(
    "load",
    0.0,
    100.0,
    (
        Term("light", (0, 0, 20, 40)),
        Term("balanced", (20, 40, 55, 70)),
        Term("busy", (55, 70, 80, 90)),
        Term("overloaded", (80, 90, 100, 100)),
    ),
)

FOCUS = {"full": 1.0, "reduced": 0.8, "low": 0.6, "very_low": 0.4, "minimal": 0.25}

# Load: a base for how much of the week is booked, plus a step for juggling three or more
# accounts and for support duty, capped at 100. Every step is upward, so the table only rises.
BASE = {"under": 15.0, "healthy": 45.0, "stretched": 72.0, "over": 92.0}
SWITCHING = {"one": 0.0, "two": 0.0, "three": 15.0, "four": 25.0, "five": 30.0}
INTERRUPTIONS = {"none": 0.0, "some": 5.0, "heavy": 15.0}
LOAD_TABLE = {
    (a, c, s): min(100.0, BASE[a] + SWITCHING[c] + INTERRUPTIONS[s])
    for a in BASE
    for c in SWITCHING
    for s in INTERRUPTIONS
}
LOAD_RULES = [
    Rule((("allocation", a), ("accounts", c), ("support", s)), (("load", f"{a}.{c}.{s}"),))
    for a, c, s in LOAD_TABLE
]
LOAD_VALUES = {f"{a}.{c}.{s}": value for (a, c, s), value in LOAD_TABLE.items()}

# Focus. Rows: accounts; columns: support none, some, heavy.
FOCUS_TABLE = {
    "one": ("full", "reduced", "low"),
    "two": ("reduced", "low", "very_low"),
    "three": ("low", "very_low", "minimal"),
    "four": ("very_low", "minimal", "minimal"),
    "five": ("minimal", "minimal", "minimal"),
}
FOCUS_RULES = [
    Rule((("accounts", accounts), ("support", support)), (("focus", term),))
    for accounts, row in FOCUS_TABLE.items()
    for support, term in zip(("none", "some", "heavy"), row, strict=True)
]


class Assessment(BaseModel):
    model_config = ConfigDict(frozen=True)

    score: float
    label: Label
    focus: float


LABELS: tuple[Label, ...] = ("light", "balanced", "busy", "overloaded")


def _label(score: float) -> Label:
    """The band the score sits most in; on a tie, the heavier one."""
    grades = LOAD.grade(score)
    return max(LABELS, key=lambda name: (grades[name], LABELS.index(name)))


@lru_cache(maxsize=4096)
def _assess(allocation: float, accounts: int, support: float) -> Assessment:
    inputs = {"allocation": allocation, "accounts": float(accounts), "support": support}
    score = infer(inputs, INPUTS, LOAD_RULES, {"load": LOAD_VALUES})["load"]
    focus = infer(inputs, INPUTS, FOCUS_RULES, {"focus": FOCUS})["focus"]
    return Assessment(score=round(score, 2), label=_label(score), focus=round(focus, 4))


def assess(allocation: float, accounts: int, support: float) -> Assessment:
    """Load and focus for one person-week. Inputs outside the ranges are held to them."""
    return _assess(round(allocation, 4), max(accounts, 1), round(support, 4))
