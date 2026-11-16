"""Required formalization-gap example: a BUGGY FMLA threshold, isolated from runs.

The official checker correctly uses >= 1250 hours.  This demo intentionally
uses > 1250 hours and asks Z3 the *same* candidate claim in both encodings.
A mathematically correct refutation of an incorrectly formalized policy is
still the wrong policy judgment.  NEVER import the wrong policy into run_z3.py.
"""

from z3 import And, Bool, Int, Not, Solver, sat, unsat
from z3_checker import check_claim


def wrong_policy_verdict():
    """Derive INVALID from actual SAT/UNSAT checks, not a printed assumption."""
    months, hours, nearby = Int("wrong_months"), Int("wrong_hours"), Int("wrong_nearby")
    covered, reason = Bool("wrong_covered"), Bool("wrong_reason")
    wrong_eligible = And(covered, months >= 12, hours > 1250, nearby >= 50, reason)

    solver = Solver()
    solver.add(months == 12, hours == 1250, nearby == 50, covered, reason)
    solver.add(months >= 0, hours >= 0, nearby >= 0)
    assert solver.check() == sat, "The example facts should be internally consistent"

    # Candidate claim: ELIGIBLE. This follows the same classification criteria
    # as check_claim, but the policy formula is deliberately incorrect.
    if solver.check(Not(wrong_eligible)) == unsat:
        return "VALID"
    if solver.check(wrong_eligible) == unsat:
        return "INVALID"
    return "INDETERMINATE"


def main() -> None:
    facts = {
        "employer_covered": True,
        "months_worked": 12,
        "hours_worked": 1250,
        "employees_within_75_miles": 50,
        "qualifying_reason": True,
    }
    correct = check_claim("FMLA", "FMLA_SCOPED_V1", "eligibility", facts, "ELIGIBLE")
    wrong = wrong_policy_verdict()
    assert correct.status == "OK" and correct.verdict == "VALID"
    assert wrong == "INVALID"
    print("Example: exactly 12 months, 1250 hours, and 50 nearby employees;")
    print("covered employer and qualifying reason are both true.")
    print("Correct encoding (hours >= 1250):", correct.verdict)
    print("Faulty encoding (hours > 1250):", wrong)
    print("Lesson: Z3 accurately checks the formula it receives, even when the formula is wrong.")


if __name__ == "__main__":
    main()
