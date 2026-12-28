"""Read current research cases or link an existing independent signoff to a specific open issue."""
import argparse,json,sqlite3,sys
import getpass
from contextlib import closing
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from d2d.research_resolution import current_cases,acknowledge_signed_hold,review_work,claim_review_work
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True,type=Path)
    sub=p.add_subparsers(dest='action',required=True)
    v=sub.add_parser('show');v.add_argument('--ticker');v.add_argument('--only-open',action='store_true')
    queue=sub.add_parser('queue');queue.add_argument('--ticker')
    for action in ('claim','release'):
        job=sub.add_parser(action);job.add_argument('--work',required=True)
    c=sub.add_parser('acknowledge');c.add_argument('--case',required=True);c.add_argument('--issue',required=True)
    c.add_argument('--signed-submission',action='append',required=True)
    a=p.parse_args()
    if not a.db.is_file():raise SystemExit('case database does not exist')
    with closing(sqlite3.connect(a.db.resolve().as_uri()+('?mode=ro' if a.action in ('show','queue') else '?mode=rw'),uri=True)) as db:
        if a.action=='show':result=[r for r in current_cases(db,a.ticker) if not a.only_open or r['open_review_ids']]
        elif a.action=='queue':result=review_work(db,a.ticker)
        elif a.action in ('claim','release'):result=claim_review_work(db,a.work,getpass.getuser(),release=a.action=='release')
        else:result=acknowledge_signed_hold(db,a.case,a.issue,a.signed_submission)
        print(json.dumps(result,indent=2))
if __name__=='__main__':main()
