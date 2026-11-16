import csv
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from heuristic_baseline import assess,heuristic_policy
from common import parse_json_reply,validate_cases,check_claim
from combine_predictions import combine

def row(domain,claim,facts,kind='eligibility'):
    return dict(case_id='test1',domain=domain,policy_id='FMLA_SCOPED_V1' if domain=='FMLA' else 'HONOR_ACT_V1',scenario_type=kind,question='q',facts_json=json.dumps(facts),candidate_claim=claim)
FMLA=dict(months_worked=12,hours_worked=1250,employees_within_75_miles=50,employer_covered=True,qualifying_reason=True)
class TestHeuristics(unittest.TestCase):
    def test_fmla_threshold(self):
        self.assertEqual(assess(row('FMLA','ELIGIBLE',FMLA))[0],'VALID')
        f={**FMLA,'hours_worked':1249}
        self.assertEqual(assess(row('FMLA','ELIGIBLE',f))[0],'INVALID')
        self.assertEqual(assess(row('FMLA','NOT_ELIGIBLE',f))[0],'VALID')
    def test_unknown_conservative(self):
        f={**FMLA,'months_worked':None,'hours_worked':1000}
        self.assertEqual(assess(row('FMLA','ELIGIBLE',f))[0],'INDETERMINATE')
    def test_collaboration(self):
        f={'context':'programming assignment','action_occurred':True,'authorized':False}
        self.assertEqual(assess(row('HONOR_CODE','VIOLATION',f,'collaboration'))[0],'VALID')
    def test_reuse(self):
        f={'context':'group project','action_occurred':True,'both_instructors_authorized':True}
        self.assertEqual(assess(row('HONOR_CODE','VIOLATION',f,'reuse_work'))[0],'INVALID')
    def test_ai_weakness(self):
        f={'context':'group project','action_occurred':True,'ai_permitted':True,'disclosure_required':True,'properly_disclosed':False}
        self.assertEqual(assess(row('HONOR_CODE','COMPLIANT',f,'ai_use'))[0],'VALID')
        # Known limitation: baseline ignores required disclosure; demonstrates why comparison matters.
    def test_json(self):
        self.assertEqual(parse_json_reply('```json\n{"verdict":"VALID"}\n```')['verdict'],'VALID')
        self.assertTrue(check_claim('FMLA','ABSTAIN'))
    def test_combine_requires_all_three(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            def write(name,columns,records):
                with (p/name).open('w',newline='') as f:
                    w=csv.DictWriter(f,fieldnames=columns);w.writeheader();w.writerows(records)
            write('b.csv',['case_id'],[{'case_id':'x'}])
            cols=['case_id','method','verdict','prediction_origin','status','reason']
            for method in ('z3','heuristic','llm_judge'):
                write(method+'.csv',cols,[dict(case_id='x',method=method,verdict='VALID',prediction_origin='MEASURED',status='OK',reason='test')])
            files={m:str(p/(m+'.csv')) for m in ('z3','heuristic','llm_judge')}
            self.assertEqual(len(combine(str(p/'b.csv'),files)),3)
            with self.assertRaises(ValueError):
                combine(str(p/'b.csv'), dict(list(files.items())[:2]))
if __name__=='__main__':unittest.main()
