"""Central registry of the deterministic corporate-action rules and their provenance.

The executable rules stay in the module where they are used; this file is the
single audit surface that answers: which rules exist, what each does, whether it
is hand-written or learned, and whether a holdout run has verified it generalises.

Run ``python3 tools/rules_registry.py`` to write/refresh ``data/rules-registry.json``.
"""

from .ai.dividend_terms import _BOARD_INCREASE_FROM, board_increase_terms, scan_rates
from .extract import (AMOUNT_RX, FROM_TO_INCREASE_RX, INCREASE_RX,
                      extract_dividend_fields, extract_installments)
from .research_resolution import passage_terms
from .research_tools import _registry_candidate, _table_candidate
from .us_discovery import _installment_candidates, _stale_candidate


def _rule(rule_id, kind, file, purpose, *, regex=None, function=None,
          provenance="hand-written", holdout_verified=False, test=None):
    return {"id": rule_id, "kind": kind, "file": file, "purpose": purpose,
            "pattern": regex.pattern if regex is not None else None,
            "function": function.__name__ if function is not None else None,
            "provenance": provenance, "holdout_verified": holdout_verified,
            "test": test}


RULES = (
    _rule("amount.per_share", "extractor", "d2d/extract.py",
          '"dividend of $X per share" amount', regex=AMOUNT_RX,
          test="tests/test_dividend_raise.py"),
    _rule("amount.increase_to", "extractor", "d2d/extract.py",
          '"dividend increase to $X per share" amount', regex=INCREASE_RX),
    _rule("amount.from_to_increase", "extractor", "d2d/extract.py",
          '"from $X per share to $Y per share" -> new rate Y', regex=FROM_TO_INCREASE_RX,
          test="tests/test_dividend_raise.py"),
    _rule("amount.installments", "extractor", "d2d/extract.py",
          '"payable in N installments of $P" -> one event per installment',
          function=extract_installments, holdout_verified=True,
          test="tests/test_dividend_raise.py"),
    _rule("extract.dividend_fields", "extractor", "d2d/extract.py",
          "sentence-level dividend field extraction", function=extract_dividend_fields),
    _rule("increase.from_to", "assessment", "d2d/ai/dividend_terms.py",
          'detect "declared an increase ... from $X to $Y" (from-first order)',
          regex=_BOARD_INCREASE_FROM),
    _rule("increase.board_terms", "assessment", "d2d/ai/dividend_terms.py",
          "select the new rate from an approval + to/from pair", function=board_increase_terms,
          test="tests/test_dividend_reference_recovery.py"),
    _rule("rates.scan", "assessment", "d2d/ai/dividend_terms.py",
          "identify new vs prior per-share rates (excludes the old rate)", function=scan_rates),
    _rule("candidate.table", "discovery", "d2d/research_tools.py",
          "dividend-history table row in the window -> candidate", function=_table_candidate),
    _rule("candidate.registry", "discovery", "d2d/research_tools.py",
          "xlsx/registry row in the window -> candidate", function=_registry_candidate),
    _rule("candidate.installments", "discovery", "d2d/us_discovery.py",
          "multi-installment announcement -> one candidate per installment",
          function=_installment_candidates, test="tests/test_dividend_raise.py"),
    _rule("candidate.stale", "filter", "d2d/us_discovery.py",
          "drop candidates whose extracted event dates predate the window",
          function=_stale_candidate),
    _rule("grounding.passage_terms", "validation", "d2d/research_resolution.py",
          "grounding-only validation: verbatim quote + span; model owns semantics",
          function=passage_terms, test="tests/test_research_resolution.py"),
)
