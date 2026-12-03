"""Read current research cases or link an existing independent signoff to a specific open issue."""
import argparse,json,sqlite3,sys
from contextlib import closing
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from d2d.research_resolution import current_cases,acknowledge_signed_hold
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True,type=Path)
    sub=p.add_subparsers(dest='action',required=True)
    v=sub.add_parser('show');v.add_argument('--ticker');v.add_argument('--only-open',action='store_true')
    c=sub.add_parser('acknowledge');c.add_argument('--case',required=True);c.add_argument('--issue',required=True)
    c.add_argument('--signed-submission',action='append',required=True)
    a=p.parse_args()
    if not a.db.is_file():raise SystemExit('case database does not exist')
    with closing(sqlite3.connect(a.db.resolve().as_uri()+('?mode=ro' if a.action=='show' else '?mode=rw'),uri=True)) as db:
        if a.action=='show':result=[r for r in current_cases(db,a.ticker) if not a.only_open or r['open_review_ids']]
        else:result=acknowledge_signed_hold(db,a.case,a.issue,a.signed_submission)
        print(json.dumps(result,indent=2))
if __name__=='__main__':main()
