"""Component-level correction against two dividend claims sharing one release."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from d2d.model import Claim
from d2d.publication import publish, read_current, claim_key
from d2d.decision_ops import sync_official_versions, operate
from d2d.us_store import connect, import_batch

with tempfile.TemporaryDirectory() as tmp:
    journal = Path(tmp) / 'claims.sqlite'
    events = Path(tmp) / 'events.sqlite'
    claims = {}
    originals = []
    for component, amount in [('regular', '0.27'), ('special', '0.50')]:
        event = dict(source_event_id=component, security_id='TEST-COMMON', mic='XNAS',
                     share_class='common', published_at='2026-11-01T10:00:00Z', state='announced',
                     component=component, amount_basis='gross_per_share', amount=amount, currency='USD',
                     document=dict(url='https://issuer.test/announcement', sha256='a'*64, retain_until='2099-01-01T00:00:00Z'))
        originals.append(event)
        claim = Claim(component, 'TEST', '2026-12-01', fields={'distribution_amount':amount},
                      provenance={'source_record':{'source':'test-vendor','id':component,'revision':1}})
        claims[component] = claim_key(claim)
        rule = dict(status='VERIFIED', fields=[], reason_codes=[], route_version='component-fixture',
                    evidence=[{'doc_id':'one','quote':f'{component} dividend {amount} per share'}],
                    documents=[{'doc_id':'one','sha256':'a'*64}])
        publish(journal, claim, rule, None, 0)
    def ingest(db, rows, cursor, previous):
        return import_batch(db,dict(source_id='issuer',role='official',authorization_ref='test-only',
                                    events=rows,cursor=cursor,previous_cursor=previous))
    with connect(events) as db:
        ingest(db,originals,'1',None)
        corrected = dict(originals[0],amount='0.28',published_at='2026-11-02T10:00:00Z',
                         document=dict(originals[0]['document'],sha256='b'*64))
        ingest(db,[corrected],'2','1')
        versions=dict(db.execute('SELECT source_event_id,count(*) FROM event JOIN event_version ON event.id=event_version.event_id GROUP BY source_event_id'))
    sync = sync_official_versions(journal, events)
    print(json.dumps({'fixture':'isolated propagation stage; initial verifier outputs supplied',
                      'official_version_counts':versions,'affected_claim_count':len(sync['affected_claims']),
                      'history':{name:[p['status'] for p in operate(journal,'history',key=key)] for name,key in claims.items()},
                      'current':{name:read_current(journal,key)['status'] for name,key in claims.items()}},indent=2))
