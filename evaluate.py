"""Final-ready evaluation: validate provenance/claims, score both domains, export plots.

No real experiment happens in this file. It evaluates predictions produced elsewhere.
Each (case_id, method) is required, and method failures are NOT policy abstentions.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from generate_benchmark import (FIELDS, POLICY_IDS, SOURCE_FMLA, SOURCE_HONOR,
                                VERDICTS, allowed_claims, claim_verdict, policy_truth,
                                render_question)

PREDICTION_FIELDS = ("case_id", "method", "verdict", "prediction_origin", "status")
STATUSES = ("OK", "TIMEOUT", "ERROR", "SOLVER_UNKNOWN")
METRIC_FIELDS = [
    "method", "domain", "split", "scenario_type", "n_cases", "n_gold_decidable", "n_gold_unknown",
    "n_system_failures", "system_failure_rate", "n_abstain", "abstention_rate",
    "coverage_on_decidable", "three_way_accuracy", "selective_accuracy",
    "precision_invalid_on_covered", "recall_invalid_on_covered", "f1_invalid_on_covered",
    "false_positive_rate_on_covered", "false_negative_rate_on_covered",
    "recall_invalid_including_abstain_and_failures", "unknown_case_accuracy",
    "TP", "FP", "TN", "FN",
]


def load_csv(path, required):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)):
            raise ValueError(f"{path}: duplicate CSV column names")
        missing = set(required) - set(headers)
        if missing:
            raise ValueError(f"{path}: missing columns {sorted(missing)}")
        rows = list(reader)
    if not rows or any(None in row or None in row.values() for row in rows):
        raise ValueError(f"{path}: empty or malformed CSV")
    return rows


def write_csv(path, rows, fields):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def safe_ratio(num, den):
    return round(num / den, 5) if den else ""


def validate_benchmark(benchmark, mode):
    cases = {}
    for row in benchmark:
        cid, domain = row["case_id"].strip(), row["domain"].strip()
        if not cid or cid in cases or domain not in POLICY_IDS or not cid.startswith(domain + "-"):
            raise ValueError(f"Bad/duplicate case ID or domain: {cid!r}/{domain!r}")
        if domain == "FMLA" and row["scenario_type"] != "eligibility":
            raise ValueError(f"{cid}: invalid FMLA scenario_type")
        source = SOURCE_FMLA if domain == "FMLA" else SOURCE_HONOR
        if (row["policy_id"] != POLICY_IDS[domain] or row["policy_source_url"] != source or
                row["split"] not in ("dev", "test")):
            raise ValueError(f"{cid}: policy version / source / split invalid")
        if row["answer_origin"] not in ("REAL_LLM", "TEMPLATE_SYNTHETIC_NOT_LLM"):
            raise ValueError(f"{cid}: unknown answer provenance")
        if mode == "measured" and row["answer_origin"] != "REAL_LLM":
            raise ValueError(f"{cid}: measured study requires REAL_LLM answers, not templates")
        if mode == "controlled" and row["answer_origin"] != "TEMPLATE_SYNTHETIC_NOT_LLM":
            raise ValueError(f"{cid}: controlled study requires synthetic template answers")
        if mode == "measured" and (not row["llm_model"].strip() or row["claim_extraction_method"]
                not in ("STRUCTURED_OUTPUT", "AUTOMATED_EXTRACTION", "HUMAN_REVIEWED")):
            raise ValueError(f"{cid}: REAL_LLM provenance must identify model and extraction method")
        try:
            facts = json.loads(row["facts_json"])
            if not isinstance(facts, dict):
                raise ValueError("facts must be a JSON object")
            gold = policy_truth(domain, facts, row["scenario_type"])
            if row["candidate_claim"] not in allowed_claims(domain):
                raise ValueError("candidate_claim has wrong domain labels")
            verdict = claim_verdict(gold, row["candidate_claim"])
        except (KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError(f"{cid}: invalid policy facts: {exc}") from exc
        if gold != row["gold_policy_verdict"] or verdict != row["gold_claim_verdict"]:
            raise ValueError(f"{cid}: ground truth does NOT match structured facts and claim")
        if row["question"].strip() != render_question(domain, row["scenario_type"], facts):
            raise ValueError(f"{cid}: question text is inconsistent with structured facts")
        if not row["question"].strip() or not row["candidate_answer"].strip():
            raise ValueError(f"{cid}: missing question or candidate answer")
        cases[cid] = row
    return cases


def validate_predictions(cases, predictions, mode):
    methods_required = ({"demo_z3", "demo_heuristic", "demo_llm_judge"} if mode == "demo" else
                        {"z3", "heuristic", "llm_judge"})
    required_origin = "SIMULATED_DEMO_ONLY" if mode == "demo" else "MEASURED"
    seen = set()
    grouped = defaultdict(list)
    for row in predictions:
        cid, method = row["case_id"].strip(), row["method"].strip()
        status, label, origin = row["status"].strip(), row["verdict"].strip(), row["prediction_origin"].strip()
        if cid not in cases:
            raise ValueError(f"Unknown case_id {cid}")
        if method not in methods_required:
            raise ValueError(f"Unexpected method {method!r}; expected {sorted(methods_required)}")
        if (cid, method) in seen:
            raise ValueError(f"Duplicate prediction for {cid}/{method}")
        if origin != required_origin:
            raise ValueError(f"{cid}/{method}: expected origin {required_origin}, got {origin!r}")
        if status not in STATUSES:
            raise ValueError(f"{cid}/{method}: invalid status {status!r}")
        if (status == "OK" and label not in VERDICTS) or (status != "OK" and label != ""):
            raise ValueError(f"{cid}/{method}: verdict must be 3-way label if OK, blank on system failures")
        seen.add((cid, method))
        grouped[method].append({**row, "case_id": cid, "method": method,
                                "gold_claim_verdict": cases[cid]["gold_claim_verdict"],
                                "domain": cases[cid]["domain"], "split": cases[cid]["split"],
                                "scenario_type": cases[cid]["scenario_type"]})
    for method in methods_required:
        missing = set(cases) - {x["case_id"] for x in grouped[method]}
        if missing:
            raise ValueError(f"{method}: {len(missing)} missing predictions (e.g., {sorted(missing)[:4]})")
    return grouped


def calculate(rows):
    known = [r for r in rows if r["gold_claim_verdict"] != "INDETERMINATE"]
    covered = [r for r in known if r["status"] == "OK" and r["verdict"] != "INDETERMINATE"]
    unknown = [r for r in rows if r["gold_claim_verdict"] == "INDETERMINATE"]
    tp = sum(r["gold_claim_verdict"] == "INVALID" and r["verdict"] == "INVALID" for r in covered)
    fp = sum(r["gold_claim_verdict"] == "VALID" and r["verdict"] == "INVALID" for r in covered)
    tn = sum(r["gold_claim_verdict"] == "VALID" and r["verdict"] == "VALID" for r in covered)
    fn = sum(r["gold_claim_verdict"] == "INVALID" and r["verdict"] == "VALID" for r in covered)
    fail = sum(r["status"] != "OK" for r in rows)
    abstain = sum(r["status"] == "OK" and r["verdict"] == "INDETERMINATE" for r in rows)
    all_invalid = sum(r["gold_claim_verdict"] == "INVALID" for r in known)
    caught_invalid = sum(r["gold_claim_verdict"] == "INVALID" and
                         r["status"] == "OK" and r["verdict"] == "INVALID" for r in known)
    return {
        "n_cases": len(rows), "n_gold_decidable": len(known), "n_gold_unknown": len(unknown),
        "n_system_failures": fail, "system_failure_rate": safe_ratio(fail, len(rows)),
        "n_abstain": abstain, "abstention_rate": safe_ratio(abstain, len(rows)),
        "coverage_on_decidable": safe_ratio(len(covered), len(known)),
        "three_way_accuracy": safe_ratio(sum(r["status"] == "OK" and
                            r["verdict"] == r["gold_claim_verdict"] for r in rows), len(rows)),
        "selective_accuracy": safe_ratio(tp + tn, len(covered)),
        "precision_invalid_on_covered": safe_ratio(tp, tp + fp),
        "recall_invalid_on_covered": safe_ratio(tp, tp + fn),
        "f1_invalid_on_covered": safe_ratio(2 * tp, 2 * tp + fp + fn),
        "false_positive_rate_on_covered": safe_ratio(fp, fp + tn),
        "false_negative_rate_on_covered": safe_ratio(fn, fn + tp),
        "recall_invalid_including_abstain_and_failures": safe_ratio(caught_invalid, all_invalid),
        "unknown_case_accuracy": safe_ratio(sum(r["status"] == "OK" and
                    r["verdict"] == "INDETERMINATE" for r in unknown), len(unknown)),
        "TP": tp, "FP": fp, "TN": tn, "FN": fn,
    }


def evaluate(benchmark, predictions, mode="demo"):
    cases = validate_benchmark(benchmark, mode)
    grouped = validate_predictions(cases, predictions, mode)
    all_by_case = defaultdict(dict)
    summary = []
    confusion = []
    for method, rows in sorted(grouped.items()):
        for row in rows:
            all_by_case[row["case_id"]][method] = row
        scopes = [("ALL", "ALL", "ALL", rows)]
        for domain in ("FMLA", "HONOR_CODE"):
            ds = [r for r in rows if r["domain"] == domain]
            if ds:
                scopes.append((domain, "ALL", "ALL", ds))
        for split in ("dev", "test"):
            s = [r for r in rows if r["split"] == split]
            if s:
                scopes.append(("ALL", split, "ALL", s))
        for domain in ("FMLA", "HONOR_CODE"):
            for split in ("dev", "test"):
                s = [r for r in rows if r["domain"] == domain and r["split"] == split]
                if s:
                    scopes.append((domain, split, "ALL", s))
        for kind in sorted({r["scenario_type"] for r in rows}):
            filtered = [r for r in rows if r["scenario_type"] == kind]
            scopes.append((filtered[0]["domain"], "ALL", kind, filtered))
        for domain, split, scenario_type, scope_rows in scopes:
            summary.append({"method": method, "domain": domain, "split": split,
                            "scenario_type": scenario_type, **calculate(scope_rows)})
            counter = Counter((r["gold_claim_verdict"],
                               r["verdict"] if r["status"] == "OK" else "SYSTEM_FAILURE")
                              for r in scope_rows)
            for actual in VERDICTS:
                for predicted in (*VERDICTS, "SYSTEM_FAILURE"):
                    confusion.append({"method": method, "domain": domain, "split": split,
                                      "scenario_type": scenario_type, "actual": actual, "predicted": predicted,
                                      "count": counter[actual, predicted]})
    detail, disagreements = [], []
    for cid, c in cases.items():
        preds = all_by_case[cid]
        claims = [r["verdict"] if r["status"] == "OK" else r["status"]
                  for r in preds.values()]
        item = {"case_id": cid, "domain": c["domain"], "split": c["split"],
                "scenario_type": c["scenario_type"], "gold_claim_verdict": c["gold_claim_verdict"],
                "candidate_claim": c["candidate_claim"], "llm_model": c["llm_model"],
                "claim_extraction_method": c["claim_extraction_method"], "question": c["question"],
                "candidate_answer": c["candidate_answer"], "facts_json": c["facts_json"]}
        for method in sorted(grouped):
            p = preds[method]
            item[f"{method}_prediction"] = p["verdict"] if p["status"] == "OK" else "SYSTEM_FAILURE"
            item[f"{method}_status"] = p["status"]
            item[f"{method}_reason"] = p.get("reason", "")
        item["n_distinct_predictions"] = len(set(claims))
        detail.append(item)
        if len(set(claims)) > 1:
            disagreements.append(item)
    return summary, confusion, detail, disagreements


def draw_charts(out, summary, confusion, mode):
    try:
        import math
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib unavailable; reports remain available as CSV")
        return
    # Test split is the primary held-out evaluation (also export per-domain rows).
    for domain in ("ALL", "FMLA", "HONOR_CODE"):
        subset = [r for r in summary if r["domain"] == domain and r["split"] == "test"
                  and r["scenario_type"] == "ALL"]
        if not subset:
            continue
        measures = [("three_way_accuracy", "3-way accuracy"),
                    ("recall_invalid_including_abstain_and_failures", "Invalid detection (all)"),
                    ("coverage_on_decidable", "Decidable coverage"),
                    ("false_positive_rate_on_covered", "FPR (covered only)"),
                    ("abstention_rate", "Policy indeterminacy rate")]
        fig, ax = plt.subplots(figsize=(10, 4.5))
        xs = list(range(len(subset)))
        for i, (field, label) in enumerate(measures):
            ax.bar([j + (i - 2) * 0.15 for j in xs],
                   [float(r[field]) if r[field] != "" else math.nan for r in subset],
                   width=0.14, label=label)
        ax.set_xticks(xs, [r["method"] for r in subset])
        ax.set_ylim(0, 1)
        ax.set_ylabel("Rate (0–1)")
        experiment_label = {"demo": "SYNTHETIC DEMO",
                            "controlled": "CONTROLLED CLAIMS / REAL CHECKERS",
                            "measured": "REAL LLM ANSWERS / REAL CHECKERS"}[mode]
        ax.set_title(f"{domain} • held-out test split • {experiment_label}")
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=3, fontsize=8)
        fig.tight_layout()
        fig.savefig(out / f"{mode}_{domain.lower()}_comparison.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
    for method in sorted({r["method"] for r in summary}):
        for domain in ("FMLA", "HONOR_CODE"):
            matrix_rows = [r for r in confusion if r["method"] == method and r["domain"] == domain
                           and r["split"] == "test" and r["scenario_type"] == "ALL"]
            if not matrix_rows:
                continue
            axes = list(VERDICTS) + ["SYSTEM_FAILURE"]
            counts = {(r["actual"], r["predicted"]): int(r["count"]) for r in matrix_rows}
            z = [[counts.get((a, p), 0) for p in axes] for a in VERDICTS]
            fig, ax = plt.subplots(figsize=(7.5, 4.5))
            ax.imshow(z, cmap="Blues")
            ax.set_xticks(range(4), axes, rotation=25, ha="right")
            ax.set_yticks(range(3), VERDICTS)
            ax.set_xlabel("Predicted")
            ax.set_ylabel("Gold")
            ax.set_title(f"{method} / {domain} / test split • {mode.upper()}")
            for i in range(3):
                for j in range(4):
                    ax.text(j, i, z[i][j], ha="center", va="center")
            fig.tight_layout()
            fig.savefig(out / f"{mode}_{method}_{domain.lower()}_confusion.png", dpi=150)
            plt.close(fig)


def run(args):
    benchmark = load_csv(args.benchmark, FIELDS)
    predictions = load_csv(args.predictions, PREDICTION_FIELDS)
    summary, confusion, detail, disagreements = evaluate(benchmark, predictions, args.mode)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    prefix = args.mode + "_"
    write_csv(out / f"{prefix}summary.csv", summary, METRIC_FIELDS)
    write_csv(out / f"{prefix}confusion.csv", confusion,
              ["method", "domain", "split", "scenario_type", "actual", "predicted", "count"])
    write_csv(out / f"{prefix}case_analysis.csv", detail, list(detail[0]))
    write_csv(out / f"{prefix}disagreements.csv", disagreements, list(detail[0]))
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    metadata = {"mode": args.mode, "benchmark_file": str(args.benchmark),
                "benchmark_sha256": sha(args.benchmark), "prediction_file": str(args.predictions),
                "prediction_sha256": sha(args.predictions), "n_cases": len(benchmark),
                "methods": sorted({p["method"] for p in predictions}),
                "label_meaning": "INVALID is the positive class; 3-way accuracy includes system failures as wrong",
                "important": ({"demo": "SYNTHETIC DEMO predictions: no real methods executed",
                               "controlled": "Actual checker results on TEMPLATE claims; NOT real LLM output",
                               "measured": "Actual checker results on REAL LLM answers; verify original logs"}[args.mode])}
    (out / f"{prefix}manifest.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    draw_charts(out, summary, confusion, args.mode)
    print(f"Mode: {args.mode} | {len(benchmark)} cases | {len(disagreements)} disagreements")
    for row in summary:
        if row["domain"] == "ALL" and row["split"] == "test" and row["scenario_type"] == "ALL":
            print(f"{row['method']:<18} test accuracy={row['three_way_accuracy']} "
                  f"coverage={row['coverage_on_decidable']} "
                  f"invalid detection={row['recall_invalid_including_abstain_and_failures']}")
    print(f"Saved CSV tables, provenance manifest, and plots in {out}")
    if args.mode == "demo":
        print("WARNING: these are SIMULATED demo results, NOT final experimental findings.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", default="benchmark.csv")
    parser.add_argument("--predictions", default="demo_predictions.csv")
    parser.add_argument("--mode", choices=["demo", "controlled", "measured"], default="demo")
    parser.add_argument("--out", default="results")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
