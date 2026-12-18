import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_C = ROOT / "data/ca-special-dividend-candidates-20261215.json"
OUT_G = ROOT / "data/ca-special-dividend-groundtruth-20261215.json"
SHA = ROOT / "data/ca-special-dividend-groundtruth-20261215.sha256"

BASE = "https://www.sec.gov/Archives/edgar/data/"
rows = [
    # ticker, company, cik, announcement, sec_file, issuer_release, accession, url,
    # amount, record, payment, ex, extra sources/status
    ("BGSF", "BGSF, Inc.", "0001474903", "2025-09-11", "2025-09-11", "2025-09-11",
     "0001474903-25-000122", BASE + "1474903/000147490325000122/ex991pressreleasespecialdi.htm",
     "2.00", "2025-09-23", "2025-09-30", "2025-10-01",
     {"ex_source": BASE + "1474903/000147490325000134/ex991pressreleasedividendu.htm",
      "ex_field_as_of": "2025-09-16"}),
    ("RELI", "Reliance Global Group, Inc.", "0001812727", "2025-09-29", "2025-10-01", "2025-09-29",
     "0001493152-25-016453", BASE + "1812727/000149315225016453/ex99-1.htm",
     "0.03", "2025-10-30", "2025-12-02", None, {}),
    ("SSY", "SunLink Health Systems, Inc.", "0000096793", "2025-07-18", "2025-07-18", "2025-07-18",
     "0000950170-25-096883", BASE + "96793/000095017025096883/ssy-20250718.htm",
     "0.10", "2025-07-29", "2025-07-30", None, {}),
    ("NBY", "NovaBay Pharmaceuticals, Inc.", "0001389545", "2025-08-26", "2025-08-26", "2025-08-26",
     "0001829126-25-006735", BASE + "1389545/000182912625006735/novabay_ex99-1.htm",
     "0.80", "2025-09-15", "2025-09-29", "2025-09-30", {}),
    ("VGAS", "Verde Clean Fuels, Inc.", "0001841425", "2026-12-01", "2026-12-01", "2026-12-01",
     "0001628280-26-076490", BASE + "1841425/000162828026076490/verde1201268kexhibit991.htm",
     "0.54", "2026-12-14", "2026-12-18", "2026-12-21", {}),
    ("GNTY", "Guaranty Bancshares, Inc.", "0001058867", "2025-09-17", "2025-09-17", "2025-09-17",
     "0001193125-25-206250", BASE + "1058867/000119312525206250/gnty-20250917.htm",
     "2.30", "2025-09-19", "2025-09-23", None, {}),
    ("UUU", "Universal Safety Products, Inc.", "0000102109", "2025-09-02", "2025-09-02", "2025-09-02",
     "0001104659-25-085972", BASE + "102109/000110465925085972/tm2524812d1_ex99-1.htm",
     "1.00", "2025-09-18", "2025-09-25", "2025-09-26", {}),
    ("TDG", "TransDigm Group Incorporated", "0001260221", "2025-08-20", "2025-08-20", "2025-08-20",
     "0001193125-25-183753", BASE + "1260221/000119312525183753/d49796dex991.htm",
     "90.00", "2025-09-02", "2025-09-12", None, {}),
    ("INDV", "Indivior Pharmaceuticals, Inc.", "0001625297", "2026-09-17", "2026-09-17", "2026-09-17",
     "0001104659-26-108417", BASE + "1625297/000110465926108417/tm2623753d7_ex99-1.htm",
     "8.13", "2026-10-30", "2026-11-06", None,
     {"payment_status": "anticipated", "note": "Payment contingent on merger closing; anticipated on or about 2026-11-06"}),
    ("FF", "FutureFuel Corp.", "0001337298", "2024-03-14", "2024-03-14", "2024-03-14",
     "0001437749-24-007794", BASE + "1337298/000143774924007794/ex_623201.htm",
     "2.50", "2024-03-26", "2024-04-09", "2024-04-10",
     {"ex_source": BASE + "1337298/000143774924008091/ex_640145.htm", "ex_field_as_of": "2024-03-15"}),
    ("ABIO", "ARCA biopharma, Inc.", "0000907654", "2024-08-16", "2024-08-16", "2024-08-16",
     "0001213900-24-070263", BASE + "907654/000121390024070263/ea021161701ex99-1_arcabio.htm",
     "1.59", "2024-08-26", "2024-08-28", "2024-08-29",
     {"amount_status": "estimated", "final_amount_per_share": "1.613",
      "ex_source": BASE + "907654/000121390024072683/ea021246201ex99-1_arcabio.htm",
      "ex_field_as_of": "2024-08-26"}),
    ("TCPC", "BlackRock TCP Capital Corp.", "0001370755", "2025-02-27", "2025-02-27", "2025-02-27",
     "0001133228-25-001616", BASE + "1370755/000113322825001616/brtc-efp14829_ex991.htm",
     "0.04", "2025-03-17", "2025-03-31", None, {}),
    ("COST", "Costco Wholesale Corporation", "0000909832", "2026-11-10", "2026-11-10", "2026-11-10",
     "0000909832-26-000134", BASE + "909832/000090983226000134/costex9918-k111026.htm",
     "30", "2026-11-24", "2026-12-04", None, {}),
    ("FIZZ", "National Beverage Corp.", "0000069891", "2024-06-12", "2024-06-13", "2024-06-12",
     "0001437749-24-020137", BASE + "69891/000143774924020137/ex_687213.htm",
     "3.25", "2024-06-24", "2024-07-24", "2024-06-24",
     {"payment_status": "on_or_before", "note": "Press release says payment on or before 2024-07-24"}),
    ("CWT", "California Water Service Group", "0001035201", "2025-01-29", "2025-01-29", "2025-01-29",
     "0001104659-25-007222", BASE + "1035201/000110465925007222/tm254826d1_ex99-1.htm",
     "0.04", "2025-02-10", "2025-02-21", None, {}),
    ("EVI", "EVI Industries, Inc.", "0000065312", "2024-09-12", "2024-09-12", "2024-09-12",
     "0001174947-24-001057", BASE + "65312/000117494724001057/ex99-1.htm",
     "0.31", "2024-09-26", "2024-10-07", None, {}),
    ("SWI", "SolarWinds Corporation", "0001739942", "2024-03-15", "2024-03-15", "2024-03-15",
     "0001739942-24-000031", BASE + "1739942/000173994224000031/swi-20240315xex991.htm",
     "1.00", "2024-04-03", "2024-04-15", None, {}),
    ("SIGA", "SIGA Technologies, Inc.", "0001010086", "2024-03-12", "2024-03-12", "2024-03-12",
     "0001140361-24-012801", BASE + "1010086/000114036124012801/ef20023953_ex99-1.htm",
     "0.60", "2024-03-26", "2024-04-11", None,
     {"record_payment_source": BASE + "1010086/000143774924015124/siga20240331_10q.htm",
      "record_payment_field_as_of": "2024-05-07"}),
    ("ETD", "Ethan Allen Interiors Inc.", "0000896156", "2024-07-31", "2024-07-31", "2024-07-31",
     "0001437749-24-024107", BASE + "896156/000143774924024107/ex_705863.htm",
     "0.40", "2024-08-13", "2024-08-29", None, {}),
    ("ORI", "Old Republic International Corporation", "0000074260", "2025-12-12", "2025-12-12", "2025-12-12",
     "0000074260-25-000166", BASE + "74260/000007426025000166/pressrelease-specialdivi.htm",
     "2.50", "2026-01-02", "2026-01-14", None, {}),
]
assert len(rows) == 20

