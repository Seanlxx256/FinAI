# CA Engine Required-Terms Final Design

Date: 2026-12-16  
Status: design decision (implementation follows)

## 1. Decision summary

### Franking

```text
franking is market-specific.
AU-listed dividends/ROC: franking required.
US-listed dividends: franking = NOT_APPLICABLE.
```

Implementation:

```text
franking_status:
  APPLICABLE | NOT_APPLICABLE
franking_percent:
  optional 0..100
franking_credit_per_share:
  optional
franking_currency:
  optional, normally AUD
```

Do not include `franking` in the denominator for US issuers.

### Currency

`ccy` is ISO 4217 currency code. It is required whenever the action has a
monetary amount or a stock consideration priced in a currency:

```text
amount ccy
subscription ccy
cash_ccy
child_ccy
receiving_currency
```

For USD-only US issuers, `currency` may be defaulted to USD, but the output
still records it when available.

### Child issuance

Design assumption:

```text
child_issuance = total number of child shares issued/distributed in the spin-off
```

It is distinct from:

```text
stock_rate       child shares per parent share
child_ticker     child security identifier
child_ccy        child price currency
```

It is required by the engine when creating the child issuance/security, but is
not needed for a pure per-share price-adjustment formula. If the source does not
disclose it at the first announcement, mark `NOT_DISCLOSED_AT_ANNOUNCEMENT`; do
not invent it. If the engine later defines it as child ISIN/security class
instead, the internal field should be renamed, not silently reused.

### M&A: option/election

`option/election` means **holder consideration election**, not an option
contract.

Assumed fields:

```text
option_election:
  election_type: none | cash | stock | mixed
  election_deadline
  election_options: [cash, stock]
  proration_terms
  cash_cap
  stock_cap
```

If the merger has a fixed consideration and no holder election:

```text
option_election = NOT_APPLICABLE
```

### M&A: cash_term / stock_term

```text
cash_term:
  cash amount per target share

cash_ccy:
  ISO currency of cash_term

stock_term:
  acquirer shares received per target share

receiving_security:
  the acquirer security received

receiving_currency:
  currency of receiving_security
```

Formula:

```text
V_target = cash_term + stock_term × P_acquirer
```

Conditional rules:

```text
cash-only:
  cash_term + cash_ccy required
  stock_term/receiving_security/receiving_currency NOT_APPLICABLE

stock-only:
  stock_term + receiving_security + receiving_currency required
  cash_term/cash_ccy NOT_APPLICABLE

mixed:
  cash_term + cash_ccy + stock_term
  + receiving_security + receiving_currency
  + option_election where applicable
```

`receiving security` and `receiving currency` are mandatory for stock and mixed
consideration. For cash-only mergers they are not applicable.

### M&A: applicable event dates

Assumed fields:

```text
announcement_date        task input
election_deadline        required when option/election exists
completion_date          required when the merger is completed
payment_date             optional
```

Announcement-stage references may legitimately have no completion date.

### Buyback

Assumed engine semantics:

```text
buyback_price  = per-share buyback/tender price on the event date
buyback_ratio  = shares repurchased / shares outstanding on the event date
event_date     = announcement, tender expiration, or execution date according
                 to event_stage
```

For an authorization/program without execution data:

```text
buyback_price: NOT_DISCLOSED or NOT_APPLICABLE
buyback_ratio: NOT_DISCLOSED or NOT_APPLICABLE
authorization_amount: retained as the authorization-stage value
```

The engine's verification schema for BuyBackPrice/BuyBackRatio is still
explicitly marked as unresolved; these definitions are the internal baseline.

### Delisting and trading suspension

The engine table does not include them. Decision:

```text
keep them as separate canonical CA event types for benchmark/event detection,
but exclude them from the price-adjustment/engine price formula scoring
unless the engine later adds them.
```

## 2. Engine-required field table

