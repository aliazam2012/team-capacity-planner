"""The assistant's tools: read-only views of a computed plan.

They return delivery odds, dates, load labels and the hiring case. None returns how many items
a person finished: the assistant cannot rank people by output because it never sees it.
Percents are whole numbers and dates are ISO strings, so an answer quotes them as given.
"""

from __future__ import annotations

from freight_agents.agentcore.tools import Risk, Tool, tool
from pydantic import BaseModel, ConfigDict

from capacity_planner.model import SUPPORT, Plan
from capacity_planner.scenarios import BASELINE, ScenarioResult, apply, hire_case


class Bundle(BaseModel):
    """A computed plan the tools read: the results per option, names, and who works where."""

    model_config = ConfigDict(frozen=True)

    names: dict[str, str]
    accounts: dict[str, dict[str, list[str]]]  # option -> person -> delivery accounts
    results: list[ScenarioResult]


def build_bundle(plan: Plan, results: list[ScenarioResult]) -> Bundle:
    plans = {BASELINE: plan} | {s.name: apply(plan, s) for s in plan.scenarios}
    accounts = {
        option: {
            p.id: sorted({a.account for a in p_plan.team.allocations
                          if a.person == p.id and a.account != SUPPORT})
            for p in p_plan.team.people
        }
        for option, p_plan in plans.items()
    }  # fmt: skip
    names = {p.id: p.name for p_plan in plans.values() for p in p_plan.team.people}
    return Bundle(names=names, accounts=accounts, results=results)


class ForecastIn(BaseModel):
    account: str | None  # null: every commitment
    option: str | None  # null: today's plan


class AccountRow(BaseModel):
    account: str
    items_low: int
    items_high: int
    due: str
    chance_on_time_percent: int
    p50: str | None
    p85: str | None
    p95: str | None


class ForecastOut(BaseModel):
    option: str
    simulated_futures: int
    accounts: list[AccountRow]


class LoadIn(BaseModel):
    person: str | None  # a name or id; null: everyone
    option: str | None


class PersonLoad(BaseModel):
    name: str
    accounts: list[str]
    weeks: int
    overloaded_weeks: int
    busy_weeks: int
    overloaded_week_dates: list[str]


class LoadOut(BaseModel):
    option: str
    people: list[PersonLoad]


class CompareIn(BaseModel):
    pass


class OptionRow(BaseModel):
    name: str
    chance_on_time_percent: dict[str, int]
    overloaded_person_weeks: int


class CompareOut(BaseModel):
    options: list[OptionRow]
    hiring_case: str


def build_tools(bundle: Bundle) -> dict[str, Tool]:
    by_name = {r.name: r for r in bundle.results}

    def option(name: str | None) -> ScenarioResult:
        if name is None:
            return bundle.results[0]
        if name not in by_name:
            raise ValueError(f"unknown option '{name}'; options: {', '.join(by_name)}")
        return by_name[name]

    def person_id(text: str) -> str:
        wanted = text.strip().lower()
        for pid, name in bundle.names.items():
            if wanted in (pid, name.lower(), name.split()[0].lower()):
                return pid
        raise ValueError(f"unknown person '{text}'; people: {', '.join(bundle.names.values())}")

    @tool(
        name="get_forecast",
        description="When each commitment is done in one option: chance on time (percent), and "
        "the dates by which 50%, 85% and 95% of simulated futures finish. account null means "
        "every commitment; option null means today's plan.",
        risk=Risk.READ,
    )
    def get_forecast(args: ForecastIn) -> ForecastOut:
        result = option(args.option)
        rows = result.forecast.accounts
        if args.account is not None:
            known = sorted(a.account for a in rows)
            rows = [a for a in rows if a.account == args.account.strip().lower()]
            if not rows:
                raise ValueError(f"unknown account '{args.account}'; accounts: {', '.join(known)}")
        return ForecastOut(
            option=result.name,
            simulated_futures=result.forecast.runs,
            accounts=[
                AccountRow(
                    account=a.account, items_low=a.items_low, items_high=a.items_high,
                    due=a.due.isoformat(), chance_on_time_percent=round(a.p_on_time * 100),
                    p50=a.p50.isoformat() if a.p50 else None,
                    p85=a.p85.isoformat() if a.p85 else None,
                    p95=a.p95.isoformat() if a.p95 else None,
                )
                for a in rows
            ],
        )  # fmt: skip

    @tool(
        name="get_load",
        description="Weekly load per person in one option: the accounts they work on, how many "
        "weeks they are busy or overloaded, and which weeks are overloaded. person null means "
        "everyone; option null means today's plan. Never reports individual output.",
        risk=Risk.READ,
    )
    def get_load(args: LoadIn) -> LoadOut:
        result = option(args.option)
        people = (
            [person_id(args.person)]
            if args.person
            else list(dict.fromkeys(r.person for r in result.forecast.load))
        )
        rows = []
        for pid in people:
            weeks = [r for r in result.forecast.load if r.person == pid]
            rows.append(PersonLoad(
                name=bundle.names[pid],
                accounts=bundle.accounts.get(result.name, {}).get(pid, []),
                weeks=len(weeks),
                overloaded_weeks=sum(r.label == "overloaded" for r in weeks),
                busy_weeks=sum(r.label == "busy" for r in weeks),
                overloaded_week_dates=[r.week.isoformat() for r in weeks
                                       if r.label == "overloaded"],
            ))  # fmt: skip
        return LoadOut(option=result.name, people=rows)

    @tool(
        name="compare_options",
        description="Every option side by side: chance on time per account (percent) and "
        "overloaded person-weeks, plus the hiring case written from those numbers.",
        risk=Risk.READ,
    )
    def compare_options(args: CompareIn) -> CompareOut:
        return CompareOut(
            options=[
                OptionRow(
                    name=r.name,
                    chance_on_time_percent={a.account: round(a.p_on_time * 100)
                                            for a in r.forecast.accounts},
                    overloaded_person_weeks=r.overloaded_weeks,
                )
                for r in bundle.results
            ],
            hiring_case=hire_case(bundle.results),
        )  # fmt: skip

    return {t.name: t for t in (get_forecast, get_load, compare_options)}
