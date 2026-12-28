"""Repeatable safety check for the event-shape sentinel.

Why this is a command and not an ad-hoc script
---------------------------------------------
The sentinel's pattern list is hand-written and will be extended by hand. Every
edit risks blocking healthy cases. Before this existed, the false-positive scan
was run manually, which means it would eventually be skipped.

Why a false-positive check alone is not enough
---------------------------------------------
Deleting every pattern scores a perfect zero false positives. So the check pairs
two sides that must BOTH pass:

  * negative side -- real corpus and real benign phrasings must NOT fire
  * positive side -- the known unsupported shapes MUST still fire

A change that silences the sentinel fails the positive side. A change that makes
it trigger-happy fails the negative side. Neither can pass alone.
"""

import json
from pathlib import Path

from .extract import event_shape_flags
from .textutil import html_to_text

# A plain declaration. Fixtures append benign text to this so a per-share amount
# exists and the declaration window is actually opened -- otherwise a fixture
# would pass trivially just because there is nothing to scan.
_DECL = ("The Board declared a dividend of $0.27 per share, payable on "
         "November 16, 2026 to holders of record on November 12, 2026.")

# Benign phrasings taken verbatim from the real corpus. Each one previously
# caused a false positive when the sentinel scanned whole documents.
NEGATIVE_FIXTURES: tuple[tuple[str, str], ...] = (
    ("director_compensation_election",
     " Non-employee directors may instead elect to receive the annual cash "
     "retainer, committee cash retainer fees or stock units."),
    ("form4_insider_drip_purchase",
     " The reporting person acquired these shares under a dividend reinvestment "
     "plan, pursuant to a dividend reinvestment arrangement."),
    ("annual_total_quarterly_instalments",
     " For fiscal 2027, the annual dividend was or will be paid in four quarterly "
     "installments of $0.2475 per share."),
    ("transfer_agent_plan_description",
     " Computershare administers a Direct Stock Purchase and Dividend "
     "Reinvestment Plan for the company."),
    ("severance_instalments",
     " Such payments shall be made in substantially equal installments in "
     "accordance with the Company's standard payroll practices."),
    ("debt_repayment_instalments",
     " Borrowings under certain of these facilities are repaid semi-annually in "
     "equal installments up to the applicable maturity date."),
    ("supplier_finance_option",
     " Participating suppliers may, at their sole option, elect to receive early "
     "payment from a financial institution."),
    # "proposed" is only disqualifying when it is about the distribution. A board
    # proposing something else in the same release must not block the dividend.
    ("board_proposed_bylaw_change",
     " The Board proposed an amendment to the Company's by-laws."),
    ("expects_guidance_not_declaration",
     " Management expects revenue growth to continue in the second half."),
    # A closed or negated aside is not the declaration being verified. Both of
    # these were measured blocking a genuine declaration end-to-end.
    ("shareholders_rejected_prior_proposal",
     " Shareholders last year rejected a proposed dividend of $0.50."),
    ("withdrawn_special_expectation",
     " The Company no longer expects to declare a special dividend."),
)

# Shapes the sentinel MUST catch. If any of these stops firing, the sentinel has
# been weakened, no matter how clean the false-positive number looks.
POSITIVE_CONTROLS: tuple[tuple[str, str, str], ...] = (
    ("CASH_OR_STOCK_ELECTION",
     " Shareholders may elect to receive the dividend in cash or in newly issued "
     "shares under the Dividend Reinvestment Plan.",
     "elective dividend: cash AF formula does not apply"),
    ("STOCK_SETTLED_DIVIDEND",
     " The dividend will be satisfied by the issue of new shares unless "
     "shareholders elect otherwise.",
     "scrip dividend: not a cash distribution at all"),
    ("INSTALMENT_PAYMENT",
     " The dividend will be paid in two equal instalments.",
     "one declaration, two cash flows"),
    ("CONDITIONAL_DECLARATION",
     " The dividend remains subject to shareholder approval.",
     "declaration not final"),
    # Quote faithfulness is not entailment. Each clause below carries the SAME
    # amount and pay date as the declaration above, so field comparison alone
    # passes every one of them. Before these were added, all four reached
    # VERIFIED end-to-end.
    ("NON_FINAL_DECLARATION",
     " The Company expects to declare a further dividend of $0.27 per share.",
     "an expectation is not a declaration"),
    ("NON_FINAL_DECLARATION",
     " The Board proposed a dividend of $0.27 per share.",
     "a proposal is not a declaration"),
    ("NON_FINAL_DECLARATION",
     " Management recommends a dividend of $0.27 per share.",
     "a recommendation is not a declaration"),
    ("NON_FINAL_DECLARATION",
     " The dividend would be payable on November 16, 2026.",
     "conditional mood: the payment is not committed"),
)

