"""The fuzzy engine: membership, grading, and both inference styles."""

import pytest

from capacity_planner.fuzzy import Rule, Term, Variable, infer, trapezoid


@pytest.mark.parametrize(
    ("x", "expected"),
    [
        (-1.0, 0.0),
        (0.0, 0.0),
        (0.5, 0.5),
        (1.0, 1.0),
        (1.5, 1.0),
        (2.0, 1.0),
        (2.5, 0.5),
        (3.0, 0.0),
        (4.0, 0.0),
    ],
)
def test_trapezoid(x: float, expected: float) -> None:
    assert trapezoid(x, 0.0, 1.0, 2.0, 3.0) == pytest.approx(expected)


def test_shoulders_reach_one_at_the_edge() -> None:
    assert trapezoid(0.0, 0.0, 0.0, 0.0, 10.0) == 1.0
    assert trapezoid(10.0, 0.0, 10.0, 10.0, 10.0) == 1.0


X = Variable("x", 0.0, 10.0, (Term("low", (0, 0, 0, 10)), Term("high", (0, 10, 10, 10))))
Y = Variable("y", 0.0, 10.0, (Term("small", (0, 0, 0, 10)), Term("big", (0, 10, 10, 10))))
RULES = [Rule((("x", "low"),), (("y", "small"),)), Rule((("x", "high"),), (("y", "big"),))]


def test_grade_clamps_to_the_range() -> None:
    assert X.grade(25.0) == X.grade(10.0)
    assert X.grade(-3.0) == X.grade(0.0)


def test_weighted_average_of_singletons() -> None:
    singletons = {"y": {"small": 2.0, "big": 8.0}}
    # x = 2: strengths 0.8 and 0.2 -> (0.8 * 2 + 0.2 * 8) / 1.0
    assert infer({"x": 2.0}, {"x": X}, RULES, singletons)["y"] == pytest.approx(3.2)


def test_and_is_the_product() -> None:
    both = [
        Rule((("x", "low"), ("z", "low")), (("y", "small"),)),
        Rule((("x", "high"),), (("y", "big"),)),
    ]
    singletons = {"y": {"small": 0.0, "big": 10.0}}
    # x = 2, z = 5: small fires 0.8 * 0.5 = 0.4, big fires 0.2 -> (0.4 * 0 + 0.2 * 10) / 0.6
    out = infer(
        {"x": 2.0, "z": 5.0}, {"x": X, "z": Variable("z", 0, 10, X.terms)}, both, singletons
    )
    assert out["y"] == pytest.approx(10 / 3)


def test_no_rule_fires_gives_the_mean_value() -> None:
    lonely = [Rule((("x", "high"),), (("y", "big"),))]
    assert infer({"x": 0.0}, {"x": X}, lonely, {"y": {"small": 2.0, "big": 8.0}})[
        "y"
    ] == pytest.approx(5.0)
