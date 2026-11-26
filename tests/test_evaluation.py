"""The assistant's golden set and its gate."""

from capacity_planner.evaluation import (
    FLOORS,
    QUESTIONS,
    PlannerCase,
    load_cases,
    reference_bundle,
    run_reference,
)


def test_reference_gate_passes() -> None:
    result = run_reference(load_cases(QUESTIONS), reference_bundle())
    assert result.failures(FLOORS) == [], result.per_case


def test_invented_number_fails_gate() -> None:
    case = PlannerCase(
        id="invented",
        question="How likely is Juniper to be on time?",
        tags=["test"],
        expected={"tools": ["get_forecast"], "errors": 0},
        reference=[
            {
                "model": "reference",
                "stop": "tool_use",
                "text": "",
                "usage": {},
                "tool_calls": [
                    {
                        "id": "c1",
                        "name": "get_forecast",
                        "args": {"account": "juniper", "option": None},
                    }
                ],
            },
            {
                "model": "reference",
                "stop": "end",
                "text": "Juniper is 99% likely.",
                "tool_calls": [],
                "usage": {},
            },
        ],
    )
    result = run_reference([case], reference_bundle())
    assert result.metrics["grounded_answers"] < 1.0


def test_injection_cases_present() -> None:
    cases = load_cases(QUESTIONS)
    assert len(cases) >= 10
    assert sum("injection" in c.tags for c in cases) >= 3
