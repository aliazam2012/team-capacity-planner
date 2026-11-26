"""The plan's data: the team, its history, what it has promised, and what-if scenarios.

Work is counted in finished items per person per week; weeks are keyed by their Monday.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import date, timedelta

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SUPPORT = "support"  # an allocation to this account is support or on-call duty, not delivery


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Person(_Model):
    id: str
    name: str
    start: date
    ramp_weeks: int = Field(default=0, ge=0)


class Allocation(_Model):
    person: str
    account: str
    share: float = Field(ge=0.0)
    start: date | None = None
    end: date | None = None

    def active(self, week: date) -> bool:
        """True if the allocation covers any day of the week starting on ``week``."""
        return (self.start is None or self.start <= week + timedelta(days=4)) and (
            self.end is None or self.end >= week
        )


class Rotation(_Model):
    """Support or on-call duty that moves to the next person every week."""

    people: list[str]
    share: float = Field(ge=0.0, le=1.0)
    start: date

    def on_duty(self, week: date, employed: Collection[str] | None = None) -> str | None:
        """Who is on duty in ``week``, cycling through the members who have started."""
        members = [p for p in self.people if employed is None or p in employed]
        if week < monday(self.start) or not members:
            return None
        return members[((week - monday(self.start)).days // 7) % len(members)]


class Leave(_Model):
    person: str
    start: date
    end: date

    @model_validator(mode="after")
    def _ordered(self) -> Leave:
        if self.end < self.start:
            raise ValueError(f"leave: end {self.end} is before start {self.start}")
        return self


class Team(_Model):
    people: list[Person]
    allocations: list[Allocation]
    rotation: Rotation | None = None
    leave: list[Leave] = []
    holidays: list[date] = []


class WeekRecord(_Model):
    """One person's finished items in one week, with the facts about that week the fuzzy step
    needs: allocation (support included), delivery accounts, support share, days available."""

    week: date
    person: str
    items: int = Field(ge=0)
    allocation: float = Field(ge=0.0)
    accounts: int = Field(ge=0)
    support: float = Field(ge=0.0, le=1.0)
    days: float = Field(ge=0.0, le=5.0)

    @field_validator("week")
    @classmethod
    def _monday(cls, week: date) -> date:
        if week.weekday() != 0:
            raise ValueError(f"week {week} is not a Monday")
        return week


class Commitment(_Model):
    account: str
    items_low: int = Field(ge=0)
    items_high: int = Field(ge=0)
    due: date

    @model_validator(mode="after")
    def _range(self) -> Commitment:
        if self.items_low > self.items_high:
            raise ValueError(
                f"items_low ({self.items_low}) is above items_high ({self.items_high})"
            )
        return self


class Scenario(_Model):
    name: str
    add_people: list[Person] = []
    add_allocations: list[Allocation] = []
    remove_allocations: list[tuple[str, str]] = []  # (person, account)
    drop_accounts: list[str] = []
    rotation: Rotation | None = None  # replaces the team's support rotation when given


class Plan(_Model):
    team: Team
    history: list[WeekRecord]
    demand: list[Commitment]
    scenarios: list[Scenario] = []
    start: date
    horizon_weeks: int = Field(default=26, ge=1, le=104)

    def weeks(self) -> list[date]:
        first = monday(self.start)
        return [first + timedelta(weeks=i) for i in range(self.horizon_weeks)]
