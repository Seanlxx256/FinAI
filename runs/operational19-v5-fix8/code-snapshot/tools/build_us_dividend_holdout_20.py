#!/usr/bin/env python3
"""Build the sealed 20-issuer US dividend holdout reference (2026-12-16).

Entity holdout: 20 US-listed dividend payers outside the JGLO-46 development
universe, outside all prior holdout/acceptance/feedback watchlists and with zero
ticker mentions in reports/tools/d2d/tests before selection. Events are the
latest ordinary common cash dividend declared in the fixed window
2025-12-01..2026-12-07. ex_date is derived with the US T+1 contract rule
(ex-date = record date when a business day); currency is USD.

Reference values come from first-party SEC filings or issuer press releases
(URL + quote below); see protocol.json for selection and caveats. Run from the
repository root: python3 tools/build_us_dividend_holdout_20.py
"""
from __future__ import annotations
import csv, hashlib, json, sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from d2d.contract import derive_ex_date
from d2d.ground_truth_db import connect

WINDOW = ["2025-12-01", "2026-12-07"]
COHORT_DIR = ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16"
EVENTS = [
    dict(ticker="ABT", announcement_date="2026-09-17", amount_per_share="0.63", record_date="2026-10-15", payment_date="2026-11-16",
         source_url="https://abbott.mediaroom.com/2026-09-17-Abbott-declares-411th-consecutive-quarterly-dividend",
         source_kind="issuer_press_release",
         quote="The board of directors of Abbott (NYSE: ABT) today declared a quarterly common dividend of 63 cents per share. ... The cash dividend is payable Nov. 16, 2026, to shareholders of record at the close of business on Oct. 15, 2026.",
         note="PRNewswire release; also described in 8-K filed 2026-10-21. Next declaration 2026-12-11 is outside the fixed window."),
    dict(ticker="TXN", announcement_date="2026-10-15", amount_per_share="1.52", record_date="2026-10-30", payment_date="2026-11-10",
         source_url="https://www.ti.com/en-us/about-ti/newsroom/news-releases/2026/2026-10-15-texas-instruments-board-declares-fourth-quarter-2026-quarterly-dividend",
         source_kind="issuer_press_release",
         quote="The board of directors of Texas Instruments Incorporated (Nasdaq: TXN) today declared a quarterly cash dividend of $1.52 per share of common stock, payable Nov. 10, 2026, to stockholders of record on Oct. 30, 2026.",
         note="Official release fetched; 2026-09-17 8-K was only a pre-announcement (contingent on October declaration)."),
    dict(ticker="QCOM", announcement_date="2026-10-21", amount_per_share="0.92", record_date="2026-12-03", payment_date="2026-12-17",
         source_url="https://investor.qualcomm.com/news-events/press-releases/news-details/2026/Qualcomm-Announces-Quarterly-Cash-Dividend-1703d4886/default.aspx",
         source_kind="issuer_press_release",
         quote="Qualcomm Incorporated (NASDAQ: QCOM) today announced a quarterly cash dividend of $0.92 per common share, payable on December 17, 2026, to stockholders of record at the close of business on December 3, 2026.",
         note="Official release dated 2026-10-21."),
    dict(ticker="CAT", announcement_date="2026-10-14", amount_per_share="1.63", record_date="2026-10-26", payment_date="2026-11-19",
         source_url="https://investors.caterpillar.com/news/news-details/2026/Caterpillar-Inc--Maintains-Dividend-6d7c77af4/default.aspx",
         source_kind="issuer_press_release",
         quote="The Board of Directors of Caterpillar Inc. (NYSE: CAT) voted to maintain the quarterly dividend of one dollar and sixty-three cents ($1.63) per share of common stock payable Nov. 19 to shareholders of record at the close of business Oct. 26.",
         note="Official release fetched."),
    dict(ticker="MO", announcement_date="2026-08-27", amount_per_share="1.11", record_date="2026-09-15", payment_date="2026-10-09",
         source_url="https://investor.altria.com/press-releases/news-details/2026/Altria-Increases-Quarterly-Dividend-to-1-11-Per-Share/default.aspx",
         source_kind="issuer_press_release",
         quote="Altria Group, Inc. (Altria) (NYSE: MO) today announced that our Board of Directors voted to increase our regular quarterly dividend by 4.7% to $1.11 per share versus the previous rate of $1.06 per share. The quarterly dividend is payable on October 9, 2026 to shareholders of record as of September 15, 2026.",
         note="Official release fetched; no later confirmed declaration in window."),
    dict(ticker="GIS", announcement_date="2026-11-16", amount_per_share="0.61", record_date="2027-01-11", payment_date="2027-02-01",
         source_url="https://investors.generalmills.com/press-releases/press-release-details/2026/General-Mills-Quarterly-Dividend-Declared/",
         source_kind="issuer_press_release",
         quote="The General Mills Board of Directors has declared a quarterly dividend at the prevailing rate of $0.61 per share, payable Feb. 1, 2027, to shareholders of record as of Jan. 11, 2027.",
         note="Release dated 2026-11-16; later than the 2026-09-29 declaration."),
    dict(ticker="CPB", announcement_date="2026-11-17", amount_per_share="0.25", record_date="2027-01-14", payment_date="2027-02-08",
         source_url="https://investor.thecampbellscompany.com/news-releases/news-release-details/campbells-company-declares-quarterly-dividend-5",
         source_kind="issuer_press_release",
         quote="The Board of Directors of The Campbell's Company (NASDAQ:CPB) (Campbell's) today declared a regular quarterly dividend on the company's capital stock of $0.25 per share. The quarterly dividend is payable February 8, 2027, to shareholders of record at the close of business as of January 14, 2027.",
         note="Release dated 2026-11-17; later than the 2026-09-03 dividend reset declaration."),
    dict(ticker="TJX", announcement_date="2026-09-16", amount_per_share="0.48", record_date="2026-11-12", payment_date="2026-12-03",
         source_url="https://investor.tjx.com/news-releases/news-release-details/tjx-companies-inc-announces-quarterly-common-stock-dividend-77",
         source_kind="issuer_press_release",
         quote="The TJX Companies, Inc. (NYSE: TJX) today announced the declaration of a quarterly dividend on its common stock of $.48 per share payable December 3, 2026, to shareholders of record on November 12, 2026.",
         note="Next declaration 2026-12-08 is outside the fixed window."),
    dict(ticker="HLT", announcement_date="2026-10-27", amount_per_share="0.15", record_date="2026-12-01", payment_date="2026-12-29",
         source_url="https://www.sec.gov/Archives/edgar/data/1585689/000158568926000049/0001585689-26-000049.txt",
         source_kind="sec_filing",
         quote="In October 2026, our board of directors authorized a regular quarterly cash dividend of $0.15 per share of common stock to be paid on December 29, 2026 to holders of record of our common stock as of the close of business on December 1, 2026.",
         note="8-K filed 2026-10-27; declaration date anchored to filing/publication date."),
    dict(ticker="ETN", announcement_date="2026-10-27", amount_per_share="1.10", record_date="2026-11-10", payment_date="2026-11-27",
         source_url="https://www.eaton.com/us/en-us/company/news-insights/news-releases/2026/eaton-declares-quarterly-dividend-payable-November-26.html",
         source_kind="issuer_press_release",
         quote="The Board of Directors of intelligent power management company Eaton (NYSE:ETN) today declared a quarterly dividend of $1.10 per ordinary share. The dividend is payable November 27, 2026, to shareholders of record at the close of business on November 10, 2026.",
         note="Official release dated 2026-10-27 (page URL says November-26)."),
    dict(ticker="PCAR", announcement_date="2026-09-17", amount_per_share="0.35", record_date="2026-11-11", payment_date="2026-12-02",
         source_url="https://investors.paccar.com/financial-news/news-details/2026/PACCAR-Declares-Regular-Quarterly-Cash-Dividend-f39403fcd/default.aspx",
         source_kind="issuer_press_release",
         quote="PACCAR Inc's Board of Directors today declared a regular quarterly cash dividend of thirty-five cents ($.35) per share, payable on December 2, 2026, to stockholders of record at the close of business on November 11, 2026.",
         note="Official release fetched. Next declaration 2026-12-08 is outside the fixed window."),
    dict(ticker="BAX", announcement_date="2026-10-28", amount_per_share="0.01", record_date="2026-11-27", payment_date="2027-01-04",
         source_url="https://www.sec.gov/Archives/edgar/data/10456/000001045626000004/0000010456-26-000004.txt",
         source_kind="sec_filing",
         quote="Effective October 28, 2026, the Company's Board of Directors declared a quarterly cash dividend of $0.01 per share ... The dividend is payable on January 4, 2027, to stockholders of record as of November 27, 2026.",
         note="8-K filed 2026-10-29 (items 2.02, 8.01, 9.01); declaration effective 2026-10-28."),
    dict(ticker="SO", announcement_date="2026-10-20", amount_per_share="0.76", record_date="2026-11-16", payment_date="2026-12-07",
         source_url="https://southerncompany.mediaroom.com/2026-10-20-Southern-Company-announces-quarterly-dividend",
         source_kind="issuer_press_release",
         quote="Southern Company today announced a regular quarterly dividend of 76 cents per share on the company's common stock, payable December 7, 2026, to shareholders of record as of November 16, 2026.",
         note="PRNewswire release dated 2026-10-20."),
    dict(ticker="GS", announcement_date="2026-10-12", amount_per_share="5.00", record_date="2026-12-02", payment_date="2026-12-30",
         source_url="https://www.sec.gov/Archives/edgar/data/886982/000088698226000529/a3q26gsearningsresults.htm",
         source_kind="sec_filing",
         quote="On October 12, 2026, the Board of Directors of The Goldman Sachs Group, Inc. declared a dividend of $5.00 per common share to be paid on December 30, 2026 to common shareholders of record on December 2, 2026.",
         note="Q3 2026 earnings exhibit 99.1 filed 2026-10-14 / 8-K 0000886982-26-000529."),
    dict(ticker="BLK", announcement_date="2026-11-18", amount_per_share="5.73", record_date="2026-12-08", payment_date="2026-12-22",
         source_url="https://ir.blackrock.com/news-and-events/press-releases/press-releases-details/2026/BlackRock-Declares-Quarterly-Dividend-of-5-73-on-Common-Stock-2a2ddcea5/",
         source_kind="issuer_press_release",
         quote="BlackRock, Inc. (NYSE:BLK) today announced that its Board of Directors has declared a quarterly cash dividend of $5.73 per share of common stock, payable December 22, 2026 to shareholders of record at the close of business on December 8, 2026.",
         note="Official release fetched."),
    dict(ticker="UPS", announcement_date="2026-11-04", amount_per_share="1.64", record_date="2026-11-16", payment_date="2026-12-03",
         source_url="https://about.ups.com/tw/zh/newsroom/press-releases/financials/ups-announces-quarterly-dividend7.html",
         source_kind="issuer_press_release",
         quote="UPS（NYSE:UPS）今天宣布所有发行在外的 A 股和 B 股配发每股 1.64 美元的定期季股利。股利应于 2026 年 12 月 3 日支付给 2026 年 11 月 16 日当天登记的股东。",
         note="Official UPS release dated 2026-11-04 (zh page); English release same event."),
    dict(ticker="TGT", announcement_date="2026-09-23", amount_per_share="1.16", record_date="2026-11-11", payment_date="2026-12-01",
         source_url="https://corporate.target.com/getmedia/3da067e6-43fa-4f04-9b66-670c24ec9319/target-corporation-declares-regular-quarterly-dividend-09-2026.pdf",
         source_kind="issuer_press_release",
         quote="The board of directors of Target Corporation (NYSE:TGT) has declared a quarterly dividend of $1.16 per common share. The dividend is payable December 1, 2026 to shareholders of record at the close of business November 11, 2026.",
         note="Official Target PDF release dated 2026-09-23."),
    dict(ticker="UNP", announcement_date="2026-11-23", amount_per_share="1.42", record_date="2026-12-04", payment_date="2026-12-30",
         source_url="https://www.up.com/press-releases/financial/4q26-dividend-declared-261123",
         source_kind="issuer_press_release",
         quote="The Board of Directors of Union Pacific Corporation (NYSE: UNP) has declared a quarterly dividend of $1.42 per share on the company's common stock, payable Dec. 30, 2026, to shareholders of record Dec. 4, 2026.",
         note="Official UP release dated 2026-11-23."),
    dict(ticker="LMT", announcement_date="2026-10-09", amount_per_share="3.60", record_date="2026-12-01", payment_date="2026-12-31",
         source_url="https://news.lockheedmartin.com/2026-10-09-Lockheed-Martin-Declares-Fourth-Quarter-2026-Dividend",
         source_kind="issuer_press_release",
         quote="The Lockheed Martin Corporation (NYSE: LMT) board of directors has authorized a fourth quarter 2026 dividend of $3.60 per share ... The dividend is payable on December 31, 2026, to holders of record as of the close of business on December 1, 2026.",
         note="Official release dated 2026-10-09."),
    dict(ticker="MDT", announcement_date="2026-12-03", amount_per_share="0.72", record_date="2026-12-23", payment_date="2027-01-15",
         source_url="https://news.medtronic.com/2026-12-03-Medtronic-announces-cash-dividend-for-third-quarter-of-fiscal-year-2027",
         source_kind="issuer_press_release",
         quote="The board of directors of Medtronic plc (NYSE:MDT) on Thursday, December 3, 2026, approved the company's cash dividend for the third quarter of fiscal year 2027 of $0.72 per ordinary share. ... The dividend is payable on January 15, 2027, to shareholders of record at the close of business on December 23, 2026.",
         note="Latest declaration in window; announcement date 2026-12-03."),
]


