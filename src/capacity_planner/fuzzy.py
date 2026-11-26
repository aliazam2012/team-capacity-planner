"""A small fuzzy logic engine: trapezoid membership, rules, and Takagi-Sugeno inference.

Inputs are graded against overlapping bands (Zadeh, 1965). A rule fires with the product of
its conditions' memberships, each output term is a single value, and the answer is the
average of those values weighted by how strongly each rule fired: zero-order Takagi-Sugeno
inference (Takagi and Sugeno, 1985).

Why this style rather than Mamdani's clip-and-centroid: with bands that always add up to one
and a rule for every combination of terms, the answer is a smooth blend of the table's values,
so a table that never decreases gives an answer that never decreases, and the answer lands
exactly on a table value where an input sits on a band's peak. Mamdani's max-of-rules dips
where two rules for the same term hand over to each other, which made load scores fall as
work rose; that was measured, and is why this engine uses products and weighted values.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


def trapezoid(x: float, a: float, b: float, c: float, d: float) -> float:
    """Membership rising from a to b, 1 from b to c, falling from c to d. a == b or c == d
    gives a shoulder that is 1 at the edge."""
    if x < a or x > d:
        return 0.0
    if b <= x <= c:
        return 1.0
    if x < b:
        return (x - a) / (b - a)
    return (d - x) / (d - c)


@dataclass(frozen=True)
class Term:
    name: str
    points: tuple[float, float, float, float]

    def __call__(self, x: float) -> float:
        return trapezoid(x, *self.points)


@dataclass(frozen=True)
class Variable:
    name: str
    low: float
    high: float
    terms: tuple[Term, ...]

    def grade(self, x: float) -> dict[str, float]:
        """Membership in every term, with x held to the variable's range."""
        held = min(max(x, self.low), self.high)
        return {term.name: term(held) for term in self.terms}


@dataclass(frozen=True)
class Rule:
    """IF every (variable, term) in ``when`` THEN every (output, term) in ``then``."""

    when: tuple[tuple[str, str], ...]
    then: tuple[tuple[str, str], ...]


def infer(
    inputs: Mapping[str, float],
    variables: Mapping[str, Variable],
    rules: Sequence[Rule],
    singletons: Mapping[str, Mapping[str, float]],
) -> dict[str, float]:
    """Each output's strength-weighted average of its term values. AND is the product of
    memberships; strengths for the same output term add. An output no rule fires reads the
    mean of its term values."""
    grades = {name: variables[name].grade(value) for name, value in inputs.items()}
    weights: dict[str, dict[str, float]] = {}
    for rule in rules:
        strength = math.prod(grades[var][term] for var, term in rule.when)
        if strength > 0.0:
            for out, term in rule.then:
                terms = weights.setdefault(out, {})
                terms[term] = terms.get(term, 0.0) + strength
    result = {}
    for name, values in singletons.items():
        fired = weights.get(name, {})
        total = sum(fired.values())
        if total > 0.0:
            result[name] = sum(values[term] * w for term, w in fired.items()) / total
        else:
            result[name] = sum(values.values()) / len(values)
    return result
