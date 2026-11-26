"""What-if scenarios and the hiring case written from their numbers."""

import re
from datetime import date
from pathlib import Path

import pytest

from capacity_planner.inputs import load_plan
from capacity_planner.model import Allocation, Person, Scenario
from capacity_planner.scenarios import apply, compare, hire_case


def test_apply_adds_hire_and_moves(northwind: Path) -> None:
    plan = load_plan(northwind)
    s = Scenario(
        name="test",
        add_people=[Person(id="zed", name="Zed", start=date(2027, 1, 4), ramp_weeks=4)],
        add_allocations=[Allocation(person="zed", account="juniper", share=1.0)],
        remove_allocations=[("dana", "juniper")],
    )
    changed = apply(plan, s)
    assert "zed" in {p.id for p in changed.team.people}
    assert ("dana", "juniper") not in {(a.person, a.account) for a in changed.team.allocations}
    assert ("zed", "juniper") in {(a.person, a.account) for a in changed.team.allocations}
    assert plan.team != changed.team  # the original is untouched


def test_drop_account_removes_its_work(northwind: Path) -> None:
    changed = apply(load_plan(northwind), Scenario(name="no lumen", drop_accounts=["lumen"]))
    assert "lumen" not in {c.account for c in changed.demand}
    assert "lumen" not in {a.account for a in changed.team.allocations}


def test_apply_unknown_person_refused(northwind: Path) -> None:
    s = Scenario(
        name="ghost", add_allocations=[Allocation(person="ghost", account="lumen", share=0.5)]
    )
    with pytest.raises(ValueError, match="scenario 'ghost': unknown person 'ghost'"):
        apply(load_plan(northwind), s)


def test_hire_raises_odds_and_cuts_overload(northwind: Path) -> None:
    results = compare(load_plan(northwind), runs=2000)
    baseline, hire = results[0], results[1]
    assert baseline.name == "Today's plan"
    on_time = {r.name: {a.account: a.p_on_time for a in r.forecast.accounts} for r in results}
    assert on_time[hire.name]["juniper"] > on_time[baseline.name]["juniper"] + 0.15
    assert hire.overloaded_weeks < baseline.overloaded_weeks


def test_hire_case_uses_only_computed_numbers(northwind: Path) -> None:
    results = compare(load_plan(northwind), runs=1000)
    text = hire_case(results)
    allowed = set()
    for r in results:
        allowed |= set(re.findall(r"\d+", r.name))
        allowed.add(str(r.overloaded_weeks))
        allowed |= {str(round(a.p_on_time * 100)) for a in r.forecast.accounts}
    assert set(re.findall(r"\d+", text)) <= allowed
    assert "Juniper" in text


def test_scenario_can_replace_the_rotation(northwind: Path) -> None:
    from capacity_planner.model import Rotation

    plan = load_plan(northwind)
    rotation = Rotation(people=["avery", "cal"], share=0.2, start=date(2026, 6, 1))
    changed = apply(plan, Scenario(name="r", rotation=rotation))
    assert changed.team.rotation == rotation
    with pytest.raises(ValueError, match="unknown person 'zed'"):
        apply(plan, Scenario(name="r", rotation=rotation.model_copy(update={"people": ["zed"]})))


def test_hire_case_recommends_the_best_worst_account(northwind: Path) -> None:
    results = compare(load_plan(northwind), runs=2000)
    text = hire_case(results)
    options = results[1:]
    best = max(options, key=lambda r: min(a.p_on_time for a in r.forecast.accounts))
    assert f'Recommended: "{best.name}"' in text


def test_hire_case_names_an_option_that_robs_one_account(northwind: Path) -> None:
    results = compare(load_plan(northwind), runs=2000)
    text = hire_case(results)
    baseline = {a.account: a.p_on_time for a in results[0].forecast.accounts}
    for r in results[1:]:
        worse = [a for a in r.forecast.accounts if a.p_on_time < baseline[a.account] - 0.02]
        for a in worse:
            assert f"{a.account.title()} falls to {round(a.p_on_time * 100)}%" in text
