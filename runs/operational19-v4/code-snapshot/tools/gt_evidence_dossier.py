"""Collect primary evidence for every failing cash-dividend incident.

For each incident dump, with verbatim snippets:
  * every SEC filing document sentence that talks about the dividend, and
  * every archived issuer (IR/newsroom) page sentence from the announcement window.
Then judge, from the evidence itself, whether the record/pay dates exist and where.
"""
from __future__ import annotations
import datetime as dt, json, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from d2d.transport import verified_tls_context
from d2d.content.parse import parse_document
from tools.run_incident_tasks import load_incidents, ROOT
from urllib.request import Request, urlopen

CTX, _ = verified_tls_context()
UA = {"User-Agent": "CA-Evidence-Research/0.1 (research@finai.example)"}
FORMS = {"8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "DEF 14A", "DEFA14A"}
EVIDENCE = ROOT / "reports" / "evidence"
DIV_WORDS = re.compile(r"dividend|distribution", re.I)
DATE_WORDS = re.compile(r"record|payable|pay date|payment date", re.I)


def fetch(url, timeout=90, tries=2):
    for _ in range(tries):
        try:
            return urlopen(Request(url, headers=UA), timeout=timeout, context=CTX).read()
        except Exception:
            time.sleep(1.0)
    return b""


def dividend_sentences(text, limit=40):
    flat = re.sub(r"\s+", " ", text)
    out = []
    for sent in re.split(r"(?<=[.;])\s+", flat):
        if len(sent) < 40 or len(sent) > 700:
            continue
        if DIV_WORDS.search(sent) and re.search(r"per share|record|payable|shareholder", sent, re.I):
            out.append(sent.strip())
            if len(out) >= limit:
                break
    return out


def sec_evidence(t, cik, ann):
    sub = json.loads(fetch(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    recent = sub["filings"]["recent"]
    rows = [(f, d, a, p) for f, d, a, p in
            zip(recent["form"], recent["filingDate"], recent["accessionNumber"], recent["primaryDocument"])
            if f in FORMS and ann - dt.timedelta(days=45) <= dt.date.fromisoformat(d) <= ann + dt.timedelta(days=90)]
    found = []
    for f, d, a, p in rows[:10]:
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{a.replace('-', '')}/"
        names = [p] if p else []
        try:
            idx = json.loads(fetch(base + "index.json"))
            for it in idx.get("directory", {}).get("item", []):
                n = it["name"]
                if n.endswith((".htm", ".html")) and not re.match(r"R\d+\.html?$", n, re.I) and n not in names:
                    names.append(n)
        except Exception:
            pass
        for n in names[:6]:
            raw = fetch(base + n)
            if not raw:
                continue
            try:
                txt = parse_document(raw, url=base + n)["text"]
            except Exception:
                continue
            sents = dividend_sentences(txt)
            if sents:
                found.append({"form": f, "filed": d, "url": base + n, "sentences": sents[:12]})
                break  # one document per filing is enough evidence
    return found


def archive_evidence(t, ir_home, ann):
    from d2d.wayback import cdx, lookup, text as wb_text
    out = []
    if not ir_home:
        return out
    netloc = ir_home.split("/")[2]
    lo, hi = (ann - dt.timedelta(days=5)).strftime("%Y%m%d"), (ann + dt.timedelta(days=12)).strftime("%Y%m%d")
    candidates = []
    for pattern in (ir_home, f"https://{netloc}/"):
        try:
            for u in cdx(pattern, limit=400, cache_only=False) or []:
                ts = ""
                m = re.search(r"/web/(\d{14})/", u)
                if m:
                    ts = m.group(1)
                if ts and lo <= ts[:8] <= hi and any(k in u.lower() for k in ("dividend", "quarterly", "news", "press", "release")):
                    candidates.append(u)
        except Exception:
            pass
    seen = set()
    for u in candidates[:12]:
        if u in seen:
            continue
        seen.add(u)
        try:
            page = wb_text(u)
        except Exception:
            continue
        body = (page or {}).get("text") or ""
        if not body:
            continue
        sents = dividend_sentences(body, limit=10)
        if sents:
            out.append({"archived_url": u, "sentences": sents})
    return out


def main():
    incidents = load_incidents(ROOT / "data/ground-truth.sqlite", dt.date(2026, 8, 1), dt.date(2027, 8, 1))
    want = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
    registry = json.loads((ROOT / "data/watchlists/jglo-us-46/ir.json").read_text())
    cmap = {r["ticker"].upper(): int(r["cik_str"]) for r in
            json.loads(fetch("https://www.sec.gov/files/company_tickers.json")).values()}
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    for inc in incidents:
        t = inc["ticker"].upper()
        if want and t not in want:
            continue
        ann = dt.date.fromisoformat(inc["announcement_date"])
        core = inc["core"]
        entry = {"ticker": t, "announcement_date": inc["announcement_date"], "gt": core}
        entry["sec"] = sec_evidence(t, cmap[t], ann)
        entry["archive"] = archive_evidence(t, (registry.get(t) or {}).get("ir_home", ""), ann)
        path = EVIDENCE / f"{t}-{inc['announcement_date']}.json"
        path.write_text(json.dumps(entry, indent=1, ensure_ascii=False))
        print(f"\n== {t} {ann} gt={core}")
        for doc in entry["sec"]:
            print(f"  SEC {doc['form']} {doc['filed']} {doc['url'].rsplit('/',1)[-1][:38]}")
            for s in doc["sentences"][:3]:
                print("    |", s[:240])
        for a in entry["archive"]:
            print("  ARCH", a["archived_url"][:110])
            for s in a["sentences"][:3]:
                print("    |", s[:240])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
