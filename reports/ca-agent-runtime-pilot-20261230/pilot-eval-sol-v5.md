# LLM-first agent pilot — engine-evaluator shadow comparison

Shadow scoring only; GT is loaded after the run and is never passed to the agent. Results are small-n and illustrative, not a new benchmark baseline.

## IBCP 2026-03-18 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-merger-05 (MERGER_AND_ACQUISITION)
- Agent: group=A, value=8/8, status=9/9, fabricated=0
- Baseline mini: group=C value=7/8 status=9/9; sol: group=C value=4/8 status=6/9
- Guardrail: ok=True, errors=[], warnings=['value_not_in_quote']; tools=['list_documents', 'read_document', 'get_action_contract', 'search_documents']

## WBA 2025-03-06 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-merger-12 (MERGER_AND_ACQUISITION)
- Agent: group=C, value=4/5, status=7/9, fabricated=2
  - mismatch `acquirer_identity`: GT=PRESENT 'Sycamore Partners affiliate' vs agent=PRESENT 'Blazing Star Parent, LLC'
  - mismatch `receiving_security`: GT=NOT_APPLICABLE None vs agent=PRESENT 'One non-transferable Divested Asset Proceed Right (DAP Right) per WBA share'
  - mismatch `receiving_currency`: GT=NOT_APPLICABLE None vs agent=DERIVED 'USD'
- Baseline mini: group=C value=4/5 status=9/9; sol: group=C value=4/5 status=9/9
- Guardrail: ok=True, errors=[], warnings=['value_not_in_quote', 'receiving_fields_on_cash_only_deal']; tools=['list_documents', 'read_document', 'get_action_contract']

## PAYX 2025-01-07 — REVIEW_REQUIRED / guardrail_passed
- GT: CA-merger-13 (MERGER_AND_ACQUISITION)
- Agent: group=A, value=5/5, status=9/9, fabricated=0
- Baseline mini: group=C value=4/5 status=9/9; sol: group=C value=4/5 status=9/9
- Guardrail: ok=True, errors=[], warnings=[]; tools=['list_documents', 'read_document', 'get_action_contract']

## AFBI 2026-03-31 — ESCALATED / input_token_budget
- GT: CA-merger-19 (MERGER_AND_ACQUISITION)
- Agent: group=C, value=0/5, status=4/9, fabricated=0
  - mismatch `target_identity`: GT=PRESENT 'Affinity Bancshares, Inc.' vs agent=NOT_DISCLOSED_AT_ANNOUNCEMENT None
  - mismatch `acquirer_identity`: GT=PRESENT 'Fidelity BancShares (N.C.), Inc.' vs agent=NOT_DISCLOSED_AT_ANNOUNCEMENT None
  - mismatch `cash_term`: GT=PRESENT '23.00' vs agent=NOT_DISCLOSED_AT_ANNOUNCEMENT None
  - mismatch `cash_ccy`: GT=PRESENT 'USD' vs agent=NOT_DISCLOSED_AT_ANNOUNCEMENT None
  - mismatch `event_dates`: GT=PRESENT {'announcement_date': '2026-03-30'} vs agent=NOT_DISCLOSED_AT_ANNOUNCEMENT None
- Baseline mini: group=A value=5/5 status=9/9; sol: group=A value=5/5 status=9/9
- Guardrail: ok=None, errors=[], warnings=[]; tools=['list_documents', 'read_document', 'get_action_contract', 'search_documents']

