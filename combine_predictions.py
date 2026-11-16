"""Combine actual outputs, explicitly requiring Z3 and both baselines."""
import argparse
import csv
from common import PRED_COLUMNS,read_csv

def combine(benchmark,files):
    if set(files) != {'z3','heuristic','llm_judge'}:
        raise ValueError('All three methods (z3, heuristic, llm_judge) are mandatory')
    ids={r['case_id'] for r in read_csv(benchmark)}
    all_rows=[];found=set()
    for method,path in files.items():
        for row in read_csv(path):
            cid=row['case_id']
            if row['method'] != method:raise ValueError(f'Wrong method in {path}: {row["method"]}')
            if cid not in ids: raise ValueError('Unknown case ID: '+cid)
            k=(cid,method)
            if k in found:raise ValueError('Duplicate prediction: '+str(k))
            if row['prediction_origin'] != 'MEASURED':raise ValueError('Unmeasured prediction: '+str(k))
            found.add(k);all_rows.append(row)
    missing={(cid,m) for cid in ids for m in files}-found
    if missing:raise ValueError(f'Missing {len(missing)} predictions, e.g. {sorted(missing)[:5]}')
    order={'z3':0,'heuristic':1,'llm_judge':2}
    return sorted(all_rows,key=lambda r:(r['case_id'],order[r['method']]))

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--benchmark',default='benchmark_real_llm.csv')
    p.add_argument('--z3',default='z3_predictions.csv')
    p.add_argument('--heuristic',default='heuristic_predictions.csv')
    p.add_argument('--judge',default='llm_judge_predictions.csv')
    p.add_argument('--out',default='measured_predictions.csv')
    a=p.parse_args()
    data=combine(a.benchmark,{'z3':a.z3,'heuristic':a.heuristic,'llm_judge':a.judge})
    with open(a.out,'w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=PRED_COLUMNS);writer.writeheader();writer.writerows(data)
    print('Saved',len(data),'measured predictions to',a.out)

if __name__=='__main__':main()
