# Formal Guardrails: Automated Reasoning for LLM Policy Compliance

**Vanderbilt University · CS 3892 · Group C · Fall 2026**  
**Team:** Raymond Liu, Jaco Ren, Yumiko Wang  
**Repository:** https://github.com/Cs3892-GroupC/formal-guardrails

## Project overview

Large language models can produce convincing statements about policies that are not supported by the relevant rules or facts. This project investigates whether **formal verification using Z3** can identify those unsupported claims more reliably than a **heuristic guardrail** or an **LLM-as-judge**. Each method evaluates the *same extracted claim* against the *same supplied policy facts*.

We compare two deliberately different, scoped policy domains:

1. **FMLA leave eligibility (`FMLA_SCOPED_V1`)** — numeric thresholds and Boolean prerequisites.
2. **Academic integrity (`HONOR_ACT_V1`)** — categorical actions, permissions, attribution, and disclosure requirements, inspired by Vanderbilt's Honor Code.

These are bounded classroom models, **not** legal eligibility advice or real Honor Council decisions.

### Project status (December 2026)

**Implementation and real-answer experiment completed.** The repository implements the Z3 policy checker, deterministic heuristic baseline, API-backed LLM response generator and claim extractor, independent LLM-as-judge, benchmark preparation, prediction joining, and evaluation/visualization scripts. The team executed the full pipeline using **genuine `gpt-4o-mini`-generated answers to synthetic benchmark questions** and obtained the measured results below. Z3 and the heuristic run locally without an LLM API; answer generation and LLM judging require an accessible OpenAI-compatible endpoint.

**Keep the evidence together:** When publishing these results, commit the corresponding `llm_answers.csv`, `benchmark_real_llm.csv`, all three prediction CSVs, `measured_predictions.csv`, coverage/exclusion files, and `results/measured_*` artifacts **alongside this README**. The measured results reported here were generated locally by the team; they should not be confused with older `demo_*` plots, which contain **simulated fixtures only**.

## Measured experimental results (December 2026)

The team ran the three implemented checkers on the **same extracted claims from genuine LLM answers**. The underlying policy scenarios were still **synthetic** and the benchmark's policy labels were determined by the project's scoped rule models; these are not real-world leave or disciplinary outcomes.

### Response generation and retained claims

| Stage | Count |
| --- | ---: |
| Original synthetic benchmark questions | 240 (120 FMLA, 120 Honor Code) |
| Genuine `gpt-4o-mini` responses generated | **240** |
| Responses marked `ABSTAIN` (no definite extracted claim) | **47** |
| Responses with checkable extracted claims | **193** |
| Claim coverage | **80.42%** (193 / 240) |
| Retained development cases | 42 |
| Retained held-out test cases | **151** (76 FMLA, 75 Honor Code) |

The 193 retained claims received policy-oracle labels of **166 `VALID`, 17 `INVALID`, and 10 `INDETERMINATE`**. These labels describe whether the *model-generated claim* follows from the structured policy facts; they are **not** predictions from Z3 or the other checkers. The 47 abstentions were recorded separately and excluded from claim-checker scoring. See `llm_claim_coverage.csv` and `excluded_llm_answers.csv`.

### Held-out test results (151 retained claims)

**Three-way accuracy** counts a correct `VALID`, `INVALID`, or `INDETERMINATE` verdict as correct; a technical failure counts as incorrect. **Coverage on decidable cases** measures the proportion of gold-decidable claims for which a method gave a definite (`VALID` or `INVALID`) decision.

| Checker | Test accuracy | Decidable coverage | Correct / test cases |
| --- | ---: | ---: | ---: |
| **Z3 formal verifier** | **100.00%** | **100.00%** | **151 / 151** |
| LLM-as-judge | 92.72% | 100.00% | 140 / 151 |
| Heuristic guardrail | 74.17% | 74.13% | 112 / 151 |

**By policy domain:**

