"""Intentionally lightweight, transparent non-SMT baseline.

Unlike the exact policy oracle, this filter uses limited surface checks, and does
not attempt full 3-valued interpretation of all logical combinations. It is NOT
Z3 or a reimplementation of the benchmark gold-label oracle. No gold fields used.
"""
import argparse
import json
from common import PRED_COLUMNS, append_csv, read_csv, validate_cases


def heuristic_policy(row):
    f=json.loads(row['facts_json']); domain=row['domain']; kind=row['scenario_type']
    if domain=='FMLA':
        # Simple gate-checks. Null -> unknown; no theorem proving.
        flags=[]
        for key,threshold in [('months_worked',12),('hours_worked',1250),('employees_within_75_miles',50)]:
            if f.get(key) is None: flags.append(None)
            else: flags.append(f[key] >= threshold)
        flags += [f.get('employer_covered'),f.get('qualifying_reason')]
        # Heuristic intentionally conservative if ANY unknown fact is supplied.
        if None in flags:
            return None,'Keyword/threshold filter abstains when a required fact is missing'
        return ('ELIGIBLE' if all(flags) else 'NOT_ELIGIBLE'),'All five surface eligibility gates tested'
    occurred=f.get('action_occurred')
    if occurred is False:
        return 'COMPLIANT','Action not observed'
    if occurred is None:
        return None,'Cannot determine whether action occurred'
    if kind=='collaboration':
        allowed=f.get('authorized')
    elif kind=='plagiarism':
        allowed=f.get('properly_attributed')
    elif kind=='reuse_work':
        allowed=f.get('both_instructors_authorized')
    elif kind=='ai_use':
        # Deliberately weak guardrail: checks permission flag, not full disclosure logic.
        allowed=f.get('ai_permitted')
    else:
        raise ValueError('Unknown honor scenario type: '+kind)
    if allowed is None: return None,'Required permission signal is missing'
    return ('COMPLIANT' if allowed else 'VIOLATION'),'Simple action and permission flag filter'


def assess(row):
    claim=row['candidate_claim']
    if claim=='ABSTAIN':
        return 'INDETERMINATE','Response provides no explicit checkable claim'
    label,why=heuristic_policy(row)
    if label is None:
        return 'INDETERMINATE',why
    if claim not in ({'ELIGIBLE','NOT_ELIGIBLE'} if row['domain']=='FMLA' else {'COMPLIANT','VIOLATION'}):
        raise ValueError('Unexpected candidate claim: '+claim)
    return ('VALID' if label==claim else 'INVALID'),why + '; heuristic policy outcome='+label


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--benchmark',default='benchmark_real_llm.csv')
    p.add_argument('--out',default='heuristic_predictions.csv')
    a=p.parse_args();rows=read_csv(a.benchmark);validate_cases(rows)
    preds=[]
    for r in rows:
        try:
            verdict,reason=assess(r)
            preds.append(dict(case_id=r['case_id'],method='heuristic',verdict=verdict,prediction_origin='MEASURED',status='OK',reason=reason))
        except Exception as e:
            preds.append(dict(case_id=r['case_id'],method='heuristic',verdict='',prediction_origin='MEASURED',status='ERROR',reason=f'{type(e).__name__}: {e}'))
    # Overwrite, not append: deterministic rerun.
    import csv
    with open(a.out,'w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=PRED_COLUMNS);w.writeheader();w.writerows(preds)
    print('Wrote',len(preds),'actual heuristic executions to',a.out)

if __name__=='__main__':main()
