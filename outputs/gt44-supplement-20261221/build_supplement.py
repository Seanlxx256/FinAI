"""Build the GT44 supplement candidate from the researched evidence.

This script never edits the v3.2 parent files. It writes a new announcement GT,
a new lifecycle GT, reports, a follow-up queue, and research return artifacts.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
REPO = Path(r"E:\work\_UBS\combined-ca-1218")
TASKS_PATH = Path(r"D:\Administrator\desktop\新建文件夹\ChatGPT\corporate action\outputs\gt44-search-handoff\tasks-44.json")
PARENT_GT = REPO / "data/ca-announcement-groundtruth-v3.2-required-restored-03.json"
PARENT_LIFECYCLE = REPO / "data/ca-lifecycle-groundtruth-v1.2-required-restored-03.json"
PARENT_POINTER = REPO / "data/ca-gt-maintenance-current.json"
NEW_VERSION = "ca-announcement-gt-v3.3-gt44-supplement-01"
NEW_LIFECYCLE_VERSION = "ca-lifecycle-gt-v1.3-gt44-supplement-01"
NEW_FILE = REPO / "data/ca-announcement-groundtruth-v3.3-gt44-supplement-01.json"
NEW_LIFECYCLE_FILE = REPO / "data/ca-lifecycle-groundtruth-v1.3-gt44-supplement-01.json"
NEW_REPORT = REPO / "reports/ca-gt74/gt44-supplement-01.json"
NEW_QUEUE = REPO / "data/ca-gt74/followup-queue-gt44-01.json"
NEW_DOC = REPO / "docs/ca-gt44-supplement-01.md"
CUTOFF = "2026-12-18"
RETRIEVED_AT = "2026-12-21"
VERSION_TAG = "gt44-supplement-01"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def dump(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256(p):
    h = hashlib.sha256()
    with Path(p).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def known(v):
    if not v:
        return False
    if v.get("status") == "NOT_APPLICABLE":
        return True
    return v.get("status") in ("PRESENT", "DERIVED") and v.get("value") not in (None, "", [], {})


def source_field(value, status, url, date, quote, **kwargs):
    d = {
        "value": value,
        "status": status,
        "source_url": url,
        "source_date": date,
        "source_basis": "subsequent_official_filing",
        "quote": quote,
    }
    d.update(kwargs)
    return d


def price(value, url, date, quote, **kwargs):
    return source_field(value, "PRESENT", url, date, quote, unit="USD per share", **kwargs)


def ratio(value, url, date, quote, original_value, **kwargs):
    return source_field(
        value, "PRESENT", url, date, quote,
        unit="ratio", original_value=original_value, original_unit="percent", **kwargs
    )


def stock_rate(value, url, date, quote, **kwargs):
    return source_field(value, "PRESENT", url, date, quote, unit="child shares per parent share", **kwargs)


def ticker(value, url, date, quote, **kwargs):
    return source_field(value, "PRESENT", url, date, quote, **kwargs)


tasks = load(TASKS_PATH)["tasks"]
task_by_id = {t["task_id"]: t for t in tasks}
parent = load(PARENT_GT)
parent_lifecycle = load(PARENT_LIFECYCLE)
parent_pointer = load(PARENT_POINTER)
assert sha256(PARENT_GT) == load(TASKS_PATH)["baseline_sha256"]
assert parent["schema_version"] == "ca-announcement-gt-v3.2-required-restored-03"
assert parent["reference_count"] == 221

refs = copy.deepcopy(parent["references"])
ref_by_id = {r["reference_id"]: r for r in refs}
parent_refs_before = copy.deepcopy(ref_by_id)
parent_ids_before = set(ref_by_id)
original_cumulative_before = {rid: copy.deepcopy(r.get("cumulative_fields")) for rid, r in ref_by_id.items()}

# ---------------------------------------------------------------------------
# Local source registry and hashes
# ---------------------------------------------------------------------------
url_to_local = {}
existing_meta = load(BASE / "existing_sources.json")
for rec in existing_meta.values():
    url_to_local[rec["url"]] = BASE / rec["raw"]
if (BASE / "buyback_10q_items.json").exists():
    for item in load(BASE / "buyback_10q_items.json"):
        url_to_local[item["url"]] = Path(item["raw"])
manual_local = {
    "https://www.sec.gov/Archives/edgar/data/1591890/000149315225024549/ex99-1.htm": "forward_sources/fgnx-20251121-ex99-1.htm",
    "https://www.sec.gov/Archives/edgar/data/1591890/000149315225023550/form10-q.htm": "forward_sources/fgnx-20250930.htm",
    "https://www.sec.gov/Archives/edgar/data/873860/000162828026071166/onit-20260930.htm": "forward_sources/onit-20260930.htm",
    "https://www.sec.gov/Archives/edgar/data/1576942/000162828026078436/sfix-20261031.htm": "forward_sources/sfix-20261031.htm",
    "https://www.sec.gov/Archives/edgar/data/1758730/000175873026000144/tw-20260930.htm": "forward_sources/tw-20260930.htm",
    "https://www.sec.gov/Archives/edgar/data/791963/000079196324000042/opy-20240630.htm": "forward_sources/opy-20240630.htm",
    "https://www.sec.gov/Archives/edgar/data/791963/000079196324000026/opy-20240331.htm": "forward_sources/opy-20240331.htm",
    "https://www.sec.gov/Archives/edgar/data/1915657/000162828026068615/dino-20261030.htm": "forward_sources/dino-20261030-8k.htm",
    "https://www.sec.gov/Archives/edgar/data/1915657/000162828026068615/dino-stockrepurchaseagreem.htm": "forward_sources/dino-stockrepurchaseagreem.htm",
    "https://www.sec.gov/Archives/edgar/data/1666700/000166670025000054/exhibit991boardapprovalofq.htm": "forward_sources/dd-20251015-ex991.htm",
    "https://www.sec.gov/Archives/edgar/data/1666700/000166670025000054/dd-20251015.htm": "forward_sources/dd-20251015-8k.htm",
    "https://www.sec.gov/Archives/edgar/data/1579091/000157909126000036/cart-20260331.htm": "forward_sources/cart-20260331.htm",
    "https://www.sec.gov/Archives/edgar/data/1772720/000162828025039617/spruearningsrelease-6302025.htm": "forward_sources/spru-q2-2025-er.htm",
    "https://www.sec.gov/Archives/edgar/data/1772720/000162828025051737/spru-20250930.htm": "forward_sources/spru-20250930.htm",
    "https://www.sec.gov/Archives/edgar/data/1772720/000162828026035176/spru-20260331.htm": "forward_sources/spru-20260331.htm",
    "https://www.sec.gov/Archives/edgar/data/1772720/000162828026073907/spru-20260930.htm": "forward_sources/spru-20260930.htm",
    "https://www.sec.gov/Archives/edgar/data/1771515/000177151525000090/go-20250329.htm": "forward_sources/go-20250329.htm",
    "https://www.sec.gov/Archives/edgar/data/1771515/000177151525000169/go-20250927.htm": "forward_sources/go-20250927.htm",
    "https://www.sec.gov/Archives/edgar/data/33213/000003321325000023/eqt-20250331.htm": "forward_sources/eqt-20250331.htm",
    "https://www.sec.gov/Archives/edgar/data/40729/000004072926000009/ally-20260331.htm": "forward_sources/000004072926000009_ally-20260331.htm.htm",
    "https://www.sec.gov/Archives/edgar/data/40729/000004072926000017/ally-20260630.htm": "forward_sources/000004072926000017_ally-20260630.htm.htm",
    "https://www.sec.gov/Archives/edgar/data/1714174/000171417425000195/bur-20251105xex992.htm": "forward_sources/bur-20251105-xex992.htm",
    "https://www.sec.gov/Archives/edgar/data/936528/000114036126035826/ef20081702_ex2-1.htm": "forward_sources/wafd-ex2-1.htm",
    "https://www.sec.gov/Archives/edgar/data/936528/000114036126041902/ny20083818x2_defm14a.htm": "forward_sources/wafd-defm14a.htm",
    "https://www.sec.gov/Archives/edgar/data/1570585/000119312524222946/d836957ddefm14a.htm": "forward_sources/lbtya-defm14a-2024.htm",
    "https://www.sec.gov/Archives/edgar/data/1570585/000157058524000283/summit-425filingxlibertygl.htm": "forward_sources/lbtya-425-20241015.htm",
    "https://www.sec.gov/Archives/edgar/data/40545/000119312522295436/d416221dex991.htm": "forward_sources/gehc-approval-20221130.htm",
    "https://www.sec.gov/Archives/edgar/data/866374/000086637426000048/axflexx121126_sporexhcappr.htm": "sources/9e391f96d93ad7e8.html",
}
for u, rel in manual_local.items():
    p = BASE / rel
    if p.exists():
        url_to_local[u] = p

doc_cache = {}


def doc_info(url):
    if url in doc_cache:
        return doc_cache[url]
    p = url_to_local.get(url)
    if p and Path(p).exists():
        rec = {
            "url": url,
            "sha256": sha256(p),
            "bytes": Path(p).stat().st_size,
            "local_path": str(Path(p).relative_to(BASE)),
            "retrieved_at": RETRIEVED_AT,
        }
    else:
        rec = {"url": url, "sha256": None, "bytes": None, "local_path": None, "retrieved_at": RETRIEVED_AT}
    doc_cache[url] = rec
    return rec


# ---------------------------------------------------------------------------
# Accepted new nodes
# ---------------------------------------------------------------------------
FGNX_URL = "https://www.sec.gov/Archives/edgar/data/1591890/000149315225024549/ex99-1.htm"
MQ_URL = "https://www.sec.gov/Archives/edgar/data/1522540/000152254026000038/mq-20260331.htm"
PD_URL = "https://www.sec.gov/Archives/edgar/data/1568100/000156810026000045/pd-20260731.htm"
ONIT_Q_URL = "https://www.sec.gov/Archives/edgar/data/873860/000162828026071166/onit-20260930.htm"
SFIX_URL = "https://www.sec.gov/Archives/edgar/data/1576942/000162828026078436/sfix-20261031.htm"
TW_URL = "https://www.sec.gov/Archives/edgar/data/1758730/000175873026000144/tw-20260930.htm"
OPY_URL = "https://www.sec.gov/Archives/edgar/data/791963/000079196324000042/opy-20240630.htm"
DINO_URL = "https://www.sec.gov/Archives/edgar/data/1915657/000162828026068615/dino-20261030.htm"
DD_URL = "https://www.sec.gov/Archives/edgar/data/1666700/000166670025000054/exhibit991boardapprovalofq.htm"

new_specs = [
    {
        "task_id": "CA-buyback_or_tender-02",
        "ref": "CA-buyback_or_tender-02-later-20251121",
        "date": "2025-11-21",
        "source_url": FGNX_URL,
        "form": "8-K",
        "accession": "0001493152-25-024549",
        "same": {
            "buyback_price": price(
                "$3.45 per share", FGNX_URL, "2025-11-21",
                "To date, these actions have resulted in the repurchase of 3.4 million common shares at an average price of approximately $3.45 per share.",
                precision="approx",
            ),
            "buyback_ratio": ratio(
                0.08, FGNX_URL, "2025-11-21",
                "Since commencing the buyback, we have repurchased 8% of our shares outstanding at a substantial discount to our net asset value while maintaining a strong ETH and cash balance,",
                "8%", as_of="2025-11-19",
            ),
        },
        "role": "FOLLOWUP_REQUIRED_COMPLETE",
        "event_match_basis": "Previously announced FG Nexus share buyback program (announced September 2025); 2025-11-20 release says repurchases commenced under that program.",
        "date_basis": "SEC 8-K filed 2025-11-21; accompanying release text dated 2025-11-20. SEC filing date used as the verified public-availability date.",
        "review_reason": "Added two execution facts tied to the previously announced buyback program: 3.4m shares at approximately $3.45 average and company-reported 8% of shares outstanding. The 2025-11-14 10-Q separately reported 6% of pre-program shares for 2.6m shares; the later 8-K is used and the earlier stage is recorded as an observation.",
    },
    {
        "task_id": "CA-buyback_or_tender-05",
        "ref": "CA-buyback_or_tender-05-later-20260505",
        "date": "2026-05-05",
        "source_url": MQ_URL,
        "form": "10-Q",
        "accession": "0001522540-26-000038",
        "same": {
            "buyback_price": price(
                "$4.49 per share", MQ_URL, "2026-05-05",
                "January 1 - 31, 2026 2,319 $ 4.49 2,319 $ 81,144; (1) On December 4, 2025, our Board of Directors authorized an additional share repurchase program of up to $100 million of the Company’s Class A common stock (the “December 2025 Share Repurchase Program”).",
                period="2026-01-01/2026-01-31", table_unit="thousands of shares",
            )
        },
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "event_match_basis": "The 10-Q purchase table is expressly attributed to the December 2025 Share Repurchase Program in footnote (1).",
        "date_basis": "Form 10-Q filing date.",
        "review_reason": "Accepted January 2026 monthly average purchase price under the December 2025 program; event-level ratio remains unresolved.",
    },
    {
        "task_id": "CA-buyback_or_tender-08",
        "ref": "CA-buyback_or_tender-08-later-20260827",
        "date": "2026-08-27",
        "source_url": PD_URL,
        "form": "10-Q",
        "accession": "0001568100-26-000045",
        "same": {
            "buyback_price": price(
                "$8.74 per share", PD_URL, "2026-08-27",
                "June 1 - 30, 2026 357,254 $ 8.74 357,254 96,879; (1) In May 2026, our Board of Directors authorized a stock repurchase program of up to $100.0 million of our common stock.",
                period="2026-06-01/2026-06-30",
            )
        },
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "event_match_basis": "The table's footnote identifies the May 2026 $100m program as the authorization for the reported repurchases.",
        "date_basis": "Form 10-Q filing date.",
        "review_reason": "Accepted June 2026 monthly average purchase price under the 2026 program; event-level ratio remains unresolved.",
    },
    {
        "task_id": "CA-buyback_or_tender-12",
        "ref": "CA-buyback_or_tender-12-later-20261105-10q",
        "date": "2026-11-05",
        "source_url": ONIT_Q_URL,
        "form": "10-Q",
        "accession": "0001628280-26-071166",
        "same": {
            "buyback_price": price(
                "$37.16 per share", ONIT_Q_URL, "2026-11-05",
                "During the three months ended September 30, 2026, we completed the repurchase of 162,184 shares of our common stock in the open market under this program at prevailing market prices for a total purchase price (inclusive of applicable fees, costs and expenses) of $6.0 million at an average price per share (excluding commissions) of $37.16.",
                period="2026-07-01/2026-09-30",
            )
        },
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "event_match_basis": "The 10-Q Note 14 identifies this as the additional $20.0 million program authorized June 1, 2026.",
        "date_basis": "Form 10-Q filing date.",
        "review_reason": "Accepted Q3 2026 average price under the June 1, 2026 program. The existing 6% ratio is not assigned to this event because it covers 457,971 shares across the February 2026 $10m program and the June 2026 $20m program.",
    },
    {
        "task_id": "CA-buyback_or_tender-13",
        "ref": "CA-buyback_or_tender-13-later-20261210",
        "date": "2026-12-10",
        "source_url": SFIX_URL,
        "form": "10-Q",
        "accession": "0001628280-26-078436",
        "same": {
            "buyback_price": price(
                "$2.59 per share", SFIX_URL, "2026-12-10",
                "August 30, 2026 - October 3, 2026 3,941,495 $ 2.51 3,941,495 $ 83,621 October 4, 2026 - October 31, 2026 3,192,658 $ 2.69 3,192,658 $ 74,958 Total 7,134,153 $ 2.59 7,134,153 $ 74,958; In January 2022, the Company’s Board of Directors authorized a share repurchase program to repurchase up to $150.0 million of our outstanding Class A common stock.",
                period="2026-08-02/2026-10-31",
            )
        },
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "event_match_basis": "The table reports repurchases under the publicly announced plans; the Note states the January 2022 $150m program was the program and the April 1, 2026 announcement resumed repurchases under it.",
        "date_basis": "Form 10-Q filing date.",
        "review_reason": "Accepted Q1 FY2027 total average price under the resumed 2022 program; ratio remains unresolved.",
    },
    {
        "task_id": "CA-buyback_or_tender-15",
        "ref": "CA-buyback_or_tender-15-later-20261029",
        "date": "2026-10-29",
        "source_url": TW_URL,
        "form": "10-Q",
        "accession": "0001758730-26-000144",
        "same": {
            "buyback_price": price(
                "$103.83 per share", TW_URL, "2026-10-29",
                "July 1, 2026 – July 31, 2026 102,194 $ 97.45 102,194 $ 324,331 August 1, 2026 – August 31, 2026 897,748 105.73 897,748 $ 229,409 September 1, 2026 – September 30, 2026 1,020,613 102.79 1,020,613 $ 124,503 Total 2,020,555 $ 103.83 2,020,555; (1) On February 5, 2026, our board of directors authorized the 2026 Share Repurchase Program for the purchase of up to $500.0 million of our Class A common stock, which became available beginning in May 2026, after completing the $300.0 million ... under the 2022 Share Repurchase Program.",
                period="2026-07-01/2026-09-30",
            )
        },
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "event_match_basis": "By Q3 2026 the 2022 program was exhausted and all Q3 purchases were under the 2026 program per footnote (1).",
        "date_basis": "Form 10-Q filing date.",
        "review_reason": "Accepted Q3 2026 total average price under the 2026 program; ratio remains unresolved.",
    },
    {
        "task_id": "CA-buyback_or_tender-19",
        "ref": "CA-buyback_or_tender-19-later-20240726",
        "date": "2024-07-26",
        "source_url": OPY_URL,
        "form": "10-Q",
        "accession": "0000791963-24-000042",
        "same": {
            "buyback_price": price(
                "$40.01 per share", OPY_URL, "2024-07-26",
                "Q2 2024 Total 23,102 $40.01 23,102 503,874; (1) None of the foregoing authorizations is subject to expiration.",
                period="2024-04-01/2024-06-30",
            )
        },
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "event_match_basis": "Q2 2024 purchases are post-March 2024 and are reported under Oppenheimer's publicly announced Share Repurchase Program; the March 2024 authorization supplemented that program.",
        "date_basis": "Form 10-Q filing date.",
        "review_reason": "Accepted Q2 2024 average price under the supplemented program. The approximately 5% disclosed on March 4, 2024 is an authorization percentage, not an actual repurchase ratio.",
    },
    {
        "task_id": "CA-buyback_or_tender-17",
        "ref": "CA-buyback_or_tender-17-later-20261030",
        "date": "2026-10-30",
        "source_url": DINO_URL,
        "form": "8-K",
        "accession": "0001628280-26-068615",
        "same": {
            "buyback_price": price(
                "$109.37 per share", DINO_URL, "2026-10-30",
                "The price per share to be paid by the Company under the Stock Purchase Agreement is $109.37 per share resulting in an aggregate purchase price of approximately $257 million.",
                period="2026-10-29", shares=2350000,
            )
        },
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "event_match_basis": "The 8-K states the repurchase is the twenty-third privately negotiated transaction with REH and is made pursuant to the $1.5 billion Share Repurchase Program authorized August 26, 2026.",
        "date_basis": "Form 8-K filing date.",
        "review_reason": "Accepted per-share price for the 2,350,000-share private repurchase under the August 2026 program; ratio denominator is not disclosed and no derived ratio is asserted.",
    },
    {
        "task_id": "CA-demerger-dd-11",
        "ref": "CA-demerger-dd-11-followup-20251015-qnity",
        "date": "2025-10-15",
        "source_url": DD_URL,
        "form": "8-K",
        "accession": "0001666700-25-000054",
        "same": {
            "stock_rate": stock_rate(
                {"child": 1, "parent": 2}, DD_URL, "2025-10-15",
                "Effective as of the distribution date, each DuPont stockholder will receive one (1) share of Qnity common stock for every two (2) shares of DuPont common stock held on the record date.",
            ),
            "child_ticker": ticker(
                "Q", DD_URL, "2025-10-15",
                "Following the separation and distribution, Qnity common stock is expected to begin “regular way” trading on the NYSE on Monday, November 3, 2025 under the symbol “Q”.",
            ),
        },
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "event_match_basis": "The 2025-10-15 release identifies the separation of the Electronics business, Qnity, as the previously announced separation; this is the later actual Qnity distribution under the 2024-05-22 separation announcement.",
        "date_basis": "Form 8-K filing date.",
        "review_reason": "Linked the actual Qnity event: 1 Qnity share for 2 DuPont shares, ticker Q on NYSE. Child trading currency and child_issuance semantics remain for contract decision; no generic child record was filled.",
    },
]

SOURCE_PUBLISHED = {
    "CA-buyback_or_tender-02-later-20251121": "Release dated 2025-11-20 (date precision); SEC 8-K accepted 2025-11-21 (date precision).",
    "CA-buyback_or_tender-05-later-20260505": "SEC 10-Q filing date 2026-05-05 (date precision; no intraday timestamp verified).",
    "CA-buyback_or_tender-08-later-20260827": "SEC 10-Q filing date 2026-08-27 (date precision).",
    "CA-buyback_or_tender-12-later-20261105-10q": "SEC 10-Q filing date 2026-11-05 (date precision).",
    "CA-buyback_or_tender-13-later-20261210": "SEC 10-Q filing date 2026-12-10 (date precision).",
    "CA-buyback_or_tender-15-later-20261029": "SEC 10-Q filing date 2026-10-29 (date precision).",
    "CA-buyback_or_tender-19-later-20240726": "SEC 10-Q filing date 2024-07-26 (date precision).",
    "CA-buyback_or_tender-17-later-20261030": "SEC 8-K filing date 2026-10-30; agreement dated 2026-10-29 (date precision).",
    "CA-demerger-dd-11-followup-20251015-qnity": "SEC 8-K filing date 2025-10-15 (date precision).",
}

# Insert new nodes into the GT.
added_refs = []
for spec in new_specs:
    t = task_by_id[spec["task_id"]]
    root = ref_by_id[spec["task_id"]]
    if spec["ref"] in ref_by_id:
        raise AssertionError("duplicate new reference " + spec["ref"])
    same = copy.deepcopy(spec["same"])
    node = {
        "reference_id": spec["ref"],
        "source_reference_id": root["reference_id"],
        "root_reference_id": root.get("root_reference_id", root["reference_id"]),
        "chain_id": root.get("chain_id", root["reference_id"]),
        "sequence": 0,
        "date_role": "subsequent_filing",
        "ticker": root["ticker"],
        "company": root["company"],
        "cik": root["cik"],
        "announcement_date": spec["date"],
        "announcement_date_basis": spec["date_basis"],
        "source_published_at": SOURCE_PUBLISHED.get(spec["ref"]),
        "action_type": root["action_type"],
        "engine_action_type": root["engine_action_type"],
        "subtype": root.get("subtype"),
        "market": root.get("market", "US"),
        "engine_applicable": root.get("engine_applicable", True),
        "engine_required_fields": copy.deepcopy(root["engine_required_fields"]),
        "engine_fields": {},
        "same_day_fields": same,
        "cumulative_fields": {},
        "field_updates": copy.deepcopy(same),
        "archive_fields": {},
        "missing_required_fields": [f for f in root["engine_required_fields"] if f not in same],
        "evidence": [
            {
                "field": f,
                "value": v.get("value"),
                "status": v.get("status"),
                "quote": v.get("quote"),
                "source_url": v.get("source_url"),
                "unit": v.get("unit"),
                "original_value": v.get("original_value"),
            }
            for f, v in same.items()
        ],
        "source": {
            "url": spec["source_url"],
            "form": spec["form"],
            "accession": spec["accession"],
            "source_type": "SEC",
            "source_tier": 1,
        },
        "source_policy": "SEC official filing only; targeted follow-up review",
        "v1_groundtruth_status": None,
        "review_status": "gap_fields_reviewed",
        "economic_event_id": root.get("economic_event_id", root["reference_id"]),
        "payload_semantics": "independent_document_fields",
        "gt_node_role": spec["role"],
        "extension_selection": "gt44_forward_gap_review_01",
        "gt44_origin": VERSION_TAG,
        "review_reason": spec["review_reason"],
    }
    # Inherit root engine fields and apply the new document-specific values.
    ef = copy.deepcopy(root["engine_fields"])
    ef.update(copy.deepcopy(same))
    node["engine_fields"] = ef
    # Sequence among the event chain by date and whether the node is new.
    chain = [r for r in refs if r.get("economic_event_id") == root.get("economic_event_id")]
    chain.append(node)
    chain.sort(key=lambda r: (r["announcement_date"], 1 if r["reference_id"] in [s["ref"] for s in new_specs] else 0, r.get("sequence") or 0, r["reference_id"]))
    for i, r in enumerate(chain, 1):
        if r["reference_id"] == node["reference_id"]:
            node["sequence"] = i
            break
    refs.append(node)
    ref_by_id[node["reference_id"]] = node
    added_refs.append(node)

# ---------------------------------------------------------------------------
# Existing-node review conclusions
# ---------------------------------------------------------------------------
# helper to update a field consistently through a node's field dictionaries
def replace_field(node, field, new_value):
    for key in ("same_day_fields", "engine_fields", "field_updates", "cumulative_fields"):
        if key in node and field in node[key]:
            node[key][field] = copy.deepcopy(new_value)
    if "evidence" in node:
        for e in node["evidence"]:
            if e.get("field") == field:
                e["value"] = new_value.get("value")
                e["status"] = new_value.get("status")
                e["unit"] = new_value.get("unit")
                e["original_value"] = new_value.get("original_value")
                e["quote"] = new_value.get("quote", e.get("quote"))
                e["source_url"] = new_value.get("source_url", e.get("source_url"))
                e["source_date"] = new_value.get("source_date")
    return node


existing_specs = {
    "CA-buyback_or_tender-07-later-20241031": {
        "task_id": "CA-buyback_or_tender-07",
        "decision": "ACCEPTED",
        "review_status": "gap_fields_reviewed",
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "fields": ["buyback_price"],
        "reason": "Reviewed 2024-10-31 official earnings release: the $11.79 average is for the initial $30m of the August 2024 Share Repurchase Program (2,545,402 shares). Accepted.",
    },
    "CA-buyback_or_tender-07-later-20251118": {
        "task_id": "CA-buyback_or_tender-07",
        "decision": "ACCEPTED",
        "review_status": "gap_fields_reviewed",
        "role": "FOLLOWUP_REQUIRED_COMPLETE",
        "fields": ["buyback_ratio"],
        "reason": "Reviewed 2025-11-18 official earnings release: August 2024-to-date spent $60m to repurchase ~4.4m shares, company-reported approximately 6% of current issued and outstanding shares. This is the same August 2024 program. Normalized to ratio 0.06; denominator basis is company-reported current shares, not independently re-derived.",
        "normalize_ratio": {
            "value": 0.06,
            "unit": "ratio",
            "original_value": "approximately 6%",
            "original_unit": "percent",
            "quote": "From August 2024 to date, the Company has used $60.0 million in available cash resources to repurchase and retire approximately 4.4 million shares of common stock, representing approximately 6% of the Company’s current issued and outstanding shares.",
            "source_url": "https://www.sec.gov/Archives/edgar/data/1937653/000119312525285259/d851143dex991.htm",
            "source_date": "2025-11-18",
        },
    },
    "CA-buyback_or_tender-09-later-20261102": {
        "task_id": "CA-buyback_or_tender-09",
        "decision": "ACCEPTED",
        "review_status": "gap_fields_reviewed",
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "fields": ["buyback_price"],
        "reason": "Reviewed existing 2026-11-02 earnings exhibit: 0.4m shares at average $36.39, exclusive of commissions and excise tax, under the share repurchase program. Price accepted; ratio not disclosed on this event.",
    },
    "CA-merger-14-u1": {
        "task_id": "CA-merger-14",
        "decision": "ACCEPTED",
        "review_status": "gap_fields_reviewed",
        "role": "FOLLOWUP_REQUIRED_COMPLETE",
        "fields": ["stock_term"],
        "reason": "Reviewed 2025-02-28 closing 8-K: final exchange ratio 0.03552 and $2.75 cash per Matterport share after the collar calculation; accepted. Full event required-field set now present.",
    },
    "CA-rights-01-later-20240306": {
        "task_id": "CA-rights-01",
        "decision": "ACCEPTED",
        "review_status": "gap_fields_reviewed",
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "fields": ["subscription_price"],
        "reason": "Reviewed 2024-03-06 pricing release: each right permits purchase of 0.2858 shares at $0.70 per whole share; accepted. Ex-date remains pending and was not searched in this round.",
    },
    "CA-demerger_or_spin_off-05-u1": {
        "task_id": "CA-demerger_or_spin_off-05",
        "decision": "ACCEPTED",
        "review_status": "gap_fields_reviewed",
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "fields": ["stock_rate", "ex_date"],
        "reason": "Reviewed 2024-10-02 completion 8-K: two CURB shares for every one SITC share and ex-date October 1, 2024. Stock rate accepted; child currency and child issuance remain contract decisions.",
    },
    "CA-buyback_or_tender-01-review02-20261102": {
        "task_id": "CA-buyback_or_tender-01",
        "decision": "RECONFIRMED",
        "review_status": "gap_fields_reviewed",
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "fields": [],
        "reason": "Rechecked existing ASR review: $100m ASR, initial ~2.59m shares, final settlement expected Q1 2027. No final price/shares by cutoff; no change.",
    },
    "CA-buyback_or_tender-20-review02-20240502": {
        "task_id": "CA-buyback_or_tender-20",
        "decision": "RECONFIRMED",
        "review_status": "gap_fields_reviewed",
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "fields": ["buyback_price"],
        "reason": "Rechecked existing 2024-05-02 10-Q: final ASR settlement total 0.8m shares at average $62.09. Price already accepted; no ratio denominator is stated for the pre-repurchase share count.",
    },
    "CA-buyback_or_tender-16-review02-20260226": {
        "task_id": "CA-buyback_or_tender-16",
        "decision": "RECONFIRMED",
        "review_status": "gap_fields_reviewed",
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "fields": [],
        "reason": "Rechecked existing review: ASR completed January 2026 and total 5,910,970 shares (5,357,621 initial + 553,349 final) are disclosed; price would require an unauthorized derivation and buyback_ratio denominator is not defined. No required field changed.",
    },
    "CA-buyback_or_tender-12-later-20261105": {
        "task_id": "CA-buyback_or_tender-12",
        "decision": "FLAGGED_CONFLICT",
        "review_status": "requires_adjudication",
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "fields": [],
        "reason": "The asserted 6% covers 457,971 shares cumulatively through 2026-09-30. Q3 2026 10-Q shows 242,753 shares repurchased under the February 2026 $10m program plus 215,218 shares under the June 2026 $20m program; the 6% cannot be assigned solely to the June 2026 event. The node is flagged and not used for event-level ratio completion.",
        "conflict": {
            "field": "buyback_ratio",
            "candidate_value": "6%",
            "candidate_source_url": "https://www.sec.gov/Archives/edgar/data/873860/000149315226050043/ex99-1.htm",
            "decomposition_source_url": ONIT_Q_URL,
            "components": {
                "february_2026_program_shares": 242753,
                "june_2026_program_shares_through_2026_09_30": 215218,
                "sum": 457971,
            },
        },
    },
    "CA-buyback_or_tender-18-later-20250515": {
        "task_id": "CA-buyback_or_tender-18",
        "decision": "FLAGGED_CONFLICT",
        "review_status": "requires_adjudication",
        "role": "FOLLOWUP_REQUIRED_PARTIAL",
        "fields": [],
        "reason": "The $2.70 average in the 2025-05-15 Q1 2025 release relates to the prior share repurchase program during Q1 2025, before the new program announced 2025-05-14 became effective on 2025-05-15. It cannot be assigned to the new program. Q2 2025 $2.10 is also before or at the transition and not clearly attributable; Q3 2025, Q1 2026, and Q3 2026 10-Qs report no repurchases. Existing node flagged.",
        "conflict": {
            "field": "buyback_price",
            "candidate_value": "$2.70",
            "candidate_source_url": "https://www.sec.gov/Archives/edgar/data/1772720/000162828025025996/spruearningsrelease-3312025.htm",
            "new_program_announcement_url": "https://www.sec.gov/Archives/edgar/data/1772720/000162828025025332/pressrelease_sprucepoweran.htm",
            "later_no_repurchase_sources": [
                "https://www.sec.gov/Archives/edgar/data/1772720/000162828025051737/spru-20250930.htm",
                "https://www.sec.gov/Archives/edgar/data/1772720/000162828026035176/spru-20260331.htm",
                "https://www.sec.gov/Archives/edgar/data/1772720/000162828026073907/spru-20260930.htm",
            ],
        },
    },
}

for rid, spec in existing_specs.items():
    node = ref_by_id[rid]
    node["review_status"] = spec["review_status"]
    node["gt_node_role"] = spec["role"]
    node["review_reason"] = spec["reason"]
    node["gt44_review"] = {
        "version": VERSION_TAG,
        "decision": spec["decision"],
        "fields": spec["fields"],
        "task_id": spec["task_id"],
    }
    if spec["decision"] == "FLAGGED_CONFLICT":
        node["gt44_review"]["conflict"] = spec.get("conflict")
    if "normalize_ratio" in spec:
        norm = spec["normalize_ratio"]
        new_ratio = source_field(
            norm["value"], "PRESENT", norm["source_url"], norm["source_date"], norm["quote"],
            unit=norm["unit"], original_value=norm["original_value"], original_unit=norm["original_unit"],
        )
        replace_field(node, "buyback_ratio", new_ratio)
        node["gt44_review"]["normalization"] = {
            "field": "buyback_ratio",
            "old_value": "approximately 6%",
            "new_value": 0.06,
            "reason": "Normalized percent representation to 0-1 ratio per GT contract; source unchanged.",
        }

# ---------------------------------------------------------------------------
# Helpers for event-level completeness and cumulative fields
# ---------------------------------------------------------------------------
ACCEPTED_REVIEW = {"source_reviewed", "gap_fields_reviewed"}


def chain_nodes(root):
    return sorted(
        [r for r in refs if (r.get("root_reference_id") or r["reference_id"]) == root["reference_id"] or r["reference_id"] == root["reference_id"]],
        key=lambda r: (r["announcement_date"], r.get("sequence") or 0, r["reference_id"]),
    )


def merge_event(root, through=None, include_all_dates=False):
    merged = copy.deepcopy(root.get("engine_fields", {}))
    for node in chain_nodes(root):
        if node is root:
            continue
        if through is not None and node["announcement_date"] > through:
            continue
        if node.get("review_status") not in ACCEPTED_REVIEW:
            continue
        for field, val in node.get("same_day_fields", {}).items():
            if known(val):
                merged[field] = copy.deepcopy(val)
    return merged


def event_summary(root):
    merged = merge_event(root)
    required = root.get("engine_required_fields", [])
    initial_missing = [f for f in required if not known(root.get("engine_fields", {}).get(f, {}))]
    pending = [f for f in required if not known(merged.get(f, {}))]
    pending_non_ex = [f for f in pending if f != "ex_date"]
    accepted_nodes = [
        n for n in chain_nodes(root)
        if n is not root and n.get("review_status") in ACCEPTED_REVIEW and n.get("same_day_fields")
    ]
    completion_date = None
    if accepted_nodes:
        completion_date = max(n["announcement_date"] for n in accepted_nodes if n.get("same_day_fields"))
    return {
        "merged": merged,
        "initial_missing": initial_missing,
        "pending": pending,
        "pending_non_ex": pending_non_ex,
        "non_ex_complete": not pending_non_ex,
        "full_complete": not pending,
        "completion_date": completion_date,
    }


# Recompute cumulative fields for new and explicitly reviewed accepted nodes.
for node in refs:
    if node["reference_id"] in parent_ids_before:
        # Only update the nodes we reviewed/accepted; leave other baseline views untouched.
        if node.get("review_status") not in ACCEPTED_REVIEW:
            continue
        if node["reference_id"] not in existing_specs:
            continue
        if node["reference_id"] in ("CA-buyback_or_tender-01-review02-20261102", "CA-buyback_or_tender-20-review02-20240502", "CA-buyback_or_tender-16-review02-20260226"):
            # Reconfirmed nodes keep their existing cumulative view; no new field facts.
            continue
    root = ref_by_id[node.get("root_reference_id") or node["reference_id"]]
    node["cumulative_fields"] = merge_event(root, through=node["announcement_date"])
    if node["reference_id"] == "CA-merger-14-u1":
        # The old u1 cumulative contained only stock_term; the event view is complete now.
        node["cumulative_fields"] = merge_event(root)

# Conflicted candidate values must not be represented as known event-level values.
for rid, spec in existing_specs.items():
    if spec["decision"] == "FLAGGED_CONFLICT" and spec.get("conflict"):
        node = ref_by_id[rid]
        field = spec["conflict"].get("field")
        node["cumulative_fields"][field] = {
            "value": None,
            "status": "UNRESOLVED",
            "source_url": spec["conflict"].get("candidate_source_url") or node.get("source", {}).get("url"),
            "source_date": node.get("announcement_date"),
            "source_basis": "gt44_conflict_review",
            "candidate_value": spec["conflict"].get("candidate_value"),
            "review_basis": spec["reason"],
        }

# ---------------------------------------------------------------------------
# Research status/observations per task
# ---------------------------------------------------------------------------
RESEARCH_STATUS = {
    "CA-buyback_or_tender-01": "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE",
    "CA-buyback_or_tender-02": "FOUND_NON_EX_COMPLETE",
    "CA-buyback_or_tender-03": "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE",
    "CA-buyback_or_tender-04": "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE",
    "CA-buyback_or_tender-05": "FOUND_FOLLOWUP_PARTIAL",
    "CA-buyback_or_tender-06": "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE",
    "CA-buyback_or_tender-07": "FOUND_NON_EX_COMPLETE",
    "CA-buyback_or_tender-08": "FOUND_FOLLOWUP_PARTIAL",
    "CA-buyback_or_tender-09": "FOUND_FOLLOWUP_PARTIAL",
    "CA-buyback_or_tender-10": "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE",
    "CA-buyback_or_tender-11": "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE",
    "CA-buyback_or_tender-12": "FOUND_FOLLOWUP_PARTIAL",
    "CA-buyback_or_tender-13": "FOUND_FOLLOWUP_PARTIAL",
    "CA-buyback_or_tender-14": "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE",
    "CA-buyback_or_tender-15": "FOUND_FOLLOWUP_PARTIAL",
    "CA-buyback_or_tender-16": "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE",
    "CA-buyback_or_tender-17": "FOUND_FOLLOWUP_PARTIAL",
    "CA-buyback_or_tender-18": "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE",
    "CA-buyback_or_tender-19": "FOUND_FOLLOWUP_PARTIAL",
    "CA-buyback_or_tender-20": "REVIEWED_EXISTING_NODE",
    "CA-demerger_or_spin_off-02": "NEEDS_CONTRACT_DECISION",
    "CA-demerger_or_spin_off-05": "NEEDS_CONTRACT_DECISION",
    "CA-demerger_or_spin_off-07": "NEEDS_CONTRACT_DECISION",
    "CA-demerger_or_spin_off-08": "NEEDS_CONTRACT_DECISION",
    "CA-demerger_or_spin_off-09": "NEEDS_CONTRACT_DECISION",
    "CA-demerger_or_spin_off-10": "NEEDS_CONTRACT_DECISION",
    "CA-demerger-hon-solstice-2024-10-08": "NEEDS_CONTRACT_DECISION",
    "CA-demerger-ge-healthcare-2021-11-09": "NEEDS_CONTRACT_DECISION",
    "CA-demerger-ge-vernova-2021-11-09": "NEEDS_CONTRACT_DECISION",
    "CA-demerger-dd-11": "NEEDS_CONTRACT_DECISION",
    "CA-merger-02": "NEEDS_CONTRACT_DECISION",
    "CA-merger-06": "NEEDS_CONTRACT_DECISION",
    "CA-merger-08": "NEEDS_CONTRACT_DECISION",
    "CA-merger-14": "FOUND_NON_EX_COMPLETE",
    "CA-rights-01": "FOUND_NON_EX_COMPLETE",
    "CA-roc-01": "NEEDS_CONTRACT_DECISION",
    "CA-roc-02": "NEEDS_CONTRACT_DECISION",
    "CA-roc-03": "NEEDS_CONTRACT_DECISION",
    "CA-roc-04": "NEEDS_CONTRACT_DECISION",
    "CA-roc-05": "NEEDS_CONTRACT_DECISION",
    "CA-roc-07": "NEEDS_CONTRACT_DECISION",
    "CA-roc-08": "NEEDS_CONTRACT_DECISION",
    "CA-roc-09": "NEEDS_CONTRACT_DECISION",
    "CA-roc-10": "NEEDS_CONTRACT_DECISION",
}

# Evidence sources for task observations (short).
OBS = {
    "CA-buyback_or_tender-01": [
        {"note": "ASR of $100m entered 2026-10-29; initial delivery ~2.59m shares; final settlement expected Q1 2027. No final price/shares by cutoff.", "sources": ["https://www.sec.gov/Archives/edgar/data/1808834/000180883426000126/prg-20261029.htm"]}
    ],
    "CA-buyback_or_tender-02": [
        {"note": "The 2025-11-21 8-K reports 3.4m shares repurchased under the previously announced program at approximately $3.45 average and 8% of shares outstanding. The earlier 2025-11-14 10-Q reports 2.6m shares / approximately 6% of pre-program shares.", "sources": [FGNX_URL, "https://www.sec.gov/Archives/edgar/data/1591890/000149315225023550/form10-q.htm"]}
    ],
    "CA-buyback_or_tender-03": [
        {"note": "New $30m program authorized 2026-09-11 and effective 2026-11-01. Through 2026-09-10, 1,607,323 shares / ~$21m were repurchased under the 2025 program; the 2026-11-13 Q3 table also covers July-September 2026 before the new program's effective date. No execution under the new program by cutoff.", "sources": ["https://www.sec.gov/Archives/edgar/data/1494582/000143774926030118/bomn20260910_8k.htm", "https://www.sec.gov/Archives/edgar/data/1494582/000143774926036870/bomn20260930_10q.htm"]}
    ],
    "CA-buyback_or_tender-04": [
        {"note": "The 2026-10-28 release completed the 2025 program (about 1.16m shares at $86.31) and announced a new $100m program. The old program's price/ratio must not be used for the new authorization; no execution under the new program by cutoff.", "sources": ["https://www.sec.gov/Archives/edgar/data/1116942/000119312526434993/d28453dex991.htm"]}
    ],
    "CA-buyback_or_tender-05": [
        {"note": "Accept January 2026 monthly average of $4.49 under the December 2025 program (table values in thousands of shares). Ratio not disclosed.", "sources": [MQ_URL]}
    ],
    "CA-buyback_or_tender-06": [
        {"note": "Reviewed 2025-11-05 investor presentation: management says it is not convinced share buybacks are prudent and frames a $200m buyback as a hypothetical use of debt. No execution disclosure found in checked SEC filings through cutoff.", "sources": ["https://www.sec.gov/Archives/edgar/data/1714174/000171417425000195/bur-20251105xex992.htm"]}
    ],
    "CA-buyback_or_tender-07": [
        {"note": "Both facts tie to the August 2024 $60m program: initial $30m completed at $11.79 (2,545,402 shares); by 2025-11-18 the program had used $60m for ~4.4m shares, company-reported approximately 6% of current shares. Ratio normalized to 0.06.", "sources": ["https://www.sec.gov/Archives/edgar/data/1937653/000193765324000049/exhibit991q3_2024xpressxre.htm", "https://www.sec.gov/Archives/edgar/data/1937653/000119312525285259/d851143dex991.htm"]}
    ],
    "CA-buyback_or_tender-08": [
        {"note": "Accept June 2026 monthly average of $8.74 under the May 2026 program. Ratio not disclosed.", "sources": [PD_URL]}
    ],
    "CA-buyback_or_tender-09": [
        {"note": "Existing 2026-11-02 earnings exhibit reports 0.4m shares for $14.4m at $36.39 average under the repurchase program. Price accepted; ratio not disclosed on this event.", "sources": ["https://www.sec.gov/Archives/edgar/data/1538379/000162828026068884/earningsrelease93026.htm"]}
    ],
    "CA-buyback_or_tender-10": [
        {"note": "Q1 and Q2 2026 10-Qs show common stock repurchase cash outflows of $147m and $148m but no share count or average price; no ratio/price basis in checked filings.", "sources": ["https://www.sec.gov/Archives/edgar/data/40729/000004072926000009/ally-20260331.htm", "https://www.sec.gov/Archives/edgar/data/40729/000004072926000017/ally-20260630.htm"]}
    ],
    "CA-buyback_or_tender-11": [
        {"note": "Q1 2025 10-Q states no equity securities were repurchased in Q1 2025; later 2025 10-Q/10-K and ARS reviewed in the search receipts did not provide a program-specific average price or actual ratio for this extension.", "sources": ["https://www.sec.gov/Archives/edgar/data/33213/000003321325000023/eqt-20250331.htm"]}
    ],
    "CA-buyback_or_tender-12": [
        {"note": "Q3 2026 10-Q reports 162,184 shares at $37.16 average under the June 2026 $20m program. The existing 6% covers 457,971 shares across the February 2026 and June 2026 programs and is flagged, not used.", "sources": [ONIT_Q_URL, "https://www.sec.gov/Archives/edgar/data/873860/000149315226050043/ex99-1.htm"]}
    ],
    "CA-buyback_or_tender-13": [
        {"note": "Q1 FY2027 10-Q reports 7,134,153 shares at $2.59 average under the January 2022 program after the April 2026 resumption. Ratio not disclosed.", "sources": [SFIX_URL]}
    ],
    "CA-buyback_or_tender-14": [
        {"note": "Q1 2025 10-Q reports no repurchases in the quarter; Q3 2025 10-Q reports $100m remaining under the 2024 program. No execution fields through the checked window.", "sources": ["https://www.sec.gov/Archives/edgar/data/1771515/000177151525000090/go-20250329.htm", "https://www.sec.gov/Archives/edgar/data/1771515/000177151525000169/go-20250927.htm"]}
    ],
    "CA-buyback_or_tender-15": [
        {"note": "Q3 2026 10-Q reports all Q3 purchases under the 2026 program after the 2022 program was exhausted: 2,020,555 shares at $103.83 average. Ratio not disclosed.", "sources": [TW_URL]}
    ],
    "CA-buyback_or_tender-16": [
        {"note": "The $250m ASR completed in January 2026; final total 5,910,970 shares (5,357,621 initial + 553,349 final). Price would require a calculation, and the pre-repurchase denominator is not defined; existing review remains partial.", "sources": ["https://www.sec.gov/Archives/edgar/data/1579091/000157909126000036/cart-20260331.htm"]}
    ],
    "CA-buyback_or_tender-17": [
        {"note": "The 2026-10-30 8-K reports a private repurchase of 2,350,000 shares from REH at $109.37 under the August 26, 2026 $1.5b program. Ratio denominator not disclosed; no derived ratio.", "sources": [DINO_URL, "https://www.sec.gov/Archives/edgar/data/1915657/000162828026068615/dino-stockrepurchaseagreem.htm"]}
    ],
    "CA-buyback_or_tender-18": [
        {"note": "The new $50m program began 2025-05-15 after the old program expired. Q1 2025 $2.70 and Q2 2025 $2.10 are old-program/transition facts; Q3 2025, Q1 2026 and Q3 2026 10-Qs report no repurchases. Existing $2.70 node flagged.", "sources": ["https://www.sec.gov/Archives/edgar/data/1772720/000162828025025332/pressrelease_sprucepoweran.htm", "https://www.sec.gov/Archives/edgar/data/1772720/000162828025025996/spruearningsrelease-3312025.htm", "https://www.sec.gov/Archives/edgar/data/1772720/000162828025039617/spruearningsrelease-6302025.htm", "https://www.sec.gov/Archives/edgar/data/1772720/000162828025051737/spru-20250930.htm", "https://www.sec.gov/Archives/edgar/data/1772720/000162828026035176/spru-20260331.htm", "https://www.sec.gov/Archives/edgar/data/1772720/000162828026073907/spru-20260930.htm"]}
    ],
    "CA-buyback_or_tender-19": [
        {"note": "Q2 2024 10-Q reports 23,102 shares at $40.01 average under the publicly announced Share Repurchase Program. The March 2024 approximately 5% is authorization, not actual ratio.", "sources": [OPY_URL, "https://www.sec.gov/Archives/edgar/data/791963/000079196324000020/opy-20240304.htm"]}
    ],
    "CA-buyback_or_tender-20": [
        {"note": "2024 ASR completed 2024-03-18; existing 10-Q reports 0.8m shares at $62.09 average. Price reconfirmed; ratio denominator pre-repurchase is not established.", "sources": ["https://www.sec.gov/Archives/edgar/data/917273/000091727324000088/rmbs-20240331.htm"]}
    ],
    "CA-demerger_or_spin_off-02": [
        {"note": "Dec 11, 2026 approval sets 1 Axiom share per 1 Flex share, Nasdaq ticker AXM, distribution expected Jan 4, 2027. Stock rate/ticker were already reviewed; child trading currency and child_issuance require contract decision.", "sources": ["https://www.sec.gov/Archives/edgar/data/866374/000086637426000048/axflexx121126_sporexhcappr.htm"]}
    ],
    "CA-demerger_or_spin_off-05": [
        {"note": "2024-10-02 completion 8-K reports 2 CURB shares for every 1 SITC share and ex-date October 1, 2024. Child currency and child_issuance require contract decision.", "sources": ["https://www.sec.gov/Archives/edgar/data/894315/000119312524231147/d104351d8k.htm"]}
    ],
    "CA-demerger_or_spin_off-07": [
        {"note": "May 13, 2026 approval: 1 FDXF share per 2 FDX shares, NYSE listing. Child currency/issuance require contract decision.", "sources": ["https://investors.fedex.com/news-and-events/investor-news/investor-news-details/2026/FedEx-Board-of-Directors-Approves-Spin-off-of-FedEx-Freight/default.aspx"]}
    ],
    "CA-demerger_or_spin_off-08": [
        {"note": "Root 2024-06-03 release: 1 GRAL share per 6 ILMN shares, Nasdaq listing, ex-date 2024-06-25. Child currency/issuance require contract decision.", "sources": ["https://www.sec.gov/Archives/edgar/data/1110803/000119312524153239/d700243d8k.htm"]}
    ],
    "CA-demerger_or_spin_off-09": [
        {"note": "June 5, 2026 approval: 1 HONA share per 2 HON shares, Nasdaq listing, distribution expected June 29, 2026. Child currency/issuance require contract decision.", "sources": ["https://www.honeywell.com/us/en/news/press-releases/2026/06/honeywell-board-of-directors-sets-record-date-and-announces-expected-timing-for-spin-off-of-honeywell-aerospace-and-honeywell-reverse-stock-split"]}
    ],
    "CA-demerger_or_spin_off-10": [
        {"note": "Sunrise spin-off: LBTYA Class A/C receive 1 Sunrise Class A share per 5 (initially in ADS form SNRE, Nasdaq); LBTYB receives 2 Sunrise Class B shares per 1. SUNN is the SIX ordinary line (CHF); SNRE is the Nasdaq ADS (USD). Multiple parent classes and both child venues make scalar stock_rate/child_ticker/child_ccy ambiguous; child_issuance is also undefined.", "sources": ["https://www.sec.gov/Archives/edgar/data/1570585/000119312524222946/d836957ddefm14a.htm", "https://www.sec.gov/Archives/edgar/data/1570585/000157058524000283/summit-425filingxlibertygl.htm"]}
    ],
    "CA-demerger-hon-solstice-2024-10-08": [
        {"note": "Oct 1, 2025 approval: 1 SOLS share per 4 HON shares, Nasdaq listing, distribution expected October 30, 2025. Child currency/issuance require contract decision.", "sources": ["https://www.honeywell.com/us/en/news/press-releases/2025/10/honeywell-board-of-directors-sets-record-date-and-announces-expected-timing-for-spin-off-of-solstice-advanced-materials"]}
    ],
    "CA-demerger-ge-healthcare-2021-11-09": [
        {"note": "Nov 30, 2022 SEC approval release: 1 GEHC share per 3 GE shares, Nasdaq listing, distribution January 3, 2023. Child currency/issuance require contract decision.", "sources": ["https://www.sec.gov/Archives/edgar/data/40545/000119312522295436/d416221dex991.htm"]}
    ],
    "CA-demerger-ge-vernova-2021-11-09": [
        {"note": "Feb 29, 2024 approval: 1 GEV share per 4 GE shares, NYSE listing. Child currency/issuance require contract decision.", "sources": ["https://www.sec.gov/Archives/edgar/data/40545/000004054524000040/ex991spinapprovalpressrele.htm"]}
    ],
    "CA-demerger-dd-11": [
        {"note": "Oct 15, 2025 release: 1 Qnity share per 2 DuPont shares, Q on NYSE, distribution November 1, 2025. Stock rate/ticker accepted; child currency/issuance require contract decision.", "sources": [DD_URL]}
    ],
    "CA-merger-02": [
        {"note": "Mar 25, 2024 release: upfront cash purchase price for private ILC Dover is approximately $2.325 billion plus an earnout. No per-share cash term is disclosed; a total purchase price cannot replace cash_term without a contract decision.", "sources": ["https://www.sec.gov/Archives/edgar/data/1699150/000162828024012806/ir20230325ex991.htm"]}
    ],
    "CA-merger-06": [
        {"note": "Feb 2, 2026 8-K final consideration is election-conditional: cash-election shares receive approximately $12.60 plus 0.13540 TCBX shares; other shares receive 0.45925 TCBX shares. A single unconditional cash_term would lose the branch structure.", "sources": ["https://www.sec.gov/Archives/edgar/data/1781730/000119312526033737/tcbx-20260201.htm"]}
    ],
    "CA-merger-08": [
        {"note": "Merger agreement defines a formula: Exchange Ratio = (WaFd Issued Shares + WaFd-Share Equivalent of EverBank Options Exercise Price Amount) / EverBank Gross Diluted Shares, with fixed ownership 59.175% EverBank / 40.825% WaFd. DEFM14A illustrates 5.0444 (June 30, 2026 share base) and 5.0404 (September 30 price); KBW opinion assumed 4.9566. No fixed ratio is set at the announcement; ownership percentages were not substituted for stock_term.", "sources": ["https://www.sec.gov/Archives/edgar/data/936528/000114036126035826/ef20081702_ex2-1.htm", "https://www.sec.gov/Archives/edgar/data/936528/000114036126041902/ny20083818x2_defm14a.htm"]}
    ],
    "CA-merger-14": [
        {"note": "2025-02-28 closing 8-K fixed the final exchange ratio at 0.03552 CoStar shares plus $2.75 cash per Matterport share. Stock term accepted; all event required fields now present.", "sources": ["https://www.sec.gov/Archives/edgar/data/1057352/000119312525042465/d899523d8k.htm"]}
    ],
    "CA-rights-01": [
        {"note": "Mar 6, 2024 pricing release: subscription price $0.70 per whole share; existing node accepted. Subscription ratio remains 1 right per 1 common share from the root; ex-date still pending.", "sources": ["https://www.sec.gov/Archives/edgar/data/1006837/000100683724000025/a202403058-kxexh991.htm"]}
    ],
    "CA-roc-01": [
        {"note": "2023 tax notice covers Series D/F/G/H/I/J/K preferred shares only; each shown as 100% ordinary income and 0% return of capital. No common stock ROC amount is disclosed. The scalar event-level amount_per_share is not determined; the event's ROC classification may need separate review, but existing GT errors are out of scope.", "sources": ["https://www.sec.gov/Archives/edgar/data/1232582/000123258224000007/aht2023q4-dividendtaxrepor.htm"]}
    ],
    "CA-roc-02": [
        {"note": "2024 notice covers multiple preferred series with different ROC percentages (e.g., Series D 55.57980%, Series F 55.57980%; amounts differ) and no common-stock row. A single amount_per_share cannot represent the affected classes.", "sources": ["https://www.sec.gov/Archives/edgar/data/1232582/000123258225000013/aht2024q4-dividendtaxrepor.htm"]}
    ],
    "CA-roc-03": [
        {"note": "2025 notice covers Series D/F/G/H/I/J/K/L/M preferred shares; all are 100% ROC but total per-share amounts differ by series (e.g., Series D $2.1124). No common-stock row; scalar mapping ambiguous.", "sources": ["https://www.sec.gov/Archives/edgar/data/1232582/000123258226000008/aht2025q4-dividendtaxrepor.htm"]}
    ],
    "CA-roc-04": [
        {"note": "2023 notice shows common stock 0% ROC (100% ordinary); preferred series have different ROC percentages (e.g., Series B 87.04660%). Multiple classes; scalar amount_per_share is ambiguous.", "sources": ["https://www.sec.gov/Archives/edgar/data/1574085/000157408524000006/bhr2023q4taxreportingpr.htm"]}
    ],
    "CA-roc-05": [
        {"note": "2024 notice shows common stock 0% ROC; Series B preferred ROC 75.50870% with other preferred series also differing. Multiple classes; scalar amount_per_share is ambiguous.", "sources": ["https://www.sec.gov/Archives/edgar/data/1574085/000157408525000008/bhr2024q4taxreportingpr.htm"]}
    ],
    "CA-roc-07": [
        {"note": "2023 notice: common stock 38% ROC (quarterly per-share ROC amounts reported; annual common total ROC $0.2686), preferred stock 0% ROC. Multiple classes and distribution periods; scalar amount_per_share is ambiguous.", "sources": ["https://www.sec.gov/Archives/edgar/data/930236/000110465924007847/tm244424d1_ex99-1.htm"]}
    ],
    "CA-roc-08": [
        {"note": "2024 notice: common stock 50% ROC, preferred 0% ROC (11% ordinary / 89% qualified). Multiple classes; scalar amount_per_share is ambiguous.", "sources": ["https://www.sec.gov/Archives/edgar/data/930236/000110465925007232/tm254646d1_ex99-1.htm"]}
    ],
    "CA-roc-09": [
        {"note": "2025 notice: common stock 59% ROC, preferred 0% ROC (96% ordinary / 4% qualified). Multiple classes; scalar amount_per_share is ambiguous.", "sources": ["https://www.sec.gov/Archives/edgar/data/930236/000110465926007991/tm264225d1_ex99-1.htm"]}
    ],
    "CA-roc-10": [
        {"note": "2025 notice: common and all preferred dividends are 100% ROC; common total $0.8450000 per share, while preferred series have different per-share totals (e.g., Series A $1.8125000). Multiple classes and periods; scalar amount_per_share is ambiguous.", "sources": ["https://www.sec.gov/Archives/edgar/data/1526113/000110465926008874/tm264611d1_ex99-1.htm"]}
    ],
}

STOP_REASON = {
    "FOUND_NON_EX_COMPLETE": "all_non_ex_required_fields_obtained_in_reviewed_sources",
    "FOUND_FOLLOWUP_PARTIAL": "non_ex_required_fields_partial_remaining_field_requires_adjudication_or_future_disclosure",
    "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE": "no_additional_complete_required_field_disclosure_in_checked_scope",
    "NEEDS_CONTRACT_DECISION": "field_definition_or_branch_structure_requires_contract_decision",
    "REVIEWED_EXISTING_NODE": "existing_price_reconfirmed_ratio_denominator_not_established",
}

# Map new nodes and review specs to tasks.
new_by_task = {}
for spec in new_specs:
    new_by_task.setdefault(spec["task_id"], []).append(spec["ref"])
review_by_task = {}
for rid, spec in existing_specs.items():
    review_by_task.setdefault(spec["task_id"], []).append(rid)
conflict_by_task = {}
for rid, spec in existing_specs.items():
    if spec["decision"] == "FLAGGED_CONFLICT":
        conflict_by_task.setdefault(spec["task_id"], []).append(rid)

# Root research metadata and task-level results.
task_results = []
event_summaries = {}
for t in tasks:
    tid = t["task_id"]
    root = ref_by_id[tid]
    summ = event_summary(root)
    event_summaries[tid] = summ
    status = RESEARCH_STATUS[tid]
    obs = OBS.get(tid, [])
    reviewed = [r for r in review_by_task.get(tid, []) if r not in conflict_by_task.get(tid, [])]
    conflicts = conflict_by_task.get(tid, [])
    root["gt44_research"] = {
        "version": VERSION_TAG,
        "task_id": tid,
        "research_status": status,
        "search_cutoff": CUTOFF,
        "pending_non_ex_fields": summ["pending_non_ex"],
        "pending_required_fields": summ["pending"],
        "non_ex_required_complete": summ["non_ex_complete"],
        "full_required_complete": summ["full_complete"],
        "new_reference_ids": new_by_task.get(tid, []),
        "reviewed_reference_ids": reviewed,
        "conflict_reference_ids": conflicts,
        "needs_contract_decision_fields": summ["pending_non_ex"] if status == "NEEDS_CONTRACT_DECISION" else [],
        "observations": obs,
    }
    if status == "NEEDS_CONTRACT_DECISION":
        root["gt44_research"]["contract_decision_fields"] = summ["pending_non_ex"]
        root["gt44_research"]["why_contract_decision"] = STOP_REASON[status]
    task_results.append({
        "task_id": tid,
        "economic_event_id": root.get("economic_event_id", tid),
        "research_status": status,
        "pending_non_ex_fields": summ["pending_non_ex"],
        "pending_required_fields": summ["pending"],
        "non_ex_required_complete": summ["non_ex_complete"],
        "full_required_complete": summ["full_complete"],
        "new_reference_ids": new_by_task.get(tid, []),
        "reviewed_reference_ids": reviewed,
        "conflict_reference_ids": conflicts,
        "stop_reason": STOP_REASON[status],
        "observations": obs,
    })

# ---------------------------------------------------------------------------
# Version metadata and counts
# ---------------------------------------------------------------------------
new_refs = [r for r in refs if r["reference_id"] not in parent_ids_before]
new_ref_ids = {r["reference_id"] for r in new_refs}
review_status_changes = {}
for rid, spec in existing_specs.items():
    old = parent_refs_before[rid].get("review_status")
    new = ref_by_id[rid].get("review_status")
    if old != new:
        review_status_changes[rid] = {"old": old, "new": new}

field_value_changes = [
    {
        "reference_id": "CA-buyback_or_tender-07-later-20251118",
        "field": "buyback_ratio",
        "old_status": "PRESENT",
        "old_value": "approximately 6%",
        "new_status": "PRESENT",
        "new_value": 0.06,
        "reason": "Normalize reported percent to 0-1 ratio per GT44 contract; same source and original value retained.",
    }
]

new_gt = copy.deepcopy(parent)
new_gt["schema_version"] = NEW_VERSION
new_gt["dataset_status"] = "versioned_review_candidate"
new_gt["parent_gt"] = "data/ca-announcement-groundtruth-v3.2-required-restored-03.json"
new_gt["parent_gt_sha256"] = sha256(PARENT_GT)
new_gt["revision"] = VERSION_TAG
new_gt["revision_manifest"] = "reports/ca-gt74/gt44-supplement-01.json"
new_gt["applied_revisions"] = list(parent.get("applied_revisions", [])) + [VERSION_TAG]
new_gt["score_note"] = "GT maintenance only; no new agent accuracy claim; unresolved inherited fields are not certified. GT44 supplement is a review candidate."
new_gt["extension_policy"] = parent.get("extension_policy")
new_gt["references"] = refs
new_gt["reference_count"] = len(refs)
new_gt["source_reviewed_count"] = sum(r.get("review_status") == "source_reviewed" for r in refs)
new_gt["operational_excluded"] = sum(r.get("review_status") == "operational_excluded" for r in refs)
new_gt["pending_gt_review"] = sum(
    r.get("review_status") not in ("source_reviewed", "operational_excluded") for r in refs
)
new_gt["changes"] = list(parent.get("changes", [])) + [
    {"change": "gt44_supplement", "version": VERSION_TAG, "new_nodes": len(new_refs), "reviewed_existing_nodes": len(existing_specs)}
]
new_gt["gt44_supplement"] = {
    "version": VERSION_TAG,
    "parent_version": parent["schema_version"],
    "parent_sha256": sha256(PARENT_GT),
    "search_cutoff": CUTOFF,
    "target_events": 44,
    "baseline_references": 221,
    "new_reference_count": len(refs),
    "new_nodes": len(new_refs),
    "baseline_related_nodes": 62,
    "related_nodes_after": 62 + len(new_refs),
    "reviewed_existing_nodes": len(existing_specs),
    "promoted_existing_nodes": sum(spec["decision"] == "ACCEPTED" for spec in existing_specs.values()),
    "reconfirmed_existing_nodes": sum(spec["decision"] == "RECONFIRMED" for spec in existing_specs.values()),
    "conflict_existing_nodes": sum(spec["decision"] == "FLAGGED_CONFLICT" for spec in existing_specs.values()),
    "same_day_corrections": 0,
    "field_value_normalizations": len(field_value_changes),
    "events_non_ex_complete": sum(v["non_ex_complete"] for v in event_summaries.values()),
    "events_full_required_complete": sum(v["full_complete"] for v in event_summaries.values()),
    "pending_non_ex_fields": sum(len(v["pending_non_ex"]) for v in event_summaries.values()),
    "pending_required_fields": sum(len(v["pending"]) for v in event_summaries.values()),
    "pending_ex_date_fields": sum(v["pending"].count("ex_date") for v in event_summaries.values()),
    "search_scope_note": "SEC full-text searches reviewed first page (max 25 hits per query); no exhaustive full-market claim.",
    "status": "REVIEW_CANDIDATE_NOT_AGENT_RERUN",
}

# Verify the 17 original buyback initial nodes remain NOT_DISCLOSED_AT_ANNOUNCEMENT.
initial_absence_ids = [f"CA-buyback_or_tender-{i:02d}" for i in [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 17, 18, 19]]
for rid in initial_absence_ids:
    r = ref_by_id[rid]
    for f in ("buyback_price", "buyback_ratio"):
        v = r["same_day_fields"][f]
        assert v.get("value") is None and v.get("status") == "NOT_DISCLOSED_AT_ANNOUNCEMENT", (rid, f, v)

# Verify new nodes all strictly post-date their root anchors.
for n in new_refs:
    root = ref_by_id[n["root_reference_id"]]
    assert n["announcement_date"] > root["announcement_date"], (n["reference_id"], n["announcement_date"], root["announcement_date"])

# The parent and baseline files must be unchanged.
assert sha256(PARENT_GT) == load(TASKS_PATH)["baseline_sha256"]

dump(NEW_FILE, new_gt)

# ---------------------------------------------------------------------------
# Lifecycle GT
# ---------------------------------------------------------------------------
new_lifecycle = copy.deepcopy(parent_lifecycle)
new_lifecycle["schema_version"] = NEW_LIFECYCLE_VERSION
new_lifecycle["dataset_status"] = "gap_review_candidate"
new_lifecycle["parent_gt"] = "data/ca-lifecycle-groundtruth-v1.2-required-restored-03.json"
new_lifecycle["parent_gt_sha256"] = sha256(PARENT_LIFECYCLE)
lifecycle_events = copy.deepcopy(parent_lifecycle["events"])
life_by_key = {e["event_key"]: e for e in lifecycle_events}

# Existing lifecycle observations and followups are retained; new accepted followups are merged by (date, url).
def merge_followup(entry, published_date, source_url, fields, observations=None, review_status="reviewed", review_reason=None):
    if "followup_disclosures" not in entry:
        entry["followup_disclosures"] = []
    target = None
    for f in entry["followup_disclosures"]:
        if f.get("published_date") == published_date and f.get("source_url") == source_url:
            target = f
            break
    if target is None:
        target = {"published_date": published_date, "source_url": source_url, "fields": {}, "observations": {}}
        entry["followup_disclosures"].append(target)
    if fields:
        target["fields"] = copy.deepcopy(fields)
    if observations:
        target.setdefault("observations", {}).update(observations)
    target["review_status"] = review_status
    if review_reason:
        target["review_reason"] = review_reason
    return target


# Add lifecycle entries for tasks not yet present.
for tid, t in task_by_id.items():
    if tid not in life_by_key:
        root = ref_by_id[tid]
        entry = {
            "event_key": tid,
            "ticker": t["ticker"],
            "action_type": t["action_type"],
            "start": t["anchor_date"],
            "end": CUTOFF,
            "review_status": "gap_fields_reviewed",
            "initial_missing_required": [],
            "followup_disclosures": [],
        }
        lifecycle_events.append(entry)
        life_by_key[tid] = entry

for t in tasks:
    tid = t["task_id"]
    entry = life_by_key[tid]
    root = ref_by_id[tid]
    summ = event_summaries[tid]
    status = RESEARCH_STATUS[tid]
    # Preserve existing followup entries; ensure accepted nodes are present/updated.
    for node in chain_nodes(root):
        if node is root:
            continue
        if node["reference_id"] in new_ref_ids or node["reference_id"] in existing_specs:
            if node.get("review_status") in ACCEPTED_REVIEW:
                fields = {k: {"value": v.get("value"), "status": v.get("status")} for k, v in node.get("same_day_fields", {}).items()}
                merge_followup(entry, node["announcement_date"], node["source"]["url"], fields, review_status="reviewed")
            elif node.get("review_status") == "requires_adjudication":
                fields = {k: {"value": v.get("value"), "status": v.get("status")} for k, v in node.get("same_day_fields", {}).items()}
                merge_followup(
                    entry, node["announcement_date"], node["source"]["url"], fields,
                    observations={"conflict": node.get("review_reason", "")},
                    review_status="requires_adjudication",
                    review_reason=node.get("review_reason"),
                )
    # If no new node/review branch was walked, preserve existing followups as-is.
    entry["ticker"] = t["ticker"]
    entry["action_type"] = t["action_type"]
    entry["start"] = t["anchor_date"]
    entry["initial_missing_required"] = summ["initial_missing"]
    entry["pending_fields"] = summ["pending"]
    entry["pending_non_ex_fields"] = summ["pending_non_ex"]
    entry["non_ex_required_complete"] = summ["non_ex_complete"]
    entry["full_required_complete"] = summ["full_complete"]
    entry["required_gap_completion_in_reviewed_sources"] = summ["full_complete"]
    entry["can_complete_within_window"] = True if summ["full_complete"] else None
    entry["terminal_outcome"] = None
    entry["review_status"] = "requires_adjudication" if status == "NEEDS_CONTRACT_DECISION" else "gap_fields_reviewed"
    entry["tracking_state"] = {
        "FOUND_NON_EX_COMPLETE": "COMPLETE",
        "FOUND_FOLLOWUP_PARTIAL": "WAITING_FOR_REMAINING_REQUIRED_FIELD",
        "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE": "WAITING_FOR_FUTURE_OFFICIAL_DISCLOSURE",
        "NEEDS_CONTRACT_DECISION": "NEEDS_CONTRACT_DECISION",
        "REVIEWED_EXISTING_NODE": "WAITING_FOR_RATIO_DEFINITION",
    }[status]
    entry["stop_reason"] = STOP_REASON[status]
    if summ["full_complete"]:
        entry["end"] = summ["completion_date"]
        entry["completion_date_certification"] = "earliest_verified_in_reviewed_sources"
        entry["completion_date"] = summ["completion_date"]
    elif summ["non_ex_complete"]:
        entry["end"] = summ["completion_date"]
        entry["completion_date_certification"] = "non_ex_required_complete_ex_date_pending"
        entry["non_ex_completion_date"] = summ["completion_date"]
    else:
        entry["end"] = CUTOFF
        entry["completion_date_certification"] = None
    entry["announcement_reference_ids"] = [
        n["reference_id"] for n in chain_nodes(root) if n["reference_id"] in ref_by_id
    ]
    entry["research_status"] = status
    entry["observations"] = OBS.get(tid, [])
    entry["contract_decision_fields"] = summ["pending_non_ex"] if status == "NEEDS_CONTRACT_DECISION" else []
    entry["review_note"] = (
        "GT44 reviewed source facts; non-ex required completeness is separate from full required completeness. "
        "Existing reviewed followups are retained; only reviewed fields advance state."
    )
    if status == "NEEDS_CONTRACT_DECISION":
        entry["why_contract_decision"] = OBS.get(tid, [])

new_lifecycle["events"] = lifecycle_events
new_lifecycle["gt44_supplement"] = {
    "version": VERSION_TAG,
    "target_events": 44,
    "event_count": len(lifecycle_events),
    "events_non_ex_complete": sum(e.get("non_ex_required_complete", False) for e in lifecycle_events if e["event_key"] in task_by_id),
    "events_full_required_complete": sum(e.get("full_required_complete", False) for e in lifecycle_events if e["event_key"] in task_by_id),
    "pending_ex_date_fields": sum(v["pending"].count("ex_date") for v in event_summaries.values()),
    "search_cutoff": CUTOFF,
}
dump(NEW_LIFECYCLE_FILE, new_lifecycle)

# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
status_counts = Counter(t["research_status"] for t in task_results)
review_decisions = Counter(spec["decision"] for spec in existing_specs.values())
report_rows = []
for t in tasks:
    tid = t["task_id"]
    summ = event_summaries[tid]
    report_rows.append({
        "task_id": tid,
        "ticker": t["ticker"],
        "action_type": t["action_type"],
        "anchor_date": t["anchor_date"],
        "research_status": RESEARCH_STATUS[tid],
        "pending_non_ex_fields": summ["pending_non_ex"],
        "pending_required_fields": summ["pending"],
        "non_ex_required_complete": summ["non_ex_complete"],
        "full_required_complete": summ["full_complete"],
        "new_reference_ids": new_by_task.get(tid, []),
        "reviewed_reference_ids": [r for r in review_by_task.get(tid, []) if r not in conflict_by_task.get(tid, [])],
        "conflict_reference_ids": conflict_by_task.get(tid, []),
        "stop_reason": STOP_REASON[RESEARCH_STATUS[tid]],
    })

report = {
    "schema_version": "ca-gt44-supplement-report-v1",
    "version": NEW_VERSION,
    "lifecycle_version": NEW_LIFECYCLE_VERSION,
    "parent_version": parent["schema_version"],
    "parent_sha256": sha256(PARENT_GT),
    "search_cutoff": CUTOFF,
    "retrieved_at": RETRIEVED_AT,
    "status": "REVIEW_CANDIDATE_NOT_AGENT_RERUN",
    "scope": "GT44 targeted follow-up review; no ex_date search; no required field removed; no contract change; no agent rerun.",
    "counts": {
        "target_events": 44,
        "baseline_references": 221,
        "new_references": len(refs),
        "baseline_related_nodes": 62,
        "new_nodes": len(new_refs),
        "related_nodes_after": 62 + len(new_refs),
        "existing_nodes_reviewed": len(existing_specs),
        "existing_nodes_promoted": review_decisions.get("ACCEPTED", 0),
        "existing_nodes_reconfirmed": review_decisions.get("RECONFIRMED", 0),
        "existing_nodes_flagged_conflict": review_decisions.get("FLAGGED_CONFLICT", 0),
        "same_day_corrections": 0,
        "field_value_normalizations": len(field_value_changes),
        "research_status": dict(status_counts),
        "events_non_ex_complete": sum(v["non_ex_complete"] for v in event_summaries.values()),
        "events_full_required_complete": sum(v["full_complete"] for v in event_summaries.values()),
        "initial_pending_non_ex_fields": sum(len(t.get("pending_non_ex_fields", [])) for t in tasks),
        "pending_non_ex_fields": sum(len(v["pending_non_ex"]) for v in event_summaries.values()),
        "pending_required_fields": sum(len(v["pending"]) for v in event_summaries.values()),
        "pending_ex_date_fields": sum(v["pending"].count("ex_date") for v in event_summaries.values()),
        "resolved_non_ex_fields": sum(len(t.get("pending_non_ex_fields", [])) for t in tasks) - sum(len(v["pending_non_ex"]) for v in event_summaries.values()),
        "initial_not_disclosed_buybacks_preserved": len(initial_absence_ids),
    },
    "field_value_changes": field_value_changes,
    "new_nodes": [
        {
            "task_id": spec["task_id"],
            "reference_id": spec["ref"],
            "announcement_date": spec["date"],
            "source_url": spec["source_url"],
            "fields": list(spec["same"].keys()),
            "role": spec["role"],
            "review_reason": spec["review_reason"],
        }
        for spec in new_specs
    ],
    "existing_node_reviews": [
        {
            "task_id": spec["task_id"],
            "reference_id": rid,
            "decision": spec["decision"],
            "review_status": spec["review_status"],
            "fields": spec["fields"],
            "reason": spec["reason"],
        }
        for rid, spec in existing_specs.items()
    ],
    "rows": report_rows,
    "search_quality": {
        "engines": ["SEC EDGAR full-text search API", "SEC EDGAR submissions/exhibits", "issuer official IR pages"],
        "pagination": "first page only (max 25 hits per query); not exhaustive",
        "cutoff": CUTOFF,
        "limitations": [
            "No full-market exhaustive search claim.",
            "Search hit dates are filing dates, not automatically public-event dates.",
            "No ex_date search; ex_date is tracked only when present in an opened official document.",
            "No required fields removed or changed to NOT_APPLICABLE.",
            "Parent GT and historical predictions untouched.",
        ],
    },
}
dump(NEW_REPORT, report)

# Queue
queue = {
    "schema_version": "ca-gt44-followup-queue-v1",
    "version": NEW_VERSION,
    "search_cutoff": CUTOFF,
    "status": "REVIEW_CANDIDATE_NOT_AGENT_RERUN",
    "rows": [
        {
            "event_id": row["task_id"],
            "ticker": row["ticker"],
            "action_type": row["action_type"],
            "research_status": row["research_status"],
            "pending_non_ex_fields": row["pending_non_ex_fields"],
            "pending_required_fields": row["pending_required_fields"],
            "non_ex_required_complete": row["non_ex_required_complete"],
            "full_required_complete": row["full_required_complete"],
            "next_action": row["stop_reason"],
        }
        for row in report_rows
    ],
}
dump(NEW_QUEUE, queue)

# Maintenance pointer (maintenance candidate only; not scoring GT)
pointer = copy.deepcopy(parent_pointer)
pointer.update({
    "version": NEW_VERSION,
    "announcement_gt": str(NEW_FILE.relative_to(REPO)).replace("\\", "/"),
    "lifecycle_gt": str(NEW_LIFECYCLE_FILE.relative_to(REPO)).replace("\\", "/"),
    "report": str(NEW_REPORT.relative_to(REPO)).replace("\\", "/"),
    "queue": str(NEW_QUEUE.relative_to(REPO)).replace("\\", "/"),
    "revision_audit": str(NEW_REPORT.relative_to(REPO)).replace("\\", "/"),
    "status": "REVIEW_CANDIDATE_NOT_AGENT_RERUN",
    "scope": "Maintenance pointer only; does not switch scoring GT.",
})
dump(PARENT_POINTER, pointer)

# ---------------------------------------------------------------------------
# Research return artifacts
# ---------------------------------------------------------------------------
forward = load(BASE / "forward_search.json") if (BASE / "forward_search.json").exists() else []
ratio_search = load(BASE / "ratio_search.json") if (BASE / "ratio_search.json").exists() else []
price_search = load(BASE / "price_search.json") if (BASE / "price_search.json").exists() else []


def compact_search(record, max_hits=3):
    out = {
        "engine": "SEC EDGAR full-text search",
        "query": record.get("term"),
        "window": {"start": record.get("anchor"), "end": CUTOFF},
        "hits_total": record.get("total"),
        "pagination": "first page only; max 25 hits returned",
        "top_hits": [],
    }
    if record.get("error"):
        out["error"] = record["error"]
    for h in record.get("hits", [])[:max_hits]:
        out["top_hits"].append({
            "file_date": h.get("date"),
            "form": h.get("form"),
            "document": h.get("id"),
        })
    return out


def build_receipts(tid):
    receipts = []
    for source in (forward, ratio_search, price_search):
        for rec in source:
            if rec.get("task_id") != tid:
                continue
            receipts.append(compact_search(rec))
    return receipts


def source_urls_for_task(tid):
    urls = []
    for node in ref_by_id.values():
        if node.get("root_reference_id") == tid or node["reference_id"] == tid:
            pass
    for spec in new_specs:
        if spec["task_id"] == tid:
            urls.append(spec["source_url"])
            urls.extend(v.get("source_url") for v in spec["same"].values())
    for rid in review_by_task.get(tid, []):
        node = ref_by_id[rid]
        urls.append(node.get("source", {}).get("url"))
        for v in node.get("same_day_fields", {}).values():
            if v.get("source_url"):
                urls.append(v["source_url"])
    for obs in OBS.get(tid, []):
        urls.extend(obs.get("sources", []))
    root = ref_by_id[tid]
    urls.append(root.get("source", {}).get("url"))
    return [u for i, u in enumerate(dict.fromkeys(u for u in urls if u)) if i < 50]


def field_obs_for_node(node, field):
    v = node.get("same_day_fields", {}).get(field, {})
    return {
        "value": v.get("value"),
        "unit": v.get("unit"),
        "status": v.get("status"),
        "source_url": v.get("source_url"),
        "source_date": v.get("source_date"),
        "quote": v.get("quote"),
        "original_value": v.get("original_value"),
        "original_unit": v.get("original_unit"),
        "derivation": v.get("derivation"),
        "precision": v.get("precision"),
        "period": v.get("period"),
    }


results = []
for t in tasks:
    tid = t["task_id"]
    root = ref_by_id[tid]
    summ = event_summaries[tid]
    status = RESEARCH_STATUS[tid]
    candidates = []
    for rid in new_by_task.get(tid, []):
        node = ref_by_id[rid]
        candidates.append({
            "reference_id": node["reference_id"],
            "economic_event_id": node.get("economic_event_id", tid),
            "root_reference_id": node.get("root_reference_id", tid),
            "announcement_date": node["announcement_date"],
            "source_url": node["source"]["url"],
            "source_published_at": node.get("source_published_at") or node.get("announcement_date_basis"),
            "event_match_basis": next(
                (spec["event_match_basis"] for spec in new_specs if spec["ref"] == rid),
                None,
            ),
            "field_observations": {f: field_obs_for_node(node, f) for f in node.get("same_day_fields", {})},
            "observations": [],
            "non_ex_required_complete": summ["non_ex_complete"],
            "full_required_complete": summ["full_complete"],
            "source_accession": node["source"].get("accession"),
            "source_document_hash": doc_info(node["source"]["url"]).get("sha256"),
        })
    existing_reviews = []
    for rid in review_by_task.get(tid, []):
        node = ref_by_id[rid]
        spec = existing_specs[rid]
        existing_reviews.append({
            "reference_id": rid,
            "decision": spec["decision"],
            "review_status": spec["review_status"],
            "fields": {f: field_obs_for_node(node, f) for f in spec["fields"]},
            "reason": spec["reason"],
            "source_url": node.get("source", {}).get("url"),
            "source_accession": node.get("source", {}).get("accession"),
            "conflict": spec.get("conflict"),
        })
    contract_fields = summ["pending_non_ex"] if status == "NEEDS_CONTRACT_DECISION" else []
    results.append({
        "task_id": tid,
        "economic_event_id": root.get("economic_event_id", tid),
        "research_status": status,
        "search_receipts": build_receipts(tid),
        "same_day_corrections": [],
        "announcement_candidates": candidates,
        "existing_node_reviews": existing_reviews,
        "observations": OBS.get(tid, []),
        "unresolved_fields": summ["pending_non_ex"],
        "pending_all_required_fields": summ["pending"],
        "pending_ex_date": "ex_date" in summ["pending"],
        "non_ex_required_complete": summ["non_ex_complete"],
        "full_required_complete": summ["full_complete"],
        "contract_decision_required": contract_fields,
        "stop_reason": STOP_REASON[status],
        "official_documents_reviewed": [
            {"url": u, "sha256": doc_info(u).get("sha256"), "local_path": doc_info(u).get("local_path")}
            for u in source_urls_for_task(tid)
        ],
    })

filled = {
    "schema_version": "ca-gt44-research-return-v1",
    "baseline_sha256": load(TASKS_PATH)["baseline_sha256"],
    "baseline_version": parent["schema_version"],
    "search_cutoff": CUTOFF,
    "generated_at": RETRIEVED_AT,
    "agent_note": "Filled research return. Candidate facts and review conclusions are not accepted GT until merged into the new maintenance candidate version.",
    "results": results,
}
dump(BASE / "return-template-44.filled.json", filled)

# Evidence file
accepted_evidence = []
for spec in new_specs:
    for f, v in spec["same"].items():
        accepted_evidence.append({
            "task_id": spec["task_id"],
            "reference_id": spec["ref"],
            "field": f,
            "value": v.get("value"),
            "unit": v.get("unit"),
            "status": v.get("status"),
            "original_value": v.get("original_value"),
            "original_unit": v.get("original_unit"),
            "source_url": v.get("source_url"),
            "source_date": v.get("source_date"),
            "quote": v.get("quote"),
            "span": v.get("span"),
            "derivation": v.get("derivation"),
            "source_basis": v.get("source_basis"),
            "document": doc_info(v.get("source_url", "")),
        })
for rid, spec in existing_specs.items():
    if spec["decision"] not in ("ACCEPTED", "RECONFIRMED"):
        continue
    node = ref_by_id[rid]
    for f in spec["fields"]:
        v = node.get("same_day_fields", {}).get(f, {})
        accepted_evidence.append({
            "task_id": spec["task_id"],
            "reference_id": rid,
            "field": f,
            "value": v.get("value"),
            "unit": v.get("unit"),
            "status": v.get("status"),
            "original_value": v.get("original_value"),
            "original_unit": v.get("original_unit"),
            "source_url": v.get("source_url"),
            "source_date": v.get("source_date"),
            "quote": v.get("quote"),
            "source_basis": v.get("source_basis"),
            "document": doc_info(v.get("source_url", "")),
        })
conflicts = []
for rid, spec in existing_specs.items():
    if spec["decision"] == "FLAGGED_CONFLICT":
        node = ref_by_id[rid]
        conflicts.append({
            "task_id": spec["task_id"],
            "reference_id": rid,
            "field": spec.get("conflict", {}).get("field"),
            "candidate_value": spec.get("conflict", {}).get("candidate_value"),
            "reason": spec["reason"],
            "conflict": spec.get("conflict"),
            "node_source": node.get("source"),
            "document": doc_info(node.get("source", {}).get("url", "")),
        })

evidence = {
    "schema_version": "ca-gt44-evidence-v1",
    "version": VERSION_TAG,
    "search_cutoff": CUTOFF,
    "retrieved_at": RETRIEVED_AT,
    "accepted_field_evidence": accepted_evidence,
    "conflict_evidence": conflicts,
    "documents": list(doc_cache.values()),
    "notes": [
        "All accepted fields come from SEC official filings/exhibits. Quotes are verbatim excerpts with whitespace normalized.",
        "Document hashes are sha256 of the locally downloaded official document, where available.",
        "The full downloaded snapshots are retained in the research folder; this package includes quotes, URLs, accession numbers and hashes.",
    ],
}
dump(BASE / "evidence-44.json", evidence)

# Search log
search_log = {
    "schema_version": "ca-gt44-search-log-v1",
    "version": VERSION_TAG,
    "search_cutoff": CUTOFF,
    "retrieved_at": RETRIEVED_AT,
    "notes": [
        "SEC EDGAR full-text search API queries; only the first page (max 25 hits) was returned per query.",
        "Search hits are leads, not final evidence. Final fields use the official documents cited in evidence-44.json.",
        "No full-market exhaustive claim.",
    ],
    "forward_searches": forward,
    "ratio_searches": ratio_search,
    "price_searches": price_search,
}
dump(BASE / "search-log-44.json", search_log)

# Nodes sorted by event/date
node_candidates = []
for n in refs:
    root_id = n.get("root_reference_id") or n["reference_id"]
    if root_id in task_by_id and (n["reference_id"] in new_ref_ids or n["reference_id"] in existing_specs):
        node_candidates.append({
            "task_id": root_id,
            "reference_id": n["reference_id"],
            "announcement_date": n["announcement_date"],
            "date_role": n.get("date_role"),
            "sequence": n.get("sequence"),
            "review_status": n.get("review_status"),
            "fields": list(n.get("same_day_fields", {}).keys()),
            "source_url": n.get("source", {}).get("url"),
            "source_form": n.get("source", {}).get("form"),
            "source_accession": n.get("source", {}).get("accession"),
            "gt44_decision": (n.get("gt44_review") or {}).get("decision"),
        })
node_candidates.sort(key=lambda x: (x["task_id"], x["announcement_date"], x["sequence"] or 0))
dump(BASE / "nodes-44.json", {
    "schema_version": "ca-gt44-nodes-v1",
    "version": VERSION_TAG,
    "search_cutoff": CUTOFF,
    "nodes": node_candidates,
})

# Existing node review conclusions
existing_reviews_out = []
for rid, spec in existing_specs.items():
    n = ref_by_id[rid]
    existing_reviews_out.append({
        "task_id": spec["task_id"],
        "reference_id": rid,
        "announcement_date": n["announcement_date"],
        "decision": spec["decision"],
        "review_status": spec["review_status"],
        "fields": spec["fields"],
        "reason": spec["reason"],
        "source_url": n.get("source", {}).get("url"),
        "source_accession": n.get("source", {}).get("accession"),
        "conflict": spec.get("conflict"),
    })
dump(BASE / "existing-node-reviews-44.json", {
    "schema_version": "ca-gt44-existing-node-reviews-v1",
    "version": VERSION_TAG,
    "reviews": existing_reviews_out,
})

field_changes = {
    "schema_version": "ca-gt44-field-changes-v1",
    "version": VERSION_TAG,
    "new_nodes": [
        {
            "task_id": spec["task_id"],
            "reference_id": spec["ref"],
            "announcement_date": spec["date"],
            "fields": {k: {"value": v.get("value"), "unit": v.get("unit"), "status": v.get("status"), "quote": v.get("quote")} for k, v in spec["same"].items()},
            "source_url": spec["source_url"],
        }
        for spec in new_specs
    ],
    "field_value_changes": field_value_changes,
    "review_status_changes": review_status_changes,
    "conflicts": [
        {"task_id": spec["task_id"], "reference_id": rid, "decision": spec["decision"], "reason": spec["reason"]}
        for rid, spec in existing_specs.items() if spec["decision"] == "FLAGGED_CONFLICT"
    ],
}
dump(BASE / "field-changes-44.json", field_changes)

# Candidate patch summary
patch = {
    "schema_version": "ca-gt44-candidate-patch-v1",
    "version": NEW_VERSION,
    "parent": "data/ca-announcement-groundtruth-v3.2-required-restored-03.json",
    "parent_sha256": sha256(PARENT_GT),
    "new_reference_ids": [n["reference_id"] for n in new_refs],
    "new_nodes": [
        {"reference_id": spec["ref"], "announcement_date": spec["date"], "fields": list(spec["same"].keys())}
        for spec in new_specs
    ],
    "field_value_changes": field_value_changes,
    "review_updates": [
        {"reference_id": rid, "old_review_status": parent_refs_before[rid].get("review_status"), "new_review_status": ref_by_id[rid].get("review_status"), "decision": spec["decision"]}
        for rid, spec in existing_specs.items()
        if parent_refs_before[rid].get("review_status") != ref_by_id[rid].get("review_status")
    ],
    "conflicts": [
        {"reference_id": rid, "event_id": spec["task_id"], "reason": spec["reason"]}
        for rid, spec in existing_specs.items() if spec["decision"] == "FLAGGED_CONFLICT"
    ],
    "counts": report["counts"],
}
dump(BASE / "candidate-patch-44.json", patch)

# ---------------------------------------------------------------------------
# Markdown docs
# ---------------------------------------------------------------------------
md = []
md.append("# 44 个经济事件 GT 补充（v3.3-gt44-supplement-01）")
md.append("")
md.append(f"- 父版：`{parent['schema_version']}`，SHA256 `{sha256(PARENT_GT)}`")
md.append(f"- 搜索截止：`{CUTOFF}`；检索日期：`{RETRIEVED_AT}`")
md.append("- 状态：`REVIEW_CANDIDATE_NOT_AGENT_RERUN`；未切换冻结评分基线，未修改历史预测")
md.append("")
md.append("## 结果统计")
md.append("")
md.append(f"- 目标事件：44；基线关联公告节点 62；新增公告节点 {len(new_refs)}；补充后关联节点 {62 + len(new_refs)}")
md.append(f"- 公告 GT 总节点：221 → {len(refs)}；根事件仍为 191")
md.append(f"- 现有节点复核：{len(existing_specs)} 个（接受/晋级 {review_decisions.get('ACCEPTED', 0)}，复核确认 {review_decisions.get('RECONFIRMED', 0)}，冲突标记 {review_decisions.get('FLAGGED_CONFLICT', 0)}）")
md.append("- 同日修正：0；现有字段值规范化：1（ZYME buyback_ratio 6% → 0.06）")
md.append(f"- 非 ex required 完整：{report['counts']['events_non_ex_complete']} 个事件；全部 required 完整：{report['counts']['events_full_required_complete']} 个事件")
md.append(f"- 未补非 ex 字段：{report['counts']['pending_non_ex_fields']} 项；仍缺 ex_date：{sum(v['pending'].count('ex_date') for v in event_summaries.values())} 项")
md.append(f"- 17 条原公告未披露回购：全部保留原节点 null / `NOT_DISCLOSED_AT_ANNOUNCEMENT`")
md.append("")
md.append("## 研究状态分布")
md.append("")
for k in sorted(status_counts):
    md.append(f"- `{k}`：{status_counts[k]}")
md.append("")
md.append("## 逐事件结果")
md.append("")
md.append("| 事件 | 类型 | 研究状态 | 非 ex 仍缺 | 新增节点 | 备注 |")
md.append("| --- | --- | --- | --- | --- | --- |")
for row in report_rows:
    pending = ", ".join(row["pending_non_ex_fields"]) or "—"
    new = ", ".join(row["new_reference_ids"]) or "—"
    note = {
        "FOUND_NON_EX_COMPLETE": "非 ex 完整",
        "FOUND_FOLLOWUP_PARTIAL": "已获部分证据",
        "NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE": "检查范围内无新增完整字段",
        "NEEDS_CONTRACT_DECISION": "待口径/分支结构裁决",
        "REVIEWED_EXISTING_NODE": "复核现有节点",
    }.get(row["research_status"], "")
    md.append(f"| {row['task_id']} | {row['action_type']} | {row['research_status']} | {pending} | {new} | {note} |")
md.append("")
md.append("## 关键口径")
md.append("")
md.append("- 17 条原公告未披露回购保持 null；没有用授权金额、授权上限、旧计划均价或初始 ASR 交付回填。")
md.append("- ZYME 价格/比例、CSGP 最终换股比例、VATE 认购价均已核验；CSGP、FGNX、ZYME 的 required 合同完成。VATE 仅非 ex 完成（ex_date 未展开）。")
md.append("- 回购比例统一用 0-1 小数；保留原百分比观察。公司自报近似比例保留原文，不冒充独立重算。")
md.append("- 发现并标记两处现有节点冲突：ONIT 6% 混用 Feb/Jun 2026 两个计划；SPRU $2.70 属旧计划。")
md.append("- 其余回购价格/比例缺失，分别因旧计划混填、只有总额、分母未定义、最终结算未发生、检查范围内未见后续披露等；不强行填值。")
md.append("- 分拆的 `child_issuance` 未采用自造定义；`child_ccy` 也未用面值币种替代交易币种。DD 仅补实际 Qnity 事件的 1:2 比例和 Q 代码。LBTYA 多父类、SUNN/SNRE 双市场，保持待裁决。")
md.append("- ROC 全部为多证券类别税务通知；逐类记录 ROC 百分比/金额观察，但单一 `amount_per_share` 不能无歧义映射。IR 为整笔收购价、TCBX 为条件分支、WAFD 为固定持股比例公式，均未强行填标量。")
md.append("- 未展开 ex_date 专项搜索；同一已打开文件中明确给出的 ex_date 才记录。")
md.append("- 检索仅覆盖 SEC 全文检索第一页及定向官方文件，不宣称全网穷尽。")
md.append("")
md.append("## 文件")
md.append("")
md.append("- 新公告候选：`data/ca-announcement-groundtruth-v3.3-gt44-supplement-01.json`")
md.append("- 新生命周期候选：`data/ca-lifecycle-groundtruth-v1.3-gt44-supplement-01.json`")
md.append("- 报告：`reports/ca-gt74/gt44-supplement-01.json`")
md.append("- 跟踪队列：`data/ca-gt74/followup-queue-gt44-01.json`")
md.append("- 研究回传：`outputs/gt44-supplement-20261221/return-template-44.filled.json`")
md.append("- 证据摘录：`outputs/gt44-supplement-20261221/evidence-44.json`")
md.append("")
NEW_DOC.write_text("\n".join(md) + "\n", encoding="utf-8")

# Deliverable README
readme = f"""# GT44 补充交付说明