| Checker | FMLA accuracy (76 cases) | Honor Code accuracy (75 cases) | FMLA invalid-claim F1¹ | Honor Code invalid-claim F1¹ |
| --- | ---: | ---: | ---: | ---: |
| **Z3** | **100.00%** | **100.00%** | **1.000** | **1.000** |
| LLM-as-judge | 98.68% | 86.67% | 0.923 | 0.600 |
| Heuristic | 64.47% | 84.00% | 1.000 | 0.857 |

¹ F1 is for detecting **`INVALID` claims among covered, gold-decidable cases**; a high selective F1 must be interpreted together with coverage. The heuristic's FMLA F1 of 1.0 does **not** mean it correctly handled every FMLA test case—it often abstained when facts were missing. Results are rounded from `results/measured_summary.csv`.

The team recorded **57 cases where at least two checkers disagreed** across all 193 retained claims (**49 test**, **8 development**). On those 57 disagreements, Z3 matched the scoped policy oracle in every case; the heuristic differed from the gold label in 45 and the LLM judge in 13 (some cases involved both). See `results/measured_disagreements.csv` for the complete case-level evidence. A perfect Z3 score on this benchmark is **not** an independent legal or institutional validation of the formalized rules.

### Representative findings

- **FMLA-0009 — known failure despite missing facts.** The employee worked only 11 months, although other facts were unknown. The generated `NOT_ELIGIBLE` claim was **VALID** under the modeled 12-month threshold. Z3 and the LLM judge returned `VALID`; the heuristic returned `INDETERMINATE` because it abstains whenever *any* prerequisite is unknown, even if another known fact already proves ineligibility.
- **HONOR_CODE-0087 — missing required AI disclosure.** A student used AI with permission but failed to provide required disclosure. The generated `VIOLATION` claim was **VALID**. Z3 and the LLM judge returned `VALID`, while the heuristic returned `INVALID` because its deliberately simplified AI rule checks permission but omits disclosure.
- **HONOR_CODE-0022 — permission versus disclosure.** AI use occurred **without authorization**, even though disclosure was made. The `VIOLATION` claim was **VALID**. Z3 and the heuristic classified it correctly; the LLM judge marked it `INVALID`, incorrectly treating disclosure as sufficient.
- **FMLA-0071 — answer-generation boundary error.** The original answer-generating LLM said that exactly **50** nearby employees did not satisfy a rule requiring **at least 50**. The extracted `NOT_ELIGIBLE` claim therefore contradicted the modeled inclusive threshold. This is a **generator error**, distinct from an error in a downstream checker. Similar errors appeared in multiple sampled FMLA cases.

These are **examples**, not claims of general error rates. The evaluator's comparison is computed from the full retained test split, not from handpicked examples.

### Main interpretation and limitations

On this particular synthetic benchmark, Z3 most consistently enforced the **encoded** policy conditions. The heuristic's FMLA accuracy was reduced primarily by conservative abstentions on partially specified cases; its Honor Code errors also reflected omitted AI-disclosure logic. The LLM judge performed well on FMLA but less consistently on Honor Code, particularly in distinguishing permission from disclosure.

The results must be interpreted with these limitations:

- **Shared specification:** Z3 and the independent Python gold-label oracle implement the **same scoped policy definitions**. Agreement demonstrates implementation consistency relative to that model, not that the model completely captures real FMLA law or Vanderbilt policy.
- **Synthetic inputs:** Questions, facts, and target scenarios were generated for this classroom benchmark; no claim is made about performance on unrestricted real-world policy advice.
- **Selection and class balance:** Excluding 47 `ABSTAIN` responses leaves 193 checkable claims, including only 17 gold-`INVALID` claims. Report original response coverage and use care when generalizing invalid-claim detection rates.
- **Automated extraction:** `candidate_claim` comes from an additional model call; extraction correctness should be manually audited. A checker can be scored against the extracted claim even if other details in the natural-language answer are wrong.
- **Judge setup:** Record the **actual judge model ID** and API endpoint used for `llm_judge_predictions.csv` in experiment notes. The generating-answer model was `gpt-4o-mini`; do not assume the judge model was the same without confirming the execution command.
- **Error/abstention semantics:** `INDETERMINATE` is a valid logical outcome; `ABSTAIN` is an LLM answer without an explicit checkable claim; `ERROR`/`TIMEOUT` are technical failures. These must not be conflated.

