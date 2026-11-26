"""The command line, end to end on the Northwind team."""

import json
from pathlib import Path

import pytest

from capacity_planner import cli
from capacity_planner.backtest import Calibration


def test_cli_forecast_prints_ranges(northwind: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["forecast", "--team", str(northwind), "--runs", "500"]) == 0
    out = capsys.readouterr().out
    for word in ("Harbor", "Juniper", "Lumen", "on time", "50%", "85%", "95%"):
        assert word in out


def test_cli_load_lists_overloaded_weeks(
    northwind: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["load", "--team", str(northwind)]) == 0
    out = capsys.readouterr().out
    assert "overloaded" in out
    assert "Avery Stone" in out


def test_cli_scenarios_prints_the_case(northwind: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["scenarios", "--team", str(northwind), "--runs", "500"]) == 0
    assert "Recommended:" in capsys.readouterr().out


def test_cli_backtest_writes_report_and_exits_nonzero_when_failing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    failing = Calibration(cases=10, by_p50=0.3, by_p85=0.6, passed=False)
    monkeypatch.setattr(cli, "calibrate", lambda **_: failing)
    code = cli.main(["backtest", "--reports", str(tmp_path), "--day", "2026-11-26"])
    assert code == 1
    assert json.loads((tmp_path / "latest.json").read_text())["passed"] is False
    assert "failed" in (tmp_path / "2026-11-26-calibration.md").read_text()


def test_cli_report_writes_the_page(
    northwind: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "calibrate", lambda **_: Calibration(cases=10, by_p50=0.5, by_p85=0.85, passed=True)
    )
    assert (
        cli.main(["report", "--team", str(northwind), "--runs", "300", "--out", str(tmp_path)]) == 0
    )
    assert (tmp_path / "index.html").exists()


def test_cli_eval_reference_passes_and_reports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["eval", "--reports", str(tmp_path), "--day", "2026-11-26"]) == 0
    assert "gate: passed" in capsys.readouterr().out
    assert (tmp_path / "2026-11-26-reference.md").exists()


def test_cli_ask_openai_needs_a_model_name(northwind: Path) -> None:
    assert (
        cli.main(["ask", "Who is overloaded?", "--team", str(northwind), "--model", "openai"]) == 2
    )


def test_cli_missing_files_give_a_message_not_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "team.yaml").write_text("people: []\nallocations: []\n")
    assert cli.main(["forecast", "--team", str(tmp_path), "--runs", "10"]) == 2
    assert "history.csv" in capsys.readouterr().err
