"""Weekly load assessment: Weinberg's anchors, monotonic load, and the labels."""

import itertools

import pytest

from capacity_planner.load import INPUTS, LOAD_TABLE, assess


@pytest.mark.parametrize(("accounts", "focus"), [(1, 1.0), (2, 0.8), (3, 0.6)])
def test_weinberg_anchors(accounts: int, focus: float) -> None:
    assert assess(1.0, accounts, 0.0).focus == pytest.approx(focus, abs=0.05)


def test_five_accounts_keep_little_focus() -> None:
    assert assess(1.0, 5, 0.0).focus <= 0.45


def test_focus_stays_in_range() -> None:
    for accounts in range(0, 8):
        for support in (0.0, 0.15, 0.3, 0.6):
            assert 0.25 <= assess(1.0, accounts, support).focus <= 1.0


@pytest.mark.parametrize("accounts", [1, 2, 3, 4])
@pytest.mark.parametrize("support", [0.0, 0.15, 0.3])
def test_load_never_falls_as_allocation_rises(accounts: int, support: float) -> None:
    scores = [assess(step * 0.05, accounts, support).score for step in range(31)]
    assert all(b >= a - 1e-9 for a, b in itertools.pairwise(scores))


@pytest.mark.parametrize("accounts", [1, 2, 3])
def test_load_never_falls_as_support_rises(accounts: int) -> None:
    scores = [assess(0.9, accounts, step * 0.025).score for step in range(21)]
    assert all(b >= a - 1e-9 for a, b in itertools.pairwise(scores))


def test_labels() -> None:
    assert assess(0.5, 1, 0.0).label == "light"
    assert assess(0.9, 1, 0.0).label == "balanced"
    assert assess(1.0, 3, 0.2).label in ("busy", "overloaded")
    assert assess(1.3, 3, 0.3).label == "overloaded"


def test_overbooked_is_overloaded() -> None:
    result = assess(1.3, 1, 0.0)
    assert result.label == "overloaded"
    assert 0.0 <= result.score <= 100.0


@pytest.mark.parametrize("name", ["allocation", "accounts", "support"])
def test_bands_always_add_up_to_one(name: str) -> None:
    var = INPUTS[name]
    for step in range(101):
        x = var.low + (var.high - var.low) * step / 100
        assert sum(var.grade(x).values()) == pytest.approx(1.0)


def test_every_combination_has_one_rule() -> None:
    sizes = [len(INPUTS[n].terms) for n in ("allocation", "accounts", "support")]
    assert len(LOAD_TABLE) == sizes[0] * sizes[1] * sizes[2]