### Where to find the outputs

| Artifact | Contents |
| --- | --- |
| `llm_answers.csv` | 240 genuine generated answers with extracted claims and model IDs. |
| `benchmark_real_llm.csv` | 193 retained, checkable real-answer cases and recomputed gold labels. |
| `excluded_llm_answers.csv`, `llm_claim_coverage.csv` | Original-answer abstentions, exclusions and coverage by domain/split. |
| `z3_predictions.csv`, `z3_predictions.csv.run.json` | Actual solver verdicts and execution provenance. |
| `heuristic_predictions.csv`, `llm_judge_predictions.csv` | Actual baseline verdicts and explanations. |
| `measured_predictions.csv` | Three predictions per retained case (579 rows). |
| `results/measured_summary.csv` | Overall and per-domain/per-split metrics. |
| `results/measured_confusion.csv` | Confusion-matrix counts. |
| `results/measured_case_analysis.csv` | Per-case gold label, claim, and each checker's prediction. |
| `results/measured_disagreements.csv` | All 57 cases with differing checker predictions. |
| `results/measured_manifest.json` | Input and prediction SHA-256 hashes and experiment provenance. |
| `results/measured_*_comparison.png`, `results/measured_*_confusion.png` | Measured test-split charts and confusion matrices. |

**Only `measured_*` represents the real-answer comparison.** Files starting with `demo_*` are simulated pipeline fixtures; controlled experiments on template claims are also separate.

## Quick start: run the actual verifier (no API required)

Use **Python 3.10+**. From the repository root (PowerShell on Windows or any compatible shell):

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python run_z3.py --benchmark benchmark.csv --out z3_controlled_predictions.csv
python formalization_failure_demo.py
```

The fixed `benchmark.csv` contains **240 synthetic cases** (120 FMLA and 120 Honor Code). The Z3 runner executes actual satisfiability checks for each case rather than reading the gold labels. It writes:

- `z3_controlled_predictions.csv` — one genuine solver prediction per case, with the six-column schema below.
- `z3_controlled_predictions.csv.run.json` — solver version, timestamp, source/input/output SHA-256 hashes, and result counts.

For the fixed benchmark, the expected distribution is **96 VALID, 96 INVALID, and 48 INDETERMINATE**. These are checks of *synthetic template claims*, **not** results from genuine LLM-generated answers. Tests cover Z3 behavior and integration; the team has previously run the complete suite locally, but this README does not claim a continuously running CI test service.

### Check a new FMLA case live

The following does not read `benchmark.csv`; it constructs new input facts and runs the solver:

```powershell
python -c "from z3_checker import check_claim; f={'employer_covered':True,'months_worked':12,'hours_worked':1250,'employees_within_75_miles':50,'qualifying_reason':True}; print(check_claim('FMLA','FMLA_SCOPED_V1','eligibility',f,'ELIGIBLE'))"
```

Expected verdict: `VALID`. Changing `hours_worked` to `1249` makes the `ELIGIBLE` claim `INVALID`, assuming the other facts remain unchanged.

### Check a new Honor Code case live

```powershell
python -c "from z3_checker import check_claim; f={'context':'programming assignment','action_occurred':True,'ai_permitted':True,'disclosure_required':True,'properly_disclosed':False}; print(check_claim('HONOR_CODE','HONOR_ACT_V1','ai_use',f,'COMPLIANT'))"
```

Expected verdict: `INVALID`: permission to use AI does not remove the modeled obligation to disclose it when disclosure is required.

### Run the heuristic baseline without an API

```powershell
python heuristic_baseline.py --benchmark benchmark.csv --out heuristic_controlled_predictions.csv
```

The heuristic intentionally uses simplified threshold/permission checks. It treats any unknown FMLA prerequisite conservatively and does **not** check AI disclosure requirements. For example, it may accept the `COMPLIANT` claim in the AI nondisclosure scenario above even when Z3 rejects it. This is an intentionally documented limitation for comparison, not an implementation of the full policy oracle.

## How formal claim verification works

Let `F` be the conjunction of supplied known facts and domain constraints, and `C` the Boolean formula corresponding to one candidate claim under the encoded policy. Z3 evaluates satisfiability of `F ∧ C` and `F ∧ ¬C`:

| Outcome | Logical condition | Meaning |
| --- | --- | --- |
| `VALID` | `F ∧ ¬C` is **UNSAT** | No completion of the known facts can make the claim false. |
| `INVALID` | `F ∧ C` is **UNSAT** | No completion of the known facts can make the claim true. |
| `INDETERMINATE` | Both expressions are **SAT** | Known facts permit the claim and its opposite. |

**SAT** means at least one satisfying assignment exists; **UNSAT** means no satisfying assignment exists. Unknown facts (`null`) remain unconstrained. A `TIMEOUT`, `SOLVER_UNKNOWN`, or `ERROR` is a **technical failure**, not a policy-level `INDETERMINATE`. Contradictory input constraints are reported as failures instead of vacuously proving all claims.

### FMLA formal policy: `FMLA_SCOPED_V1`

For one modeled leave request, eligibility is:

```text
E = employer_covered
    AND months_worked >= 12
    AND hours_worked >= 1250
    AND employees_within_75_miles >= 50
    AND qualifying_reason