## 先看什么

- 新公告 GT 候选：`data/ca-announcement-groundtruth-v3.3-gt44-supplement-01.json`
- 新生命周期 GT 候选：`data/ca-lifecycle-groundtruth-v1.3-gt44-supplement-01.json`
- 报告：`reports/ca-gt74/gt44-supplement-01.json`
- 队列：`data/ca-gt74/followup-queue-gt44-01.json`
- 44 条回传：`outputs/gt44-supplement-20261221/return-template-44.filled.json`
- 证据摘录（URL、逐字引用、SHA256、SEC accession）：`outputs/gt44-supplement-20261221/evidence-44.json`
- 节点候选（按公告日期）：`outputs/gt44-supplement-20261221/nodes-44.json`
- 现有节点复核结论：`outputs/gt44-supplement-20261221/existing-node-reviews-44.json`
- 字段修改清单：`outputs/gt44-supplement-20261221/field-changes-44.json`
- 候选补丁：`outputs/gt44-supplement-20261221/candidate-patch-44.json`
- 检索日志：`outputs/gt44-supplement-20261221/search-log-44.json`

## 本次实际改动

- 新增 {len(new_refs)} 个公告节点（221 → {len(refs)}）；根事件仍为 191。
- 复核 {len(existing_specs)} 个现有节点：接受/晋级 {review_decisions.get('ACCEPTED', 0)}，复核确认 {review_decisions.get('RECONFIRMED', 0)}，冲突标记 {review_decisions.get('FLAGGED_CONFLICT', 0)}。
- 同日修正 0；现有字段值规范化 1。
- 非 ex required 完整 {report['counts']['events_non_ex_complete']} 个事件；全部 required 完整 {report['counts']['events_full_required_complete']} 个事件。
- 父版 v3.2 和冻结评分 GT 未变；历史预测未改；没有重跑 Agent，不输出正确率。

