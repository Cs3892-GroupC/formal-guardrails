"""Replace synthetic template answers with genuine LLM outputs and recompute gold labels.

Input from Yumiko: one row per case_id with the raw answer and an extracted,
explicit policy verdict. This tool does NOT generate, classify, or invent LLM answers.
"""
import argparse
import csv
from collections import Counter
from evaluate import validate_benchmark

from generate_benchmark import FIELDS, allowed_claims, claim_verdict, write_csv


def load_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"{path} is empty")
    return rows


def build_real_benchmark(template_rows, llm_rows, exclude_abstentions=False):
    validate_benchmark(template_rows, "demo")
    base = {r["case_id"]: r for r in template_rows}
    if len(base) != len(template_rows):
        raise ValueError("Duplicate case_id in template benchmark")
    answers = {}
    exclusions = []
    for r in llm_rows:
        cid = (r.get("case_id") or "").strip()
        if cid not in base or cid in answers:
            raise ValueError(f"Unrecognized or duplicate LLM case_id: {cid}")
        raw = (r.get("raw_answer") or "").strip()
        claim = (r.get("candidate_claim") or "").strip()
        method = (r.get("extraction_method") or "").strip()
        model_id = (r.get("model_id") or "").strip()
        if not model_id:
            raise ValueError(f"{cid}: missing model_id; record actual LLM model used")
        if not raw:
            raise ValueError(f"{cid}: raw_answer is required, even for an abstention")
        if claim != "ABSTAIN" and claim not in allowed_claims(base[cid]["domain"]):
            raise ValueError(f"{cid}: structured claim invalid or absent; use ABSTAIN explicitly")
        if method not in ("STRUCTURED_OUTPUT", "AUTOMATED_EXTRACTION", "HUMAN_REVIEWED"):
            raise ValueError(f"{cid}: extraction_method must describe how the claim was obtained")
        if claim == "ABSTAIN":
            if not exclude_abstentions:
                raise ValueError(f"{cid}: LLM supplied no checkable policy claim; run with "
                                 "--no-claim-policy exclude to track and exclude these cases")
            exclusions.append({"case_id": cid, "domain": base[cid]["domain"],
                               "split": base[cid]["split"], "raw_answer": raw,
                               "model_id": model_id, "extraction_method": method,
                               "reason": "REAL_LLM_ABSTAINED_NO_CHECKABLE_CLAIM"})
        answers[cid] = (raw, claim, method, model_id)
    if set(answers) != set(base):
        raise ValueError(f"Missing {len(set(base) - set(answers))} LLM responses: "
                         f"{sorted(set(base)-set(answers))[:5]}")
    output = []
    for cid, row in base.items():
        raw, claim, method, model_id = answers[cid]
        if claim == "ABSTAIN":
            continue
        output.append({**row, "candidate_claim": claim, "candidate_answer": raw,
                       "answer_origin": "REAL_LLM", "llm_model": model_id,
                       "claim_extraction_method": method, "gold_claim_verdict":
                       claim_verdict(row["gold_policy_verdict"], claim)})
    if not output:
        raise ValueError("No checkable real LLM claims in the supplied response file")
    return output, exclusions



def claim_coverage_rows(original, retained, exclusions):
    """Report LLM answer coverage with denominator = all original scenarios.

    Report each domain and split, including gold-unknown situations. The coverage
    report describes the LLM's claim rate, NOT checker abstention behavior.
    """
    scopes = [("ALL", "ALL")]
    scopes += [(d, "ALL") for d in ("FMLA", "HONOR_CODE")]
    scopes += [("ALL", s) for s in ("dev", "test")]
    scopes += [(d, s) for d in ("FMLA", "HONOR_CODE") for s in ("dev", "test")]
    excluded_ids = {r["case_id"] for r in exclusions}
    retained_ids = {r["case_id"] for r in retained}
    out = []
    for domain, split in scopes:
        group = [r for r in original if (domain == "ALL" or r["domain"] == domain)
                 and (split == "ALL" or r["split"] == split)]
        if not group:
            continue
        total = len(group)
        n_abstain = sum(r["case_id"] in excluded_ids for r in group)
        n_retained = sum(r["case_id"] in retained_ids for r in group)
        n_gold_unknown = sum(r["gold_policy_verdict"] == "INDETERMINATE" for r in group)
        n_unknown_abstain = sum(r["gold_policy_verdict"] == "INDETERMINATE"
                                and r["case_id"] in excluded_ids for r in group)
        assert n_abstain + n_retained == total
        out.append({"domain": domain, "split": split, "n_original": total,
                    "n_retained_claims": n_retained, "n_llm_abstain": n_abstain,
                    "claim_coverage": round(n_retained / total, 5),
                    "llm_abstention_rate": round(n_abstain / total, 5),
                    "n_gold_unknown": n_gold_unknown,
                    "n_unknown_llm_abstain": n_unknown_abstain})
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", default="benchmark.csv")
    parser.add_argument("--llm-answers", required=True)
    parser.add_argument("--out", default="benchmark_real_llm.csv")
    parser.add_argument("--no-claim-policy", choices=["error", "exclude"], default="error")
    parser.add_argument("--excluded-out", default="excluded_llm_answers.csv")
    parser.add_argument("--coverage-out", default="llm_claim_coverage.csv")
    args = parser.parse_args()
    original = load_rows(args.benchmark)
    output, exclusions = build_real_benchmark(original,
                        load_rows(args.llm_answers), args.no_claim_policy == "exclude")
    write_csv(args.out, output, FIELDS)
    coverage_rows = claim_coverage_rows(original, output, exclusions)
    write_csv(args.coverage_out, coverage_rows, list(coverage_rows[0]))
    print(f"Saved LLM claim coverage summary to {args.coverage_out}")
    if exclusions:
        write_csv(args.excluded_out, exclusions, list(exclusions[0]))
        print(f"WARNING: excluded {len(exclusions)} LLM-abstention cases from claim-verification study; "
              f"recorded in {args.excluded_out}")
    print(f"Wrote {len(output)} REAL LLM answer rows to {args.out}")
    print("Gold labels recomputed from policy facts + extracted claims.")
    print("Extraction correctness is an empirical limitation: audit a sample of structured claims.")
    print("Gold label counts:", dict(Counter(r["gold_claim_verdict"] for r in output)))


if __name__ == "__main__":
    main()
