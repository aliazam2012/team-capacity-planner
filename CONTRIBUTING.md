# Contributing

## Table of Contents

- [Setup](#setup)
- [Making a Change](#making-a-change)
- [Rules](#rules)

---

## Setup

Install [uv](https://docs.astral.sh/uv/), then `make setup` and `make check`. `make report` builds the demo report without an API key.

## Making a Change

1. Write the failing test first, then the code.
2. `make check` and `make eval` must pass.
3. Open a pull request using the template; CI runs the same checks plus secret scanning, a dependency audit and CodeQL.
4. A change to the method gets an ADR in `docs/adr/`.

## Rules

- Tests and CI never call a paid model API.
- Every person, account and number in the examples is made up.
- No output may report or rank a person's individual output.
