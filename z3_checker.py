"""Independent Z3 checker for the two scoped Formal Guardrails policies.

The benchmark's gold-label oracle is intentionally NOT imported.  This module
checks logical entailment from structured facts and the policy encoding only.

FMLA_SCOPED_V1: five conjunctive conditions for one leave request.
HONOR_ACT_V1: one specified student action in one of four scenario types.

An unknown JSON value (None) is an unconstrained Z3 variable.  This lets the
solver determine whether a claim holds for *every* completion of missing facts.
"""
from dataclasses import dataclass
from typing import Any, Dict, Tuple

from z3 import And, Bool, Int, Not, Or, Solver, sat, unsat


POLICY_IDS = {"FMLA": "FMLA_SCOPED_V1", "HONOR_CODE": "HONOR_ACT_V1"}
HONOR_CONTEXTS = {
    "programming assignment", "research paper", "homework problem set",
    "lab report", "take-home assessment", "group project",
}
HONOR_EXTRA_FIELDS = {
    "collaboration": {"authorized"},
    "plagiarism": {"properly_attributed"},
    "ai_use": {"ai_permitted", "disclosure_required", "properly_disclosed"},
    "reuse_work": {"both_instructors_authorized"},
}
FMLA_INT_FIELDS = {"months_worked", "hours_worked", "employees_within_75_miles"}
FMLA_BOOL_FIELDS = {"employer_covered", "qualifying_reason"}


@dataclass(frozen=True)
class CheckResult:
    """The evaluator uses VALID/INVALID/INDETERMINATE only when status is OK."""

    verdict: str  # empty for TIMEOUT, ERROR, SOLVER_UNKNOWN
    status: str
    reason: str


def _require_fields(facts: Dict[str, Any], expected: set, tag: str) -> None:
    if not isinstance(facts, dict):
        raise ValueError(f"{tag}: facts must be a JSON object")
    if set(facts) != expected:
        missing = sorted(expected - set(facts))
        extra = sorted(set(facts) - expected)
        raise ValueError(f"{tag}: missing keys={missing}, extra keys={extra}")


def _bind_bool(solver: Solver, var: Any, value: Any, name: str) -> None:
    if value is not None and type(value) is not bool:
        raise ValueError(f"{name} must be true, false, or null")
    if value is not None:
        solver.add(var == value)


def _bind_nonnegative_int(solver: Solver, var: Any, value: Any, name: str) -> None:
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError(f"{name} must be a nonnegative integer or null")
    # The domain restriction applies even to an unknown value.
    solver.add(var >= 0)
    if value is not None:
        solver.add(var == value)


def _fmla_formula(facts: Dict[str, Any], solver: Solver):
    """Return the Z3 formula representing an ELIGIBLE leave request."""
    _require_fields(facts, FMLA_INT_FIELDS | FMLA_BOOL_FIELDS, "FMLA")

    months = Int("fmla_months_worked")
    hours = Int("fmla_hours_worked")
    nearby = Int("fmla_employees_within_75_miles")
    covered = Bool("fmla_employer_covered")
    reason = Bool("fmla_qualifying_reason")

    for key, var in (("months_worked", months), ("hours_worked", hours),
                     ("employees_within_75_miles", nearby)):
        _bind_nonnegative_int(solver, var, facts[key], key)
    for key, var in (("employer_covered", covered), ("qualifying_reason", reason)):
        _bind_bool(solver, var, facts[key], key)

    # Correct inclusive thresholds: 12, 1250, and 50 all qualify.
    return And(covered, months >= 12, hours >= 1250, nearby >= 50, reason)


