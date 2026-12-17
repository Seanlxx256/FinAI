# CA minimal required fields for price impact

Date: 2026-12-16

Primary `required_fields` mean:

```text
the value(s) that change price/share count
+ the date(s) on which the change is applied
```

The field set is calibrated against the **actual frozen GT**. A field that has
zero coverage in a CA cohort is not required for that cohort. A field that is
null on a particular reference is also not required for that reference.

## Actual-GT-calibrated table

| action_type | minimal required fields | GT coverage | notes |
|---|---:|---:|---|
| `REGULAR_CASH_DIVIDEND` | `amount_per_share`, `record_date`, `payment_date` | 41/41 | `ex_date` optional |
| `SPECIAL_CASH_DIVIDEND` | `amount_per_share`, `record_date`, `payment_date` | 20/20 | `ex_date` optional |
| `RETURN_OF_CAPITAL` | **none** | 0/10 | current GT is tax-character notices, no price-impact amount/date |
| `STOCK_OR_BONUS_DIVIDEND` | `ratio`, `record_date`, `distribution_date` | ratio 20/20, dates 19/20 and 18/20 | fields with per-reference null are skipped |
| `STOCK_SPLIT_REVERSE` | `split_ratio`, `effective_date` | ratio 20/20, effective 19/20 | `market_effective_date` optional |
| `MERGER_AND_ACQUISITION` | `cash_per_share`, `exchange_ratio` | 11/20, 13/20 | completion_date absent in current GT; optional |
| `DEMERGER_OR_SPIN_OFF` | `distribution_ratio`, `distribution_date` | 1/10 each | record_date absent; optional |
| `DELISTING` | `last_trading_date`, `effective_date` | 5/10, 6/10 | no per-share adjustment |
| `TRADING_SUSPENSION` | `suspension_start`, `suspension_end` | 10/10 | interval only |
| `BUYBACK_OR_TENDER` | `event_stage`, `authorization_amount` | 20/20 | tender price/expiry absent in current GT; optional |
| `RIGHTS_ISSUE` | `subscription_ratio`, `subscription_price`, `record_date` | 10/10, 7/10, 7/10 | per-reference null skipped |

## Not primary required

These remain in `verification_fields` for validation and evidence:

```text
status
currency
share_class
frequency
ex_date
exchange
security
reason
voluntary
buyback_method
program_term
price_range
expiration_date
transferable
subscription_period
parent / subsidiary / acquirer / target
completion_date
market_effective_date
record_date (spin-off)
```

`currency` is needed only when an amount is not USD.

## Coverage consequence

The following fields are intentionally not required because the frozen references
do not contain them:

```text
RETURN_OF_CAPITAL: amount_per_share, record_date, distribution_date
MERGER_AND_ACQUISITION: completion_date
DEMERGER_OR_SPIN_OFF: record_date
BUYBACK_OR_TENDER: price_range, expiration_date
```

For a specific reference, null values are excluded from the field denominator.

## Type-level required vs reference-level expected

```text
type-level required:
  fields that can matter for this CA type

reference-level expected:
  only those required fields that the frozen first-announcement reference
  actually contains a value for
```

Example:

```text
MERGER_AND_ACQUISITION type requires:
  cash_per_share, exchange_ratio

reference has:
  cash_per_share = null
  exchange_ratio = "2.0"
```

Then:

```text
expected fields = {exchange_ratio}
not_disclosed_at_first_announcement = {cash_per_share}
```

The null field is not in the field denominator and is not an agent retrieval
failure.  Returning null for it is not penalized; inventing a value is.

The evaluator records both:

```text
gt_not_disclosed_fields
field_status
field_scoreable
```

## Implementation

- `d2d/ca_action_spec.py`:
  - `required_fields`: minimal price-impact fields calibrated against GT
  - `verification_fields`: fuller evidence/validation fields
  - `required_fields_for_reference()`: applies stage conditions if present
- `d2d/ca_benchmark.py`: primary scoring uses the minimal fields; full-field
  counts remain available as diagnostics.
- `d2d/ca_agent.py`: LLM schema prompt uses minimal fields.
