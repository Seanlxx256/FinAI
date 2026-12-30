# LLM-first agent pilot — engine-evaluator shadow comparison

Shadow scoring only; GT is loaded after the run and is never passed to the agent. Results are small-n and illustrative, not a new benchmark baseline.

## IBCP 2026-03-18 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-merger-05 (MERGER_AND_ACQUISITION)
- Agent: group=A, value=8/8, status=9/9, fabricated=0
- Baseline mini: group=C value=7/8 status=9/9; sol: group=C value=4/8 status=6/9
- Guardrail: ok=True, errors=[], warnings=['value_not_in_quote']; tools=['search_documents', 'read_document', 'get_action_contract']

## WBA 2025-03-06 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-merger-12 (MERGER_AND_ACQUISITION)
- Agent: group=C, value=4/5, status=9/9, fabricated=0
  - mismatch `acquirer_identity`: GT=PRESENT 'Sycamore Partners affiliate' vs agent=PRESENT 'an entity affiliated with Sycamore Partners'
- Baseline mini: group=C value=4/5 status=9/9; sol: group=C value=4/5 status=9/9
- Guardrail: ok=True, errors=[], warnings=[]; tools=['list_documents', 'search_documents', 'read_document', 'get_action_contract']

## PAYX 2025-01-07 — ESCALATED / total_token_budget
- GT: CA-merger-13 (MERGER_AND_ACQUISITION)
- Agent: group=A, value=5/5, status=6/9, fabricated=3
  - mismatch `stock_term`: GT=NOT_APPLICABLE None vs agent=PRESENT 1.0
  - mismatch `receiving_security`: GT=NOT_APPLICABLE None vs agent=PRESENT 'common stock, par value $0.01 per share, of the Surviving Corporation'
  - mismatch `receiving_currency`: GT=NOT_APPLICABLE None vs agent=PRESENT 'USD'
- Baseline mini: group=C value=4/5 status=9/9; sol: group=C value=4/5 status=9/9
- Guardrail: ok=False, errors=['quote_not_grounded', 'quote_not_grounded'], warnings=['value_not_in_quote']; tools=['list_documents', 'read_document', 'get_action_contract']

## AFBI 2026-03-31 — ESCALATED / tool_call_budget
- GT: CA-merger-19 (MERGER_AND_ACQUISITION)
- Agent: group=C, value=4/5, status=9/9, fabricated=0
  - mismatch `event_dates`: GT=PRESENT {'announcement_date': '2026-03-30'} vs agent=PRESENT {'announcement_date': '2026-03-31'}
- Baseline mini: group=A value=5/5 status=9/9; sol: group=A value=5/5 status=9/9
- Guardrail: ok=False, errors=['quote_not_grounded'], warnings=[]; tools=['list_documents', 'read_document', 'get_action_contract']

## AAPL 2026-11-02 — ESCALATED / model_call_budget
- GT: CA-legacy-aapl-div-2026-11-12 (REGULAR_CASH_DIVIDEND)
- Agent: group=C, value=3/4, status=4/4, fabricated=0
  - mismatch `ex_date`: GT=DERIVED '2026-11-12' vs agent=DERIVED '2026-11-11'
- Baseline mini: group=A value=4/4 status=4/4; sol: group=A value=4/4 status=4/4
- Guardrail: ok=False, errors=['t_plus_1_derivation_mismatch'], warnings=[]; tools=['list_documents', 'read_document', 'get_action_contract']

## FTLF 2025-02-05 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-stock_split_reverse-01 (STOCK_SPLIT_REVERSE)
- Agent: group=A, value=4/4, status=4/4, fabricated=0
- Baseline mini: group=A value=4/4 status=4/4; sol: group=A value=4/4 status=4/4
- Guardrail: ok=True, errors=[], warnings=['value_not_numeric']; tools=['list_documents', 'read_document', 'get_action_contract']

## SYRS 2025-02-28 — ESCALATED / total_token_budget
- GT: CA-delisting-04 (DELISTING)
- Agent: group=A, value=1/1, status=1/1, fabricated=0
- Baseline mini: group=A value=1/1 status=1/1; sol: group=A value=1/1 status=1/1
- Guardrail: ok=False, errors=['quote_not_grounded'], warnings=[]; tools=['list_documents', 'read_document', 'get_action_contract']

## DIT 2026-02-10 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-stock-dividend-01 (STOCK_OR_BONUS_DIVIDEND)
- Agent: group=C, value=3/4, status=4/4, fabricated=0
  - mismatch `ex_date`: GT=PRESENT '2026-03-20' vs agent=PRESENT '2026-03-23'
- Baseline mini: group=C value=3/4 status=3/4; sol: group=A value=4/4 status=4/4
- Guardrail: ok=True, errors=[], warnings=['value_not_in_quote']; tools=['list_documents', 'read_document', 'get_action_contract']

