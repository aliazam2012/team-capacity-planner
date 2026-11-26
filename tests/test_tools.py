"""The assistant's read-only tools over the committed reference bundle."""

import json

import pytest

from capacity_planner.evaluation import reference_bundle
from capacity_planner.scenarios import hire_case
from capacity_planner.tools import CompareIn, ForecastIn, LoadIn, build_tools


@pytest.fixture
def tools():  # type: ignore[no-untyped-def]
    return build_tools(reference_bundle())


def test_get_forecast_quotes_the_bundle(tools) -> None:  # type: ignore[no-untyped-def]
    bundle = reference_bundle()
    out = tools["get_forecast"].fn(ForecastIn(account="juniper", option=None))
    juniper = next(a for a in bundle.results[0].forecast.accounts if a.account == "juniper")
    row = out.accounts[0]
    assert row.chance_on_time_percent == round(juniper.p_on_time * 100)
    assert row.p85 == (juniper.p85.isoformat() if juniper.p85 else None)
    assert out.option == "Today's plan"


def test_unknown_account_names_the_choices(tools) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError, match="harbor, juniper, lumen"):
        tools["get_forecast"].fn(ForecastIn(account="atlantis", option=None))


def test_load_never_reports_items(tools) -> None:  # type: ignore[no-untyped-def]
    out = tools["get_load"].fn(LoadIn(person=None, option=None))
    text = json.dumps(out.model_dump(mode="json"))
    assert "items" not in text
    assert any(p.overloaded_weeks for p in out.people)


def test_compare_options_carries_the_case(tools) -> None:  # type: ignore[no-untyped-def]
    bundle = reference_bundle()
    out = tools["compare_options"].fn(CompareIn())
    assert len(out.options) == len(bundle.results)
    assert out.hiring_case == hire_case(bundle.results)
