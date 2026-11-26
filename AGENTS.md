# Agent Instructions

## Table of Contents

- [Commands](#commands)
- [Rules](#rules)

---

## Commands

- `make setup`: install with uv, including the pinned agent-runtime release.
- `make check`: ruff, mypy strict and pytest. Run it before every commit.
- `make eval`: the assistant's golden set and the calibration gate.
- `make report`: the HTML report for the demo team in `var/site`.
- `make purity`: the clean-room scan and the Markdown link check.

## Rules

- Test first: write the failing test, watch it fail, then write the code.
- Never call a paid model API from a test. Use `ScriptedModel` or a recorded cassette.
- Never show a person's item count in any output, tool or report. Load is shown; individual output is not.
- Never widen a gate to make it pass. Find the cause.
- After a change that moves the numbers: `uv run python -m capacity_planner.demo`, `uv run python evals/make_reference.py`, `make backtest`, and commit what they write.
- Made-up data only. Shared agent behavior belongs in [agent-runtime](https://github.com/aliazam2012/agent-runtime).