candidates = []
refs = []
for i, row in enumerate(rows, 1):
    (ticker, company, cik, ann, sec, issuer, accession, url,
     amount, rec, pay, ex, extra) = row
    cid = f"special-cash-{i:02d}"
    rel = "SAME_DAY" if ann == sec else ("ISSUER_FIRST" if ann < sec else "UNKNOWN")
    candidates.append({
        "candidate_id": cid, "action_type": "SPECIAL_CASH_DIVIDEND",
        "subtype": "special", "ticker": ticker, "company": company, "cik": cik,
        "announcement_date": ann, "sec_filing_date": sec, "issuer_release_date": issuer,
        "date_relation": rel, "form": "8-K", "accession": accession,
        "filing_url": url, "source_type": "SEC", "source_tier": 1,
        "discovery_method": "SEC EDGAR full-text search",
        "discovery_query": '"special cash dividend"',
    })
    fields = {
        "amount_per_share": amount, "currency": "USD", "is_special": True,
        "share_class": "COMMON", "record_date": rec, "payment_date": pay,
        "status": "announced",
    }
    if ex:
        fields["ex_date"] = ex
    if extra.get("payment_status"):
        fields["payment_date_status"] = extra["payment_status"]
    if extra.get("amount_status"):
        fields["amount_status"] = extra["amount_status"]
    if extra.get("final_amount_per_share"):
        fields["final_amount_per_share"] = extra["final_amount_per_share"]
    missing = [f for f in ("amount_per_share", "currency", "share_class", "record_date",
                           "payment_date", "ex_date") if not fields.get(f)]
    field_status = {f: ("present" if fields.get(f) else "not_disclosed_at_announcement")
                    for f in ("amount_per_share", "currency", "share_class",
                              "record_date", "payment_date", "ex_date")}
    source_notes = []
    if extra.get("ex_source"):
        source_notes.append({"fields": ["ex_date"], "url": extra["ex_source"],
                             "field_as_of": extra["ex_field_as_of"]})
    if extra.get("record_payment_source"):
        source_notes.append({"fields": ["record_date", "payment_date"],
                             "url": extra["record_payment_source"],
                             "field_as_of": extra["record_payment_field_as_of"]})
    refs.append({
        "reference_id": f"CA-{cid}", "action_type": "SPECIAL_CASH_DIVIDEND",
        "ticker": ticker, "company": company, "cik": cik,
        "announcement_date": ann, "sec_filing_date": sec, "issuer_release_date": issuer,
        "date_relation": rel, "required_fields": fields,
        "missing_required_fields": missing, "field_status": field_status,
        "field_sources": source_notes, "note": extra.get("note", ""),
        "evidence": [{"field": "amount_per_share", "value": amount, "source_url": url},
                     {"field": "record_date", "value": rec, "source_url": url},
                     {"field": "payment_date", "value": pay, "source_url": url}],
        "source": {"url": url, "form": "8-K", "accession": accession,
                   "source_type": "SEC", "source_tier": 1},
        "source_policy": "SEC official filing only; no agent outputs",
        "groundtruth_status": "partial_not_disclosed" if missing else "frozen",
        "freeze_version": "ca-special-cash-20261215-v1",
    })

OUT_C.write_text(json.dumps({"schema_version": "ca-special-cash-candidates-v1",
    "reference_count": len(candidates), "candidates": candidates}, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8")
canonical = json.dumps(refs, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
digest = hashlib.sha256(canonical).hexdigest()
gt = {"schema_version": "ca-special-cash-groundtruth-v1",
      "dataset_status": "frozen", "frozen_at": "2026-12-15",
      "reference_count": len(refs), "content_sha256": digest,
      "freeze_notes": "First-announcement snapshot; later official dates marked in field_sources/field_as_of. All 20 events are issuer special cash dividends.",
      "references": refs}
OUT_G.write_text(json.dumps(gt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
SHA.write_text(f"{digest}  ca-special-dividend-groundtruth-20261215.json\n", encoding="utf-8")
print("WROTE", len(refs), digest)
