"""Synthetic fixture predictions for testing pipeline only. NEVER research results."""
import argparse
import csv
import random
from pathlib import Path

LABELS = ("VALID", "INVALID", "INDETERMINATE")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", default="benchmark.csv")
    parser.add_argument("--out", default="demo_predictions.csv")
    args = parser.parse_args()
    with open(args.benchmark, newline="", encoding="utf-8-sig") as f:
        cases = list(csv.DictReader(f))
    if not cases:
        raise ValueError("Benchmark is empty")
    rng = random.Random(2026)
    rows = []
    for case in cases:
        for method, chance_correct in (("demo_z3", 0.85), ("demo_heuristic", 0.60),
                                       ("demo_llm_judge", 0.75)):
            gold = case["gold_claim_verdict"]
            verdict = gold if rng.random() < chance_correct else rng.choice([x for x in LABELS if x != gold])
            rows.append({"case_id": case["case_id"], "method": method, "verdict": verdict,
                         "prediction_origin": "SIMULATED_DEMO_ONLY", "status": "OK",
                         "reason": "SYNTHETIC FIXTURE - NOT A REAL METHOD OUTPUT"})
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Generated {len(rows)} SIMULATED predictions -> {path}")
    print("Do not use Demo metrics as evidence of Z3, heuristic, or LLM judge performance.")


if __name__ == "__main__":
    main()