def main():
    COHORT_DIR.mkdir(parents=True, exist_ok=True)
    tickers = [e["ticker"] for e in EVENTS]
    assert len(tickers) == 20 and len(set(tickers)) == 20
    # validate against development registry / existing watchlists
    jglo = set((ROOT / "data/watchlists/jglo-us-46/universe.txt").read_text().split())
    prior = set()
    for f in ROOT.glob("data/watchlists/*/universe.txt"):
        if "holdout-20" in str(f):
            continue
        prior |= set(f.read_text().split())
    overlap = set(tickers) & (jglo | prior)
    assert not overlap, f"overlap with known cohorts: {overlap}"
    events = []
    for e in EVENTS:
        rec = date.fromisoformat(e["record_date"])
        ex, basis = derive_ex_date(rec, ())
        assert ex is not None, (e["ticker"], basis)
        row = {**e, "ex_date": ex.isoformat(), "ex_date_basis": basis, "currency": "USD",
               "currency_basis": "US domestic common cash dividend; USD",
               "event_id": f"{e['ticker']}-cash-dividend-{e['announcement_date']}",
               "family": "CASH_DIVIDEND"}
        events.append(row)
    (COHORT_DIR / "universe.txt").write_text("\n".join(tickers) + "\n")
    protocol = {
        "id": "us-dividend-holdout-20-2026-12-16",
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "kind": "entity holdout (unseen issuers, no JGLO IR registry / no manual IR leads)",
        "selection": "20 US-listed large/mid-cap dividend payers outside JGLO-46, outside all prior holdout/acceptance/feedback/research50/evidence-binding watchlists, and with zero ticker mentions in reports/tools/d2d/tests before selection; chosen from a pre-screened dividend-payer pool. Caveat: names were checked for a SEC-filed dividend declaration in 2026 so the reference could be built from SEC first-party filings; this biases the cohort toward SEC-disclosing issuers (easier than IR-only issuers).",
        "window": WINDOW,
        "event_scope": "Latest ordinary common cash dividend declared in the fixed window (declaration/publication date in window); special dividends and preferred/ADR distributions excluded.",
        "window_cutoff_examples": ["ABT 2026-12-11", "PCAR 2026-12-08", "TJX 2026-12-08", "GIS after 2026-12-07"] ,
        "ex_date_rule": "US T+1 contract rule (d2d.contract.derive_ex_date): ex-date = record date when it is an exchange business day; derived, not quoted.",
        "currency_rule": "USD (US domestic common dividend); explicit in issuer/SEC documents or established by the US contract.",
        "registry_condition": "Holdout tickers are absent from data/watchlists/jglo-us-46 (no IR home, no Q4 feed, no IR lead). CIK is resolved by the generic EDGAR identity master (data/security_master/us-identities.json, 10,400 symbols); discovery has no issuer IR routing, so SEC EDGAR (and XBRL) is the only first-party source path.",
        "reference_sources": "First-party SEC filings or issuer press releases; each event has source_url, quote, source_kind and note in data/us-dividend-holdout-20-gt.json.",
        "gt_file": "data/us-dividend-holdout-20-gt.json",
        "gt_db": "data/us-dividend-holdout-20.sqlite",
        "gt_csv": "data/us-dividend-holdout-20-gt.csv",
    }
    (COHORT_DIR / "protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=1) + "\n")
    gt = {"protocol": protocol, "events": events}
    gt_path = ROOT / "data/us-dividend-holdout-20-gt.json"
    gt_path.write_text(json.dumps(gt, ensure_ascii=False, indent=1) + "\n")
    with (ROOT / "data/us-dividend-holdout-20-gt.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["ticker", "event_id", "announcement_date", "amount_per_share", "currency", "ex_date", "record_date", "payment_date",
                    "ex_date_basis", "source_kind", "source_url", "quote", "note"])
        for e in events:
            w.writerow([e["ticker"], e["event_id"], e["announcement_date"], e["amount_per_share"], e["currency"], e["ex_date"],
                        e["record_date"], e["payment_date"], e["ex_date_basis"], e["source_kind"], e["source_url"], e["quote"], e["note"]])
    db_path = ROOT / "data/us-dividend-holdout-20.sqlite"
    if db_path.exists():
        db_path.unlink()
    db = connect(db_path)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for e in events:
        sec_id = f"US:{e['ticker']}:COMMON"
        db.execute("INSERT OR REPLACE INTO securities(id,ticker,exchange,share_class,issuer_id,valid_from,valid_to) VALUES(?,?,?,?,?,?,?)",
                   (sec_id, e["ticker"], None, "COMMON", None, None, None))
        db.execute("INSERT OR REPLACE INTO events(id,security_id,family,component,declaration_id,parent_event_id,state) VALUES(?,?,?,?,?,?,?)",
                   (e["event_id"], sec_id, "CASH_DIVIDEND", "regular", None, None, "signed"))
        dates = {"announcement_date": e["announcement_date"], "record_date": e["record_date"],
                 "payment_date": e["payment_date"], "ex_date": e["ex_date"],
                 "ex_date_basis": e["ex_date_basis"]}
        terms = {"amount_per_share": e["amount_per_share"], "currency": e["currency"],
                 "currency_basis": e["currency_basis"], "source_url": e["source_url"], "source_kind": e["source_kind"]}
        db.execute("INSERT OR REPLACE INTO event_versions(event_id,version,status,published_at,observed_at,dates,terms,change_reason) VALUES(?,?,?,?,?,?,?,?)",
                   (e["event_id"], 1, "announced", e["announcement_date"], now, json.dumps(dates, ensure_ascii=False),
                    json.dumps(terms, ensure_ascii=False), "holdout20 reference v1 (first-party URL + quote)"))
        db.execute("INSERT OR REPLACE INTO documents(id,url,publisher,source_type,published_at,captured_at,sha256,disclosure_family) VALUES(?,?,?,?,?,?,?,?)",
                   (hashlib.sha256((e["ticker"] + e["source_url"]).encode()).hexdigest(), e["source_url"],
                    "SEC" if e["source_kind"] == "sec_filing" else "issuer", e["source_kind"], e["announcement_date"], now, None, None))
        doc_id = hashlib.sha256((e["ticker"] + e["source_url"]).encode()).hexdigest()
        for field, value in (("announcement_date", e["announcement_date"]), ("amount_per_share", e["amount_per_share"]),
                             ("record_date", e["record_date"]), ("payment_date", e["payment_date"]),
                             ("ex_date", e["ex_date"]), ("currency", e["currency"])):
            db.execute("INSERT OR REPLACE INTO field_evidence(event_id,version,field,doc_id,span_start,span_end,quote,association) VALUES(?,?,?,?,?,?,?,?)",
                       (e["event_id"], 1, field, doc_id, None, None, e["quote"], "regular"))
    db.commit()
    db.close()
    # verify loader
    from tools.run_incident_tasks import load_incidents
    incidents = load_incidents(db_path, date.fromisoformat(WINDOW[0]), date.fromisoformat(WINDOW[1]))
    assert len(incidents) == 20 and all(set(x["core"]) == {"announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date", "currency"} for x in incidents)
    freeze = {"protocol": hashlib.sha256((COHORT_DIR / "protocol.json").read_bytes()).hexdigest(),
              "universe": hashlib.sha256((COHORT_DIR / "universe.txt").read_bytes()).hexdigest(),
              "gt_json": hashlib.sha256(gt_path.read_bytes()).hexdigest(),
              "gt_csv": hashlib.sha256((ROOT / "data/us-dividend-holdout-20-gt.csv").read_bytes()).hexdigest(),
              "gt_sqlite": hashlib.sha256(db_path.read_bytes()).hexdigest(),
              "frozen_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    (ROOT / "data/us-dividend-holdout-20-freeze.json").write_text(json.dumps(freeze, ensure_ascii=False, indent=1) + "\n")
    print("built holdout20:", len(events), "events;", len(incidents), "incidents; freeze", freeze["gt_json"][:16])


if __name__ == "__main__":
    main()