| Internal action type | Engine action | Required terms (engine) | Conditional / applicability |
|---|---|---|---|
| `REGULAR_CASH_DIVIDEND` | `REGULAR_DIVIDEND` | amount, ccy, franking, ex_date, issuer identity | franking only AU; US NOT_APPLICABLE |
| `SPECIAL_CASH_DIVIDEND` | `SPECIAL_CASH` | amount, ccy, franking, ex_date, issuer identity | franking only AU |
| `RETURN_OF_CAPITAL` | `RETURN_OF_CAPITAL` | amount, ccy, franking, ex_date, official capital-return classification, issuer identity | current US GT tax-character cohort is not price-impact scorable |
| `STOCK_SPLIT_REVERSE` | `STOCK_SPLIT_STOCK_BONUS` | split_ratio, split_direction, ex_date, issuer identity | stock bonus additionally needs ratio_basis internally |
| `STOCK_OR_BONUS_DIVIDEND` | `STOCK_SPLIT_STOCK_BONUS` | split_ratio, split_direction, ex_date, issuer identity | ratio_basis needed to interpret stock-bonus ratio |
| `DEMERGER_OR_SPIN_OFF` | `SPIN_OFF` | stock_rate, child_ticker, child_ccy, child_issuance, ex_date, parent identity | record_date optional; child price external |
| `RIGHTS_ISSUE` | `RIGHTS_ISSUE` | subscription_price, subscription_ratio, ccy, ex_date, issuer identity | subscription_period optional |
| `MERGER_AND_ACQUISITION` | `MERGER` | target/acquirer identities, option/election, cash_term/cash_ccy, stock_term, applicable event dates, receiving security/currency | cash/stock/mixed conditions |
| `BUYBACK_OR_TENDER` | `BUY_BACK` | buyback_price, buyback_ratio, event_date | authorization-stage values may be absent; verification schema TBD |
| `DELISTING` | (not in engine table) | last_trading_date, effective_date | event/benchmark only |
| `TRADING_SUSPENSION` | (not in engine table) | suspension_start, suspension_end | event/benchmark only |

## 3. Output schema

Every returned field carries:

```text
value
status:
  PRESENT | NOT_DISCLOSED_AT_ANNOUNCEMENT | DERIVED | NOT_APPLICABLE
  | GT_GAP | BLOCKED
quote / source_url / source_date
derivation_basis (when DERIVED)
```

Examples:

```text
US dividend:
  franking = NOT_APPLICABLE
  ex_date = DERIVED + basis if not explicit

AU dividend:
  franking = PRESENT required
  ex_date = PRESENT or DERIVED

Cash-only merger:
  stock_term = NOT_APPLICABLE
  receiving_security = NOT_APPLICABLE
  receiving_currency = NOT_APPLICABLE
```

## 4. Task definition

Input remains:

```text
ticker + announcement_date
```

The task does not pass action type or required fields. The agent must:

```text
1. detect CA event(s)
2. classify action type/subtype/stage
3. apply the engine required-term schema for the predicted type
4. output values and field statuses
```

Evaluation primary denominator includes only:

```text
engine required terms that are:
  PRESENT in the reference, or
  explicitly marked NOT_APPLICABLE,
  and are applicable to the event
```

It excludes:

```text
extended fields
legacy full fields
GT_GAP fields
fields not disclosed at first announcement
DOCUMENTATION/verification fields
```

Missing-status scoring:

```text
GT says field absent -> agent null/NOT_DISCLOSED = OK
GT says field present -> agent missing = field miss
GT says field absent -> agent invents a value = hallucination penalty
```

## 5. Agent workflow changes

### Step 1: classifier

Returns only:

```text
event list
action_type
subtype/stage
event date
```

No engine field extraction in this call.

### Step 2: typed extraction

For each detected action type, call a smaller prompt containing only that
action's engine required terms. This avoids the current all-types long JSON
output and the 68 truncations.

### Field extraction priority

```text
rule/structured source first
LLM only for missing or ambiguous required terms
derivation for ex_date where exchange rules permit
field status always returned
```

## 6. Files to modify

```text
d2d/ca_engine_spec.py              new engine action/field schema
d2d/ca_action_spec.py              internal canonical bridge
d2d/ca_agent.py                    two-stage classifier + typed extraction
d2d/ca_benchmark.py                engine-required scoring + field status
d2d/sources/ca_all_extract.py      add new extractors
d2d/ai/task_profiles.py            align prompts/fields
tools/run_ca_benchmark.py          engine mode, progress records
tests/test_ca_engine_*.py          new tests
data/ca-engine-groundtruth-v2.json new GT projection/schema
```

Old `data/ca-all-groundtruth-20261215.json` remains frozen and unchanged.

## 7. Scope of GT v2

For each current reference, populate:

```text
engine_action_type
engine_required_terms
value
field_status
source_url
source_date
field_as_of
derivation_basis
```

For fields not in the current first announcement:

```text
NOT_DISCLOSED_AT_ANNOUNCEMENT
```

Do not copy values from later documents into first-announcement fields unless
the field clearly records `field_as_of` and `source_date`.

## 8. Acceptance

```text
- ticker + announcement_date is the only agent input
- action type is still predicted by the agent
- only engine required terms are primary-scored
- every field has status
- missing-at-announcement fields are not agent failures
- US franking is not required
- stock/mixed M&A requires receiving security/currency
- old frozen GT remains intact
- progress/predictions/evaluation/test records are saved
```
