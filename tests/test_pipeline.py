import itertools
import json
import unittest

from evaluate import calculate, evaluate, validate_benchmark
from generate_benchmark import (ACTIVITIES, POLICY_IDS, claim_verdict,
                                generate_cases, policy_truth)
from prepare_llm_benchmark import build_real_benchmark, claim_coverage_rows


class TestPolicyOracle(unittest.TestCase):
    def test_fmla_boundary_and_unknown(self):
        base = dict(months_worked=12, hours_worked=1250, employees_within_75_miles=50,
                    employer_covered=True, qualifying_reason=True)
        self.assertEqual(policy_truth("FMLA", base), "ELIGIBLE")
        for key, value in (("months_worked", 11), ("hours_worked", 1249),
                           ("employees_within_75_miles", 49), ("employer_covered", False),
                           ("qualifying_reason", False)):
            case = {**base, key: value}
            self.assertEqual(policy_truth("FMLA", case), "NOT_ELIGIBLE", key)
        self.assertEqual(policy_truth("FMLA", {**base, "hours_worked": None}), "INDETERMINATE")
        self.assertEqual(policy_truth("FMLA", {**base, "hours_worked": None,
                                                "months_worked": 11}), "NOT_ELIGIBLE")

    def test_honor_individual_actions(self):
        def f(kind, action, extra):
            return policy_truth("HONOR_CODE", {"context": "research paper",
                                                "action_occurred": action, **extra}, kind)
        self.assertEqual(f("collaboration", True, {"authorized": False}), "VIOLATION")
        self.assertEqual(f("collaboration", True, {"authorized": True}), "COMPLIANT")
        self.assertEqual(f("collaboration", True, {"authorized": None}), "INDETERMINATE")
        self.assertEqual(f("plagiarism", True, {"properly_attributed": False}), "VIOLATION")
        self.assertEqual(f("reuse_work", True, {"both_instructors_authorized": False}), "VIOLATION")
        self.assertEqual(f("ai_use", True, {"ai_permitted": True,
                                            "disclosure_required": True,
                                            "properly_disclosed": False}), "VIOLATION")
        self.assertEqual(f("ai_use", True, {"ai_permitted": True,
                                            "disclosure_required": False,
                                            "properly_disclosed": False}), "COMPLIANT")
        self.assertEqual(f("ai_use", True, {"ai_permitted": True,
                                            "disclosure_required": None,
                                            "properly_disclosed": False}), "INDETERMINATE")
        self.assertEqual(f("ai_use", False, {"ai_permitted": None,
                                             "disclosure_required": None,
                                             "properly_disclosed": None}), "COMPLIANT")

    def test_invalid_fact_types(self):
        good = dict(months_worked=12, hours_worked=1250, employees_within_75_miles=50,
                    employer_covered=True, qualifying_reason=True)
        for bad in (True, -1, 12.3):
            with self.assertRaises(ValueError):
                policy_truth("FMLA", {**good, "months_worked": bad})
        with self.assertRaises(ValueError):
            policy_truth("FMLA", {**good, "extra": 2})
        with self.assertRaises(ValueError):
            policy_truth("HONOR_CODE", {"context": "research paper",
                                        "action_occurred": True, "authorized": "no"}, "collaboration")

    def test_claim_verdict(self):
        self.assertEqual(claim_verdict("ELIGIBLE", "NOT_ELIGIBLE"), "INVALID")
        self.assertEqual(claim_verdict("COMPLIANT", "VIOLATION"), "INVALID")
        self.assertEqual(claim_verdict("INDETERMINATE", "COMPLIANT"), "INDETERMINATE")
        with self.assertRaises(ValueError):
            claim_verdict("COMPLIANT", "ELIGIBLE")

    def test_benchmark_reproducible_unique_stratified(self):
        a, b = generate_cases(120, 3892), generate_cases(120, 3892)
        self.assertEqual(a, b)
        self.assertEqual(len(a), 240)
        self.assertEqual(len({r["case_id"] for r in a}), 240)
        for domain in POLICY_IDS:
            cases = [r for r in a if r["domain"] == domain]
            self.assertEqual(len(cases), 120)
            self.assertEqual({x["gold_claim_verdict"] for x in cases},
                             {"VALID", "INVALID", "INDETERMINATE"})
            self.assertEqual(len({(r["scenario_type"], r["facts_json"]) for r in cases}), 120)
            self.assertTrue({"dev", "test"} <= {r["split"] for r in cases})
            if domain == "HONOR_CODE":
                self.assertTrue(set(ACTIVITIES) <= {r["scenario_type"] for r in cases})

    def test_invalid_count(self):
        with self.assertRaises(ValueError):
            generate_cases(1)

    def test_z3_fmla_oracle_independent(self):
        try:
            from z3 import And, Bool, Int, Not, Solver, sat, unsat
        except ImportError:
            self.skipTest("z3-solver not installed")
        m, h, n = Int("m"), Int("h"), Int("n")
        c, q = Bool("c"), Bool("q")
        eligibility = And(m >= 12, h >= 1250, n >= 50, c, q)
        mapping = {"months_worked": m, "hours_worked": h,
                   "employees_within_75_miles": n, "employer_covered": c,
                   "qualifying_reason": q}
        for row in generate_cases(120, 3892, ("FMLA",)):
            facts = json.loads(row["facts_json"])
            solver = Solver()
            solver.add(m >= 0, h >= 0, n >= 0)
            for k, v in facts.items():
                if v is not None:
                    solver.add(mapping[k] == v)
            solver.push(); solver.add(eligibility); yes = solver.check(); solver.pop()
            solver.push(); solver.add(Not(eligibility)); no = solver.check(); solver.pop()
            if yes == sat and no == unsat:
                expected = "ELIGIBLE"
            elif yes == unsat and no == sat:
                expected = "NOT_ELIGIBLE"
            elif yes == sat and no == sat:
                expected = "INDETERMINATE"
            else:
                self.fail(f"Unexpected Z3 result {yes} / {no}")
            self.assertEqual(row["gold_policy_verdict"], expected, row["case_id"])

    def test_honor_truth_table_completions(self):
        # Independently enumerate unknown Boolean values for event-level Honor scenarios.
        for row in generate_cases(120, 3892, ("HONOR_CODE",)):
            f = json.loads(row["facts_json"])
            keys = [k for k in f if k != "context" and f[k] is None]
            possibilities = set()
            for states in itertools.product((False, True), repeat=len(keys)):
                completed = {**f, **dict(zip(keys, states))}
                action = completed["action_occurred"]
                kind = row["scenario_type"]
                if not action:
                    violation = False
                elif kind == "collaboration":
                    violation = not completed["authorized"]
                elif kind == "plagiarism":
                    violation = not completed["properly_attributed"]
                elif kind == "reuse_work":
                    violation = not completed["both_instructors_authorized"]
                else:
                    violation = ((not completed["ai_permitted"]) or
                                 (completed["disclosure_required"] and
                                  not completed["properly_disclosed"]))
                possibilities.add("VIOLATION" if violation else "COMPLIANT")
            expected = possibilities.pop() if len(possibilities) == 1 else "INDETERMINATE"
            self.assertEqual(row["gold_policy_verdict"], expected, row["case_id"])