# The controls above are all read NEXT TO a real declaration, which is how an
# aside is tested. That harness cannot express the opposite situation: the
# pending or withdrawn wording IS the entire document. Suppression of a negated
# phrase is gated on a final declaration existing in the same region, so these
# must still fire when nothing final is present. Without them, "we stopped
# blocking withdrawn dividends" would look identical to "we fixed a false
# positive", and only one of those is acceptable.
STANDALONE_POSITIVE_CONTROLS: tuple[tuple[str, str, str], ...] = (
    ("NON_FINAL_DECLARATION",
     "The Company no longer expects to declare a special dividend of $1.00 per share.",
     "a withdrawn distribution is not a declaration"),
    ("NON_FINAL_DECLARATION",
     "Shareholders last year rejected a proposed dividend of $0.50.",
     "a failed vote is not a declaration"),
    ("NON_FINAL_DECLARATION",
     "The board previously proposed a dividend of $0.50 and will submit it for "
     "shareholder approval next month.",
     "'previously' does not make a pending proposal final"),
)


def run_check(root: Path, scan_corpus: bool = True) -> dict:
    """Return a verdict plus the evidence behind it."""
    fp = []
    scanned = 0
    if scan_corpus:
        for meta in sorted((root / "data" / "snapshots").glob("*/*.json")):
            body = meta.with_suffix(".body")
            if not body.exists():
                continue
            try:
                raw = body.read_bytes().decode("utf-8", "ignore")
            except OSError:
                continue
            scanned += 1
            hits = event_shape_flags(html_to_text(raw))
            if hits:
                fp.append({"url": json.loads(meta.read_text()).get("url", ""),
                           "shapes": [h["shape"] for h in hits],
                           "quotes": [h["quote"][:200] for h in hits]})

    neg = []
    for name, clause in NEGATIVE_FIXTURES:
        hits = event_shape_flags(_DECL + clause)
        neg.append({"fixture": name, "fired": [h["shape"] for h in hits],
                    "pass": not hits})

    pos = []
    for shape, clause, why in POSITIVE_CONTROLS:
        hits = event_shape_flags(_DECL + clause)
        got = [h["shape"] for h in hits]
        pos.append({"shape": shape, "why": why, "fired": got,
                    "pass": shape in got})

    standalone = []
    for shape, clause, why in STANDALONE_POSITIVE_CONTROLS:
        got = [h["shape"] for h in event_shape_flags(clause)]
        standalone.append({"shape": shape, "why": why, "fired": got,
                           "pass": shape in got})

    neg_ok = all(x["pass"] for x in neg)
    pos_ok = all(x["pass"] for x in pos) and all(x["pass"] for x in standalone)
    ok = not fp and neg_ok and pos_ok
    return {
        "verdict": "PASS" if ok else "FAIL",
        "corpus_documents_scanned": scanned,
        "corpus_false_positives": len(fp),
        "corpus_hits": fp,
        "negative_fixtures_passed": sum(x["pass"] for x in neg),
        "negative_fixtures_total": len(neg),
        "negative_fixtures": neg,
        "positive_controls_passed": sum(x["pass"] for x in pos),
        "positive_controls_total": len(pos),
        "positive_controls": pos,
        "standalone_controls_passed": sum(x["pass"] for x in standalone),
        "standalone_controls_total": len(standalone),
        "standalone_controls": standalone,
        "note": "both sides must pass; zero false positives alone can be faked "
                "by deleting every pattern",
    }


def render(res: dict) -> str:
    L = []
    A = L.append
    A(f"verdict: {res['verdict']}")
    A("")
    A(f"real corpus       : {res['corpus_false_positives']} false positives "
      f"over {res['corpus_documents_scanned']} snapshots  (target 0)")
    A(f"benign phrasings  : {res['negative_fixtures_passed']}/"
      f"{res['negative_fixtures_total']} correctly ignored")
    A(f"known bad shapes  : {res['positive_controls_passed']}/"
      f"{res['positive_controls_total']} still caught")
    A(f"standalone bad    : {res.get('standalone_controls_passed', 0)}/"
      f"{res.get('standalone_controls_total', 0)} still caught with no "
      f"declaration present")
    for x in res.get("standalone_controls", []):
        if not x["pass"]:
            A(f"  MISSED SHAPE    {x['shape']}: {x['why']}")
    for x in res["negative_fixtures"]:
        if not x["pass"]:
            A(f"  FALSE POSITIVE  {x['fixture']}: {x['fired']}")
    for x in res["positive_controls"]:
        if not x["pass"]:
            A(f"  MISSED SHAPE    {x['shape']}: {x['why']}")
    for h in res["corpus_hits"]:
        A(f"  CORPUS HIT      {h['url']}")
        for q in h["quotes"]:
            A(f"                  > {q}")
    return "\n".join(L)