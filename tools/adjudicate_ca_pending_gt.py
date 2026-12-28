#!/usr/bin/env python3
"""Field-level adjudication of the remaining CA GT-pending announcement fields.

The parent frozen GT is never modified.  This build produces a separately
named review candidate plus a machine-readable decisions file.  Only the
recorded fields are replaced; review_status and the frozen pointer stay as
they were so field-level resolution is not misreported as a full initial-chain
source review.

The decisions are evidence-first.  A source-supported formula, conditional
consideration branch or terminated offering is not converted into a scalar just
to make a case pass.  In particular the two cancelled/withdrawn rights records
remain terminal-incomplete under docs/ca-gt-required-restoration-03.md.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "data/ca-gt-freezes/ca-gt-freeze-20261221-v3.3/announcement.json"
PARENT_SHA = "9d99f8e1d7f13c46dc59d9ae8460b0e0d3581208ba0766273354d893216c5cf3"
OUT = ROOT / "data/ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json"
REVIEW_DIR = ROOT / "reports/ca-gt-pending-review-20261223"
REVIEW_ID = "ca-gt-pending-review-20261223"
BASIS = "official_gt_pending_review_20261223"


URL = {
    "bac": "https://newsroom.bankofamerica.com/content/newsroom/press-releases/2026/10/bank-of-america-declares-fourth-quarter-2026-stock-dividends",
    "prg": "https://www.sec.gov/Archives/edgar/data/1808834/000180883426000126/prg-20261029.htm",
    "prg_root": "https://www.sec.gov/Archives/edgar/data/1808834/000162828026067737/prg-20261028.htm",
    "cart": "https://www.sec.gov/Archives/edgar/data/1579091/000157909126000018/cart-20251231.htm",
    "rmbs": "https://www.sec.gov/Archives/edgar/data/917273/000091727324000088/rmbs-20240331.htm",
    "flex": "https://www.sec.gov/Archives/edgar/data/866374/000086637426000048/axflexx121126_sporexhcappr.htm",
    "flex_8k": "https://www.sec.gov/Archives/edgar/data/866374/000086637426000048/flex-20261211.htm",
    "fdx": "https://investors.fedex.com/news-and-events/investor-news/investor-news-details/2026/FedEx-Board-of-Directors-Approves-Spin-off-of-FedEx-Freight/default.aspx",
    "fdx_form10": "https://www.sec.gov/Archives/edgar/data/1048911/000110465926060233/tm2520565d15_ex99-1.htm",
    "hon_aero": "https://www.honeywell.com/us/en/news/press-releases/2026/06/honeywell-board-of-directors-sets-record-date-and-announces-expected-timing-for-spin-off-of-honeywell-aerospace-and-honeywell-reverse-stock-split",
    "hon_solstice": "https://www.honeywell.com/us/en/news/press-releases/2025/10/honeywell-board-of-directors-sets-record-date-and-announces-expected-timing-for-spin-off-of-solstice-advanced-materials",
    "gehc": "https://www.sec.gov/Archives/edgar/data/40545/000119312522295436/d416221dex991.htm",
    "gev": "https://www.sec.gov/Archives/edgar/data/40545/000004054524000040/ex991spinapprovalpressrele.htm",
    "tcbx": "https://www.sec.gov/Archives/edgar/data/1781730/000119312526033737/tcbx-20260201.htm",
    "tcbx_initial": "https://www.sec.gov/Archives/edgar/data/1781730/000119312525246982/tcbx-ex99_1.htm",
    "csgp_initial": "https://www.sec.gov/Archives/edgar/data/1057352/000119312524103937/d828310dex991.htm",
    "mpti": "https://ir.mtronpti.com/news/news-details/2025/M-tron-Industries-Inc.-Announces-Cancellation-of-Subscription-Rights-Offering/default.aspx",
    "lee": "https://www.sec.gov/Archives/edgar/data/58361/000005836126000069/letterheads1withdrawal.htm",
}


def field(value, status, url, date, quote=None, basis=None, review_basis=None, **extra):
    item = {
        "value": value,
        "status": status,
        "source_url": url,
        "source_date": date,
        "source_basis": basis or BASIS,
    }
    if quote:
        item["evidence"] = [{"quote": quote, "source_url": url, "source_date": date}]
    if review_basis:
        item["review_basis"] = review_basis
    item.update(extra)
    return item


def parent_identity(ticker, name, cik, url, date, quote):
    return field(
        {"ticker": ticker, "name": name, "cik": cik},
        "PRESENT", url, date, quote,
        basis="official_issuer_heading",
        review_basis="Parent legal issuer is identified by the official filing/heading.",
    )


def nd(url, date, review_basis, quote=None, **extra):
    return field(
        None, "NOT_DISCLOSED_AT_ANNOUNCEMENT", url, date,
        quote, basis="official_full_document_review",
        review_basis=review_basis, absence_scope="this_announcement_only", **extra,
    )


DECISIONS = {
    "CA-legacy-bac-div-2026-12-04": {
        "outcome": "FIELDS_ADJUDICATED",
        "note": "BAC ex_date resolved as a US T+1 derivation from the record date in the official release; the official page is JS-rendered, so the record/payment text was cross-checked against the indexed official release.",
        "fields": {
            "ex_date": field(
                "2026-12-04", "DERIVED", URL["bac"], "2026-10-21",
                "payable on December 24, 2026 to shareholders of record as of December 4, 2026",
                basis="us_t_plus_1_record_date",
                review_basis="Official release states record date 2026-12-04 but no literal ex-date. Under the US T+1 rule used by this GT, ex-date equals the exchange-business-day record date; not an absence claim.",
                derivation_basis="US T+1 settlement (effective 2024-05-28): ex-date equals the record date for a regular cash dividend on a US exchange-listed issuer.",
                source_access_note="Newsroom page served a JavaScript shell; wording verified through the indexed official release and independent copies. No ex-date was invented beyond the recorded T+1 derivation.",
            ),
        },
        "review_status_after": "gap_fields_reviewed",
    },
    "CA-buyback_or_tender-01-review02-20261102": {
        "outcome": "FIELDS_ADJUDICATED",
        "note": "PRG follow-up: final per-share price/ratio are not disclosed in the ASR notice; event_date is kept on the original event date for the same economic event, not the later filing date.",
        "fields": {
            "buyback_price": nd(
                URL["prg"], "2026-11-02",
                "ASR notice states a $100 million aggregate repurchase and about 2.59 million initial shares, but no final per-share price; final settlement depends on VWAP.",
                "Final settlement of the ASR Program is expected to be completed by the end of the first quarter of 2027.",
            ),
            "buyback_ratio": nd(
                URL["prg"], "2026-11-02",
                "No final ratio is stated; number of shares depends on the VWAP-based settlement.",
                "The total number of shares to be repurchased under the ASR Program will be based on the volume-weighted average prices of the Common Stock during the term of the ASR Program",
            ),
            "event_date": field(
                "2026-10-28", "PRESENT", URL["prg_root"], "2026-10-28",
                "On October 28, 2026, the Company announced its intention to enter into an accelerated share repurchase program",
                basis="original_event_disclosure",
                review_basis="Same economic event as the root node; event_date retains the original event date rather than the closing/filing date of this follow-up. The 8-K reports entry on October 29.",
            ),
        },
    },
    "CA-buyback_or_tender-16-review02-20260226": {
        "outcome": "FIELDS_ADJUDICATED",
        "note": "CART follow-up: the 10-K reports the ASR and final share count but no average price or ratio; event_date remains the 2025-11-10 ASR date.",
        "fields": {
            "buyback_price": nd(
                URL["cart"], "2026-02-26",
                "10-K gives the $250 million ASR, initial 5,357,621 shares and a January 2026 additional 553,349 shares, but no average price per share.",
                "initial delivery of 5,357,621 shares of common stock",
            ),
            "buyback_ratio": nd(
                URL["cart"], "2026-02-26",
                "No total-shares-outstanding denominator or stated repurchase ratio is given; the review does not compute a ratio from the payment and final share count.",
                "The Company received and immediately retired an additional 553,349 shares in January 2026.",
            ),
            "event_date": field(
                "2025-11-10", "PRESENT", URL["cart"], "2026-02-26",
                "On November 10, 2025, we entered into an accelerated share repurchase agreement",
                basis="original_event_disclosure",
                review_basis="10-K identifies the ASR entered November 10, 2025; event_date is the event's original date, not the 10-K filing date.",
            ),
        },
    },
    "CA-buyback_or_tender-20-review02-20240502": {
        "outcome": "FIELDS_ADJUDICATED",
        "note": "RMBS follow-up: average price $62.09 and initial delivery date March 1, 2024 are explicit; ratio remains not disclosed because no denominator is stated.",
        "fields": {
            "buyback_ratio": nd(
                URL["rmbs"], "2024-05-02",
                "10-Q gives 0.8 million ASR shares and average price $62.09 but no stated repurchase ratio or pre-repurchase share-count denominator.",
                "The total shares of our common stock received and retired under the terms of the accelerated share repurchase program were 0.8 million",
            ),
            "event_date": field(
                "2024-03-01", "PRESENT", URL["rmbs"], "2024-05-02",
                "received an initial delivery of approximately 0.7 million shares of its common stock from RBC on March 1, 2024",
                basis="original_event_disclosure",
                review_basis="10-Q identifies initial delivery on March 1, 2024 for the ASR entered February 29, 2024; event date is the initial event/delivery date, not the 10-Q filing date.",
            ),
        },
    },
    "CA-demerger_or_spin_off-02-review02-20261211": {
        "outcome": "FIELDS_ADJUDICATED",
        "note": "FLEX spin-off: parent and ex-distribution market start are explicit; child currency and total issuance are not disclosed. The ex-date is the parent FLEXV ex-distribution market start, not the January 4 distribution date.",
        "fields": {
            "child_ccy": nd(
                URL["flex"], "2026-12-11",
                "Press release states Nasdaq listing but never states the child's trading currency; par value is not substituted for trading currency.",
                "Axiom to begin regular-way trading on Nasdaq",
            ),
            "child_issuance": nd(
                URL["flex"], "2026-12-11",
                "Press release states Flex will distribute 88% of Axiom's outstanding stock and one Axiom share per Flex share, but no total number of child shares.",
                "Flex will distribute 88%",
            ),
            "ex_date": field(
                "2026-12-28", "PRESENT", URL["flex"], "2026-12-11",
                "From on or about Dec. 28, 2026 through Dec. 31, 2026, Flex ordinary shares are expected to trade in two markets on Nasdaq",
                basis="official_ex_distribution_market_start",
                review_basis="This is the parent ordinary shares' ex-distribution market start, not the January 4, 2027 distribution date. The 'on or about' qualifier is preserved.",
                value_qualifier="on_or_about",
            ),
            "parent_identity": parent_identity(
                "FLEX", "FLEX LTD.", "0000866374", URL["flex_8k"], "2026-12-11",
                "FLEX LTD. (Exact Name of Registrant as Specified in Its Charter)",
            ),
        },
    },
    "CA-demerger_or_spin_off-07-review02-20260513": {
        "outcome": "FIELDS_ADJUDICATED",
        "note": "FDX spin-off: ex-distribution market start, parent and estimated child issuance are explicit; child currency is not stated. The 119,273,833 share count is the explicit estimate in the Form 10 information statement, not a final record-date count.",
        "fields": {
            "child_ccy": nd(
                URL["fdx"], "2026-05-13",
                "Press release/Form 10 identify NYSE listing and FDXF but no trading currency; no par-value-based currency substitution.",
                "FDXF",
            ),
            "child_issuance": field(
                "119,273,833", "PRESENT", URL["fdx_form10"], "2026-05-13",
                "FedEx will distribute approximately 119,273,833 shares of our common stock in the Spin-Off, based on the approximately 238,547,667 shares of FedEx common stock outstanding as of February 28, 2026",
                basis="official_form10_information_statement",
                review_basis="Explicit approximate distribution count in the Form 10 information statement; actual count depends on shares outstanding at the record date.",
                value_qualifier="approximately",
            ),
            "ex_date": field(
                "2026-05-27", "PRESENT", URL["fdx"], "2026-05-13",
                "Beginning May 27, 2026 and ending at the close of business on May 29, 2026, it is expected that there will be two markets for FedEx common stock on the NYSE",
                basis="official_ex_distribution_market_start",
                review_basis="Parent FDX ex-distribution market start, not the distribution date.",
            ),
            "parent_identity": parent_identity(
                "FDX", "FedEx Corp.", "0001048911", URL["fdx"], "2026-05-13",
                "FedEx Corp. (NYSE: FDX",
            ),
        },
    },
    "CA-demerger_or_spin_off-09-review02-20260605": {
        "outcome": "FIELDS_ADJUDICATED",
        "note": "Honeywell Aerospace spin-off: ex-distribution market start and parent are explicit; child currency and total issuance are not stated.",
        "fields": {
            "child_ccy": nd(
                URL["hon_aero"], "2026-06-05",
                "Press release states Nasdaq listing but no child trading currency.",
                "Honeywell Aerospace expected to begin trading on Nasdaq",
            ),
            "child_issuance": nd(
                URL["hon_aero"], "2026-06-05",
                "Press release states 'all of the issued and outstanding shares' but no total number.",
                "Honeywell will distribute all of the issued and outstanding shares of Honeywell Aerospace common stock",
            ),
            "ex_date": field(
                "2026-06-15", "PRESENT", URL["hon_aero"], "2026-06-05",
                "beginning on June 15, 2026 and continuing through June 26, 2026",
                basis="official_ex_distribution_market_start",
                review_basis="Parent HON ex-distribution market start (HONIV), not the June 29 distribution date.",
            ),
            "parent_identity": parent_identity(
                "HON", "Honeywell International Inc.", "0000773840", URL["hon_aero"], "2026-06-05",
                "Honeywell (NASDAQ: HON)",
            ),
        },
    },
    "CA-demerger-hon-solstice-2024-10-08-review02-20251001": {
        "outcome": "FIELDS_ADJUDICATED",
        "note": "Honeywell Solstice spin-off: ex-distribution market start and parent are explicit; child currency and total issuance are not stated.",
        "fields": {
            "child_ccy": nd(
                URL["hon_solstice"], "2025-10-01",
                "Press release states Nasdaq listing but no child trading currency.",
                "Solstice expected to begin trading on Nasdaq",
            ),
            "child_issuance": nd(
                URL["hon_solstice"], "2025-10-01",
                "Press release states 'all of the issued and outstanding shares' but no total number.",
                "Honeywell will distribute all of the issued and outstanding shares of Solstice common stock",
            ),
            "ex_date": field(
                "2025-10-20", "PRESENT", URL["hon_solstice"], "2025-10-01",
                "beginning on October 20, 2025 and continuing through October 29, 2025",
                basis="official_ex_distribution_market_start",
                review_basis="Parent HON ex-distribution market start (HON WI), not the October 17 record date or October 30 distribution date.",
            ),
            "parent_identity": parent_identity(
                "HON", "Honeywell International Inc.", "0000773840", URL["hon_solstice"], "2025-10-01",
                "Honeywell (NASDAQ: HON)",
            ),
        },
    },
    "CA-demerger-ge-healthcare-2021-11-09-review02-20221130": {
        "outcome": "FIELDS_ADJUDICATED",
        "note": "GE HealthCare spin-off: source gives record date, distribution after market close and child first trading day, but no ex-distribution date; child currency and total issuance are not disclosed.",
        "fields": {
            "child_ccy": nd(
                URL["gehc"], "2022-11-30",
                "Source identifies Nasdaq listing and GEHC but no child trading currency.",
                "GE HealthCare to begin trading on The Nasdaq Market LLC",
            ),
            "child_issuance": nd(
                URL["gehc"], "2022-11-30",
                "Source gives at least 80.1% of outstanding shares, not a total share count.",
                "GE's Board of Directors approved a distribution to GE shareholders of at least 80.1% of the outstanding shares of GE HealthCare",
            ),
            "ex_date": nd(
                URL["gehc"], "2022-11-30",
                "No ex-date or ex-distribution date is stated. The source gives record date December 16, 2022, distribution after market close January 3, 2023 and GEHC first Nasdaq trading January 4, 2023; none substitutes for the parent ex-date.",
                "GE HealthCare to begin trading on The Nasdaq Market LLC",
            ),
            "parent_identity": parent_identity(
                "GE", "General Electric Company", "0000040545", URL["gehc"], "2022-11-30",
                "General Electric Company",
            ),
        },
    },
    "CA-demerger-ge-vernova-2021-11-09-review02-20240229": {
        "outcome": "FIELDS_ADJUDICATED",
        "note": "GE Vernova spin-off: ex-distribution market start and parent are explicit; child currency and total issuance are not stated. The model's child_issuance ratio is not an issuance quantity.",
        "fields": {
            "child_ccy": nd(
                URL["gev"], "2024-02-29",
                "Source identifies NYSE and GEV but no child trading currency.",
                "The company is expected to begin trading on the New York Stock Exchange",
            ),
            "child_issuance": nd(
                URL["gev"], "2024-02-29",
                "Source says all shares of GE Vernova common stock, not a total number.",
                "approved a distribution to GE shareholders of all shares of GE Vernova's common stock",
            ),
            "ex_date": field(
                "2024-03-27", "PRESENT", URL["gev"], "2024-02-29",
                "Beginning on March 27, 2024 and continuing through April 1, 2024",
                basis="official_ex_distribution_market_start",
                review_basis="Parent GE ex-distribution market start (GE WI), not the April 2 distribution date.",
            ),
            "parent_identity": parent_identity(
                "GE", "General Electric Company", "0000040545", URL["gev"], "2024-02-29",
                "General Electric Company",
            ),
        },
    },
    "CA-merger-06-review02-20260202": {
        "outcome": "BRANCH_FIELDS_REMAIN_UNRESOLVED",
        "note": "TCBX merger completion: identities, election, currency, dates and receiving security are explicit. Cash and stock terms are conditional on the holder's election and have no scalar branch contract; they remain UNRESOLVED with the disclosed terms recorded.",
        "fields": {
            "target_identity": field(
                "Keystone Bancshares, Inc.", "PRESENT", URL["tcbx"], "2026-02-02",
                "completed its merger with Keystone Bancshares, Inc.",
                basis="official_merger_completion",
                review_basis="Target identified in the completed-merger 8-K.",
            ),
            "acquirer_identity": field(
                "Third Coast Bancshares, Inc.", "PRESENT", URL["tcbx"], "2026-02-02",
                "Third Coast Bancshares, Inc.",
                basis="official_merger_completion",
                review_basis="Acquirer identified by the filing issuer and transaction description.",
            ),
            "option_election": field(
                {"election_type": "stock_or_cash"}, "PRESENT", URL["tcbx"], "2026-02-02",
                "with respect to which such holder made a cash election",
                basis="official_merger_completion",
                review_basis="Consideration includes a cash-election branch and a non-cash-election stock branch.",
            ),
            "cash_term": field(
                None, "UNRESOLVED", URL["tcbx"], "2026-02-02",
                "approximately $12.60 in cash",
                basis="official_branch_consideration_review",
                review_basis="Cash Election Shares receive approximately $12.60 in cash; non-cash-election shares receive no cash. A single unconditional cash-per-share scalar is not defined; aggregate cash was approximately $20 million.",
                disclosed_terms={
                    "kind": "holder_election_branch",
                    "cash_election_usd_per_share": "12.60",
                    "non_cash_election_cash": "0",
                    "aggregate_cash_cap_usd": "20000000",
                },
            ),
            "cash_ccy": field(
                "USD", "PRESENT", URL["tcbx"], "2026-02-02",
                "approximately $12.60 in cash",
                basis="dollar_amount_adjacent_currency",
                review_basis="The conditional cash branch is stated in dollars; USD is the issuer's US reporting currency.",
            ),
            "stock_term": field(
                None, "UNRESOLVED", URL["tcbx"], "2026-02-02",
                "0.13540 shares of common stock, par value $1.00 per share, of the Company",
                basis="official_branch_consideration_review",
                review_basis="Cash Election Shares receive 0.13540 Third Coast shares; non-cash-election shares receive 0.45925 shares. Two branch-specific exchange ratios exist; no single scalar contract is defined.",
                disclosed_terms={
                    "kind": "holder_election_branch",
                    "cash_election_shares": "0.13540",
                    "non_cash_election_shares": "0.45925",
                    "receiving_security": "Third Coast common stock",
                },
            ),
            "event_dates": field(
                {"announcement_date": "2025-10-22", "completion_date": "2026-02-01"},
                "PRESENT", URL["tcbx"], "2026-02-02",
                "Agreement and Plan of Reorganization, dated as of October 22, 2025",
                basis="official_merger_completion",
                review_basis="8-K reports completion February 1, 2026 and identifies the merger agreement dated October 22, 2025.",
            ),
            "receiving_security": field(
                "Third Coast Bancshares, Inc.", "PRESENT", URL["tcbx"], "2026-02-02",
                "shares of common stock, par value $1.00 per share, of the Company",
                basis="official_merger_completion",
                review_basis="Receiving security is Third Coast common stock; GT uses the issuer legal name, consistent with other merger records.",
            ),
            "receiving_currency": field(
                "USD", "PRESENT", URL["tcbx"], "2026-02-02",
                "shares of common stock, par value $1.00 per share, of the Company",
                basis="us_exchange_listing_and_dollar_par_value",
                review_basis="US-listed Third Coast common stock with dollar par value; GT merger convention uses USD.",
            ),
        },
    },
    "CA-rights-07-review02-20250227": {
        "outcome": "TERMINAL_REMAINS_INCOMPLETE",
        "note": "MPTI cancellation confirmed from the official issuer release. Per docs/ca-gt-required-restoration-03.md, terminated records remain incomplete and are not counted as required-field completion; the required fields stay UNRESOLVED rather than being turned into NOT_APPLICABLE to manufacture a pass.",
        "fields": {},
        "review_note_extra": {
            "source_url": URL["mpti"],
            "source_date": "2025-02-27",
            "quote": "no subscription rights or shares of common stock will be issued pursuant to the offering",
        },
    },
    "CA-rights-06-review02-20260911": {
        "outcome": "TERMINAL_REMAINS_INCOMPLETE",
        "note": "LEE registration withdrawal confirmed from the SEC Form RW letter. Per docs/ca-gt-required-restoration-03.md, terminated records remain incomplete and are not counted as required-field completion; required fields stay UNRESOLVED.",
        "fields": {},
        "review_note_extra": {
            "source_url": URL["lee"],
            "source_date": "2026-09-11",
            "quote": "The Registration Statement has not been declared effective",
        },
    },
    "CA-merger-06": {
        "outcome": "FORMULA_REMAINS_UNRESOLVED",
        "note": "TCBX initial cash_term is a disclosed formula (0.45925 x 20-trading-day VWAP, capped at $20 million), not an unconditional scalar. UNRESOLVED is the correct field state; the model's NOT_APPLICABLE is wrong.",
        "fields": {},
        "review_note_extra": {
            "source_url": URL["tcbx_initial"],
            "source_date": "2025-10-22",
            "quote": "an amount of cash equal to 0.45925 multiplied by the volume-weighted average price",
        },
    },
    "CA-merger-14": {
        "outcome": "COLLAR_REMAINS_UNRESOLVED",
        "note": "CSGP initial stock_term is a dollar-value stock consideration with a 10% symmetrical collar, not a fixed exchange ratio at the task date. The later 2025-02-28 0.03552 ratio must not be backfilled into the 2024-04-22 node.",
        "fields": {},
        "review_note_extra": {
            "source_url": URL["csgp_initial"],
            "source_date": "2024-04-22",
            "quote": "$2.75 in cash and $2.75 in shares of CoStar Group common stock",
        },
    },
}


def known(item):
    return item.get("status") == "NOT_APPLICABLE" or (
        item.get("status") in {"PRESENT", "DERIVED"}
        and item.get("value") not in (None, "", [], {})
    )


def missing(ref):
    return [k for k in ref["engine_required_fields"] if not known((ref.get("same_day_fields") or {}).get(k, {}))]


def apply():
    raw = PARENT.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PARENT_SHA:
        raise ValueError("Parent frozen GT hash changed")
    gt = json.loads(raw)
    refs = {ref["reference_id"]: ref for ref in gt["references"]}
    if len({*DECISIONS} - {*refs}) > 0:
        raise ValueError("Unknown references in decisions")
    reason = {
        "CA-legacy-bac-div-2026-12-04": "Source pending ex_date adjudicated; ex_date derived from official record date under US T+1.",
        "CA-buyback_or_tender-01-review02-20261102": "Follow-up final ASR price/ratio not disclosed; event date retained from original event.",
        "CA-buyback_or_tender-16-review02-20260226": "Follow-up final ASR price/ratio not disclosed; event date retained from original event.",
        "CA-buyback_or_tender-20-review02-20240502": "Follow-up ratio not disclosed; avg price and initial delivery date identified.",
        "CA-demerger_or_spin_off-02-review02-20261211": "Parent and ex-distribution market start identified; child currency/total issuance not disclosed.",
        "CA-demerger_or_spin_off-07-review02-20260513": "Parent, ex-distribution market start and approximate child issuance identified.",
        "CA-demerger_or_spin_off-09-review02-20260605": "Parent and ex-distribution market start identified; child currency/total issuance not disclosed.",
        "CA-demerger-hon-solstice-2024-10-08-review02-20251001": "Parent and ex-distribution market start identified; child currency/total issuance not disclosed.",
        "CA-demerger-ge-healthcare-2021-11-09-review02-20221130": "No parent ex-date or ex-distribution date stated; child currency/total issuance not disclosed.",
        "CA-demerger-ge-vernova-2021-11-09-review02-20240229": "Parent and ex-distribution market start identified; child currency/total issuance not disclosed.",
        "CA-merger-06-review02-20260202": "Merger identities, election, currency, dates and receiving security identified; conditional cash/stock branches remain unresolved by contract.",
        "CA-rights-07-review02-20250227": "Termination confirmed; terminated records remain incomplete by GT policy.",
        "CA-rights-06-review02-20260911": "Withdrawal confirmed; terminated records remain incomplete by GT policy.",
        "CA-merger-06": "Formula cash term remains unresolved; model NOT_APPLICABLE is wrong.",
        "CA-merger-14": "Dollar-value stock term with collar remains unresolved; model NOT_APPLICABLE is wrong.",
    }
    resolved_fields = 0
    remaining_fields = 0
    for rid, decision in DECISIONS.items():
        ref = refs[rid]
        for key, item in decision["fields"].items():
            if key not in ref["engine_required_fields"]:
                raise ValueError(f"{rid}: field {key} is not required")
            for container in ("same_day_fields", "engine_fields", "cumulative_fields"):
                ref.setdefault(container, {})[key] = copy.deepcopy(item)
        ref["missing_required_fields"] = missing(ref)
        if decision.get("review_status_after"):
            ref["review_status"] = decision["review_status_after"]
        ref["pending_field_review"] = {
            "review_id": REVIEW_ID,
            "reviewed_at": "2026-12-23",
            "outcome": decision["outcome"],
            "note": decision["note"],
            **({"terminal_evidence": decision["review_note_extra"]} if decision.get("review_note_extra") else {}),
        }
        if rid == "CA-legacy-bac-div-2026-12-04" and not ref["missing_required_fields"]:
            ref["gt_node_role"] = "INITIAL_COMPLETE"
        # Count unresolved required fields after the edit.  NOT_DISCLOSED is a
        # resolved field status even though the value is not known.
        for k in ref["engine_required_fields"]:
            status = ((ref.get("same_day_fields") or {}).get(k) or {}).get("status")
            if status in {"UNRESOLVED", "PENDING", "PLACEHOLDER"}:
                remaining_fields += 1
        resolved_fields += sum(
            1 for item in decision["fields"].values() if item["status"] not in {"UNRESOLVED", "PENDING"}
        )

    # The frozen pointer and source review counter are intentionally unchanged.
    gt.update(
        schema_version="ca-announcement-gt-v3.5-pending-adjudicated-01",
        dataset_status="versioned_review_candidate",
        parent_gt=str(PARENT.relative_to(ROOT)).replace("\\", "/"),
        parent_gt_sha256=PARENT_SHA,
        review_candidate="reports/ca-gt-pending-review-20261223",
        pending_field_review={
            "review_id": REVIEW_ID,
            "reviewed_at": "2026-12-23",
            "reviewed_references": len(DECISIONS),
            "adjudicated_field_updates": resolved_fields,
            "remaining_unresolved_required_fields": remaining_fields,
            "frozen_parent_unchanged": True,
            "source_policy": "official source documents only; no agent prediction used as authority",
        },
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(gt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    decisions = {
        "schema_version": "ca-gt-pending-adjudication-v1",
        "review_id": REVIEW_ID,
        "reviewed_at": "2026-12-23",
        "parent_gt": gt["parent_gt"],
        "parent_gt_sha256": PARENT_SHA,
        "output": str(OUT.relative_to(ROOT)).replace("\\", "/"),
        "scope": "all 15 announcement references marked gt_pending in reports/ca-full229-retest-20261223; fields resolved only where the source supports a determinate state",
        "policy": "PRESENT/DERIVED require support; NOT_DISCLOSED requires full-document review; NOT_APPLICABLE is not used to manufacture completion; formula/branch/terminated records remain unresolved where no scalar/complete contract applies",
        "decisions": {
            rid: {
                **{k: v for k, v in decision.items() if k != "fields"},
                "field_updates": decision["fields"],
            }
            for rid, decision in DECISIONS.items()
        },
    }
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    (REVIEW_DIR / "decisions.json").write_text(
        json.dumps(decisions, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8"
    )
    manifest = {
        "schema_version": "ca-gt-review-candidate-manifest-v1",
        "review_id": REVIEW_ID,
        "parent_announcement": str(PARENT.relative_to(ROOT)).replace("\\", "/"),
        "parent_announcement_sha256": PARENT_SHA,
        "candidate_announcement": str(OUT.relative_to(ROOT)).replace("\\", "/"),
        "candidate_announcement_sha256": hashlib.sha256(OUT.read_bytes()).hexdigest(),
        "reviewed_references": len(DECISIONS),
        "adjudicated_field_updates": resolved_fields,
        "remaining_unresolved_required_fields": remaining_fields,
        "decisions_file": str((REVIEW_DIR / "decisions.json").relative_to(ROOT)).replace("\\", "/"),
        "frozen_parent_unchanged": True,
    }
    (REVIEW_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


if __name__ == "__main__":
    print(json.dumps(apply(), ensure_ascii=False, indent=2))
