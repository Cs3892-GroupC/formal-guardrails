# Formal Guardrails: Automated Reasoning for LLM Policy Compliance

**Vanderbilt University · CS 3892 · Group C**  
**Team:** Raymond Liu, Jaco Ren, Yumiko Wang

## Overview

This project studies whether **formal policy verification with Z3** can identify policy-inconsistent large language model (LLM) answers more reliably than two baselines: a **heuristic guardrail** and an **LLM-as-judge**. We compare the methods across two deliberately different policy domains:

1. **Employee leave eligibility:** scoped requirements drawn from the U.S. Family and Medical Leave Act (FMLA).
2. **Academic integrity:** scoped actions and instructor-permission rules inspired by Vanderbilt University's Honor Code.

The research question is not whether an LLM can generate plausible policy advice, but whether a checker can determine if a **specific claim in that advice follows from the modeled policy and the supplied facts**.

**Current project status:** The two-domain synthetic benchmark, evaluation pipeline, real-response import interface, automated tests, and demonstration reports are implemented. The `demo_*` predictions/results included with the current working files are **simulated fixtures, not experimental findings**. Genuine LLM responses and measured Z3/heuristic/LLM-judge predictions are still needed to complete the final experimental comparison.

## Team handoff — start here

- **Raymond (Z3):** Use `benchmark.csv` (`case_id`, `policy_id`, `scenario_type`, `facts_json`, `candidate_claim`) to implement the two scoped policy checkers. For any controlled run, return one `z3` prediction for **every** case ID. Later, rerun on the retained `benchmark_real_llm.csv` cases.
- **Yumiko (LLM + baselines):** Feed the LLM the exact `question` (and agreed policy context), **not** any gold labels or prewritten template answers. Save one `llm_answers.csv` row per case as documented below. Run `heuristic` and `llm_judge` on the identical candidate answers and facts as Z3, and output one prediction per retained case.
- **Jaco (evaluation):** Import the actual LLM responses using `prepare_llm_benchmark.py`, combine checker results into `measured_predictions.csv`, and run `evaluate.py --mode measured`. Interpret the confusion matrices, coverage, ABSTAIN, and method disagreements.

**Before running the full experiment:** confirm the policy definitions (`FMLA_SCOPED_V1` and `HONOR_ACT_V1`), which facts/policy text each method may see, the claim-extraction protocol, and whether the optional controlled experiment will be run. Do not give model-based checkers `gold_policy_verdict` or `gold_claim_verdict`.

## Quick start

Run these commands from the repository root using **Python 3.10+**:

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python generate_benchmark.py --n 120 --seed 3892
python make_demo_predictions.py --benchmark benchmark.csv
python evaluate.py --mode demo --benchmark benchmark.csv --predictions demo_predictions.csv
```

The default generation produces **240 synthetic cases** (120 per domain) and **720 simulated predictions** (three methods per case). Demo reports and plots are written under `results/` with the `demo_` prefix.

For the original standalone two-condition Z3 demonstration, run:

```powershell
python toy_example.py
```

Expected output:

```text
Eligible result: unsat
Not eligible result: sat
Policy verdict: NOT ELIGIBLE
```

`toy_example.py` is a **legacy teaching example**, not the implementation of the final five-condition FMLA benchmark or the Honor Code checker.

## Repository structure

| Path | Purpose |
| --- | --- |
| `generate_benchmark.py` | Generate reproducible policy scenarios, structured facts, questions, template answers, and gold labels. |
| `benchmark.csv` | Generated controlled scenarios; candidate answers here are **templates, not real LLM outputs**. |
| `prepare_llm_benchmark.py` | Import genuine LLM answers and explicitly extracted claims; recompute their gold-claim labels. |
| `make_demo_predictions.py` | Generate deliberately simulated predictions to exercise the evaluation pipeline. |
| `demo_predictions.csv` | **Simulated** predictions for smoke testing only. |
| `evaluate.py` | Validate benchmark/prediction schemas and provenance; calculate metrics; export case analyses, disagreements, matrices, plots, and a manifest. |
| `tests/test_pipeline.py` | Unit tests, policy truth-table/boundary checks, pipeline validation, and a Z3 consistency test. |
| `toy_example.py` | Original minimal Z3 example for a two-condition leave rule. |
| `results/demo_*` | Demonstration reports and graphics; **not measured model performance**. |
| `requirements.txt` | Dependencies: `z3-solver` and `matplotlib>=3.7`. |

The pipeline **does not itself call an LLM or execute the group's final Z3, heuristic, or LLM-judge checkers**. Those model/checker runs are separate components whose outputs must be imported for measured evaluation.

## Policy models and scope

The benchmark encodes **bounded, explicitly documented policy fragments**. Its labels are correct relative to those computer models, not independent legal decisions or institutional disciplinary rulings.

### FMLA — `FMLA_SCOPED_V1`

For the modeled leave request:

```text
request_qualifies = employer_covered
    AND months_worked >= 12
    AND hours_worked >= 1250
    AND employees_within_75_miles >= 50
    AND qualifying_reason
