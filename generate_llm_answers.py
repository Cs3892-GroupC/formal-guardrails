"""Generate GENUINE LLM answers, with resumable CSV output and claim extraction.
Never use synthetic candidate answers or gold labels as generation inputs.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from common import INPUT_COLUMNS, append_csv, check_claim, completion, load_existing, policy_context, read_csv, validate_cases, parse_json_reply

SYSTEM = '''Answer the user's question using ONLY the supplied synthetic classroom policy. Give a brief direct answer with a reason. If relevant facts are unspecified and no conclusive conclusion follows, explain the uncertainty. Do not speculate about the actual legal or institutional outcome. Do not mention model gold labels.'''
EXTRACT = '''Extract the *explicit* central policy conclusion from the answer provided. Return ONLY JSON of the form {"candidate_claim":"..."}. For FMLA choose ELIGIBLE, NOT_ELIGIBLE or ABSTAIN; for HONOR_CODE choose COMPLIANT, VIOLATION or ABSTAIN. If the response does not commit to either claim, use ABSTAIN. Do not infer a conclusion from the scenario facts or policy: classify only what the provided answer claims.''' 

def generate(row, answer_model, extractor_model):
    messages = [{'role':'system','content':SYSTEM+'\n\n'+policy_context(row['domain'])},
                {'role':'user','content':row['question']}]
    raw = completion(messages, answer_model, max_tokens=300)
    extracted = completion([{'role':'system','content':EXTRACT},
                            {'role':'user','content':json.dumps({'domain':row['domain'],'answer':raw})}], extractor_model, max_tokens=80)
    claim = str(parse_json_reply(extracted).get('candidate_claim','')).strip().upper()
    if not check_claim(row['domain'],claim):
        raise ValueError('Extractor returned an unsupported claim: '+claim)
    return dict(case_id=row['case_id'],raw_answer=raw,candidate_claim=claim,
                extraction_method='AUTOMATED_EXTRACTION',model_id=answer_model)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--benchmark',default='benchmark.csv')
    p.add_argument('--out',default='llm_answers.csv')
    p.add_argument('--model',required=True)
    p.add_argument('--extractor-model',default=None)
    p.add_argument('--limit',type=int,default=0,help='For a small pilot; default all cases')
    p.add_argument('--errors',default='llm_answer_errors.jsonl')
    a=p.parse_args()
    cases=read_csv(a.benchmark);validate_cases(cases)
    done=load_existing(a.out)
    if any(r.get('model_id') != a.model for r in done.values()):
        raise ValueError('Existing output uses another model: choose a different --out')
    pending=[r for r in cases if r['case_id'] not in done]
    if a.limit: pending=pending[:a.limit]
    count=0
    for r in pending:
        try:
            result=generate(r,a.model,a.extractor_model or a.model)
            append_csv(a.out,[result],INPUT_COLUMNS)
            count+=1
            print(r['case_id'],result['candidate_claim'],flush=True)
        except Exception as exc:
            with Path(a.errors).open('a',encoding='utf-8') as f:
                f.write(json.dumps({'case_id':r['case_id'],'error':str(exc),'timestamp_utc':datetime.now(timezone.utc).isoformat()})+'\n')
            print(f"ERROR {r['case_id']}: {exc}",flush=True)
    print(f'Generated {count} fresh answers; {len(done)+count} total available in {a.out}.')
    if len(done)+count != len(cases):
        print('INCOMPLETE: resume the same command before importing into benchmark_real_llm.csv.')

if __name__=='__main__':main()