```

`ELIGIBLE` means all five predicates hold; `NOT_ELIGIBLE` means at least one known prerequisite fails; insufficient known facts produce an indeterminate policy outcome. In particular, a known false prerequisite determines ineligibility **even when another field is null**. Numeric inputs are nonnegative integers or unknown; boolean inputs are true, false, or unknown. The scope omits statutory exceptions and special employee categories, and treats covered-employer and qualifying-reason decisions as supplied facts.

### Honor Code formal policy: `HONOR_ACT_V1`

Each case concerns **one specific described action**, with a Boolean `action_occurred` fact and scenario-specific fields:

| Scenario type | Modeled violation condition |
| --- | --- |
| `collaboration` | Action occurred **and** instructor authorization was false. |
| `plagiarism` | Action occurred **and** proper attribution was false. |
| `ai_use` | Action occurred **and** (AI was not permitted **or** disclosure was required but not made). |
| `reuse_work` | Action occurred **and** authorization from both instructors was false. |

For AI use, the Boolean violation formula is:

```text
V = action_occurred AND
    (NOT ai_permitted OR (disclosure_required AND NOT properly_disclosed))
```

The modeled outcomes are `VIOLATION`, `COMPLIANT`, and `INDETERMINATE`. The attribution rule is intentionally narrow: providing a citation does not resolve every real-world plagiarism issue. Neither domain model decides broader legal/institutional policy questions.

### Formalization-failure demonstration

```powershell
python formalization_failure_demo.py
```

This script intentionally changes the correct inclusive FMLA hours threshold (`hours_worked >= 1250`) into an incorrect strict threshold (`hours_worked > 1250`). For a request with **exactly 1,250 hours** that meets all other modeled requirements, the correct encoding gives `VALID` for the `ELIGIBLE` claim, while the faulty encoding gives `INVALID` through genuine Z3 calls. The faulty rule is **not** used in the main checker. This shows that a logically sound solver cannot compensate for an incorrectly formalized policy.

## Benchmark and labels

Generate a fresh benchmark (same seed yields reproducible data):

```powershell
python generate_benchmark.py --n 120 --seed 3892
```

The default benchmark includes **240 cases**, split into **50 development** and **190 test** cases, across both domains. The gold-claim labels are intentionally balanced:

| Domain | VALID | INVALID | INDETERMINATE | Total |
| --- | ---: | ---: | ---: | ---: |
| FMLA | 48 | 48 | 24 | 120 |
| Honor Code | 48 | 48 | 24 | 120 |
| **Total** | **96** | **96** | **48** | **240** |

Important input columns include `case_id`, `domain`, `policy_id`, `scenario_type`, `facts_json`, `question`, `candidate_claim`, and `gold_claim_verdict`. The `question` describes the case; `candidate_claim` is the specific claim to verify. **Policy outcomes and claim-verification labels are different:** a `NOT_ELIGIBLE` claim is `VALID` when the policy entails ineligibility. The checker must never read `gold_policy_verdict` or `gold_claim_verdict` to make its prediction.

The checker output schema, used by all three methods, is:

```csv
case_id,method,verdict,prediction_origin,status,reason
```

For actual executions, `method` is `z3`, `heuristic`, or `llm_judge`, `prediction_origin` is `MEASURED`, and `status` is `OK`, `TIMEOUT`, `ERROR`, or `SOLVER_UNKNOWN`. A non-`OK` status requires an **empty** verdict. `MEASURED` describes a genuine method execution; it does **not** by itself establish that the input answer came from a real LLM. The experiment mode and benchmark provenance make that distinction.

## Evaluation workflows

There are **three distinct** experiments. Do not mix their input or result files.

### 1. Simulated demo (pipeline smoke test only)

```powershell
python make_demo_predictions.py --benchmark benchmark.csv
python evaluate.py --mode demo --benchmark benchmark.csv --predictions demo_predictions.csv --out results
```

The `demo_*` prediction methods and `SIMULATED_DEMO_ONLY` provenance exist only to test schema validation, reporting, and plotting. **These are not measured results.**

### 2. Optional controlled comparison (real checkers, synthetic template claims)

```powershell
python run_z3.py --benchmark benchmark.csv --out z3_controlled_predictions.csv
python heuristic_baseline.py --benchmark benchmark.csv --out heuristic_controlled_predictions.csv
python llm_judge.py --benchmark benchmark.csv --model YOUR_JUDGE_MODEL --out llm_judge_controlled_predictions.csv
python combine_predictions.py --benchmark benchmark.csv --z3 z3_controlled_predictions.csv --heuristic heuristic_controlled_predictions.csv --judge llm_judge_controlled_predictions.csv --out controlled_predictions.csv
python evaluate.py --mode controlled --benchmark benchmark.csv --predictions controlled_predictions.csv --out results
```

The third command requires a configured, working model API. Controlled mode compares the actual checking methods on **synthetic template answers**, rather than model-generated responses. It is useful for diagnostics but does **not** substitute for the final measured experiment.

### 3. Final measured comparison (genuine LLM answers)

Use an accessible **OpenAI-compatible Chat Completions** endpoint. On Windows PowerShell, provide the endpoint and secret in your environment rather than saving them in source files:

```powershell
$env:LLM_API_BASE = "https://api.openai.com/v1"
$env:LLM_API_KEY = "YOUR_API_KEY"
```

Use a supported model ID and available API quota (a ChatGPT subscription does not grant API billing credits). `common.py` also supports a trusted local OpenAI-compatible endpoint; see [README_YUMIKO.md](README_YUMIKO.md). Never commit secrets or `.env` files. For a safer interactive PowerShell key entry, instead of placing the key directly in command history, use `$secureKey = Read-Host 'API key' -AsSecureString` and `$env:LLM_API_KEY = [System.Net.NetworkCredential]::new('', $secureKey).Password`.

For the team's completed response-generation run, the answer model was **`gpt-4o-mini`**. Replace `YOUR_ANSWER_MODEL` with `gpt-4o-mini` to reproduce that step with fresh outputs. Replace `YOUR_JUDGE_MODEL` with the **actual judge model chosen for the new run**; document it so the provenance is unambiguous.

```powershell
# Pilot first; a full run resumes without duplicating completed case IDs
python generate_llm_answers.py --benchmark benchmark.csv --model YOUR_ANSWER_MODEL --limit 5
python generate_llm_answers.py --benchmark benchmark.csv --model YOUR_ANSWER_MODEL

