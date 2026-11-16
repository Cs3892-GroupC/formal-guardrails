# Z3 Formal Verification Component (CS 3892 Group C)

This reviewed folder contains **new files** to copy into the root of your existing
[`Cs3892-GroupC/formal-guardrails`](https://github.com/Cs3892-GroupC/formal-guardrails)
repository. Put `tests/test_z3_checker.py` in the existing `tests/` directory.
Do not replace the existing benchmark generator, evaluator, or `toy_example.py`.

## What it checks

- `FMLA_SCOPED_V1`: `employer_covered AND months_worked >= 12 AND hours_worked >= 1250 AND employees_within_75_miles >= 50 AND qualifying_reason`.
- `HONOR_ACT_V1`: one action from collaboration, plagiarism, AI use, and reuse of work. AI use violates the rule if the action occurred **and** either permission was denied or required disclosure was missing.

Unknown values (`null`) remain **unconstrained** in Z3, rather than being
interpreted as false. A claim is VALID when its negation is unsatisfiable,
INVALID when the claim is unsatisfiable, and INDETERMINATE when both the claim
and its negation are satisfiable. Timeouts/errors are separate statuses.

## Install, test, and run

Run all commands from the **existing repository root**, using Python 3.10+.

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python run_z3.py --benchmark benchmark.csv --out z3_controlled_predictions.csv
python formalization_failure_demo.py
```

The repository's `requirements.txt` already lists `z3-solver`. You do not need
an API key for this component.

The controlled run reads **synthetic template claims**, so it measures the
checker's handling of the controlled benchmark, **not** genuine LLM output.
The CSV has: `case_id,method,verdict,prediction_origin,status,reason`.
`method` is exactly `z3`, `prediction_origin` is `MEASURED` (the actual solver
was executed), `status` is `OK` for semantic verdicts and `TIMEOUT`, `ERROR`,
or `SOLVER_UNKNOWN` for technical failures. Solver failures have empty verdicts.

The runner also creates `z3_controlled_predictions.csv.run.json` (or the matching
name of your `--out` file) containing input/output SHA-256 hashes, Z3 version,
checker-source hash, execution date, and counts. Keep this log as evidence that
the Z3 checks actually ran. The six-column predictions CSV is unchanged and
remains compatible with Jaco's evaluator.

The runner prevents accidental input/output path collisions and writes each
case's malformed-input errors as `ERROR` without dropping a case. Its test suite
checks the benchmark's constants and policy IDs to flag incompatible future
schema edits immediately.

## Once real LLM answers are available

Yumiko/Jaco should first generate `benchmark_real_llm.csv` with the existing
`prepare_llm_benchmark.py`. Then run:

```bash
python run_z3.py --benchmark benchmark_real_llm.csv --out z3_measured_predictions.csv
```

Give `z3_measured_predictions.csv` to Jaco, who combines it with the **real**
`heuristic` and `llm_judge` prediction rows for the identical retained case IDs.
Only after that can the evaluation pipeline be used:

```bash
python evaluate.py --mode measured --benchmark benchmark_real_llm.csv --predictions measured_predictions.csv --out results
```

If testing the optional controlled comparison, combine all three *actual*
checker outputs into `controlled_predictions.csv` and instead use:

```bash
python evaluate.py --mode controlled --benchmark benchmark.csv --predictions controlled_predictions.csv --out results
```

**Never use demo_predictions.csv as measured evidence.** The Z3 component
intentionally ignores `gold_policy_verdict` and `gold_claim_verdict` when making
predictions; the test suite uses gold labels only to check correctness.

## Required formalization-failure example

`formalization_failure_demo.py` intentionally replaces the inclusive FMLA
hours threshold `>= 1250` with the incorrect strict threshold `> 1250`.
An employee who worked *exactly* 1250 hours and meets the other conditions
must be ELIGIBLE in the scoped policy, but the incorrect formalization declares
that ELIGIBLE claim INVALID using an actual SAT/UNSAT solver check. This illustrates that an SMT solver can reliably
prove the **wrong encoded rule**; formal soundness does not fix specification
mistakes. Keep the faulty encoding separate from official experiments.

## Interpretation limits

This is a scoped classroom policy model. FMLA results are **not** legal advice
or determinations of employee benefits; Honor Code results are not actual
student disciplinary rulings. Model correctness relative to the source policies
requires team review. The solver only checks one explicitly extracted claim per
row, not all sentences in a natural-language model answer.

## Compatibility review (2026-11-16)

Based on the publicly accessible `main` branch of the project repository, the
FMLA and Honor Code rule names, fact keys, `generate_cases` interface, and
`evaluate.py` prediction schema match this Z3 implementation. This review does
not establish whether a newer push on a different branch or a not-yet-visible
commit has changed the interfaces. No teammate files are replaced by this ZIP.

If the team changes `FMLA_SCOPED_V1` or `HONOR_ACT_V1`, do not silently modify
this checker: review and version the formal rules and generator together. If
`benchmark_real_llm.csv` excludes `ABSTAIN` answers, run on that filtered file,
not the original benchmark, so all methods use the same retained case IDs.

## Additional regression protections

The reviewed tests also verify that intentionally corrupted gold-label and
answer fields cannot change Z3 predictions, and that a filtered real-LLM
benchmark containing only retained case IDs does not make the runner fabricate
rows. These supplement the existing boundary checks and the full 240-case
reference-benchmark comparison.

**Review scope:** The public `main` branch was checked against the team's
current benchmark generator, prediction evaluator, import pipeline, tests, and
requirements. No GitHub branch was modified or pushed during this review.
