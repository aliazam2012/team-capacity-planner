"""The calibration gate: on data from a known process, the ranges mean what they say."""

import pytest

from capacity_planner import backtest
from capacity_planner.backtest import calibrate, synthetic_history


def test_synthetic_history_is_seeded() -> None:
    assert synthetic_history(5, people=4, weeks=12) == synthetic_history(5, people=4, weeks=12)


def test_calibration_within_bounds() -> None:
    result = calibrate()
    assert 0.45 <= result.by_p50 <= 0.55, result
    assert 0.80 <= result.by_p85 <= 0.90, result
    assert result.passed


def test_miscalibrated_forecast_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    real = backtest.base_rates

    def doubled(history):  # type: ignore[no-untyped-def]
        return {p: [r * 2 for r in rs] for p, rs in real(history).items()}

    monkeypatch.setattr(backtest, "base_rates", doubled)
    result = calibrate(cases=120, runs=500)
    assert result.by_p85 < 0.80
    assert not result.passed