class TestPipeline(unittest.TestCase):
    @staticmethod
    def sample():
        b = generate_cases(9, 3892)
        p = []
        for row in b:
            for method in ("demo_z3", "demo_heuristic", "demo_llm_judge"):
                p.append({"case_id": row["case_id"], "method": method,
                          "verdict": row["gold_claim_verdict"],
                          "prediction_origin": "SIMULATED_DEMO_ONLY", "status": "OK", "reason": ""})
        return b, p

    def test_perfect_predictions_and_confusion(self):
        benchmark, predictions = self.sample()
        summaries, confusion, details, disagreements = evaluate(benchmark, predictions)
        self.assertEqual(disagreements, [])
        self.assertEqual(len(details), len(benchmark))
        for row in summaries:
            self.assertEqual(row["three_way_accuracy"], 1.0)
        for method in ("demo_z3", "demo_heuristic", "demo_llm_judge"):
            self.assertEqual(sum(r["count"] for r in confusion if r["method"] == method and
                                 r["domain"] == "ALL" and r["split"] == "ALL" and r["scenario_type"] == "ALL"), len(benchmark))

    def test_abstain_and_fail_are_different(self):
        rows = [
            {"gold_claim_verdict": "INVALID", "verdict": "INVALID", "status": "OK"},
            {"gold_claim_verdict": "INVALID", "verdict": "INDETERMINATE", "status": "OK"},
            {"gold_claim_verdict": "VALID", "verdict": "", "status": "TIMEOUT"},
            {"gold_claim_verdict": "VALID", "verdict": "VALID", "status": "OK"},
            {"gold_claim_verdict": "INDETERMINATE", "verdict": "INDETERMINATE", "status": "OK"},
        ]
        m = calculate(rows)
        self.assertEqual((m["n_system_failures"], m["n_abstain"]), (1, 2))
        self.assertEqual(m["three_way_accuracy"], .6)
        self.assertEqual(m["recall_invalid_including_abstain_and_failures"], .5)
        self.assertEqual((m["TP"], m["FP"], m["TN"], m["FN"]), (1, 0, 1, 0))

    def test_missing_predictions_rejected(self):
        b, p = self.sample()
        with self.assertRaisesRegex(ValueError, "missing predictions"):
            evaluate(b, p[:-1])

    def test_duplicate_predictions_rejected(self):
        b, p = self.sample()
        with self.assertRaisesRegex(ValueError, "Duplicate prediction"):
            evaluate(b, p + [p[0]])

    def test_unknown_case_rejected(self):
        b, p = self.sample()
        p[0]["case_id"] = "BAD-9876"
        with self.assertRaisesRegex(ValueError, "Unknown case_id"):
            evaluate(b, p)

    def test_malformed_system_failure_rejected(self):
        b, p = self.sample()
        p[0]["status"] = "TIMEOUT"
        with self.assertRaisesRegex(ValueError, "verdict must"):
            evaluate(b, p)

    def test_ground_truth_tampering_rejected(self):
        b, p = self.sample()
        b[0]["gold_claim_verdict"] = "INVALID" if b[0]["gold_claim_verdict"] != "INVALID" else "VALID"
        with self.assertRaisesRegex(ValueError, "ground truth does NOT match"):
            evaluate(b, p)

    def test_mismatched_question_rejected(self):
        b, p = self.sample()
        b[0]["question"] = "Facts were altered in the question"
        with self.assertRaisesRegex(ValueError, "question text is inconsistent"):
            evaluate(b, p)

    def test_bad_fact_json_rejected(self):
        b, p = self.sample()
        b[0]["facts_json"] = "broken"
        with self.assertRaisesRegex(ValueError, "invalid policy facts"):
            evaluate(b, p)

    def test_controlled_with_real_checker_names_preserves_all_cases(self):
        b, demo = self.sample()
        predictions = [{**p, "method": p["method"].removeprefix("demo_"),
                        "prediction_origin": "MEASURED"} for p in demo]
        summary, confusion, detail, disagreement = evaluate(b, predictions, "controlled")
        self.assertEqual(len(detail), len(b))
        self.assertFalse(disagreement)
        for method in ("z3", "heuristic", "llm_judge"):
            overall = [s for s in summary if s["method"] == method and
                       s["domain"] == "ALL" and s["split"] == "ALL" and
                       s["scenario_type"] == "ALL"]
            self.assertEqual(len(overall), 1)
            self.assertEqual(overall[0]["three_way_accuracy"], 1.0)

    def test_controlled_rejects_simulated_predictions(self):
        b, demo = self.sample()
        with self.assertRaisesRegex(ValueError, "Unexpected method"):
            evaluate(b, demo, "controlled")

    def test_controlled_rejects_real_llm_answer(self):
        b, demo = self.sample()
        b[0]["answer_origin"] = "REAL_LLM"
        with self.assertRaisesRegex(ValueError, "controlled study requires"):
            evaluate(b, demo, "controlled")

    def test_llm_claim_coverage_reports_unknown_abstentions(self):
        b, _ = self.sample()
        answers = [{"case_id": r["case_id"], "raw_answer": "No conclusion can be drawn",
                    "candidate_claim": "ABSTAIN" if r["gold_policy_verdict"] == "INDETERMINATE"
                    else ("ELIGIBLE" if r["domain"] == "FMLA" else "COMPLIANT"),
                    "extraction_method": "STRUCTURED_OUTPUT", "model_id": "TEST_FIXTURE_MODEL"}
                   for r in b]
        real, excluded = build_real_benchmark(b, answers, exclude_abstentions=True)
        coverage = claim_coverage_rows(b, real, excluded)
        overall = next(s for s in coverage if s["domain"] == "ALL" and s["split"] == "ALL")
        self.assertEqual(overall["n_original"], len(b))
        self.assertEqual(overall["n_retained_claims"] + overall["n_llm_abstain"], len(b))
        self.assertEqual(overall["n_unknown_llm_abstain"], len(excluded))

    def test_measured_requires_real_llm(self):
        b, p = self.sample()
        with self.assertRaisesRegex(ValueError, "requires REAL_LLM"):
            evaluate(b, p, "measured")

    def test_measured_requires_real_methods(self):
        b, p = self.sample()
        b = [{**r, "answer_origin": "REAL_LLM", "llm_model": "TEST_FIXTURE_MODEL",
              "claim_extraction_method": "STRUCTURED_OUTPUT"} for r in b]
        with self.assertRaisesRegex(ValueError, "Unexpected method"):
            evaluate(b, p, "measured")

    def test_measured_fixture_in_memory(self):
        b, p = self.sample()
        b = [{**r, "answer_origin": "REAL_LLM", "llm_model": "TEST_FIXTURE_MODEL",
              "claim_extraction_method": "STRUCTURED_OUTPUT"} for r in b]
        for r in p:
            r["method"] = r["method"].removeprefix("demo_")
            r["prediction_origin"] = "MEASURED"
        summary, _, _, _ = evaluate(b, p, "measured")
        self.assertEqual(len([r for r in summary if r["domain"] == "ALL" and
                              r["split"] == "test"]), 3)
        # This is an in-memory API/unit-test fixture, not actual measured evidence.

    def test_prepare_llm_answers_relabels(self):
        b, _ = self.sample()
        answer_rows = [{"case_id": r["case_id"], "raw_answer": "a model-generated claim",
                        "candidate_claim": ("NOT_ELIGIBLE" if r["domain"] == "FMLA" else "VIOLATION"),
                        "extraction_method": "STRUCTURED_OUTPUT", "model_id": "TEST_FIXTURE_MODEL"} for r in b]
        real, excluded = build_real_benchmark(b, answer_rows)
        self.assertEqual(len(real), len(b))
        self.assertEqual(excluded, [])
        self.assertTrue(all(r["answer_origin"] == "REAL_LLM" for r in real))
        validate_benchmark(real, "measured")

    def test_prepare_llm_abstention_tracking(self):
        b, _ = self.sample()
        answers = [{"case_id": r["case_id"], "raw_answer": "I cannot tell from the available facts",
                    "candidate_claim": "ABSTAIN" if i == 0 else
                    ("ELIGIBLE" if r["domain"] == "FMLA" else "COMPLIANT"),
                    "extraction_method": "AUTOMATED_EXTRACTION", "model_id": "TEST_FIXTURE_MODEL"}
                   for i, r in enumerate(b)]
        with self.assertRaisesRegex(ValueError, "no checkable policy claim"):
            build_real_benchmark(b, answers)
        real, excluded = build_real_benchmark(b, answers, exclude_abstentions=True)
        self.assertEqual((len(real), len(excluded)), (len(b) - 1, 1))
        self.assertNotIn(excluded[0]["case_id"], {r["case_id"] for r in real})

    def test_prepare_llm_missing_rows_rejected(self):
        b, _ = self.sample()
        answers = [{"case_id": r["case_id"], "raw_answer": "Yes",
                    "candidate_claim": "ELIGIBLE" if r["domain"] == "FMLA" else "COMPLIANT",
                    "extraction_method": "STRUCTURED_OUTPUT", "model_id": "TEST_FIXTURE_MODEL"} for r in b[:-1]]
        with self.assertRaisesRegex(ValueError, "Missing 1 LLM responses"):
            build_real_benchmark(b, answers)


if __name__ == "__main__":
    unittest.main()