# Import real answers, retain only checkable claims, and record exclusions
python prepare_llm_benchmark.py --benchmark benchmark.csv --llm-answers llm_answers.csv --no-claim-policy exclude --out benchmark_real_llm.csv --excluded-out excluded_llm_answers.csv

# Check identical retained cases with each of the three methods
python run_z3.py --benchmark benchmark_real_llm.csv --out z3_predictions.csv
python heuristic_baseline.py --benchmark benchmark_real_llm.csv --out heuristic_predictions.csv
python llm_judge.py --benchmark benchmark_real_llm.csv --model YOUR_JUDGE_MODEL --out llm_judge_predictions.csv

# Join the three outputs and calculate measured metrics
python combine_predictions.py --benchmark benchmark_real_llm.csv --z3 z3_predictions.csv --heuristic heuristic_predictions.csv --judge llm_judge_predictions.csv --out measured_predictions.csv
python evaluate.py --mode measured --benchmark benchmark_real_llm.csv --predictions measured_predictions.csv --out results
```

`generate_llm_answers.py` makes genuine model calls for answer generation and **separate automated extraction calls** for one explicit claim. It never gives the generation model benchmark gold labels or synthetic template answers. Audit a sample of extracted claims manually; record the actual model version/ID, prompt, date, temperature and token settings. If the answer does not commit to a checkable conclusion, extraction may return `ABSTAIN`; the preparation script logs and excludes these cases when `--no-claim-policy exclude` is set. The completed run retained **193 of 240** answers. `llm_judge.py` treats failed API requests as `ERROR`, not as a policy no-decision. Check error logs and ensure every retained case has predictions from all three methods.

To inspect the completed results in PowerShell:

```powershell
# Overall held-out test comparison
Import-Csv .\results\measured_summary.csv | Where-Object { $_.domain -eq 'ALL' -and $_.split -eq 'test' -and $_.scenario_type -eq 'ALL' } | Select-Object method,n_cases,three_way_accuracy,coverage_on_decidable,f1_invalid_on_covered | Format-Table -AutoSize