## BOC 2026-09-11 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-buyback_or_tender-03 (BUYBACK_OR_TENDER)
- Agent: group=B, value=1/1, status=3/3, fabricated=0
- Baseline mini: group=B value=1/1 status=3/3; sol: group=B value=1/1 status=3/3
- Guardrail: ok=True, errors=[], warnings=['not_disclosed_without_excerpt', 'not_disclosed_without_excerpt', 'value_not_in_quote']; tools=['search_documents', 'read_document', 'get_action_contract']

## NBY 2025-08-26 — ESCALATED / invalid_model_output
- GT: CA-special-cash-04 (SPECIAL_CASH_DIVIDEND)
- Agent: group=A, value=4/4, status=4/4, fabricated=0
- Baseline mini: group=A value=4/4 status=4/4; sol: group=A value=4/4 status=4/4
- Guardrail: ok=False, errors=['quote_not_grounded'], warnings=[]; tools=['search_documents', 'read_document', 'get_action_contract']

## AHT 2026-01-27 — ESCALATED / model_call_budget
- GT: CA-roc-03 (RETURN_OF_CAPITAL)
- Agent: group=B, value=3/3, status=4/5, fabricated=1
  - mismatch `amount_per_share`: GT=NOT_DISCLOSED_AT_ANNOUNCEMENT None vs agent=PRESENT 2.1124
- Baseline mini: group=B value=3/3 status=5/5; sol: group=B value=3/3 status=5/5
- Guardrail: ok=False, errors=['quote_not_grounded'], warnings=['not_disclosed_without_excerpt']; tools=['search_documents', 'read_document', 'get_action_contract']

## VATE 2024-02-26 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-rights-01 (RIGHTS_ISSUE)
- Agent: group=C, value=2/3, status=3/5, fabricated=1
  - mismatch `subscription_ratio`: GT=PRESENT '1 right per 1 common share' vs agent=NOT_DISCLOSED_AT_ANNOUNCEMENT None
  - mismatch `ex_date`: GT=NOT_DISCLOSED_AT_ANNOUNCEMENT None vs agent=PRESENT '2024-03-06'
- Baseline mini: group=B value=3/3 status=5/5; sol: group=B value=3/3 status=5/5
- Guardrail: ok=True, errors=[], warnings=['not_disclosed_without_excerpt', 'not_disclosed_without_excerpt']; tools=['list_documents', 'read_document', 'get_action_contract']

## MGN 2026-12-14 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-suspension-01 (TRADING_SUSPENSION)
- Agent: group=B, value=3/3, status=4/4, fabricated=0
- Baseline mini: group=B value=3/3 status=3/4; sol: group=B value=3/3 status=4/4
- Guardrail: ok=True, errors=[], warnings=['not_disclosed_without_excerpt', 'value_not_in_quote']; tools=['list_documents', 'read_document', 'get_action_contract']

## TJGC 2026-10-14 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-suspension-02 (TRADING_SUSPENSION)
- Agent: group=C, value=3/3, status=3/4, fabricated=1
  - mismatch `trading_resumption_at`: GT=NOT_DISCLOSED_AT_ANNOUNCEMENT None vs agent=PRESENT '2026-10-28'
- Baseline mini: group=B value=3/3 status=3/4; sol: group=B value=3/3 status=4/4
- Guardrail: ok=True, errors=[], warnings=['value_not_in_quote']; tools=['search_documents', 'read_document', 'get_action_contract']

## FLEX 2026-05-05 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-demerger_or_spin_off-02 (DEMERGER_OR_SPIN_OFF)
- Agent: group=B, value=1/1, status=6/6, fabricated=0
- Baseline mini: group=B value=1/1 status=5/6; sol: group=B value=1/1 status=6/6
- Guardrail: ok=True, errors=[], warnings=['not_disclosed_without_excerpt', 'not_disclosed_without_excerpt', 'not_disclosed_without_excerpt', 'not_disclosed_without_excerpt', 'not_disclosed_without_excerpt']; tools=['list_documents', 'read_document', 'get_action_contract']

## SITC 2024-07-30 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-demerger_or_spin_off-05 (DEMERGER_OR_SPIN_OFF)
- Agent: group=C, value=0/2, status=4/6, fabricated=0
  - mismatch `child_ticker`: GT=PRESENT 'CURB' vs agent=NOT_DISCLOSED_AT_ANNOUNCEMENT None
  - mismatch `parent_identity`: GT=PRESENT {'ticker': 'SITC', 'name': 'SITE Centers Corp.  (SITC, SITC-PA)  (CIK 0000894315)', 'cik': '0000894315'} vs agent=NOT_DISCLOSED_AT_ANNOUNCEMENT None
- Baseline mini: group=B value=2/2 status=6/6; sol: group=B value=2/2 status=6/6
- Guardrail: ok=True, errors=[], warnings=['value_not_in_quote']; tools=['search_documents', 'read_document', 'get_action_contract']

