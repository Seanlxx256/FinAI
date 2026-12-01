# US dividend feed intake

Use this workflow for a licensed vendor export and an independently collected
official event list. Both inputs use the same JSON schema and share a stable
security identifier from a trusted security master. This intake does not poll
providers or StockAnalysis. It complements the existing document verifier.

## Import contract

Each JSON file represents one increment. The first batch uses a null
`previous_cursor`. Later batches pass the last committed cursor and a new opaque
`cursor`. The source's event identifier must survive any correction or
cancellation. The authorization reference points to the applicable permission
record. Store a reference ID there, rather than a credential or contract text.

```json
{
  "source_id": "example-vendor",
  "role": "vendor",
  "authorization_ref": "fixture-reference",
  "previous_cursor": null,
  "cursor": "page-1",
  "events": [
    {
      "source_event_id": "vendor-123",
      "security_id": "US-EXAMPLE-COMMON",
      "mic": "XNAS",
      "share_class": "common",
      "published_at": "2026-11-01T13:00:00Z",
      "state": "announced",
      "component": "regular",
      "amount_basis": "gross_per_share",
      "amount": "0.2700",
      "currency": "USD",
      "ex_date": "2026-11-12",
      "record_date": "2026-11-12",
      "pay_date": "2026-11-16"
    }
  ]
}
```

Use role `official` for the separate official input and enter its own identifiers.
Allowed components are `regular`, `special`, `supplemental` and `unknown`.
Amount basis supports `gross_per_share`, `net_per_share` and `unknown`. Fields
whose source does not provide a date can be omitted. A correction sends a full
replacement event with the original source event ID and the correction's
publication timestamp. A cancellation uses state `cancelled` and the same ID.
When a cancellation omits dates, component or amount basis, the store retains
those values for linking the cancellation to its original event. An absent row
never implies cancellation.

An optional `document` object takes `url`, `retain_until` (timezone-aware
timestamp), and either authorized UTF-8 `text` or a SHA256 of an externally held
document. With text, the hash covers the exact submitted UTF-8 bytes. Record a
metadata-only document when the source permits retaining its metadata but
forbids retaining its body. The same URL can have multiple content versions.

## Operations

```bash
python3 cli.py us-dividends --db us-dividends.sqlite import vendor.json
python3 cli.py us-dividends --db us-dividends.sqlite import official.json
python3 cli.py us-dividends --db us-dividends.sqlite status
python3 cli.py us-dividends --db us-dividends.sqlite reconcile --vendor example-vendor --official example-official
python3 cli.py us-dividends --db us-dividends.sqlite purge-expired
```

A batch, its event versions and its cursor commit in one SQLite transaction.
Exact retries are safe. Reusing a cursor with different input or submitting a
batch out of order fails without advancing the cursor. A future provider job
can read the committed cursor, fetch one increment and submit a batch.

Reconciliation requires the same stable security ID, a known matching
component, at least one shared exact date and a unique candidate in both
directions. The amount is compared after alignment. Unpaired, incomplete and
ambiguous events are review leads. Interpret source-only records against the
coverage of each feed. A comparison is not a verification verdict.

Pass a timezone-aware `--as-of` timestamp to use only versions both published
and observed by that instant. Observation time is the actual import time.
Loading a historical export today never backdates what the store knew.

The purge command previews expired document bodies. Add `--apply` to clear
those bodies and record the deletion date while retaining their hashes and
event links. This governs documents persisted by this intake. Backups and
input exports need their own retention policy. Keep the database and licensed
exports in the approved storage location outside Git.

The production hedge against ambiguous HTML tables runs in the existing
verifier. If two distinct rows tie for the claim's date anchors, the parser
does not pick one based on amount or row order. Rows whose date or amount
cannot be parsed, multi-row headers and complex footnotes still need broader
table support and review.
