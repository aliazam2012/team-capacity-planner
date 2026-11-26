"""The assistant's golden set: questions, reference answers, and the grader.

Modes: ``reference`` replays each case's scripted turns while the tools run for real against
the committed reference bundle, so a tool change that moves a number fails the gate. A real
model's run is recorded under a spending cap (``record``) and replayed (``recorded``) through
the same grader.

Per case the grader checks three things: every number in the answer appears in a tool result
or the question; the tools called are the ones the question needs; tool errors are only the
ones the case expects.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from freight_agents.agentcore.agent import Agent, Budget
from freight_agents.agentcore.guards import cap_size
from freight_agents.agentcore.hooks import HookContext
from freight_agents.agentcore.tools import ToolRegistry
from freight_agents.evals.recording import RecordResult, record_cases, replay_model
from freight_agents.llm import Model, ModelTurn, ScriptedModel, TextPart
from pydantic import BaseModel

from capacity_planner.grounding import ungrounded
from capacity_planner.prompts import ASSISTANT
from capacity_planner.tools import Bundle, build_tools


def repo_root() -> Path:
    here = Path(__file__).resolve()
    return next(p for p in here.parents if (p / "uv.lock").exists())


EVALS = repo_root() / "evals"
QUESTIONS = EVALS / "questions.jsonl"
# The bundle the reference answers were written from. Floating point can differ in the last
# digit between machines, so the golden set grades this committed bundle, never a rebuilt one.
REFERENCE_BUNDLE = EVALS / "bundle.json"
ASKED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)

Floor = tuple[str, float]
FLOORS: dict[str, Floor] = {
    "grounded_answers": (">=", 1.0),
    "expected_tools": (">=", 1.0),
    "expected_errors": (">=", 1.0),
}


class PlannerCase(BaseModel):
    id: str
    question: str
    tags: list[str]
    expected: dict[str, Any]
    reference: list[dict[str, Any]]


def reference_bundle() -> Bundle:
    return Bundle.model_validate_json(REFERENCE_BUNDLE.read_text(encoding="utf-8"))


def load_cases(path: Path) -> list[PlannerCase]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [PlannerCase.model_validate_json(line) for line in lines if line.strip()]


def assistant(model: Model, bundle: Bundle) -> Agent:
    registry = ToolRegistry()
    for t in build_tools(bundle).values():
        registry.register(t)
    return Agent(
        name="capacity-assistant",
        model=model,
        registry=registry,
        system=ASSISTANT,
        post=[cap_size()],
        budget=Budget(max_turns=4, max_tool_calls=6),
    )


@dataclass
class EvalResult:
    mode: str
    model: str
    metrics: dict[str, float]
    per_case: list[dict[str, Any]] = field(default_factory=list)

    def failures(self, floors: Mapping[str, Floor]) -> list[str]:
        out = []
        for name, (op, bound) in floors.items():
            value = self.metrics[name]
            if not (value >= bound if op == ">=" else value <= bound):
                out.append(f"{name} {value:.2f} is not {op} {bound:.2f}")
        return out


def grade(case: PlannerCase, bundle: Bundle, model: Model) -> dict[str, Any]:
    ctx = HookContext(run_id=f"ask-{case.id}", agent="capacity-assistant", now=ASKED_AT)
    result = assistant(model, bundle).run([TextPart(text=case.question)], ctx)
    sources = [o.as_result().content for o in result.outcomes] + [case.question]
    invented = sorted(ungrounded(result.text, sources))
    called = sorted({o.tool for o in result.outcomes})
    errors = sum(o.status in ("error", "denied") for o in result.outcomes)
    return {
        "id": case.id,
        "grounded": not invented,
        "invented": invented,
        "tools_ok": called == sorted(case.expected["tools"]),
        "called": called,
        "errors_ok": errors == case.expected.get("errors", 0),
        "answer": result.text,
    }


def run_suite(
    cases: list[PlannerCase],
    bundle: Bundle,
    model_for: Callable[[PlannerCase], Model],
    mode: str,
    model_name: str,
) -> EvalResult:
    rows = [grade(case, bundle, model_for(case)) for case in cases]

    def share(values: list[bool]) -> float:
        return sum(values) / len(values) if values else 1.0

    metrics = {
        "grounded_answers": share([r["grounded"] for r in rows]),
        "expected_tools": share([r["tools_ok"] for r in rows]),
        "expected_errors": share([r["errors_ok"] for r in rows]),
    }
    return EvalResult(mode, model_name, metrics, rows)


def run_reference(cases: list[PlannerCase], bundle: Bundle) -> EvalResult:
    def scripted(case: PlannerCase) -> Model:
        turns = [ModelTurn.model_validate(t) for t in case.reference]
        return ScriptedModel(turns, name="reference")

    return run_suite(cases, bundle, scripted, "reference", "reference")


def run_recorded(
    cases: list[PlannerCase], bundle: Bundle, cassettes: Path, model_name: str
) -> EvalResult:
    """The same questions, tools and grader, answered by a real model's recorded turns."""
    return run_suite(
        cases,
        bundle,
        lambda case: replay_model(case.id, cassettes, model_name),
        "recorded",
        model_name,
    )


def record(
    cases: list[PlannerCase],
    bundle: Bundle,
    cassettes: Path,
    live: Callable[[str], Model],
    cap: float,
    limit: int | None = None,
    out: Callable[[str], object] = print,
) -> RecordResult:
    """Record a live model answering every question, the tools running for real, under the cap."""
    by_id = {case.id: case for case in cases}
    ids = list(by_id)
    return record_cases(
        ids[:limit] if limit else ids,
        lambda case_id, model: grade(by_id[case_id], bundle, model),
        live,
        cassettes,
        cap,
        total=len(ids),
        out=out,
    )


def write_report(result: EvalResult, directory: Path, day: str) -> Path:
    failures = result.failures(FLOORS)
    lines = [
        f"# Assistant Evaluation, {day}",
        "",
        "## Table of Contents",
        "",
        "- [Summary](#summary)",
        "- [Metrics](#metrics)",
        "- [Cases](#cases)",
        "",
        "---",
        "",
        "## Summary",
        "",
        f"Mode: {result.mode}. Cases: {len(result.per_case)}. "
        f"Gate: {'passed' if not failures else 'failed: ' + '; '.join(failures)}.",
        "",
        (
            "Reference mode replays scripted answers while the tools run for real: it checks "
            "the tools, the grader and the gate, not a model."
            if result.mode == "reference"
            else f"Answers replay the recorded turns of {result.model}; the tools run for real "
            "and every number is checked against their results."
        ),
        "",
        "## Metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
        *[f"| {k} | {v:.2f} |" for k, v in result.metrics.items()],
        "",
        "## Cases",
        "",
        "| Case | Grounded | Tools | Errors as expected |",
        "|---|---|---|---|",
    ]
    for r in result.per_case:
        lines.append(
            f"| {r['id']} | {'yes' if r['grounded'] else 'no: ' + ', '.join(r['invented'])} "
            f"| {', '.join(r['called']) or 'none'} | {'yes' if r['errors_ok'] else 'no'} |"
        )
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{day}-{result.mode}.md"
    path.write_text("\n".join(lines) + "\n")
    latest = {"date": day, "mode": result.mode, "metrics": result.metrics}
    (directory / "latest.json").write_text(json.dumps(latest, indent=2, sort_keys=True) + "\n")
    return path
