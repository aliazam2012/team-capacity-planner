"""What-if scenarios, compared on delivery odds and overload together, and the hiring case.

Every scenario runs with the same seed as today's plan, so differences come from the plan
change, not from luck. The hiring case is a template over those numbers; no model writes it.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from capacity_planner.model import Plan, Scenario
from capacity_planner.simulate import AccountForecast, Forecast, simulate

BASELINE = "Today's plan"


class ScenarioResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    forecast: Forecast
    overloaded_weeks: int


def apply(plan: Plan, scenario: Scenario) -> Plan:
    """The plan with the scenario's changes; the original plan is not changed."""
    where = f"scenario '{scenario.name}'"
    people = [*plan.team.people, *scenario.add_people]
    ids = [p.id for p in people]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{where}: a person id appears twice")
    known = set(ids)
    for person, _account in scenario.remove_allocations:
        if person not in known:
            raise ValueError(f"{where}: unknown person '{person}'")
    for a in scenario.add_allocations:
        if a.person not in known:
            raise ValueError(f"{where}: unknown person '{a.person}'")
    for person in scenario.rotation.people if scenario.rotation else []:
        if person not in known:
            raise ValueError(f"{where}: unknown person '{person}'")
    removed = {tuple(pair) for pair in scenario.remove_allocations}
    dropped = set(scenario.drop_accounts)
    kept = [a for a in plan.team.allocations if (a.person, a.account) not in removed]
    allocations = [a for a in [*kept, *scenario.add_allocations] if a.account not in dropped]
    rotation = scenario.rotation or plan.team.rotation
    team = plan.team.model_copy(
        update={"people": people, "allocations": allocations, "rotation": rotation}
    )
    demand = [c for c in plan.demand if c.account not in dropped]
    return plan.model_copy(update={"team": team, "demand": demand})


def _result(name: str, plan: Plan, runs: int, seed: int) -> ScenarioResult:
    forecast = simulate(plan, runs=runs, seed=seed)
    overloaded = sum(1 for row in forecast.load if row.label == "overloaded")
    return ScenarioResult(name=name, forecast=forecast, overloaded_weeks=overloaded)


def compare(plan: Plan, runs: int = 10_000, seed: int = 7) -> list[ScenarioResult]:
    """Today's plan first, then each scenario in the plan, all with the same seed."""
    results = [_result(BASELINE, plan, runs, seed)]
    for scenario in plan.scenarios:
        results.append(_result(scenario.name, apply(plan, scenario), runs, seed))
    return results


def _odds(result: ScenarioResult) -> str:
    parts = [f"{a.account.title()} {round(a.p_on_time * 100)}%" for a in result.forecast.accounts]
    return ", ".join(parts)


def hire_case(results: list[ScenarioResult]) -> str:
    """The case, in plain sentences, from the computed numbers only.

    Each option is judged by its worst account (a plan is only as safe as its riskiest
    commitment), and any account an option makes worse by more than two points is named.
    """
    baseline, options = results[0], results[1:]
    today = {a.account: a.p_on_time for a in baseline.forecast.accounts}
    lines = [
        f"{baseline.name}: chance on time {_odds(baseline)}; "
        f"{baseline.overloaded_weeks} overloaded person-weeks."
    ]
    for r in options:
        falls = [
            f"{a.account.title()} falls to {round(a.p_on_time * 100)}%"
            for a in r.forecast.accounts
            if a.p_on_time < today[a.account] - 0.02
        ]
        cost = f" Trade-off: {', '.join(falls)}." if falls else ""
        lines.append(f"{r.name}: {_odds(r)}; {r.overloaded_weeks} overloaded person-weeks.{cost}")
    if options:

        def worst(r: ScenarioResult) -> AccountForecast:
            return min(r.forecast.accounts, key=lambda a: a.p_on_time)

        best = max(options, key=lambda r: worst(r).p_on_time)
        now, then = worst(baseline), worst(best)
        lines.append(
            f'Recommended: "{best.name}". Its riskiest account is {then.account.title()} at '
            f"{round(then.p_on_time * 100)}% (today the riskiest is {now.account.title()} at "
            f"{round(now.p_on_time * 100)}%), with {best.overloaded_weeks} overloaded "
            f"person-weeks against {baseline.overloaded_weeks} today."
        )
    return "\n".join(lines)
