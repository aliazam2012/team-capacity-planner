"""The ``capacity`` command line."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from capacity_planner.backtest import BY_P50, BY_P85, Calibration, calibrate
from capacity_planner.inputs import load_plan
from capacity_planner.report import write_report
from capacity_planner.scenarios import compare, hire_case
from capacity_planner.simulate import simulate
from capacity_planner.tracker import log_week

DEFAULT_TEAM = Path("examples/northwind")
DEFAULT_CALIBRATION = Path("reports/latest.json")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="capacity", description="Delivery ranges, weekly load, and the hiring case."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def team(p: argparse.ArgumentParser, runs: bool = True) -> None:
        p.add_argument("--team", type=Path, default=DEFAULT_TEAM, help="plan directory")
        if runs:
            p.add_argument("--runs", type=int, default=10_000)
            p.add_argument("--seed", type=int, default=7)

    team(sub.add_parser("forecast", help="when each commitment is done, as ranges"))
    team(sub.add_parser("load", help="who is overloaded, and in which weeks"), runs=False)
    team(sub.add_parser("scenarios", help="what-if options and the hiring case"))
    report = sub.add_parser("report", help="write the HTML report and the README charts")
    team(report)
    report.add_argument("--out", type=Path, default=Path("var/site"))
    report.add_argument("--calibration", type=Path, default=DEFAULT_CALIBRATION)
    backtest = sub.add_parser("backtest", help="the calibration gate")
    backtest.add_argument("--reports", type=Path, default=Path("reports"))
    backtest.add_argument("--cases", type=int, default=400)
    backtest.add_argument("--runs", type=int, default=2_000)
    backtest.add_argument("--day", default=date.today().isoformat())
    log = sub.add_parser("log-week", help="log one person's finished items for a week")
    team(log, runs=False)
    log.add_argument("--week", type=date.fromisoformat, required=True)
    log.add_argument("--person", required=True)
    log.add_argument("--items", type=int, required=True)
    log.add_argument("--days", type=float, default=None)
    ask = sub.add_parser("ask", help="ask the assistant about the plan (calls a real model)")
    ask.add_argument("question")
    team(ask)
    ask.add_argument("--model", choices=["anthropic", "openai"], default="anthropic")
    ask.add_argument("--model-name", default=None)
    ev = sub.add_parser("eval", help="the assistant's golden set and gate")
    ev.add_argument("--mode", choices=["reference", "recorded", "record"], default="reference")
    ev.add_argument("--reports", type=Path, default=Path("evals/reports"))
    ev.add_argument("--cassettes", type=Path, default=Path("evals/cassettes"))
    ev.add_argument("--model-name", default="claude-opus-5-5")
    ev.add_argument("--max-usd", type=float, default=0.0)
    ev.add_argument("--limit", type=int, default=None)
    ev.add_argument("--day", default=date.today().isoformat())
    return parser


def _ask(args: argparse.Namespace) -> int:
    from datetime import UTC, datetime

    from freight_agents.agentcore.hooks import HookContext
    from freight_agents.llm import Model, TextPart

    from capacity_planner.evaluation import assistant
    from capacity_planner.tools import build_bundle

    model: Model
    if args.model == "anthropic":
        from freight_agents.llm.anthropic_adapter import AnthropicModel

        model = AnthropicModel(model=args.model_name) if args.model_name else AnthropicModel()
    else:
        if not args.model_name:
            print("--model openai needs --model-name", file=sys.stderr)
            return 2
        from freight_agents.llm.openai_adapter import OpenAIModel

        model = OpenAIModel(model=args.model_name)
    plan = load_plan(args.team)
    bundle = build_bundle(plan, compare(plan, runs=args.runs, seed=args.seed))
    ctx = HookContext(run_id="ask", agent="capacity-assistant", now=datetime.now(UTC))
    result = assistant(model, bundle).run([TextPart(text=args.question)], ctx)
    print(result.text)
    for outcome in result.outcomes:
        print(f"  tool {outcome.tool}: {outcome.status}")
    return 0


def _eval(args: argparse.Namespace) -> int:
    from freight_agents.evals.recording import StaleCassette
    from freight_agents.llm import Model

    from capacity_planner.evaluation import (
        FLOORS,
        QUESTIONS,
        load_cases,
        record,
        reference_bundle,
        run_recorded,
        run_reference,
        write_report,
    )

    bundle, cases = reference_bundle(), load_cases(QUESTIONS)
    if args.mode == "record":
        from freight_agents.llm.anthropic_adapter import AnthropicModel

        def live(case_id: str) -> Model:
            return AnthropicModel(model=args.model_name, effort="low")

        return record(cases, bundle, args.cassettes, live, args.max_usd, args.limit).code
    try:
        result = (
            run_reference(cases, bundle)
            if args.mode == "reference"
            else run_recorded(cases, bundle, args.cassettes, args.model_name)
        )
    except StaleCassette as exc:
        print(f"FAIL {exc}")
        return 2
    path = write_report(result, args.reports, args.day)
    for name, value in result.metrics.items():
        print(f"{name}: {value:.2f}")
    failures = result.failures(FLOORS)
    print(f"gate: {'passed' if not failures else 'failed: ' + '; '.join(failures)}")
    print(f"report: {path}")
    return 1 if failures else 0


def _forecast(args: argparse.Namespace) -> int:
    plan = load_plan(args.team)
    f = simulate(plan, runs=args.runs, seed=args.seed)
    print(f"{f.runs:,} simulated futures from {plan.start}")
    print(
        f"{'Commitment':<12}{'Items':>12}  {'Due':<11}{'Chance on time':>15}  "
        f"{'50% by':<12}{'85% by':<12}{'95% by':<12}"
    )
    for a in f.accounts:
        dates = [str(d) if d else "beyond" for d in (a.p50, a.p85, a.p95)]
        print(
            f"{a.account.title():<12}{f'{a.items_low} to {a.items_high}':>12}  "
            f"{a.due!s:<11}{round(a.p_on_time * 100):>14}%  " + "".join(f"{d:<12}" for d in dates)
        )
    if f.pooled:
        print(
            f"Forecast from the team's pooled history (too little of their own): "
            f"{', '.join(f.pooled)}"
        )
    return 0


def _load(args: argparse.Namespace) -> int:
    plan = load_plan(args.team)
    f = simulate(plan, runs=1, seed=0)
    names = {p.id: p.name for p in plan.team.people}
    print(f"Weekly load over {plan.horizon_weeks} weeks from {plan.start}")
    for person, name in names.items():
        labels = Counter(r.label for r in f.load if r.person == person)
        heavy = [str(r.week) for r in f.load if r.person == person and r.label == "overloaded"]
        summary = ", ".join(
            f"{labels[k]} {k}" for k in ("light", "balanced", "busy", "overloaded") if labels[k]
        )
        print(f"  {name:<18} {summary}")
        if heavy:
            print(f"  {'':<18} overloaded weeks of: {', '.join(heavy)}")
    return 0


def _scenarios(args: argparse.Namespace) -> int:
    print(hire_case(compare(load_plan(args.team), runs=args.runs, seed=args.seed)))
    return 0


def _report(args: argparse.Namespace) -> int:
    plan = load_plan(args.team)
    results = compare(plan, runs=args.runs, seed=args.seed)
    if args.calibration.exists():
        calibration = Calibration.model_validate_json(args.calibration.read_text())
    else:
        calibration = calibrate(seed=11, cases=400, runs=2_000)
    path = write_report(plan, results, calibration, args.out)
    print(f"report: {path}")
    return 0


def _backtest(args: argparse.Namespace) -> int:
    result = calibrate(seed=11, cases=args.cases, runs=args.runs)
    args.reports.mkdir(parents=True, exist_ok=True)
    verdict = "passed" if result.passed else "failed"
    (args.reports / "latest.json").write_text(result.model_dump_json(indent=2) + "\n")
    lines = [
        f"# Calibration, {args.day}",
        "",
        "## Table of Contents",
        "",
        "- [Result](#result)",
        "- [Method](#method)",
        "",
        "---",
        "",
        "## Result",
        "",
        f"Gate {verdict}.",
        "",
        "| Measure | Value | Gate |",
        "|---|---|---|",
        f"| Finished by the 50% date | {result.by_p50:.2%} | {BY_P50[0]:.0%} to {BY_P50[1]:.0%} |",
        f"| Finished by the 85% date | {result.by_p85:.2%} | {BY_P85[0]:.0%} to {BY_P85[1]:.0%} |",
        f"| Test cases | {result.cases} | |",
        "",
        "## Method",
        "",
        "Each case is a random team with known true rates. Twelve weeks of history are drawn "
        "from the known process; the forecast sees only that history; the actual future is "
        'drawn from the same process. One-sided shares: the claim is "85% likely done by".',
        "",
    ]
    (args.reports / f"{args.day}-calibration.md").write_text("\n".join(lines))
    print(f"by the 50% date: {result.by_p50:.2%}; by the 85% date: {result.by_p85:.2%}")
    print(f"gate: {verdict}")
    return 0 if result.passed else 1


def _log_week(args: argparse.Namespace) -> int:
    record = log_week(args.team, args.week, args.person, args.items, args.days)
    print(json.dumps(record.model_dump(mode="json")))
    return 0


COMMANDS = {
    "forecast": _forecast,
    "load": _load,
    "scenarios": _scenarios,
    "report": _report,
    "backtest": _backtest,
    "log-week": _log_week,
    "ask": _ask,
    "eval": _eval,
}


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"error: missing file {exc.filename}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
