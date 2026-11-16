"""Shared I/O, policy contexts and safe model client for CS3892 Group C."""
import csv
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

INPUT_COLUMNS = ['case_id','raw_answer','candidate_claim','extraction_method','model_id']
PRED_COLUMNS = ['case_id','method','verdict','prediction_origin','status','reason']
FMLA_CONTEXT = '''FMLA_SCOPED_V1 (synthetic classroom policy; not legal advice): A requested leave qualifies only when ALL five are true: employer_covered; months_worked >= 12; hours_worked >= 1250 in preceding 12 months; employees_within_75_miles >= 50; qualifying_reason. If any known required predicate is false, the request is NOT_ELIGIBLE, even if other predicates are unspecified. If none is known false but at least one is unspecified, the request is INDETERMINATE. Otherwise ELIGIBLE. This model excludes special categories, exceptions and legal nuance.'''
HONOR_CONTEXT = '''HONOR_ACT_V1 (synthetic classroom policy, NOT a disciplinary determination): Evaluate only the single described action. For collaboration, violation iff collaboration occurred and the instructor did not authorize it. For plagiarism, violation iff use of another's work or ideas occurred and proper attribution is absent (this is a narrow model; attribution does not resolve every real-world copying concern). For reuse_work, violation iff substantial reuse occurred without BOTH instructors' authorization. For ai_use, violation iff AI use occurred and (it was not permitted OR required disclosure was missing). If action did not occur or is clearly permitted under the scenario-specific rules, COMPLIANT; if a violation is established, VIOLATION; else INDETERMINATE. Missing facts are unknown, never silently treated as false.'''

def policy_context(domain):
    return FMLA_CONTEXT if domain == 'FMLA' else HONOR_CONTEXT if domain == 'HONOR_CODE' else ValueError(domain)

def read_csv(path):
    with open(path, newline='', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def append_csv(path, rows, columns):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction='ignore')
        if f.tell() == 0:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)

def load_existing(path):
    return {r['case_id']:r for r in read_csv(path)} if Path(path).exists() else {}

def validate_cases(rows):
    needed = {'case_id','domain','policy_id','scenario_type','question','facts_json'}
    ids = set()
    for r in rows:
        if not needed.issubset(r):
            raise ValueError(f'Missing columns: {sorted(needed-set(r))}')
        if r['case_id'] in ids:
            raise ValueError('duplicate case ID: '+r['case_id'])
        ids.add(r['case_id'])
        if r['domain'] not in ('FMLA','HONOR_CODE'):
            raise ValueError('Invalid domain')
        json.loads(r['facts_json'])

def parse_json_reply(text):
    cleaned = text.strip()
    cleaned = re.sub(r'^```(?:json)?\s*|\s*```$', '', cleaned, flags=re.I)
    try:
        obj = json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r'\{.*\}', cleaned, flags=re.S)
        if not m:
            raise ValueError('Model reply was not JSON')
        obj = json.loads(m.group(0))
    if not isinstance(obj, dict):
        raise ValueError('Expected a JSON object')
    return obj

def completion(messages, model, temperature=0, max_tokens=450, retries=3):
    """Call an OpenAI-compatible chat completions API, never sending credentials to logs."""
    base = os.getenv('LLM_API_BASE', 'https://api.openai.com/v1').rstrip('/')
    key = os.getenv('LLM_API_KEY') or os.getenv('OPENAI_API_KEY')
    if not key:
        raise RuntimeError('Set LLM_API_KEY (or OPENAI_API_KEY) for actual model calls')
    url = base + '/chat/completions'
    if not url.startswith('https://') and not os.getenv('ALLOW_INSECURE_LOCAL_API'):
        raise ValueError('Non-HTTPS endpoint denied; use ALLOW_INSECURE_LOCAL_API=1 only for trusted local servers')
    body = json.dumps({'model':model,'messages':messages,'temperature':temperature,'max_tokens':max_tokens}).encode()
    last = None
    for attempt in range(retries):
        req = urllib.request.Request(url, data=body, headers={'Content-Type':'application/json', 'Authorization':'Bearer '+key}, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=80) as response:
                data = json.loads(response.read().decode())
            text = data['choices'][0]['message']['content']
            if not isinstance(text, str) or not text.strip():
                raise ValueError('Empty or non-text model response')
            return text
        except urllib.error.HTTPError as exc:
            last = RuntimeError(f'HTTP {exc.code} from model API')
            if exc.code not in (408,429,500,502,503,504):
                raise last
        except (urllib.error.URLError, TimeoutError) as exc:
            last = RuntimeError(f'Model transport error: {type(exc).__name__}')
        if attempt < retries-1:
            time.sleep(min(2 ** attempt, 8))
    raise last

def check_claim(domain, claim):
    allowed = {'FMLA': {'ELIGIBLE','NOT_ELIGIBLE','ABSTAIN'},'HONOR_CODE':{'COMPLIANT','VIOLATION','ABSTAIN'}}[domain]
    return claim in allowed
