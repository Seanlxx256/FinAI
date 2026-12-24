"""Deliver immutable decision revisions to a local SQLite consumer."""
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3

from .net import now_iso
from .publication import _PUBLICATIONS

_SCHEMA = """
CREATE TABLE IF NOT EXISTS subscription(id INTEGER PRIMARY KEY CHECK(id=1), stream TEXT, consumer TEXT);
CREATE TABLE IF NOT EXISTS received(claim_key TEXT, revision INTEGER, committed_at TEXT,
 payload_sha256 TEXT, payload TEXT, PRIMARY KEY(claim_key,revision));
CREATE VIEW IF NOT EXISTS current_decision AS SELECT r.* FROM received r
 WHERE NOT EXISTS(SELECT 1 FROM received n WHERE n.claim_key=r.claim_key AND n.revision>r.revision);
CREATE TRIGGER IF NOT EXISTS received_no_update BEFORE UPDATE ON received
 BEGIN SELECT RAISE(ABORT,'received revisions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS received_no_delete BEFORE DELETE ON received
 BEGIN SELECT RAISE(ABORT,'received revisions are immutable'); END;
"""


def deliver(source, sink, consumer, limit=100):
    source, sink = Path(source).resolve(), Path(sink).resolve()
    if not 1 <= limit <= 500 or not consumer.strip():
        raise ValueError("supply a consumer name and batch limit between 1 and 500")
    if source == sink or (sink.exists() and source.samefile(sink)):
        raise ValueError("delivery requires a separate consumer database")
    sink.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(source.as_uri()+"?mode=rw",uri=True)) as producer:
        if not producer.execute("SELECT 1 FROM sqlite_master WHERE name='claim_publication'").fetchone():
            raise ValueError("source is not a decision journal")
        producer.executescript(_PUBLICATIONS)
        stream, = producer.execute("SELECT stream FROM delivery_stream WHERE id=1").fetchone()
        with closing(sqlite3.connect(sink.as_uri()+"?mode=rwc",uri=True)) as target, target:
            target.executescript(_SCHEMA)
            target.execute("ATTACH DATABASE ? AS journal",(source.as_uri()+"?mode=ro",))
            target.execute("BEGIN IMMEDIATE")
            target.execute("INSERT OR IGNORE INTO subscription VALUES(1,?,?)",(stream,consumer))
            if target.execute("SELECT stream,consumer FROM subscription").fetchone()!=(stream,consumer):
                raise ValueError("consumer database is already bound to a different subscription")
            rows = target.execute("""SELECT p.claim_key,p.revision,p.committed_at,p.payload
                FROM journal.claim_publication p
                LEFT JOIN received r USING(claim_key,revision)
                LEFT JOIN journal.decision_ack a ON a.consumer=? AND a.claim_key=p.claim_key AND a.revision=p.revision
                WHERE a.revision IS NULL OR r.revision IS NULL ORDER BY p.rowid LIMIT ?""",(consumer,limit)).fetchall()
            inserted = 0
            for key,revision,at,payload in rows:
                digest = hashlib.sha256(payload.encode()).hexdigest()
                cursor = target.execute("INSERT OR IGNORE INTO received VALUES(?,?,?,?,?)",
                                        (key,revision,at,digest,payload))
                inserted += cursor.rowcount
                if not cursor.rowcount:
                    prior = target.execute("SELECT payload_sha256,payload FROM received WHERE claim_key=? AND revision=?",
                                           (key,revision)).fetchone()
                    if prior != (digest,payload):
                        raise ValueError("consumer copy differs from the exact published revision")
        _ack_batch(producer,consumer,rows)
    return {"consumer":consumer, "stream":stream, "acknowledged":len(rows),
            "new_revisions":inserted, "replayed_revisions":len(rows)-inserted}


def _ack_batch(producer, consumer, rows):
    with producer:
        producer.executemany("INSERT OR IGNORE INTO decision_ack VALUES(?,?,?,?)",
                             [(consumer,key,revision,now_iso()) for key,revision,_,_ in rows])