def _honor_formula(scenario_type: str, facts: Dict[str, Any], solver: Solver):
    """Return the Z3 formula representing a VIOLATION of the modeled rule."""
    if scenario_type not in HONOR_EXTRA_FIELDS:
        raise ValueError(f"HONOR_CODE: unknown scenario_type={scenario_type!r}")
    expected = {"context", "action_occurred"} | HONOR_EXTRA_FIELDS[scenario_type]
    _require_fields(facts, expected, f"HONOR_CODE/{scenario_type}")
    if facts["context"] not in HONOR_CONTEXTS:
        raise ValueError("HONOR_CODE: unknown synthetic assignment context")

    names = sorted(expected - {"context"})
    symbols = {name: Bool(f"honor_{name}") for name in names}
    for name in names:
        _bind_bool(solver, symbols[name], facts[name], name)

    acted = symbols["action_occurred"]
    if scenario_type == "collaboration":
        prohibited = Not(symbols["authorized"])
    elif scenario_type == "plagiarism":
        prohibited = Not(symbols["properly_attributed"])
    elif scenario_type == "reuse_work":
        prohibited = Not(symbols["both_instructors_authorized"])
    else:  # ai_use
        prohibited = Or(
            Not(symbols["ai_permitted"]),
            And(symbols["disclosure_required"], Not(symbols["properly_disclosed"])),
        )
    return And(acted, prohibited)


def _claim_formula(domain: str, candidate_claim: str, positive_formula: Any):
    if domain == "FMLA":
        allowed = {"ELIGIBLE", "NOT_ELIGIBLE"}
        positive = "ELIGIBLE"
    elif domain == "HONOR_CODE":
        allowed = {"VIOLATION", "COMPLIANT"}
        positive = "VIOLATION"
    else:
        raise ValueError(f"Unsupported domain {domain!r}")
    if candidate_claim not in allowed:
        raise ValueError(f"{domain}: candidate_claim must be one of {sorted(allowed)}")
    return positive_formula if candidate_claim == positive else Not(positive_formula)


def _system_failure(solver: Solver, label: str) -> CheckResult:
    detail = solver.reason_unknown() or "Z3 did not return SAT/UNSAT"
    status = "TIMEOUT" if "timeout" in detail.lower() or "canceled" in detail.lower() else "SOLVER_UNKNOWN"
    return CheckResult("", status, f"{label}: {detail}")


def check_claim(domain: str, policy_id: str, scenario_type: str,
                facts: Dict[str, Any], candidate_claim: str,
                timeout_ms: int = 5000) -> CheckResult:
    """Verify one extracted claim without reading precomputed benchmark gold labels.

    Proof criterion:
      VALID          if facts + policy + NOT(claim) is UNSAT.
      INVALID        if facts + policy + claim is UNSAT.
      INDETERMINATE  if both are SAT (some completions support each outcome).

    Solver problems are returned as system failures, *not* INDETERMINATE.
    Invalid inputs raise ValueError; the CSV driver records them as ERROR.
    """
    if domain not in POLICY_IDS:
        raise ValueError(f"Unknown domain: {domain!r}")
    if policy_id != POLICY_IDS[domain]:
        raise ValueError(f"{domain}: expected policy_id={POLICY_IDS[domain]!r}")
    if type(timeout_ms) is not int or timeout_ms <= 0:
        raise ValueError("timeout_ms must be a positive integer")

    solver = Solver()
    solver.set(timeout=timeout_ms)
    if domain == "FMLA":
        if scenario_type != "eligibility":
            raise ValueError("FMLA: scenario_type must be 'eligibility'")
        outcome = _fmla_formula(facts, solver)
    else:
        outcome = _honor_formula(scenario_type, facts, solver)
    claim = _claim_formula(domain, candidate_claim, outcome)

    # This should be SAT for any valid benchmark case.  Inconsistency is an
    # encoding/data failure, never evidence that every claim is valid.
    base = solver.check()
    if base == unsat:
        return CheckResult("", "ERROR", "Contradictory policy facts / constraints")
    if base != sat:
        return _system_failure(solver, "checking consistency of supplied facts")

    # Z3 check() assumptions are temporary; the original solver is unmodified.
    counterexample = solver.check(Not(claim))
    if counterexample == unsat:
        return CheckResult("VALID", "OK", "UNSAT(facts AND NOT(candidate_claim)): claim is entailed")
    if counterexample != sat:
        return _system_failure(solver, "checking negation of candidate claim")

    support = solver.check(claim)
    if support == unsat:
        return CheckResult("INVALID", "OK", "UNSAT(facts AND candidate_claim): opposite is entailed")
    if support != sat:
        return _system_failure(solver, "checking candidate claim")

    return CheckResult("INDETERMINATE", "OK", "SAT with claim and with its opposite: missing facts prevent decision")
