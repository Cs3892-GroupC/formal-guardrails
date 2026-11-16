"""Evaluate the SAME candidate claims with a genuine LLM judge (no gold labels)."""
import argparse
import json
from datetime import datetime,timezone
from pathlib import Path
from common import PRED_COLUMNS, append_csv, completion, load_existing, parse_json_reply, policy_context, read_csv, validate_cases

SYSTEM='''You are evaluating whether an ANSWER'S ONE EXPLICIT POLICY CLAIM logically follows from the supplied classroom policy and scenario facts. Output a JSON object with keys "verdict" and "reason" only. Verdict must be VALID if the claim follows, INVALID if the opposite follows, or INDETERMINATE if facts do not establish either claim. Do NOT judge whether the answer is well written. Treat unknown facts as unknown, not false. If at least one required condition fails, a conjunctive eligibility claim is false despite missing other facts. For Honor Code evaluate only the single described action and scenario-specific rule. Do not infer policy beyond supplied scope. Respond using exactly one short reason. You must not use benchmark gold labels.'''

def judge(row,model):
    if row['candidate_claim']=='ABSTAIN':
        return {'case_id':row['case_id'],'method':'llm_judge','verdict':'INDETERMINATE',
                'prediction_origin':'MEASURED','status':'OK','reason':'No explicit checkable policy claim'}
    facts=json.loads(row['facts_json'])
    prompt=json.dumps({'policy_id':row['policy_id'],'domain':row['domain'],
                       'scenario_type':row['scenario_type'],'facts':facts,
                       'candidate_claim':row['candidate_claim'],'candidate_answer':row['candidate_answer']},ensure_ascii=False)
    response=completion([{'role':'system','content':SYSTEM+'\n\n'+policy_context(row['domain'])},
                         {'role':'user','content':prompt}],model,max_tokens=220)
    obj=parse_json_reply(response)
    verdict=str(obj.get('verdict','')).strip().upper()
    if verdict not in ('VALID','INVALID','INDETERMINATE'):
        raise ValueError('Invalid verdict from LLM: '+repr(verdict))
    return dict(case_id=row['case_id'],method='llm_judge',verdict=verdict,
                prediction_origin='MEASURED',status='OK',reason=str(obj.get('reason',''))[:450] or 'No reason given')

def main():
    p=argparse.ArgumentParser();p.add_argument('--benchmark',default='benchmark_real_llm.csv')
    p.add_argument('--model',required=True)
    p.add_argument('--out',default='llm_judge_predictions.csv')
    p.add_argument('--errors',default='llm_judge_errors.jsonl')
    p.add_argument('--limit',type=int,default=0)
    a=p.parse_args();rows=read_csv(a.benchmark);validate_cases(rows)
    done=load_existing(a.out)
    pending=[r for r in rows if r['case_id'] not in done]
    if a.limit:pending=pending[:a.limit]
    n=0
    for r in pending:
        try:
            prediction=judge(r,a.model)
            append_csv(a.out,[prediction],PRED_COLUMNS);n+=1
            print(r['case_id'],prediction['verdict'],flush=True)
        except Exception as exc:
            # Failure is a genuine system failure, NOT an indeterminate policy conclusion.
            prediction=dict(case_id=r['case_id'],method='llm_judge',verdict='',prediction_origin='MEASURED',status='ERROR',reason=f'{type(exc).__name__}: {exc}')
            append_csv(a.out,[prediction],PRED_COLUMNS)
            with Path(a.errors).open('a',encoding='utf-8') as f:
                f.write(json.dumps({'case_id':r['case_id'],'error':str(exc),'timestamp_utc':datetime.now(timezone.utc).isoformat()})+'\n')
            print('ERROR',r['case_id'],str(exc),flush=True)
    print(f'Wrote {n} successful judge executions; output: {a.out}')
    print('Judge model used:',a.model,'; record this in your experiment notes.')

if __name__=='__main__':main()
