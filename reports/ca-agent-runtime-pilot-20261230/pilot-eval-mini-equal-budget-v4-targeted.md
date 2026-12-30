# LLM-first agent pilot — engine-evaluator shadow comparison

Shadow scoring only; GT is loaded after the run and is never passed to the agent. Results are small-n and illustrative, not a new benchmark baseline.

## PAYX 2025-01-07 — ESCALATED / total_token_budget
- GT: CA-merger-13 (MERGER_AND_ACQUISITION)
- Agent: group=C, value=4/5, status=9/9, fabricated=0
  - mismatch `cash_term`: GT=PRESENT '22.50' vs agent=PRESENT 68.0
- Baseline mini: group=C value=4/5 status=9/9; sol: group=C value=4/5 status=9/9
- Guardrail: ok=False, errors=['document_not_read', 'document_not_read', 'quote_not_grounded'], warnings=[]; tools=['list_documents', 'read_document', 'get_action_contract']

## AFBI 2026-03-31 — ESCALATED / total_token_budget
- GT: CA-merger-19 (MERGER_AND_ACQUISITION)
- Agent: group=C, value=3/5, status=7/9, fabricated=0
  - mismatch `cash_term`: GT=PRESENT '23.00' vs agent=NOT_DISCLOSED_AT_ANNOUNCEMENT None
  - mismatch `cash_ccy`: GT=PRESENT 'USD' vs agent=NOT_APPLICABLE None
- Baseline mini: group=A value=5/5 status=9/9; sol: group=A value=5/5 status=9/9
- Guardrail: ok=False, errors=['required_field_marked_not_applicable', 'required_field_marked_not_applicable', 'required_field_marked_not_applicable'], warnings=['not_disclosed_without_excerpt', 'not_disclosed_without_excerpt', 'announcement_date_mismatch']; tools=['list_documents', 'read_document', 'get_action_contract']

## AAPL 2026-11-02 — ESCALATED / model_call_budget
- GT: CA-legacy-aapl-div-2026-11-12 (REGULAR_CASH_DIVIDEND)
- Agent: group=A, value=4/4, status=4/4, fabricated=0
- Baseline mini: group=A value=4/4 status=4/4; sol: group=A value=4/4 status=4/4
- Guardrail: ok=False, errors=['quote_not_grounded', 'quote_not_grounded', 'quote_not_grounded'], warnings=[]; tools=['list_documents', 'search_documents', 'get_action_contract', 'read_document']

## BOC 2026-09-11 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-buyback_or_tender-03 (BUYBACK_OR_TENDER)
- Agent: group=B, value=1/1, status=3/3, fabricated=0
- Baseline mini: group=B value=1/1 status=3/3; sol: group=B value=1/1 status=3/3
- Guardrail: ok=True, errors=[], warnings=['not_disclosed_without_excerpt', 'not_disclosed_without_excerpt', 'value_not_in_quote']; tools=['list_documents', 'read_document', 'get_action_contract']

