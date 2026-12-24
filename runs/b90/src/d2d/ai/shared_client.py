"""Local shared reservations around document and claim model calls."""
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
import json
import sqlite3

from .client import ModelResponse
from .usage import local_event, new_id, scope
from ..batch_audit import digest
from ..us_store import _now

WEB_SEARCH_RESERVATION = 16_000

def cumulative_allowance(total,position,size):
    """Release a proportional tranche for each new issuer; unused earlier slots carry forward."""
    if type(total) is not int or total<0 or not 1<=position<=size:raise ValueError('invalid basket allowance')
    return (total*position+size-1)//size


class SharedClient:
    def __init__(self, path, client, calls, tokens):
        self.path, self.client = Path(path), client
        self.model_id, self.calls, self.tokens = client.model_id, calls, tokens
        self.usage_store = getattr(client, "usage_store", None)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS reservation(
                request TEXT PRIMARY KEY, model TEXT, started TEXT, charge INTEGER, state TEXT, result TEXT)""")
            if "origin_id" not in {col[1] for col in db.execute("PRAGMA table_info(reservation)")}:
                db.execute("ALTER TABLE reservation ADD COLUMN origin_id TEXT")

    def complete(self, *, system, user, max_output_tokens, timeout):
        key = digest([self.model_id,system,user,max_output_tokens])
        reserve = len(system.encode()) + len(user.encode()) + max_output_tokens + 128
        if getattr(self.client,'profile',None)=='responses_web':
            # The provider adds retrieved context to billed input. This is
            # a local reservation estimate, reconciled against the receipt.
            reserve = max(reserve,WEB_SEARCH_RESERVATION)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state,result,origin_id FROM reservation WHERE request=?",(key,)).fetchone()
            # A completed request has already been charged. Never reissue an
            # uncertain external request automatically.
            origin = row[2] if row else new_id()
            reason = None
            if not row:
                count, spent = db.execute("SELECT count(*),coalesce(sum(charge),0) FROM reservation").fetchone()
                if count >= self.calls or spent + reserve > self.tokens:
                    reason = "shared_budget_exhausted"
                else:
                    db.execute("INSERT INTO reservation(request,model,started,charge,state,origin_id) VALUES (?,?,?,?,?,?)",
                               (key, self.model_id, _now(), reserve, "in_flight", origin))
            elif row[0] != "done":
                reason = "previous_request_uncertain"
        # Release the reservation transaction before writing the usage event.
        if reason:
            event = local_event(self, key, "shared", origin=origin if row else None, reason=reason)
            return ModelResponse(error=reason, error_kind=reason, skipped=True, model_id=self.model_id,
                                 usage_event_id=event)
        if row:
            event = local_event(self, key, "shared", origin=origin)
            data = json.loads(row[1])
            data.update(cached=True, input_tokens=0, output_tokens=0, usage_known=True, latency_ms=0,
                        usage_event_id=event, cached_input_tokens=0)
            return ModelResponse(**data)
        with scope(event_id=origin):
            response = self.client.complete(system=system,user=user,max_output_tokens=max_output_tokens,timeout=timeout)
        with closing(sqlite3.connect(self.path)) as db, db:
            if response.skipped:
                db.execute("DELETE FROM reservation WHERE request=?",(key,))
            else:
                charge = response.input_tokens+response.output_tokens if response.usage_known else reserve
                db.execute("UPDATE reservation SET state=?,charge=?,result=? WHERE request=?",
                           ("done" if response.ok else "uncertain",charge,
                            json.dumps(asdict(response)) if response.ok else None,key))
        return response

    def usage(self):
        with closing(sqlite3.connect(self.path)) as db:
            return [dict(state=state,calls=n,tokens=t) for state,n,t in db.execute(
                "SELECT state,count(*),sum(charge) FROM reservation GROUP BY state")]
