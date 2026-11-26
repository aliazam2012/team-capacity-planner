# ADR-0001: The Forecasting and Load Method

Status: accepted, 2026-11-26.

## Table of Contents

- [Context](#context)
- [Decisions](#decisions)
- [Consequences](#consequences)

---

## Context

A lead needs three answers from the same model of the team: when each commitment is likely done, who is overloaded, and what a change (a hire, a move) buys. Single-date estimates hide risk; per-person productivity scores harm the people they measure. The method had to give honest ranges, protect people, and prove itself on every change.

## Decisions

1. **Ranges from history, by Monte Carlo.** Each person's past weeks are replayed against the weeks ahead. Work is counted in finished items, not estimated hours.
2. **Load by fuzzy logic, read with Takagi-Sugeno inference.** Allocation, accounts juggled and support duty are graded against bands that always add up to one, and a full rule table gives a load score and a focus factor. Mamdani's clip-and-centroid was built first; its load score fell as allocation rose (80.8 to 80.0 between 110% and 115% booked at three accounts) because max aggregation dips where two rules for one term hand over, and its centroid could not reach a focus of 1.0. Takagi-Sugeno over a table that never decreases cannot fall, and lands exactly on the table's values.
3. **Context switching counts once.** A past week's items already carry that week's load, so each is divided by its focus, availability and delivery share before resampling; the plan's focus is applied once, going forward.
4. **Two-level bootstrap.** Each simulated future first resamples the history it believes in, then draws its weeks from that sample. With one level, the 85% date was right only 78.5% of the time on a 12-week history; with two, 82.75% (gate: 80% to 90%).
5. **Options judged by their riskiest commitment.** The hiring case recommends the option whose worst commitment is safest, and names any commitment an option makes worse. A first version recommended the option that most lifted the account at risk, which was a rebalance that dropped another account to 54%.
6. **No individual output, anywhere.** Throughput per person lives only inside the simulation. Reports, the command line and the assistant's tools show load and dates, never a person's item count, so nothing can rank people by output.

## Consequences

- The calibration gate runs in CI; a change that makes the ranges overconfident fails the build.
- Ranges are a little wider than a perfect model's, the price of an honest short history.
- Focus anchors at three and five-plus accounts are filled in between quoted points, not measured; a team can change them in `load.py`.
