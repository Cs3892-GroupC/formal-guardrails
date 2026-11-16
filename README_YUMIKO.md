# CS 3892 Group C — Yumiko's executable AI + baseline handoff

These files are **additions** to the existing [`formal-guardrails`](https://github.com/Cs3892-GroupC/formal-guardrails) repository. Place these `.py` files in the repository **root**, beside `benchmark.csv` and `prepare_llm_benchmark.py`. Place `test_yumiko.py` in `tests/`.

## What's implemented

- `generate_llm_answers.py`: genuine LLM calls on each original `question`, policy context, independent explicit-claim extraction, case-ID matched output, resume support, retry and error logs. The original gold labels and synthetic template candidate claims are **never** passed to the model.
- `heuristic_baseline.py`: a deliberately simplified, transparent, deterministic rule/threshold checker; not Z3, not the benchmark's gold oracle. Intentionally ignores the AI disclosure requirement and is overly conservative with unknown FMLA fields. This creates real, explainable baseline weaknesses rather than fabricated errors.
- `llm_judge.py`: genuine independent LLM judge API calls using context + facts + candidate claim + answer (but no gold labels); tri-state outputs and recorded system failures; resume support.
- `combine_predictions.py`: validates and joins your two methods with Raymond's actual `z3_predictions.csv` into Jaco's required schema.
- `tests/test_yumiko.py`: unit tests for boundary cases, missing information, Honor Code cases, deliberate heuristic limitation, and output combining.

## Run locally (from repo root)

1. Install Python 3.10+; existing requirements as documented in the repository:

   ```bash
   python -m pip install -r requirements.txt
   python -m unittest discover -s tests -v
   ```

2. Set credentials in your terminal — **never put your key in the code or commit it**. The code supports a standard OpenAI-compatible chat-completions endpoint:

   ```bash
   export LLM_API_KEY='your-secret-key'
   export LLM_API_BASE='https://api.openai.com/v1'
   ```

   On Windows PowerShell:

   ```powershell
   $env:LLM_API_KEY = 'your-secret-key'
   $env:LLM_API_BASE = 'https://api.openai.com/v1'
   ```

3. Pilot on 5 cases first (replace `YOUR_MODEL_ID` with an actually accessible chat-completions model ID):

   ```bash
   python generate_llm_answers.py --benchmark benchmark.csv --model YOUR_MODEL_ID --limit 5
   ```

4. Generate the remaining cases. The command resumes by skipping existing case IDs:

   ```bash
   python generate_llm_answers.py --benchmark benchmark.csv --model YOUR_MODEL_ID
   ```

   This produces `llm_answers.csv` with EXACTLY the repository's columns `case_id,raw_answer,candidate_claim,extraction_method,model_id`. The claimed extraction method is `AUTOMATED_EXTRACTION`, not `STRUCTURED_OUTPUT`, because a separate model call reads the free-form response. Audit a sample of extractions, particularly unknown cases; change `extraction_method` to `HUMAN_REVIEWED` where you actually review/correct an extraction.

5. Import actual model responses with Jaco's existing script. Explicitly track abstentions:

   ```bash
   python prepare_llm_benchmark.py --benchmark benchmark.csv --llm-answers llm_answers.csv --no-claim-policy exclude --out benchmark_real_llm.csv --excluded-out excluded_llm_answers.csv
   ```

6. Run the two **real** baseline implementations on the **same retained cases**:

   ```bash
   python heuristic_baseline.py --benchmark benchmark_real_llm.csv --out heuristic_predictions.csv
   python llm_judge.py --benchmark benchmark_real_llm.csv --model YOUR_JUDGE_MODEL_ID --out llm_judge_predictions.csv
   ```

7. Once Raymond provides `z3_predictions.csv` for those **same** retained cases:

   ```bash
   python combine_predictions.py --benchmark benchmark_real_llm.csv --z3 z3_predictions.csv --heuristic heuristic_predictions.csv --judge llm_judge_predictions.csv --out measured_predictions.csv
   python evaluate.py --mode measured --benchmark benchmark_real_llm.csv --predictions measured_predictions.csv --out results
   ```

## Critical scientific rules

- All methods must evaluate identical retained responses and candidate claims. Use `benchmark_real_llm.csv`, not `benchmark.csv`, for the final measured experiment.
- No gold-label leakage into generation, judgment, or heuristic code. The benchmark gold labels are for evaluation ONLY.
- A real model endpoint and valid credentials are required for the LLM generator and judge. No model API calls were made while packaging these files, so no `llm_answers.csv`, `llm_judge_predictions.csv`, or measured results are claimed.
- The included heuristic is intentionally **not** an exact logical oracle. It is plausible but simplistic, e.g. it may miss an AI nondisclosure violation, and abstains on incomplete FMLA scenarios even when a known criterion already fails. State these design decisions in the report.
- The API accepts `LLM_API_BASE` and `LLM_API_KEY`, using `POST /chat/completions`. Choose models that actually support this interface. It does not rely on any ChatGPT web subscription as an API credential.
- Experiment logs need actual model/version, temperature (0 here), maximum output lengths, model endpoint, prompt protocol, dates, failures, extraction audit and number excluded.
- CSV raw responses may contain sensitive/personal content if you ever change the benchmark. Do not publish keys or proprietary content.
- `llm_judge.py` writes `ERROR` if a judge request fails and leaves the verdict empty, rather than fabricating an `INDETERMINATE` answer. To retry failure rows, remove only those rows from its output CSV, then rerun.
- The current two benchmark domains are scoped models; results are **not** comprehensive legal eligibility findings or real Honor Code disciplinary rulings.
- The benchmark is synthetic and the test split contains 190 cases at default settings. Use *test* metrics for headline conclusions.

## Suggested section in the report (replace placeholders after real runs)

We evaluated a common set of real LLM-generated policy claims on two synthetic policy domains (FMLA_SCOPED_V1 and HONOR_ACT_V1). The answer-generation model was [MODEL/VERSION] and the independent LLM judge was [MODEL/VERSION]. A claim extractor classified each generated response into an explicit policy conclusion or ABSTAIN. We retained [N] of 240 scenarios after excluding [N] responses without checkable claims. The heuristic baseline applied simple threshold checks and categorical permission rules; it deliberately did not perform complete logical inference. We compared these results with the group's Z3 checker using the same candidate claims, facts, and policy versions, reporting test-split accuracy, selective accuracy with coverage, invalid-detection precision and recall, abstentions, and concrete disagreement cases. [INSERT ACTUAL OBSERVED RESULTS AND LIMITATIONS.] No experimental performance numbers should be reported until genuine runs have completed.
