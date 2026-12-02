"""Local shared reservations around document and claim model calls."""
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
import json
import sqlite3

from .client import ModelResponse
from ..batch_audit import digest
from ..us_store import _now


class SharedClient:
    def __init__(self, path, client, calls, tokens):
        self.path, self.client = Path(path), client
        self.model_id, self.calls, self.tokens = client.model_id, calls, tokens
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS reservation(
                request TEXT PRIMARY KEY, model TEXT, started TEXT, charge INTEGER, state TEXT, result TEXT)""")

    def complete(self, *, system, user, max_output_tokens, timeout):
        key = digest([self.model_id,system,user,max_output_tokens])
        reserve = len(system.encode()) + len(user.encode()) + max_output_tokens + 128
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state,result FROM reservation WHERE request=?",(key,)).fetchone()
            # A completed request has already been charged. Never reissue an
            # uncertain external request automatically.
            if row and row[0] == "done":
                data = json.loads(row[1])
                data.update(cached=True,input_tokens=0,output_tokens=0,usage_known=True,latency_ms=0)
                return ModelResponse(**data)
            count, spent = db.execute("SELECT count(*),coalesce(sum(charge),0) FROM reservation").fetchone()
            if row or count >= self.calls or spent+reserve > self.tokens:
                reason = "previous_request_uncertain" if row else "shared_budget_exhausted"
                return ModelResponse(error=reason,error_kind=reason,skipped=True,model_id=self.model_id)
            db.execute("INSERT INTO reservation VALUES (?,?,?,?,?,NULL)",
                       (key,self.model_id,_now(),reserve,"in_flight"))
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
