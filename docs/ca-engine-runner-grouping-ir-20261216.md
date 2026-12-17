# CA Engine Runner: Grouped Tasks + Official IR/Q4

Date: 2026-12-16

## A. Issuer IR / Q4 source

`tools/run_ca_engine_benchmark.py` now adds same-day issuer Q4 releases when
the ticker has a registered `ir_home`.

Source order:

```text
SEC filings / exhibits
issuer Q4 releases
```

Default:

```text
--issuer-ir        enabled
--no-issuer-ir     disable
```

Same-day rule:

```text
release.published == task.announcement_date
```

No later-date or prior-date release is used for that task.  A Q4 release only
enters the document set for its own date.

Current limitation: the existing `us-official-origins.json` does not yet cover
the open CA tickers; those issuers need official IR origins registered before
Q4 retrieval can be used for them.

## B. Group tasks by unique ticker/date

`d2d.ca_benchmark.build_pair_tasks()` creates:

```text
one task per unique (ticker, announcement_date)
```

For v2.1:

```text
200 references -> 198 tasks
```

Examples:

```text
GE 2021-11-09:
  one task
  two expected references (GE HealthCare spin-off, GE Vernova spin-off)

DIS 2026-11-17:
  one task
  two expected references (two installment dividends)
```

The task input remains:

```text
task_id + ticker + announcement_date
```

`reference_ids` are evaluator-side metadata and are not passed to the agent.

The evaluator receives the same task prediction for every reference in the
group and scores each reference independently.
