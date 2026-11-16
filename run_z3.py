"""Run independent Z3 checks and export evaluator-compatible predictions.

Examples (run from the repository root):
  python run_z3.py --benchmark benchmark.csv --out z3_controlled_predictions.csv
  python run_z3.py --benchmark benchmark_real_llm.csv --out z3_measured_predictions.csv

No benchmark gold labels are read by the checker. Every input case gets one row.
The companion *.run.json file records input/output hashes and Z3 version.
"""

import argparse
import csv
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from z3 import Z3Exception, get_version_string
from z3_checker import POLICY_IDS, check_claim

FIELDS = ("case_id", "method", "verdict", "prediction_origin", "status", "reason")
INPUT_FIELDS = ("case_id", "domain", "policy_id", "scenario_type", "facts_json", "candidate_claim")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_write_csv(path: Path, results: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", newline="", encoding="utf-8",
                                         dir=path.parent, prefix=".z3_", suffix=".csv",
                                         delete=False) as handle:
            temporary = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(results)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _atomic_write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                         prefix=".z3_", suffix=".json", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def run(input_path: str, output_path: str, timeout_ms: int = 5000) -> dict:
    """Return counts after recording exactly one actual Z3 result per input case.

    If an individual row contains malformed policy input, emit status=ERROR for
    that row rather than quietly dropping it or aborting all subsequent rows.
    """
    if type(timeout_ms) is not int or timeout_ms <= 0:
        raise ValueError("timeout_ms must be a positive integer")
    source, output = Path(input_path), Path(output_path)
    if source.resolve() == output.resolve():
        raise ValueError("The output path cannot overwrite the input benchmark")
    evidence_path = output.with_suffix(output.suffix + ".run.json")
    if evidence_path.resolve() == source.resolve():
        raise ValueError("The execution log cannot overwrite the input benchmark")

    with source.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("Missing or duplicate input CSV headers")
        missing = set(INPUT_FIELDS) - set(reader.fieldnames)
        if missing:
            raise ValueError(f"Benchmark is missing columns: {sorted(missing)}")
        cases = list(reader)
    if not cases:
        raise ValueError("No benchmark cases found")

    seen, results, counts = set(), [], {}
    for row in cases:
        case_id = (row.get("case_id") or "").strip()
        if not case_id or case_id in seen:
            raise ValueError(f"Missing or duplicate case_id: {case_id!r}")
        seen.add(case_id)
        try:
            facts = json.loads(row["facts_json"])
            result = check_claim(
                domain=row["domain"], policy_id=row["policy_id"],
                scenario_type=row["scenario_type"], facts=facts,
                candidate_claim=row["candidate_claim"], timeout_ms=timeout_ms,
            )
            verdict, status, reason = result.verdict, result.status, result.reason
        except (ValueError, TypeError, KeyError, json.JSONDecodeError, Z3Exception) as exc:
            verdict, status, reason = "", "ERROR", f"{type(exc).__name__}: {exc}"
        results.append({
            "case_id": case_id, "method": "z3", "verdict": verdict,
            "prediction_origin": "MEASURED", "status": status, "reason": reason,
        })
        label = verdict if status == "OK" else status
        counts[label] = counts.get(label, 0) + 1

    _atomic_write_csv(output, results)
    # Execution provenance is separate from the six-column evaluator input.
    _atomic_write_json(evidence_path, {
        "completed_utc": datetime.now(timezone.utc).isoformat(),
        "checker": "z3_checker.py",
        "solver": "z3-solver",
        "z3_version": get_version_string(),
        "policy_ids": POLICY_IDS,
        "timeout_ms": timeout_ms,
        "input_path": str(source), "input_sha256": _sha256(source),
        "prediction_path": str(output), "prediction_sha256": _sha256(output),
        "checker_source_sha256": _sha256(Path(__file__).with_name("z3_checker.py")),
        "total_cases": len(cases), "counts": counts,
        "note": "MEASURED means this script executed Z3 checks; never combine with simulated demo predictions.",
    })
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Formal Guardrails Z3 prediction runner")
    parser.add_argument("--benchmark", default="benchmark.csv")
    parser.add_argument("--out", default="z3_predictions.csv")
    parser.add_argument("--timeout-ms", type=int, default=5000)
    args = parser.parse_args()
    if args.timeout_ms <= 0:
        parser.error("--timeout-ms must be positive")
    counts = run(args.benchmark, args.out, args.timeout_ms)
    print(f"Wrote {sum(counts.values())} Z3 predictions to {args.out}")
    print("Results:", dict(sorted(counts.items())))
    print(f"Execution record: {args.out}.run.json")
    print("Combine with actual heuristic and llm_judge predictions for evaluate.py")


if __name__ == "__main__":
    main()