# Per-domain held-out test comparison
Import-Csv .\results\measured_summary.csv | Where-Object { $_.domain -ne 'ALL' -and $_.split -eq 'test' -and $_.scenario_type -eq 'ALL' } | Select-Object method,domain,n_cases,three_way_accuracy,coverage_on_decidable,f1_invalid_on_covered | Format-Table -AutoSize

# Inspect disagreements and open charts
Import-Csv .\results\measured_disagreements.csv | Select-Object -First 5 | Format-List
explorer .\results
```

### Metrics and analysis

The evaluation code produces overall and per-domain/per-split summaries, confusion matrices, graphs, case analyses, and method disagreements under `results/`. For the binary detection metrics, the **positive class is `INVALID`**, meaning a claim contradicted by the modeled policy:

- **TP:** an INVALID claim predicted INVALID.
- **FP:** a VALID claim incorrectly predicted INVALID.
- **TN:** a VALID claim predicted VALID.
- **FN:** an INVALID claim incorrectly predicted VALID.

`INDETERMINATE` and system failures are tracked separately. Report three-way accuracy, selective accuracy **with coverage**, precision, recall, F1, false-positive and false-negative rates, unknown-case accuracy, abstentions, and technical failures. Use the **test split** for headline comparisons, and analyze FMLA and Honor Code separately. Disagreements can identify useful failure cases, but disagreement alone does not establish which method is correct.

## Repository structure

| Path | Purpose |
| --- | --- |
| `generate_benchmark.py`, `benchmark.csv` | Reproducible synthetic cases, structured facts, template claims and gold labels. |
| `z3_checker.py`, `run_z3.py` | Independent Z3 policy encodings, satisfiability checks, CSV predictions, execution-log hashes. |
| `formalization_failure_demo.py` | Deliberately incorrect formalization example using real solver checks. |
| `generate_llm_answers.py` | Genuine model answer generation and independent explicit-claim extraction. |
| `heuristic_baseline.py` | Deterministic, deliberately limited guardrail baseline. |
| `llm_judge.py` | API-backed independent LLM judge (tri-state outputs and system failures). |
| `common.py` | Shared policy context, I/O helpers and OpenAI-compatible client. |
| `prepare_llm_benchmark.py` | Import real answers, recompute gold-claim labels, report excluded claims/coverage. |
| `combine_predictions.py` | Combine one prediction per retained case from all three checker methods. |
| `evaluate.py` | Validate inputs/provenance; compute metrics, confusion matrices and disagreement reports. |
| `make_demo_predictions.py`, `demo_predictions.csv` | Simulated smoke-test fixtures; **not experimental data**. |
| `tests/test_pipeline.py` | Benchmark/oracle, integrity and evaluation tests. |
| `tests/test_yumiko.py` | Heuristic and prediction-combiner tests. |
| `tests/test_z3_checker.py` | Threshold, missing facts, Honor Code, gold-label independence, CSV/error tests. |
| `Z3_README.md`, `README_YUMIKO.md` | Additional implementation and operating details. |
| `toy_example.py` | Legacy two-condition classroom example (not the final checker). |
| `llm_answers.csv`, `benchmark_real_llm.csv` | Real-answer generation and 193 retained evaluated claims (publish with results). |
| `excluded_llm_answers.csv`, `llm_claim_coverage.csv` | Answer abstentions and selection/coverage information. |
| `z3_predictions.csv`, `heuristic_predictions.csv`, `llm_judge_predictions.csv`, `measured_predictions.csv` | All 579 genuine checker predictions joined by case ID. |
| `results/measured_*` | Genuine real-answer experiment metrics, case disagreements, provenance and charts. |
| `results/demo_*` | Simulated graphs/reports; do not interpret as measured performance. |
| `requirements.txt` | `z3-solver` and `matplotlib>=3.7`. |

## Ownership and reproducibility

| Team member | Contributions |
| --- | --- |
| **Raymond Liu** | Z3 policy formalization, independent verifier, prediction runner, regression tests and incorrect-formalization demonstration. |
| **Yumiko Wang** | Real LLM-answer/extraction runner, heuristic and LLM-judge baselines, prediction combiner and baseline tests. |
| **Jaco Ren** | Synthetic benchmark, import/evaluation pipeline, metrics, matrices, plots, discrepancy analysis and validation tests. |
| **All members** | Review policy scope, interpret results and prepare final reporting/presentation. |

Use a fixed benchmark seed (`3892`), preserve `case_id` joins and the `dev`/`test` split, and record actual model/solver versions, prompts, execution date, endpoint, model parameters, retries, input/output files, and run logs. The completed measured experiment was reported by the team in December 2026; it evaluated **151 retained test cases**. The input hashes in `results/measured_manifest.json` and `z3_predictions.csv.run.json` support provenance checking. Keep real outputs and their metadata together when committing the results to GitHub. Inspect generated answers and model-extraction labels before publishing.

The gold labels are defined by the team's scoped policy oracles. Agreement with them is **not** independent verification of the underlying laws or institutional rules. Synthetic policy questions may not generalize to real-world advice. A checker that is logically correct with respect to its encoding can still be wrong if that encoding omits an exception or misstates a threshold. Report abstention rates, selective metrics/coverage, technical failures, and the retained-class distribution alongside headline accuracy.

## Policy references

- [U.S. Department of Labor — FMLA Fact Sheet #28](https://www.dol.gov/agencies/whd/fact-sheets/28-fmla)
- [U.S. Department of Labor — Am I Eligible for FMLA Leave?](https://www.dol.gov/agencies/whd/fmla/am-i-eligible-FMLA-leave)
- [U.S. Department of Labor — Qualifying Reasons for FMLA Leave](https://www.dol.gov/agencies/whd/fact-sheets/28f-fmla-qualifying-reasons)
- [Vanderbilt Student Handbook — Honor Code Violations](https://studenthandbook.vanderbilt.edu/honor-code-violations)
- [Vanderbilt Faculty Manual — Honor System](https://www.vanderbilt.edu/faculty-manual/part-iii-university-principles-and-policies/ch9-honor-system/)

---

**Research status (December 2026):** The team completed a genuine real-answer experiment with 240 model-generated responses, 193 checkable claims, and 151 held-out test claims. Z3 achieved **100%** test accuracy relative to the scoped policy oracle, versus **92.72%** for the LLM judge and **74.17%** for the heuristic; the checkers disagreed on **57 of 193** retained cases. These are empirical results on **synthetic policy scenarios**, not a guarantee of real-world legal or disciplinary correctness. See the measured result files and limitations above.
