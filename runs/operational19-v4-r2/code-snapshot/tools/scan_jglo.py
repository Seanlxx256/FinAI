"""Read-only, intraday research slice. Never advances the completed-day monitor cursor.

Run the sec and vendor phases serially per host. IR workers have distinct hosts.
Keep each run in a new directory. Capture metadata and outcome per ticker even on gaps.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
import hashlib
from http.client import HTTPException
import json
import re
from pathlib import Path
import sys
from time import monotonic
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from d2d.content.decode import snapshot_markup, inflate
from d2d.model import SourceType
from d2d.net import Fetcher, Recorder
from d2d.sources.vendor import SITE, parse_dividend_table
from d2d.us_discovery import discover, _links, _candidate

PACK = ROOT / 'data/watchlists/jglo-us-46'
ET = ZoneInfo('America/New_York')


def save(path, value):
    path.write_text(json.dumps(value, indent=2, default=str) + '\n')


def scan(phase, out, day, resume=False):
    watch = json.loads((PACK / 'watchlist.json').read_text())
    ids = watch['issuers']
    raw = (PACK / 'universe.txt').read_bytes()
    if hashlib.sha256(raw).hexdigest() != watch['universe_sha256'] or set(raw.decode().split()) != set(ids):
        raise ValueError('fixed universe digest or identifiers changed')
    if phase == 'evidence':
        # This optional run-specific phase is explicitly tied to the reviewed filings.
        ev = json.loads((ROOT / 'reports/jglo-us-46' / str(day) / 'governance.json').read_text())
        targets = {e['ticker']: e for e in ev['events']}
        if not targets.keys() <= ids.keys():
            raise ValueError('evidence outside fixed universe')
        ids = {t: ids[t] for t in targets}
    registry = json.loads((PACK / 'ir.json').read_text()) if phase == 'ir' else {}
    if registry and len({urlsplit(e['ir_home']).hostname for e in registry.values()}) != len(registry):
        raise ValueError('IR workers must use distinct hosts')
    dest = out / phase
    dest.mkdir(parents=True, exist_ok=resume)
    def client(hosts):
        return Fetcher(out / 'snapshots', Recorder('jglo-' + phase), allowed_hosts=hosts,
                       timeout=8, content_parse=phase != 'vendor')
    shared = client({'data.sec.gov','www.sec.gov'} if phase in ('sec','proxy') else
                    {'efts.sec.gov'} if phase == 'prior' else {'stockanalysis.com'})
    def one(t):
        target = dest / (t + '.json')
        if resume and target.exists():
            old = json.loads(target.read_text())
            if old.get('ticker') != t or old.get('day') != str(day):
                raise ValueError('incompatible resume record')
            return
        begin = monotonic()
        stamp = datetime.now(timezone.utc).isoformat()
        f = shared
        if phase == 'evidence':
            f = client({urlsplit(targets[t]['issuer']).hostname})
        if phase == 'ir':
            f = client({urlsplit(registry[t]['ir_home']).hostname})
        ix = len(f.recorder.attempts)
        try:
            if phase == 'sec':
                res = discover(f,[t],day,day,registered_ciks=ids,max_archive_pages=3)['securities'][0]
                row = {'index': res['sec'], 'candidates':res['candidates']}
            elif phase == 'evidence':
                e = targets[t]
                doc = f.fetch(e['issuer'],source_type=SourceType.ISSUER,step='capture_proxy_mirror')
                row = dict(url=e['issuer'],sha256=doc.sha256,ok=doc.ok,error=doc.error)
            elif phase == 'proxy':
                # Replay today's captured issuer index, then request the latest definitive
                # proxy circular, independently of today's filing date.
                u = f'https://data.sec.gov/submissions/CIK{ids[t]:010d}.json'
                k = hashlib.sha256(u.encode()).hexdigest()
                sub = json.loads(inflate((out/'snapshots'/k[:2]/(k+'.body')).read_bytes())[0])
                recent = sub['filings']['recent']
                idx = next((i for i, form in enumerate(recent['form']) if form == 'DEF 14A'
                            and recent['filingDate'][i] < str(day)),None)
                row = {'status':'no_prior_definitive_proxy_in_recent_index'}
                if idx is not None:
                    acc = recent['accessionNumber'][idx]
                    name = recent['primaryDocument'][idx]
                    url = f'https://www.sec.gov/Archives/edgar/data/{ids[t]}/{acc.replace("-","")}/{name}'
                    doc = f.fetch(url,source_type=SourceType.REGULATOR,step='prior_definitive_proxy')
                    rx = re.compile(r'\b(?:'+day.strftime('%B')+r'|'+day.strftime('%b')+r'\.?)\s+0?'
                                    +str(day.day)+r'(?:st|nd|rd|th)?[,]?\s+'+str(day.year)+r'\b',re.I)
                    row = dict(url=url, filed=recent['filingDate'][idx], sha256=doc.sha256,
                               status='read' if doc.ok else 'unavailable', error=doc.error,
                               excerpts=[doc.text[max(0,m.start()-240):m.end()+180]
                                         for m in rx.finditer(doc.text or '')][:12] if doc.ok else [])
            elif phase == 'prior':
                # Previous filings only. SEC OR query covers two common textual dates.
                # Exact-date search is supplementary and cannot certify a negative.
                name = day.strftime('%B')
                short = day.strftime('%b')
                phrase = f'"{name} {day.day}, {day.year}" OR "{short}. {day.day}, {day.year}"'
                params = dict(q=phrase, ciks=f'{ids[t]:010d}', dateRange='custom',
                              startdt=str(day-timedelta(days=365)), enddt=str(day-timedelta(days=1)),
                              forms='8-K,8-K/A,6-K,10-Q,10-K,DEF 14A,DEFM14A,DEFA14A,S-4,SC TO-I')
                url = 'https://efts.sec.gov/LATEST/search-index?' + urlencode(params)
                data, doc = f.fetch_json(url, source_type=SourceType.REGULATOR,step='prior_filing_search')
                hits = (data or {}).get('hits',{})
                files = []
                for hit in hits.get('hits',[]):
                    src=hit['_source']
                    files.append(dict(id=hit['_id'],date=src.get('file_date'),form=src.get('form'),
                                      ciks=src.get('ciks'),description=src.get('file_description')))
                row = dict(url=url, sha256=doc.sha256, total=hits.get('total'), files=files,
                           index_ok=isinstance(hits.get('hits'),list))
            elif phase == 'ir':
                docs, scope = _links(f,registry[t],day,day,5,max_pages=2,approved_live=True)
                row = {'index':scope,'candidates':[x for d in docs if (x:=_candidate(d))],
                       'documents':[{'url':d.url,'sha256':d.sha256,'published_at':d.published_at} for d in docs]}
            else:
                url = SITE.format(ticker=t.lower())
                doc = f.fetch(url,source_type=SourceType.VENDOR,step='dividend_calendar')
                diag = {}
                rows = parse_dividend_table(snapshot_markup(doc),diagnostics=diag) if doc.ok else []
                roles = ('ex_date','record_date','pay_date')
                row = {'url':url,'ok':doc.ok,'error':doc.error,'sha256':doc.sha256,
                       'parsed_rows':len(rows),'column_diagnostics':diag,
                       'matches':[dict(r, matched_roles=[k for k in roles if r.get(k)==day])
                                  for r in rows if any(r.get(k)==day for k in roles)],
                       'most_recent_row':rows[0] if rows else None}
        except (HTTPException,OSError,ValueError,KeyError,IndexError,TypeError) as exc:
            row = {'error_type':type(exc).__name__,'error':str(exc)}
        save(dest/(t+'.json'),dict(row,ticker=t,day=day,started_utc=stamp,
                                   ended_utc=datetime.now(timezone.utc).isoformat(),
                                   elapsed_s=round(monotonic()-begin,3),
                                   attempts=[asdict(a) for a in f.recorder.attempts[ix:]]))
    if phase == 'ir':
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(one, ids))
    else:
        for t in ids:
            one(t)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=('sec','ir','vendor','prior','proxy','evidence'))
    p.add_argument('--day',required=True,type=date.fromisoformat)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--resume',action='store_true',help='skip already recorded securities for this date')
    a=p.parse_args()
    if a.day > datetime.now(ET).date():
        p.error('cannot check a future day')
    scan(a.phase,a.out,a.day,a.resume)
