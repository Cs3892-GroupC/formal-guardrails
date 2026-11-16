"""Independent checker tests. Run from repository root: python -m unittest discover -s tests -v"""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from z3_checker import check_claim, POLICY_IDS, HONOR_CONTEXTS, HONOR_EXTRA_FIELDS
from run_z3 import run


FMLA = dict(months_worked=12, hours_worked=1250,
            employees_within_75_miles=50, employer_covered=True,
            qualifying_reason=True)
CONTEXT = "research paper"


def fmla(facts, claim="ELIGIBLE"):
    return check_claim("FMLA", "FMLA_SCOPED_V1", "eligibility", facts, claim)


def honor(kind, facts, claim="VIOLATION"):
    return check_claim("HONOR_CODE", "HONOR_ACT_V1", kind,
                       {"context": CONTEXT, **facts}, claim)


class TestZ3Checker(unittest.TestCase):
    def test_fmla_inclusive_thresholds(self):
        self.assertEqual(fmla(FMLA).verdict, "VALID")
        self.assertEqual(fmla(FMLA, "NOT_ELIGIBLE").verdict, "INVALID")
        for field, below in (("months_worked", 11), ("hours_worked", 1249),
                             ("employees_within_75_miles", 49)):
            with self.subTest(field=field):
                case = {**FMLA, field: below}
                self.assertEqual(fmla(case, "ELIGIBLE").verdict, "INVALID")
                self.assertEqual(fmla(case, "NOT_ELIGIBLE").verdict, "VALID")
        for field in ("employer_covered", "qualifying_reason"):
            self.assertEqual(fmla({**FMLA, field: False}).verdict, "INVALID")

    def test_fmla_missing_facts_semantics(self):
        self.assertEqual(fmla({**FMLA, "hours_worked": None}).verdict, "INDETERMINATE")
        self.assertEqual(fmla({**FMLA, "hours_worked": None, "months_worked": 11}).verdict,
                         "INVALID")
        self.assertEqual(fmla({key: None for key in FMLA}).verdict, "INDETERMINATE")
        self.assertEqual(fmla({**FMLA, "employer_covered": False,
                               "qualifying_reason": None}, "NOT_ELIGIBLE").verdict, "VALID")

    def test_honor_collaboration_and_attribution(self):
        self.assertEqual(honor("collaboration", {"action_occurred": True,
                                                  "authorized": False}).verdict, "VALID")
        self.assertEqual(honor("collaboration", {"action_occurred": True,
                                                  "authorized": True}).verdict, "INVALID")
        self.assertEqual(honor("plagiarism", {"action_occurred": True,
                                               "properly_attributed": False}).verdict, "VALID")
        self.assertEqual(honor("plagiarism", {"action_occurred": False,
                                               "properly_attributed": None}, "COMPLIANT").verdict,
                         "VALID")
        self.assertEqual(honor("reuse_work", {"action_occurred": True,
                                               "both_instructors_authorized": False}).verdict,
                         "VALID")

    def test_honor_ai_use_disclosure(self):
        base = {"action_occurred": True, "ai_permitted": True,
                "disclosure_required": True, "properly_disclosed": False}
        self.assertEqual(honor("ai_use", base).verdict, "VALID")
        self.assertEqual(honor("ai_use", {**base, "disclosure_required": False}).verdict,
                         "INVALID")
        self.assertEqual(honor("ai_use", {**base, "disclosure_required": None}).verdict,
                         "INDETERMINATE")
        self.assertEqual(honor("ai_use", {**base, "ai_permitted": False,
                                           "disclosure_required": None}).verdict, "VALID")
        self.assertEqual(honor("ai_use", {**base, "action_occurred": False,
                                           "ai_permitted": None}, "COMPLIANT").verdict, "VALID")

    def test_honor_unknown_action_and_permission(self):
        self.assertEqual(honor("collaboration", {"action_occurred": None,
                                                  "authorized": False}).verdict, "INDETERMINATE")
        self.assertEqual(honor("collaboration", {"action_occurred": None,
                                                  "authorized": True}, "COMPLIANT").verdict,
                         "VALID")

    def test_strict_input_schema(self):
        for invalid in (-1, True, 12.5, "12"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                fmla({**FMLA, "months_worked": invalid})
        with self.assertRaises(ValueError):
            fmla({**FMLA, "unexpected": True})
        with self.assertRaises(ValueError):
            honor("ai_use", {"action_occurred": True, "ai_permitted": True})
        with self.assertRaises(ValueError):
            check_claim("FMLA", "WRONG_POLICY_VERSION", "eligibility", FMLA, "ELIGIBLE")
        with self.assertRaises(ValueError):
            fmla(FMLA, "VIOLATION")
        with self.assertRaises(ValueError):
            honor("something_else", {"action_occurred": True})

    def test_csv_output_contract(self):
        fields = ["case_id", "domain", "policy_id", "scenario_type", "facts_json", "candidate_claim"]
        rows = [
            dict(case_id="FMLA-0001", domain="FMLA", policy_id="FMLA_SCOPED_V1",
                 scenario_type="eligibility", facts_json=json.dumps(FMLA), candidate_claim="ELIGIBLE"),
            dict(case_id="HONOR_CODE-0001", domain="HONOR_CODE", policy_id="HONOR_ACT_V1",
                 scenario_type="collaboration",
                 facts_json=json.dumps({"context": CONTEXT, "action_occurred": True, "authorized": False}),
                 candidate_claim="COMPLIANT"),
        ]
        with tempfile.TemporaryDirectory() as temp:
            inp, out = Path(temp) / "cases.csv", Path(temp) / "predictions.csv"
            with inp.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            counts = run(str(inp), str(out))
            with out.open(newline="", encoding="utf-8") as f:
                predictions = list(csv.DictReader(f))
        self.assertEqual(counts, {"VALID": 1, "INVALID": 1})
        self.assertEqual([r["verdict"] for r in predictions], ["VALID", "INVALID"])
        self.assertTrue(all(r["method"] == "z3" and r["prediction_origin"] == "MEASURED"
                            and r["status"] == "OK" for r in predictions))
        self.assertEqual([r["case_id"] for r in predictions], [r["case_id"] for r in rows])

    def test_runner_preserves_bad_cases_and_does_not_overwrite_input(self):
        fields = ["case_id", "domain", "policy_id", "scenario_type", "facts_json", "candidate_claim"]
        with tempfile.TemporaryDirectory() as temp:
            inp, out = Path(temp) / "cases.csv", Path(temp) / "predictions.csv"
            rows = [
                dict(case_id="FMLA-OK", domain="FMLA", policy_id="FMLA_SCOPED_V1",
                     scenario_type="eligibility", facts_json=json.dumps(FMLA),
                     candidate_claim="ELIGIBLE"),
                dict(case_id="FMLA-BAD", domain="FMLA", policy_id="FMLA_SCOPED_V1",
                     scenario_type="eligibility", facts_json="not json",
                     candidate_claim="ELIGIBLE"),
            ]
            with inp.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            original = inp.read_bytes()
            with self.assertRaisesRegex(ValueError, "overwrite"):
                run(str(inp), str(inp))
            self.assertEqual(inp.read_bytes(), original)
            counts = run(str(inp), str(out))
            with out.open(newline="", encoding="utf-8") as handle:
                output = list(csv.DictReader(handle))
            self.assertEqual(counts, {"VALID": 1, "ERROR": 1})
            self.assertEqual(len(output), 2)
            self.assertEqual(output[1]["verdict"], "")
            self.assertEqual(output[1]["status"], "ERROR")
            evidence = json.loads((Path(str(out) + ".run.json")).read_text())
            self.assertEqual(evidence["total_cases"], 2)
            self.assertEqual(evidence["counts"], counts)
            self.assertEqual(len(evidence["input_sha256"]), 64)
            self.assertEqual(len(evidence["prediction_sha256"]), 64)

    def test_formalization_failure_is_solver_derived(self):
        from formalization_failure_demo import wrong_policy_verdict
        self.assertEqual(wrong_policy_verdict(), "INVALID")

    def test_predictions_do_not_depend_on_gold_labels_or_answers(self):
        """The checker is a genuine solver run, never a lookup of benchmark answers."""
        fields = [
            "case_id", "domain", "policy_id", "scenario_type", "facts_json",
            "candidate_claim", "gold_claim_verdict", "gold_policy_verdict",
            "candidate_answer", "answer_origin", "llm_model",
        ]
        common = {
            "case_id": "FMLA-0001", "domain": "FMLA",
            "policy_id": "FMLA_SCOPED_V1", "scenario_type": "eligibility",
            "facts_json": json.dumps(FMLA), "candidate_claim": "ELIGIBLE",
        }
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            input_a, input_b = base / "a.csv", base / "b.csv"
            predictions_a, predictions_b = base / "out_a.csv", base / "out_b.csv"
            for path, gold_claim, gold_policy, answer in (
                (input_a, "VALID", "ELIGIBLE", "Correct answer"),
                (input_b, "INVALID", "NOT_ELIGIBLE", "Intentionally false answer"),
            ):
                with path.open("w", newline="", encoding="utf-8") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields)
                    writer.writeheader()
                    writer.writerow({**common, "gold_claim_verdict": gold_claim,
                                     "gold_policy_verdict": gold_policy,
                                     "candidate_answer": answer,
                                     "answer_origin": "REAL_LLM", "llm_model": "test-fixture"})
            run(str(input_a), str(predictions_a))
            run(str(input_b), str(predictions_b))
            with predictions_a.open(newline="", encoding="utf-8") as handle:
                a = list(csv.DictReader(handle))
            with predictions_b.open(newline="", encoding="utf-8") as handle:
                b = list(csv.DictReader(handle))
        self.assertEqual(a, b)
        self.assertEqual(a[0]["verdict"], "VALID")
        self.assertEqual(a[0]["status"], "OK")

    def test_filtered_real_llm_case_subset_keeps_exact_ids(self):
        """The runner accepts a retained real-answer subset without padding cases."""
        fields = ["case_id", "domain", "policy_id", "scenario_type", "facts_json",
                  "candidate_claim", "answer_origin", "candidate_answer"]
        case = dict(case_id="HONOR_CODE-0015", domain="HONOR_CODE",
                    policy_id="HONOR_ACT_V1", scenario_type="ai_use",
                    facts_json=json.dumps({
                        "context": CONTEXT, "action_occurred": True,
                        "ai_permitted": True, "disclosure_required": None,
                        "properly_disclosed": False,
                    }), candidate_claim="VIOLATION", answer_origin="REAL_LLM",
                    candidate_answer="This may be a violation depending on disclosure.")
        with tempfile.TemporaryDirectory() as folder:
            src, dest = Path(folder) / "benchmark_real_llm.csv", Path(folder) / "pred.csv"
            with src.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerow(case)
            counts = run(str(src), str(dest))
            with dest.open(newline="", encoding="utf-8") as handle:
                result = list(csv.DictReader(handle))
        self.assertEqual(counts, {"INDETERMINATE": 1})
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["case_id"], "HONOR_CODE-0015")
        self.assertEqual(result[0]["status"], "OK")

    def test_checker_and_benchmark_policy_schema_stay_aligned(self):
        # Fail explicitly if the team changes a V1 schema in generate_benchmark.py.
        from generate_benchmark import CONTEXTS, ACTIVITIES, POLICY_IDS as GENERATOR_POLICIES
        self.assertEqual(POLICY_IDS, GENERATOR_POLICIES)
        self.assertEqual(HONOR_CONTEXTS, set(CONTEXTS))
        self.assertEqual(set(HONOR_EXTRA_FIELDS), set(ACTIVITIES))

    def test_entire_fixed_benchmark_agrees_with_oracle(self):
        # This is a TEST ONLY. The production checker never imports gold labels.
        from generate_benchmark import generate_cases
        for row in generate_cases(120, 3892):
            with self.subTest(case_id=row["case_id"]):
                result = check_claim(row["domain"], row["policy_id"],
                                     row["scenario_type"], json.loads(row["facts_json"]),
                                     row["candidate_claim"])
                self.assertEqual(result.status, "OK")
                self.assertEqual(result.verdict, row["gold_claim_verdict"])


if __name__ == "__main__":
    unittest.main()
