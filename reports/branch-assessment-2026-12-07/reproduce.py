"""Offline assessment probes. Run from the root of FinAI commit 829c779."""
import json
from contextlib import closing
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

root = Path.cwd()
sys.path[:0] = [str(root), str(root / "tests")]
from test_us_review import OfficialReviewTest
from test_us_store import batch, event
from test_ca_history import row
from d2d import us_review, us_event_export, us_store, history, decision_ops, publication
from d2d.model import Claim

def amounts(f):
    return {r['source_event_id']: r['amount'] for r in
            us_event_export.build_export(f.cache.parent/'events.sqlite', 'official')['events']}

def mixed(f):
    submission = f.signoff()
    regular, special = submission['decisions'][0]['events']
    regular['event']['amount'] = special['event']['amount']
    regular['evidence']['amount'] = special['evidence']['amount']
    result = us_review.sign_discovery(f.db, submission, f.cache)
    return dict(fixture_original=f.document['text'], signed=result['reviewed_events'], exported=amounts(f))

def sync(f):
    us_review.sign_discovery(f.db, f.signoff(), f.cache)
    journal = f.cache.parent/'decisions.sqlite'
    claim = Claim('c', 'EXM', '2026-12-03', fields={'distribution_amount':'0.270'})
    rule = dict(status='VERIFIED', route_version='fixture', fields=[], reason_codes=[],
                documents=[dict(doc_id='d',sha256=f.primary['sha256'])],
                evidence=[dict(doc_id='d',quote='Regular gross per share USD 0.27')])
    publication.publish(journal,claim,rule,None,0)
    cursor = f.db.execute("select cursor from source where id='official'").fetchone()[0]
    result = us_store.import_batch(f.db,batch('official',[event('reg',amount='0.28')],cursor,'same-time'))
    receipt = decision_ops.sync_official_versions(journal, f.cache.parent/'events.sqlite')
    return dict(conflicts=result['revision_conflicts_added'], official_export=amounts(f),
                sync=receipt, fixture_claim_after_sync=publication.read_current(journal,publication.claim_key(claim))['status'])

def fixture(fn):
    f = OfficialReviewTest()
    try:
        f.setUp()
        return fn(f)
    finally:
        f.doCleanups()

def dates():
    with TemporaryDirectory() as tmp, closing(history.connect(Path(tmp)/'h.db')) as db:
        history.put(db,[row('A',disclosed_on='2026-06-01',dates={'pay_date':['2026-06-25']})],'2026-06-01T14:00:00Z')
        history.put(db,[row('B',disclosed_on='2026-06-05',dates={'pay_date':['2026-06-20']})],'2026-06-05T14:00:00Z')
        latest=history.query(db,on='pay_date',latest=True)
        history.put(db,[row('A',disclosed_on='2026-06-08',dates={'pay_date':['2026-06-26']})],'2026-06-08T14:00:00Z')
        keys = lambda rs: [r['event_id'] for r in rs]
        return dict(latest_pay_filter=keys(latest),matched_pay_dates=[r['matched_dates'] for r in latest],
                    published_through_june_3=keys(history.query(db,published_through='2026-06-03')),
                    known_at_june_3=keys(history.query(db,known_at='2026-06-03T23:59:59Z')))
if __name__ == '__main__':
    print(json.dumps(dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                          cross_component=fixture(mixed),claim_sync=fixture(sync),date_queries=dates()),indent=2))