## 重要限制

1. 17 条原公告未披露回购全部保持原 `null` / `NOT_DISCLOSED_AT_ANNOUNCEMENT`。
2. ONIT 6% 与 SPRU $2.70 为已发现的口径/计划冲突，保留为待裁决证据，未用于补齐。
3. 分拆的 `child_ccy`、`child_issuance`；ROC 的 `amount_per_share`；IR 的 `cash_term`；TCBX 的条件现金条款；WAFD 的固定持股比例公式，均需主工作区裁决，未强行填值。
4. 未做 ex_date 专项搜索；仅在已打开文件中明确出现时记录。
5. SEC 全文检索只取第一页（每查询最多 25 条），不是全市场穷尽检索。

## 复核方法

1. 比对 `parent_sha256` 与 `data/ca-announcement-groundtruth-v3.2-required-restored-03.json`。
2. 检查新增节点的 `source.url` 为 SEC 官方链接，且 `review_status=gap_fields_reviewed`。
3. 检查两个冲突节点的 `review_status=requires_adjudication` 并未进入事件累计。
4. 对照 `evidence-44.json` 的逐字引用与原始下载文件。
5. 核对 required 列表未被删减、17 条原公告状态未被改写。
"""
# Written relative to BASE for portability.
(BASE / "README-交付说明.md").write_text(readme, encoding="utf-8")

# Zip selected deliverables (not the full 120MB source snapshots).
import zipfile

zip_path = BASE / "gt44-supplement-01.zip"
selected = [
    NEW_FILE,
    NEW_LIFECYCLE_FILE,
    NEW_REPORT,
    NEW_QUEUE,
    NEW_DOC,
    PARENT_POINTER,
    BASE / "return-template-44.filled.json",
    BASE / "evidence-44.json",
    BASE / "search-log-44.json",
    BASE / "nodes-44.json",
    BASE / "existing-node-reviews-44.json",
    BASE / "field-changes-44.json",
    BASE / "candidate-patch-44.json",
    BASE / "README-交付说明.md",
    BASE / "build_supplement.py",
    BASE / "validate_gt44.py",
]
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
    for p in selected:
        if p.exists():
            z.write(p, arcname=p.name if p.name not in ("ca-announcement-groundtruth-v3.3-gt44-supplement-01.json", "ca-lifecycle-groundtruth-v1.3-gt44-supplement-01.json", "gt44-supplement-01.json", "followup-queue-gt44-01.json", "ca-gt44-supplement-01.md", "ca-gt-maintenance-current.json") else "repo/" + p.name)

print(json.dumps({
    "new_version": NEW_VERSION,
    "new_lifecycle_version": NEW_LIFECYCLE_VERSION,
    "reference_count": len(refs),
    "new_nodes": len(new_refs),
    "reviewed_existing_nodes": len(existing_specs),
    "events_non_ex_complete": report["counts"]["events_non_ex_complete"],
    "events_full_required_complete": report["counts"]["events_full_required_complete"],
    "pending_non_ex_fields": report["counts"]["pending_non_ex_fields"],
    "pending_required_fields": report["counts"]["pending_required_fields"],
    "research_status": dict(status_counts),
    "zip": str(zip_path),
}, ensure_ascii=False, indent=2))
