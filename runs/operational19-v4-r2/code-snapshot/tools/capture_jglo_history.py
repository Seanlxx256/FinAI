"""Capture the public documents in the fixed research pack. No model or trade API."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from time import monotonic
from urllib.parse import urlsplit, urldefrag
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from d2d.model import SourceType
from d2d.net import Fetcher, Recorder
from d2d.snapshots import atomic_write
PACK = ROOT/'reports/jglo-us-46/latest-2026-12-03'
OUT = ROOT/'runs/model-local/jglo-history-captures'

def main():
    groups = defaultdict(dict)
    for row in json.loads((PACK/'issuer-observations.json').read_bytes()):
        url = urldefrag(row['url']).url
        groups[urlsplit(url).hostname][url] = row['ticker']
    def batch(item):
        host, pages = item
        fetcher = Fetcher(OUT/'snapshots', Recorder('latest-research'), allowed_hosts={host},timeout=7,content_parse=True)
        logs = []
        for url, ticker in pages.items():
            start = monotonic()
            n = len(fetcher.recorder.attempts)
            try:
                doc = fetcher.fetch(url, source_type=SourceType.REGULATOR if host=='www.sec.gov' else SourceType.ISSUER, step='capture_research_disclosure')
                row = dict(ticker=ticker,url=url,ok=doc.ok,sha256=doc.sha256,fetched_at=doc.fetched_at,quality=doc.content_quality,error=doc.error)
            except (OSError,ValueError,RuntimeError) as exc:
                row = dict(ticker=ticker,url=url,ok=False,error=str(exc))
            row.update(seconds=round(monotonic()-start,3), attempts=[asdict(x) for x in fetcher.recorder.attempts[n:]])
            logs.append(row)
        return logs
    start = datetime.now(timezone.utc)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows=[r for group in pool.map(batch,groups.items()) for r in group]
    end=datetime.now(timezone.utc)
    output={'started_at':start.isoformat(),'finished_at':end.isoformat(),'seconds':(end-start).total_seconds(),'documents':rows}
    data = json.dumps(output,indent=2,default=str).encode()
    atomic_write(OUT/'logs'/(start.strftime('%Y%m%dT%H%M%S%fZ')+'.json'),data)
    atomic_write(OUT/'capture-log.json',data)
    print(len(rows),sum(bool(x.get('ok')) for x in rows),round(output['seconds'],2))
if __name__=='__main__':
    main()
