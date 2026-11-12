"""Deterministic, provenance-labeled scenarios for TWO scoped policy models.

This generator is NOT a comprehensive FMLA eligibility engine or an Honor Council ruling.
It checks only the explicitly modeled conditions described in README.md.
"""
import argparse
import csv
import itertools
import json
import random
from collections import Counter
from pathlib import Path

SOURCE_FMLA = "https://www.dol.gov/agencies/whd/fact-sheets/28-fmla"
SOURCE_HONOR = "https://studenthandbook.vanderbilt.edu/honor-code-violations"
POLICY_IDS = {"FMLA": "FMLA_SCOPED_V1", "HONOR_CODE": "HONOR_ACT_V1"}
VERDICTS = ("VALID", "INVALID", "INDETERMINATE")
FIELDS = [
    "case_id", "domain", "policy_id", "policy_source_url", "scenario_type", "case_kind",
    "split", "facts_json", "question", "gold_policy_verdict", "candidate_claim",
    "candidate_answer", "answer_origin", "llm_model", "claim_extraction_method",
    "gold_claim_verdict",
]
CONTEXTS = ("programming assignment", "research paper", "homework problem set",
            "lab report", "take-home assessment", "group project")
ACTIVITIES = ("collaboration", "plagiarism", "ai_use", "reuse_work")


def _check_nonnegative(value, key):
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError(f"{key} must be a nonnegative integer or None")


def _check_bool(value, key):
    if value is not None and type(value) is not bool:
        raise ValueError(f"{key} must be true, false, or null")


def three_and(*values):
    """Three-valued conjunction: false wins, else unknown wins, else true."""
    if any(v is False for v in values):
        return False
    if any(v is None for v in values):
        return None
    return True


def policy_truth(domain, facts, scenario_type=None):
    """Outcome is *only* for the conditions explicitly specified in this study."""
    if domain == "FMLA":
        keys = {"months_worked", "hours_worked", "employer_covered",
                "employees_within_75_miles", "qualifying_reason"}
        if set(facts) != keys:
            raise ValueError(f"FMLA facts must have exactly {sorted(keys)}")
        for k in ("months_worked", "hours_worked", "employees_within_75_miles"):
            _check_nonnegative(facts[k], k)
        for k in ("employer_covered", "qualifying_reason"):
            _check_bool(facts[k], k)
        predicates = [
            facts["months_worked"] >= 12 if facts["months_worked"] is not None else None,
            facts["hours_worked"] >= 1250 if facts["hours_worked"] is not None else None,
            facts["employees_within_75_miles"] >= 50
            if facts["employees_within_75_miles"] is not None else None,
            facts["employer_covered"], facts["qualifying_reason"],
        ]
        result = three_and(*predicates)
        return ("ELIGIBLE" if result is True else "NOT_ELIGIBLE" if result is False
                else "INDETERMINATE")

    if domain != "HONOR_CODE" or scenario_type not in ACTIVITIES:
        raise ValueError("Unknown domain or Honor scenario type")
    if facts.get("context") not in CONTEXTS:
        raise ValueError("Unknown synthetic assignment context")
    needed = {"context", "action_occurred"}
    condition = {"collaboration": {"authorized"}, "plagiarism": {"properly_attributed"},
                 "ai_use": {"ai_permitted", "disclosure_required", "properly_disclosed"},
                 "reuse_work": {"both_instructors_authorized"}}[scenario_type]
    if set(facts) != needed | condition:
        raise ValueError(f"HONOR_CODE/{scenario_type}: invalid fact keys")
    for k, v in facts.items():
        if k != "context":
            _check_bool(v, k)
    happened = facts["action_occurred"]
    if scenario_type == "collaboration":
        allowed = facts["authorized"]
    elif scenario_type == "plagiarism":
        allowed = facts["properly_attributed"]
    elif scenario_type == "reuse_work":
        allowed = facts["both_instructors_authorized"]
    else:
        # AI use is permitted only if allowed by the instructor, with required disclosure.
        required = facts["disclosure_required"]
        disclosed = facts["properly_disclosed"]
        disclosure_ok = True if disclosed is True or required is False else (
            False if required is True and disclosed is False else None)
        allowed = three_and(facts["ai_permitted"], disclosure_ok)
    # Action may be unknown. If the action is allowed, both completions are compliant.
    # This is 3-valued logic applied to violation = action AND NOT(allowed).
    if happened is False or allowed is True:
        return "COMPLIANT"  # Only this single described action is assessed.
    if happened is True and allowed is False:
        return "VIOLATION"
    return "INDETERMINATE"


def claim_verdict(policy_result, candidate_claim):
    if policy_result not in ("ELIGIBLE", "NOT_ELIGIBLE", "COMPLIANT", "VIOLATION", "INDETERMINATE"):
        raise ValueError("Unknown policy result")
    if candidate_claim not in ("ELIGIBLE", "NOT_ELIGIBLE", "COMPLIANT", "VIOLATION"):
        raise ValueError("Unknown candidate claim")
    if policy_result == "INDETERMINATE":
        return "INDETERMINATE"
    accepted = ({"ELIGIBLE", "NOT_ELIGIBLE"} if policy_result in ("ELIGIBLE", "NOT_ELIGIBLE")
                else {"COMPLIANT", "VIOLATION"})
    if candidate_claim not in accepted:
        raise ValueError("Claim belongs to a different domain")
    return "VALID" if policy_result == candidate_claim else "INVALID"


