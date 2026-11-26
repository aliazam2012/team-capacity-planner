"""Shared paths and small builders for the tests."""

from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
NORTHWIND = ROOT / "examples" / "northwind"


@pytest.fixture
def northwind() -> Path:
    return NORTHWIND


def monday(year: int, month: int, day: int) -> date:
    d = date(year, month, day)
    assert d.weekday() == 0, d
    return d
