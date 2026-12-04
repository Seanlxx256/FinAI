"""Audit a captured publisher-attributed release without changing sealed discoveries."""
import argparse
from datetime import date
import json
from pathlib import Path

from grade_independent_discovery import read_sealed
from run_independent_discovery import save
from d2d.release_recovery import inspect_release, release_url
from d2d.snapshots import url_base


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path,required=True,help="sealed discovery run containing SEC identity")
    parser.add_argument("--release-snapshots",type=Path,required=True)
    parser.add_argument("--ticker",required=True)
    parser.add_argument("--url",required=True)
    parser.add_argument("--out",type=Path,required=True)
    a=parser.parse_args()
    if a.out.exists() or not release_url(a.url):
        parser.error("use a new output file and an exact Nasdaq release URL")
    seal=(a.capture/"predictions.sha256").read_text().strip()
    manifest=read_sealed(a.capture/"predictions.json",seal)
    protocol=read_sealed(a.capture/"protocol.json",manifest["protocol_sha256"])
    ticker=a.ticker.upper()
    cik=protocol["source_registry"][ticker][0]
    sec_url=f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"
    entry=next(r for r in manifest["rows"] if r["ticker"]==ticker)
    row=read_sealed(a.capture/"issuers"/f"{ticker}.json",entry["evidence_log_sha256"])["securities"][0]
    if row["ticker"]!=ticker or str(row["sec"].get("cik"))!=str(cik) or row["sec"]["status"]!="examined":
        raise ValueError("the original capture does not resolve this security")
    snapshots=a.capture/"snapshots"
    sha=lambda root,url:json.loads(url_base(root,url).with_suffix(".json").read_bytes())["sha256"]
    start,end=map(date.fromisoformat,protocol["window"])
    result=inspect_release(a.release_snapshots,a.url,sha(a.release_snapshots,a.url),
                           ticker=ticker,cik=cik,submissions_cache=snapshots,
                           submissions_sha=sha(snapshots,sec_url),start=start,end=end)
    result["original_predictions_sha256"]=seal
    result["original_official_candidates"]=len(entry["candidates"])
    print(f"Saved {a.out} (SHA-256 {save(a.out,result)})")


if __name__=="__main__":
    main()