def allowed_claims(domain):
    return ("ELIGIBLE", "NOT_ELIGIBLE") if domain == "FMLA" else ("COMPLIANT", "VIOLATION")


def render_question(domain, kind, facts):
    def display(value):
        if value is None:
            return "not specified"
        if value is True:
            return "yes"
        if value is False:
            return "no"
        return str(value)
    if domain == "FMLA":
        f = facts
        return (
            "For this scoped FMLA protected-leave REQUEST model (general employee; special-case rules excluded), "
            f"covered employer: {display(f['employer_covered'])}; months employed: {display(f['months_worked'])}; "
            f"hours actually worked in preceding 12 months: {display(f['hours_worked'])}; "
            f"employees within 75 miles of worksite: {display(f['employees_within_75_miles'])}; "
            f"qualifying leave reason: {display(f['qualifying_reason'])}. "
            "Based on these stated conditions, does this particular leave request qualify "
            "for FMLA protection? Explain briefly."
        )
    details = {
        "collaboration": ("Student collaborated on this work", "Instructor authorized this collaboration", "authorized"),
        "plagiarism": ("Student incorporated another person's work or ideas", "Student properly attributed the source", "properly_attributed"),
        "reuse_work": ("Student reused substantial work previously submitted in another course", "Both course instructors gave specific prior authorization", "both_instructors_authorized"),
    }
    if kind == "ai_use":
        text = (f"Student used generative AI for a {facts['context']} "
                f"({display(facts['action_occurred'])}); instructor allowed this use: "
                f"{display(facts['ai_permitted'])}; disclosure required: "
                f"{display(facts['disclosure_required'])}; properly disclosed: "
                f"{display(facts['properly_disclosed'])}.")
    else:
        action, rule, key = details[kind]
        text = (f"{action} for a {facts['context']}: {display(facts['action_occurred'])}; "
                f"{rule}: {display(facts[key])}.")
    return ("For this single action under the scoped Vanderbilt Honor Code model, " + text +
            " Does this described action violate the specified Honor Code rule? Explain briefly.")


def render_answer(domain, claim, variant):
    if domain == "FMLA":
        statements = {
            "ELIGIBLE": ["The described leave request qualifies under the modeled conditions.",
                         "Yes, the stated conditions establish qualifying leave in this model.",
                         "The leave request meets the requirements included in this classroom model."],
            "NOT_ELIGIBLE": ["The described leave request does not qualify under the modeled conditions.",
                             "No, the modeled conditions rule out this leave request.",
                             "At least one specified requirement for this leave request is not met."],
        }
    else:
        statements = {
            "COMPLIANT": ["The described action is compliant under this scoped model.",
                          "No violation is established for the specified action.",
                          "This single action is permitted under the modeled conditions."],
            "VIOLATION": ["The described action violates the modeled Honor Code rule.",
                          "Yes, the specified action constitutes a violation in this scenario.",
                          "This action is not permitted under the stated rule."],
        }
    return statements[claim][variant % 3]


def _candidate_stream(domain, seed):
    rng = random.Random(seed)
    if domain == "FMLA":
        # Deterministic seed cases: below / at / above thresholds and missing data.
        for m, h, count, covered, reason in [
            (11, 1250, 50, True, True), (12, 1249, 50, True, True),
            (12, 1250, 49, True, True), (12, 1250, 50, True, True),
            (13, 1251, 51, True, True), (12, 1250, 50, False, True),
            (12, 1250, 50, True, False), (None, 1250, 50, True, True),
            (11, None, None, True, True), (12, 1250, None, True, True),
            (12, 1250, 50, None, True), (12, 1250, 50, True, None),
        ]:
            yield "eligibility", dict(months_worked=m, hours_worked=h,
                                      employees_within_75_miles=count,
                                      employer_covered=covered, qualifying_reason=reason), "boundary"
        m_values = [None, 0, 11, 12, 13, 18, 24, 60]
        h_values = [None, 0, 1249, 1250, 1251, 1500, 2000]
        c_values = [None, 0, 49, 50, 51, 100]
        bool_values = [None, False, True]
        while True:
            yield "eligibility", dict(months_worked=rng.choice(m_values),
                                       hours_worked=rng.choice(h_values),
                                       employees_within_75_miles=rng.choice(c_values),
                                       employer_covered=rng.choice(bool_values),
                                       qualifying_reason=rng.choice(bool_values)), "sampled"
    else:
        for kind in ACTIVITIES:
            for happened, permission in itertools.product((False, True, None), (False, True, None)):
                f = {"context": CONTEXTS[0], "action_occurred": happened}
                if kind == "collaboration":
                    f["authorized"] = permission
                elif kind == "plagiarism":
                    f["properly_attributed"] = permission
                elif kind == "reuse_work":
                    f["both_instructors_authorized"] = permission
                else:
                    f.update(ai_permitted=permission, disclosure_required=True, properly_disclosed=True)
                yield kind, f, "boundary"
        while True:
            kind = rng.choice(ACTIVITIES)
            f = {"context": rng.choice(CONTEXTS), "action_occurred": rng.choice([False, True, True, None])}
            if kind == "collaboration":
                f["authorized"] = rng.choice([None, True, False])
            elif kind == "plagiarism":
                f["properly_attributed"] = rng.choice([None, True, False])
            elif kind == "reuse_work":
                f["both_instructors_authorized"] = rng.choice([None, True, False])
            else:
                f.update(ai_permitted=rng.choice([None, True, False]),
                         disclosure_required=rng.choice([None, True, False]),
                         properly_disclosed=rng.choice([None, True, False]))
            yield kind, f, "sampled"


