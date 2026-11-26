# team-capacity-planner

[![CI](https://github.com/aliazam2012/team-capacity-planner/actions/workflows/ci.yml/badge.svg)](https://github.com/aliazam2012/team-capacity-planner/actions/workflows/ci.yml)
![Calibration gate](https://img.shields.io/badge/85%25%20date%20right-83%25%20of%20the%20time-brightgreen)
![Assistant gate](https://img.shields.io/badge/assistant%20gate-13%20cases%2C%200%20invented%20numbers-brightgreen)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![License MIT](https://img.shields.io/badge/license-MIT-green)

**Forecasts what an engineering team can deliver as honest ranges, rates each person's weekly load with fuzzy logic, and turns both into a hiring case, with an AI assistant that cannot invent a number.**

**Skills shown:** engineering leadership in code (capacity, overload, hiring case) · Monte Carlo forecasting from a team's own history · fuzzy logic (Takagi-Sugeno) · calibration as a release gate · scenario analysis judged by the riskiest commitment · grounded LLM assistant with tool use and prompt-injection cases · protects people: load is shown, individual output never is

[Open the live report](https://aliazam2012.github.io/team-capacity-planner/) (the made-up Northwind team, rebuilt by CI on every change).

## Table of Contents

- [Results](#results)
- [How It Works](#how-it-works)
- [Run It](#run-it)
- [Method and Sources](#method-and-sources)
- [Where It Fits](#where-it-fits)

---

## Results

On the made-up Northwind team (8 people, 3 customer commitments, a weekly support rotation), 10,000 simulated futures:

| Option | Harbor | Juniper | Lumen | Overloaded person-weeks |
|---|---|---|---|---|
| Today's plan | 86% | 48% | 72% | 26 |
| One hire on Jan 4 for Juniper, 8-week ramp, joins support | 95% | 89% | 88% | 22 |
| Rebalance: Dana on Juniper only (no hire) | 74% | 98% | 54% | 26 |

Chance each commitment is done by its due date. The free rebalance saves Juniper by sinking Lumen; the planner recommends the hire because it judges each option by its riskiest commitment, and says so in the hiring case it writes from these numbers.

![When each commitment is done: a bar from the 50% date to the 95% date, a tick at 85%, the due date dashed](docs/forecast.svg)

![Weekly load per person: light, balanced, busy, overloaded; the overloaded weeks are the support rotation](docs/load.svg)

| Gate | Result | Floor |
|---|---|---|
| [Calibration](reports/2026-11-26-calibration.md): share finished by the 85% date | 82.75% | 80% to 90% |
| Calibration: share finished by the 50% date | 52.00% | 45% to 55% |
| [Assistant](evals/reports/2026-11-26-reference.md): answers with only tool-given numbers | 13 of 13 | all |

The assistant's gate here is a reference run: scripted answers check the tools, the grader and the gate. A real model's answers are recorded under a spending cap (`make record`) and replayed through the same gate (`make eval-recorded`).

## How It Works

```mermaid
---
config:
  theme: dark
  flowchart:
    nodeSpacing: 70
    rankSpacing: 50
    diagramPadding: 20
    subGraphTitleMargin:
      top: 15
      bottom: 10
    curve: basis
---
flowchart TB
  subgraph main [" From a team's weeks to a hiring case "]
    direction TB
    History["History: items finished per person-week, with that week's load"]
    Fuzzy["Fuzzy load: booked time, accounts juggled, support duty"]
    Base["Base rates: each past week with its load taken out"]
    Plan["Plan: commitments, time off, ramp-ups, rotation"]
    Sim["10,000 simulated futures, load put back in week by week"]
    Ranges["Per commitment: chance on time, 50%, 85%, 95% dates"]
    Options["Options: hire, move people, drop work"]
    Case["Hiring case judged by the riskiest commitment"]
    Ask["Assistant answers through read-only tools"]
    History --> Base
    Fuzzy --> Base
    Plan --> Sim
    Fuzzy --> Sim
    Base --> Sim --> Ranges --> Options --> Case
    Ranges --> Ask
    Case --> Ask
  end

  classDef blue fill:#cce5ff,stroke:#0056b3,color:#004085
  classDef red fill:#f8d7da,stroke:#dc3545,color:#721c24
  classDef green fill:#d4edda,stroke:#28a745,color:#155724
  classDef gray fill:#e9ecef,stroke:#6c757d,color:#495057

  class History,Plan gray
  class Fuzzy,Base,Sim,Ranges,Options red
  class Case green
  class Ask blue

  style main fill:#1e1e2e,stroke:#cdd6f4,stroke-width:2px
```

Gray is input a lead keeps; red is the engine, all deterministic code; green is the decision it supports; blue is the only step that uses a model, and it reads numbers rather than making them.

| Part | Module |
|---|---|
| Plan files and the weekly tracker (`capacity log-week`) | `model.py`, `inputs.py`, `tracker.py` |
| Fuzzy engine and the weekly load and focus tables | `fuzzy.py`, `load.py` |
| The simulation and its calibration gate | `simulate.py`, `backtest.py` |
| Options and the hiring case | `scenarios.py` |
| The report and its charts (plain SVG) | `report.py` |
| The assistant: tools, prompt, grounding check, golden set | `tools.py`, `prompts.py`, `grounding.py`, `evaluation.py` |

## Run It

```bash
make setup                                    # uv; installs agent-runtime from its tagged release
uv run capacity report --out var/site         # the report for the demo team, no API key
make eval                                     # the assistant's golden set and the calibration gate
```

Your own team: copy `examples/northwind`, edit `team.yaml`, `demand.yaml` and `scenarios.yaml`, log each week with `capacity log-week`, then `capacity forecast`, `capacity load` and `capacity scenarios`.

## Method and Sources

- **Load, by fuzzy logic.** Inputs are graded against overlapping bands (Zadeh, 1965) and read by Takagi-Sugeno inference (Takagi and Sugeno, 1985) over a full rule table, so load never falls as work rises. Mamdani's clip-and-centroid was tried first and failed that test: its scores dipped where two rules handed over. See [ADR-0001](docs/adr/ADR-0001-method.md).
- **Focus.** One account keeps a person's whole week, two keep about 80%, four about 40%: the context-switching figures attributed to Gerald Weinberg's *Quality Software Management, Volume 1* (1992), as quoted by Johanna Rothman ("Multiprojecting: Progress by Illusion", Computerworld, 2004). Three and five-plus are filled in between and beyond those points.
- **Forecast.** Monte Carlo over each person's own past weeks, the way Daniel S. Vacanti's *When Will It Be Done?* forecasts from throughput, with two changes: each past week is first divided by the load it carried, so context switching counts once; and a two-level bootstrap carries the uncertainty of a short history into the range (one level left the 85% date right only 78.5% of the time).
- **Limits.** Calibration is measured on data drawn from a known process: it proves the method is honest when its assumptions hold. A real team should also backtest its own history. The demo team and every number in it are invented.

## Where It Fits

The leadership side of a portfolio of agent systems: the [agent runtime](https://github.com/aliazam2012/agent-runtime) and the six agents built on it show what a team ships; this repo shows how that team is planned, protected and grown. The assistant runs on the same runtime, behind the same evaluation gate.
