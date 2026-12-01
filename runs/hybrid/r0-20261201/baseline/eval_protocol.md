# Frozen evaluation protocol

Version `hybrid-eval-protocol-1` - sha256 `6fb748756d7337a93efbc7dccb8697a42c4a49075e0cdfe39f1ee4abcde62625`

Frozen before any prompt or rule tuning. The legacy 91 cases are a regression
suite, not a generalisation sample.

## Variants

| Variant | Meaning |
|---|---|
| R0 | handoff baseline, rules only, frozen pipeline unchanged |
| R1 | rules only, after P1 acquisition and parsing improvements |
| H1 | R1 plus AI extraction in shadow mode |
| H2 | H1 plus adaptive retrieval (P3, NOT part of this round) |

## Metric definitions

| Metric | Numerator | Denominator |
|---|---|---|
| field_correctness | output fields a human judged correct | output fields a human has checked |
| event_match_correctness | matches a human confirmed bind to the right event | matches a human has checked |
| false_verification_rate | released events a human confirmed carry a critical error | released events a human has checked |
| release_rate | released events | events included in the evaluation |
| over_abstention | events a human confirmed meet the standard yet were refused | events a human confirmed are verifiable |
| document_discovery_rate | events where a document carrying the target evidence was found | events a human confirmed have accessible evidence |
| cost_per_correct_event | cost of ALL attempts, including failures | events a human confirmed were completed correctly |
| latency | - | - |

## Acceptance thresholds

**NOT SET.** They must be fixed by the user or business owner before the final
test results are seen. No evaluating AI may fill them in.

## New sample

- issuers: 30-50 new issuers, none from the legacy set
- grouping: base event, then issuer; no issuer in two splits
- exclusions: special / supplemental / elective distributions: identified and refused, counted separately; stock dividends, splits, rights, mergers: out of scope this round; non-USD declarations and ADR/depositary lines: identified and refused, counted separately; issuers whose IR and regulator documents are both inaccessible: recorded as access-limited
