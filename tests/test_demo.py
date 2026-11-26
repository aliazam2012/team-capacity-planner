"""The Northwind demo team is seeded, so the committed example can be rebuilt exactly."""

from pathlib import Path

from capacity_planner.demo import write_demo


def _files(directory: Path) -> dict[str, str]:
    return {f.name: f.read_text() for f in sorted(directory.iterdir())}


def test_demo_is_seeded(tmp_path: Path) -> None:
    write_demo(tmp_path / "a", seed=7)
    write_demo(tmp_path / "b", seed=7)
    write_demo(tmp_path / "c", seed=8)
    assert _files(tmp_path / "a") == _files(tmp_path / "b")
    assert _files(tmp_path / "a")["history.csv"] != _files(tmp_path / "c")["history.csv"]


def test_committed_example_matches_the_generator(tmp_path: Path, northwind: Path) -> None:
    write_demo(tmp_path, seed=7)
    assert _files(tmp_path) == _files(northwind)