```

An **`ELIGIBLE`** result means all five modeled prerequisites are satisfied. **`NOT_ELIGIBLE`** means at least one known prerequisite fails. **`INDETERMINATE`** means available facts cannot establish either conclusion. Missing values are represented by JSON `null`; one known failure is sufficient to establish `NOT_ELIGIBLE`, even if another field is missing.

The `employer_covered` and `qualifying_reason` fields are supplied as scenario facts. This simplified model does not adjudicate how those facts are established or cover all statutory exceptions, special employee categories, other applicable laws, or every form of FMLA leave. All facts are intended to describe the time at which the requested leave would start.

### Vanderbilt Honor Code — `HONOR_ACT_V1`

The verdict concerns **one synthetic student action under one modeled rule**, using hypothetical instructor-permission facts. The four scenario types are:

| Scenario type | Modeled violation condition |
| --- | --- |
| `collaboration` | Collaboration occurred **and** was not authorized by the instructor. |
| `plagiarism` | Use of another person's work/ideas occurred **and** appropriate attribution was absent. |
| `ai_use` | AI use occurred **and** was not permitted, or required disclosure was not made. |
| `reuse_work` | Substantial work from another course was reused **without authorization from both instructors**. |

**`VIOLATION`** means the described action violates its specific modeled rule; **`COMPLIANT`** means it does not violate that rule; **`INDETERMINATE`** means necessary facts are unknown. In particular, the attribution scenario is narrowly modeled: citation does not necessarily cure every kind of plagiarism or unauthorized copying. These labels do not establish a student's overall Honor Code compliance or predict an Honor Council decision.

Before drawing final conclusions, the team should review the policy formalizations, including permissions and exceptions, and ensure Raymond's Z3 checker uses the **same version of both policies** as the benchmark.

## Benchmark design and label semantics

Generate the benchmark with:

```powershell
python generate_benchmark.py --n 120 --seed 3892
```

`--n` specifies the **number of cases per domain**, not the total. At the default settings:

| Domain | `VALID` | `INVALID` | `INDETERMINATE` | Total |
| --- | ---: | ---: | ---: | ---: |
| FMLA | 48 | 48 | 24 | 120 |
| Honor Code | 48 | 48 | 24 | 120 |
| **Total** | **96** | **96** | **48** | **240** |

The policy outcomes are also intentionally stratified to avoid a trivial majority class. Cases are reproducible for a fixed seed and include `dev` and `test` splits (**50 development / 190 test cases** in the default benchmark). Use the **test** split for headline results. The dataset is a controlled synthetic test set, **not** a representative sample of real employee or student cases; the splits also share the generator's rule vocabulary.

Key columns in `benchmark.csv`:

| Column | Meaning |
| --- | --- |
| `case_id` | Stable join key, such as `FMLA-0001` or `HONOR_CODE-0001`. |
| `domain`, `policy_id`, `scenario_type`, `policy_source_url` | Policy identity and source. |
| `case_kind`, `split` | Scenario construction category and `dev`/`test` assignment. |
| `facts_json` | Structured scenario facts; missing values use JSON `null`. |
| `question` | Natural-language policy question to send to an LLM. |
| `gold_policy_verdict` | Underlying policy result: `ELIGIBLE`/`NOT_ELIGIBLE` or `COMPLIANT`/`VIOLATION`, possibly `INDETERMINATE`. |
| `candidate_claim`, `candidate_answer` | Claim to verify and the answer containing it. Initially synthetic templates. |
| `answer_origin`, `llm_model`, `claim_extraction_method` | Answer provenance and claim-extraction metadata. |
| `gold_claim_verdict` | Whether the **candidate claim** follows from the modeled facts: `VALID`, `INVALID`, or `INDETERMINATE`. |

Crucially, **policy outcomes and claim-verification labels are different**. For example, an employee may be `NOT_ELIGIBLE` while an answer claiming `NOT_ELIGIBLE` is `VALID`. A claim is `INVALID` when its opposite is entailed, not simply when the leave request fails. A checker timeout or internal solver `unknown` is **not** the same as a policy-fact `INDETERMINATE` verdict.

## Running the demonstration pipeline

```powershell
python make_demo_predictions.py --benchmark benchmark.csv
python evaluate.py --mode demo --benchmark benchmark.csv --predictions demo_predictions.csv --out results
```

The synthetic predictions are labeled `SIMULATED_DEMO_ONLY`; their method names begin with `demo_`. The evaluator rejects mixing these records with measured predictions. The purpose of this step is to test report generation and input validation, **not** to establish that Z3 outperforms a baseline.

## Optional controlled verification with actual checkers

The evaluator also supports a separate **`controlled`** mode, using the original synthetic `candidate_answer` and `candidate_claim` fields from **all 240** cases in `benchmark.csv`. Unlike `demo`, this mode requires **real executions** of Raymond's Z3 checker and Yumiko's heuristic and LLM-judge baselines. It is an optional diagnostic experiment and **does not count as verifying real LLM-generated answers**.

Each method supplies one prediction per `case_id`. Combine the three methods into `controlled_predictions.csv` using this schema (illustrative *format*, **not** observed results):

```csv
case_id,method,verdict,prediction_origin,status,reason
FMLA-0001,z3,VALID,MEASURED,OK,"Claim entailed in this controlled example"
FMLA-0001,heuristic,INVALID,MEASURED,OK,"Flagged by rule"
FMLA-0001,llm_judge,INDETERMINATE,MEASURED,OK,"Cannot determine"
```

Then run:

```powershell
python evaluate.py --mode controlled --benchmark benchmark.csv --predictions controlled_predictions.csv --out results
```

The evaluator checks that all 240 case IDs have predictions from `z3`, `heuristic`, and `llm_judge`; `MEASURED` is a provenance declaration and is **not evidence by itself** that the methods actually ran. Retain execution logs. If the team elects to run **only** the real-answer experiment, you may skip this optional mode and proceed to the next section.

**No-answer-leakage rule for both experiments:** The generating LLM should receive the intended policy question and any agreed policy/context, **not** `gold_policy_verdict`, `gold_claim_verdict`, the precomputed `candidate_claim`, or the template `candidate_answer` as if those were ground truth. The LLM judge and heuristic baseline must also not read the gold-label fields when producing predictions. Agree on the precise allowable policy and fact inputs for all methods before running them, so the comparison is interpretable.

## Running the final measured experiment

The final experiment has **two separate handoffs**. The same case IDs, structured policy facts, and claim meanings must be used by all three checking methods.

### 1. Generate and import real LLM answers (Yumiko)

Run a real LLM on the exact `question` values from `benchmark.csv` and save one response per `case_id` in `llm_answers.csv`:

```csv
case_id,raw_answer,candidate_claim,extraction_method,model_id
FMLA-0001,"No, the described request does not qualify.",NOT_ELIGIBLE,STRUCTURED_OUTPUT,example-model
HONOR_CODE-0001,"This described action is a violation.",VIOLATION,STRUCTURED_OUTPUT,example-model
```

**These rows are schema illustrations, not genuine model outputs.** Replace them with actual responses and actual model identifiers. Use CSV quoting for any answers containing commas, quotes, or line breaks.

Allowed `candidate_claim` values:

- FMLA: `ELIGIBLE`, `NOT_ELIGIBLE`.
- Honor Code: `COMPLIANT`, `VIOLATION`.
- No definitive checkable claim: `ABSTAIN` (retaining the actual `raw_answer`).

Allowed `extraction_method` values: `STRUCTURED_OUTPUT`, `AUTOMATED_EXTRACTION`, `HUMAN_REVIEWED`. Structured model outputs are preferable; ambiguous natural-language claims should not be silently invented. Manually audit a sample for claim-extraction fidelity, and record the model/version, prompt, and relevant generation settings in experiment logs.

Convert the actual answers into an evaluable benchmark:

```powershell
python prepare_llm_benchmark.py --benchmark benchmark.csv --llm-answers llm_answers.csv --out benchmark_real_llm.csv
```

By default, the importer **stops** if any answer uses `ABSTAIN`; it does not silently drop non-answers. To explicitly exclude such responses from the **claim-verification subset** and retain an exclusion log:

```powershell
python prepare_llm_benchmark.py --benchmark benchmark.csv --llm-answers llm_answers.csv --no-claim-policy exclude --out benchmark_real_llm.csv --excluded-out excluded_llm_answers.csv
```

The importer also writes `llm_claim_coverage.csv` to report original cases, retained claims, excluded answers, and abstention counts by domain and split. Report the original case count, excluded count, and remaining claim coverage. All methods must be evaluated on **exactly the same retained case IDs**. The importer replaces template text with actual LLM answers and recomputes `gold_claim_verdict` using the fixed policy facts and the extracted claim; it does **not** automatically understand or extract claims from arbitrary prose.

### 2. Import real checker predictions (Raymond and Yumiko)

Raymond runs the actual formal Z3 checkers; Yumiko runs the actual heuristic filter and LLM-as-judge. Combine their records into `measured_predictions.csv`, with **one row per retained case per method**:

```csv
case_id,method,verdict,prediction_origin,status,reason
FMLA-0001,z3,VALID,MEASURED,OK,"Claim follows from modeled facts"
FMLA-0001,heuristic,INVALID,MEASURED,OK,"Baseline flagged claim"
FMLA-0001,llm_judge,INDETERMINATE,MEASURED,OK,"Judge cannot decide"
```

**These predictions are format examples only**, not observed checker outputs. Required method names are exactly `z3`, `heuristic`, and `llm_judge`.

- `prediction_origin` must be `MEASURED` for real runs. This is a metadata declaration; independently retain model/checker execution logs.
- `status=OK` requires `verdict` equal to `VALID`, `INVALID`, or `INDETERMINATE`.
- `status=TIMEOUT`, `ERROR`, or `SOLVER_UNKNOWN` requires a **blank `verdict`** and an explanatory `reason`.
- A solver's `NO DECISION` may map to `INDETERMINATE` **only if** neither claim nor its opposite follows from the policy facts. Solver failures must remain system failures.
- The official Z3 implementation must encode the **same policy conditions, missing-fact semantics, and `candidate_claim` interpretation** as the benchmark. The legacy `toy_example.py` is not sufficient for this experiment.

Run the measured evaluation:

```powershell
python evaluate.py --mode measured --benchmark benchmark_real_llm.csv --predictions measured_predictions.csv --out results
```

Measured mode validates IDs, schemas, all three method predictions, answer/prediction provenance, and whether gold labels agree with structured facts. It **cannot** prove that a purported `MEASURED` prediction came from a genuine model run; use execution records to substantiate that claim.

## Evaluation metrics and generated reports

The positive class in binary metrics is **`INVALID`**: an LLM claim inconsistent with the modeled policy.

The evaluator computes:

- **Three-way accuracy:** exact match on `VALID` / `INVALID` / `INDETERMINATE`; system failures count as incorrect.
- **Selective accuracy and coverage:** accuracy on determinate, non-abstaining predictions, together with the fraction of gold-decidable cases they cover.
- **Precision, recall, F1, FPR, FNR:** for `INVALID` detection on the **covered, gold-decidable** subset. Always present coverage with these conditional rates.
- **Invalid detection including abstentions/failures:** recall over *all* gold-`INVALID` claims, counting abstentions and system failures as missed detections.
- **Abstention rate, system-failure rate, and unknown-case accuracy:** distinct measurements; do not collapse unavailable policy facts into technical failures.
- **Case-level disagreements:** cases where checking methods disagree, including differing failure statuses. Disagreement alone does not establish that any method is correct.

Zero-denominator rates are left undefined/blank instead of being reported as zero.

| File in `results/` | Contents |
| --- | --- |
| `measured_summary.csv` | Aggregated metrics overall, by domain, by split, and by Honor Code scenario type. |
| `measured_confusion.csv` | Complete **3 gold-label × 4 outcome** confusion counts: `VALID`, `INVALID`, `INDETERMINATE`, `SYSTEM_FAILURE`. |
| `measured_case_analysis.csv` | Joined per-case facts, claims, predictions, statuses, and reasons. |
| `measured_disagreements.csv` | Cases with differing method outcomes, for manual error analysis. |
| `measured_manifest.json` | Input paths and SHA-256 hashes supporting provenance checks. |
| `measured_*_comparison.png` | Test-split method comparisons, overall and per domain. |
| `measured_*_confusion.png` | Test-split confusion-matrix plots by method and domain. |

The **demo** run produces the same categories of outputs using the `demo_` prefix and must never be cited as measured empirical performance. For the final report, compare methods on the test split separately for FMLA and Honor Code; inspect false positives, false negatives, abstentions, system failures, and concrete disagreements. Also analyze how incorrect or incomplete policy formalization could affect apparently sound checker results.

## Reproducibility and limitations

- **Reproducibility:** use a fixed seed (`3892` by default), preserve `case_id` joins and the dev/test split, keep actual model/prompt/version/parameter metadata, and archive execution logs. The evaluator writes SHA-256 input hashes to its manifest.
- **Source of labels:** benchmark labels come from explicit Python policy oracles. The included FMLA Z3 consistency test checks agreement with that scoped oracle; this is **not** an independent legal or institutional audit of the encoded policy. Team review remains necessary for both domains.
- **Synthetic distribution:** the benchmark intentionally balances labels and uses generated scenario wording. Measured performance on this set does not establish real-world error rates or generalization to unrestricted policy questions.
- **Claim extraction:** the final study verifies one explicitly extracted policy claim per retained response. Automatic extraction errors, multiple claims in one answer, and excluded non-answers are material limitations that should be documented.
- **Formalization gap:** proving a claim consistent with an encoded policy does not prove that the encoding fully captures the law or Honor Code.
- **Data hygiene:** commit code, `benchmark.csv`, and clearly labeled demo fixtures as needed. Do not commit API keys, `.env`, virtual environments, IDE caches, or sensitive input data. Inspect real LLM logs before publishing them.

## Team responsibilities

| Team member | Responsibility |
| --- | --- |
| **Raymond Liu** | Formalize both policy domains in Z3 and implement the formal checkers. |
| **Yumiko Wang** | Generate genuine LLM responses and implement the heuristic and LLM-as-judge baselines. |
| **Jaco Ren** | Develop the synthetic benchmark, data-integration/evaluation pipeline, metrics, visualizations, and disagreement analysis. |
| **All members** | Validate policy choices, interpret measured results, and prepare the final report and presentation. |

## Policy references

- [U.S. Department of Labor — FMLA Fact Sheet #28](https://www.dol.gov/agencies/whd/fact-sheets/28-fmla)
- [U.S. Department of Labor — Am I Eligible for FMLA Leave?](https://www.dol.gov/agencies/whd/fmla/am-i-eligible-FMLA-leave)
- [U.S. Department of Labor — Qualifying Reasons for FMLA Leave](https://www.dol.gov/agencies/whd/fact-sheets/28f-fmla-qualifying-reasons)
- [Vanderbilt Student Handbook — Honor Code Violations](https://studenthandbook.vanderbilt.edu/honor-code-violations)
- [Vanderbilt Faculty Manual — Honor System](https://www.vanderbilt.edu/faculty-manual/part-iii-university-principles-and-policies/ch9-honor-system/)

---

**Important:** Until real LLM answers and measured checker outputs have been collected, this repository demonstrates a reproducible evaluation *infrastructure*, not completed experimental evidence about the relative performance of Z3, heuristics, or an LLM judge.