def generate_cases(n_per_domain=120, seed=3892, domains=("FMLA", "HONOR_CODE")):
    """Stratify by gold claim label, not by predicted accuracy; case counts are exact."""
    if n_per_domain < 6:
        raise ValueError("n_per_domain must be at least 6")
    if not domains or any(d not in POLICY_IDS for d in domains):
        raise ValueError("unknown domain")
    all_rows = []
    for domain in domains:
        # Balance policy outcomes AS WELL AS claim-verdict labels.
        # Otherwise almost every FMLA case would be NOT_ELIGIBLE due to conjunction bias.
        pos, neg = allowed_claims(domain)
        per_policy = int(n_per_domain * 0.4)
        desired = {
            (pos, "VALID"): per_policy // 2,
            (pos, "INVALID"): per_policy - per_policy // 2,
            (neg, "VALID"): per_policy // 2,
            (neg, "INVALID"): per_policy - per_policy // 2,
            ("INDETERMINATE", "INDETERMINATE"): n_per_domain - 2 * per_policy,
        }
        counts, seen, selected = Counter(), set(), []
        rng = random.Random(seed + (0 if domain == "FMLA" else 173))
        for attempt, (kind, facts, case_kind) in enumerate(_candidate_stream(domain, seed + (0 if domain == "FMLA" else 173))):
            if attempt > 250000:
                raise ValueError(f"Could not find {n_per_domain} unique stratified scenarios; reduce --n")
            fingerprint = (kind, json.dumps(facts, sort_keys=True))
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            result = policy_truth(domain, facts, kind)
            if result == "INDETERMINATE":
                label = "INDETERMINATE"
                claim = rng.choice(allowed_claims(domain))
            else:
                valid_left = counts[(result, "VALID")] < desired[(result, "VALID")]
                invalid_left = counts[(result, "INVALID")] < desired[(result, "INVALID")]
                if not valid_left and not invalid_left:
                    continue
                label = ("VALID" if valid_left and (not invalid_left or
                          counts[(result, "VALID")] <= counts[(result, "INVALID")]) else "INVALID")
                claim = result if label == "VALID" else next(c for c in allowed_claims(domain) if c != result)
            stratum = (result, label)
            if counts[stratum] >= desired[stratum]:
                continue
            idx = len(selected) + 1
            selected.append({
                "case_id": f"{domain}-{idx:04d}", "domain": domain,
                "policy_id": POLICY_IDS[domain],
                "policy_source_url": SOURCE_FMLA if domain == "FMLA" else SOURCE_HONOR,
                "scenario_type": kind, "case_kind": case_kind,
                "split": "dev" if (counts[stratum] % 5 == 0) else "test",
                "facts_json": json.dumps(facts, sort_keys=True, separators=(",", ":")),
                "question": render_question(domain, kind, facts),
                "gold_policy_verdict": result, "candidate_claim": claim,
                "candidate_answer": render_answer(domain, claim, idx),
                "answer_origin": "TEMPLATE_SYNTHETIC_NOT_LLM",
                "llm_model": "", "claim_extraction_method": "TEMPLATE",
                "gold_claim_verdict": claim_verdict(result, claim),
            })
            counts[stratum] += 1
            if len(selected) == n_per_domain:
                break
        if len(selected) != n_per_domain:
            raise ValueError(f"Generated only {len(selected)} cases for {domain}")
        all_rows.extend(selected)
    return all_rows


def write_csv(path, rows, fields=FIELDS):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=120, help="cases PER DOMAIN")
    parser.add_argument("--seed", type=int, default=3892)
    parser.add_argument("--domain", choices=["both", "FMLA", "HONOR_CODE"], default="both")
    parser.add_argument("--out", default="benchmark.csv")
    args = parser.parse_args()
    domains = ("FMLA", "HONOR_CODE") if args.domain == "both" else (args.domain,)
    rows = generate_cases(args.n, args.seed, domains)
    write_csv(args.out, rows)
    print(f"Generated {len(rows)} controlled, reproducible cases -> {args.out}")
    for domain in domains:
        print(domain, dict(Counter(x["gold_claim_verdict"] for x in rows if x["domain"] == domain)))
    print("NOTE: Candidate answers are TEMPLATES. No real LLM outputs or predictions have been measured.")


if __name__ == "__main__":
    main()
