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
Loading a historical export today never backdates what the store knew. If the
feed supplies a monotonic integer, pass it as `source_revision`. Conflicting
payloads at the same publication time require a strictly higher revision from
both versioned records. Otherwise the current event is preserved, the conflict
is recorded and the cursor advances atomically. Read held versions with
`python3 cli.py us-dividends --db us-dividends.sqlite revision-conflicts`.

The purge command previews expired document bodies. Add `--apply` to clear
those bodies and record the deletion date while retaining their hashes and
event links. This governs documents persisted by this intake. Backups and
input exports need their own retention policy. Keep the database and licensed
exports in the approved storage location outside Git.

The verifier reads dates, amount and currency from their mapped table cells.
When an explicit per-share column and a generic amount column both exist, it
uses the per-share column. Tied rows and unaligned layouts require review.
Complex headers and footnotes still need broader table support. Shadow review
prioritizes ambiguous documents identified by the verifier and takes a stable
10% sample of ordinary verified events as an additional audit.

## Official disclosure discovery

Run discovery independently of the vendor input:

```bash
python3 cli.py discover-us-dividends --ticker AAPL --ticker MAIN \
  --start 2026-11-01 --end 2026-11-28 --issuer-registry data/issuers.json
```

The default is replay. The report includes the securities, filing window,
coverage constraints, document digests, evidence suggestions and missing
snapshots. SEC discovery reads the recent 8-K and 6-K index and selected
exhibits. Issuer discovery reads configured homepages and ranked same-host
links from the local snapshots. A URL date is a search hint, not a publication
timestamp. Use a registry and snapshots approved for the discovery task.

For a separate SEC network run, specify `--live-sec --cache <separate-snapshot-directory>`
and omit `--issuer-registry`. It uses HTTPS SEC hosts, denies redirects and
enforces the existing robots gate. The bounds and source gaps are visible in
the report. A candidate report does not claim that the selected filings cover
every distribution.

## Review and signed import

Save the discovery output, then queue it and inspect a candidate:

```bash
python3 cli.py us-dividends --db us-dividends.sqlite queue-discovery discovery.json
python3 cli.py us-dividends --db us-dividends.sqlite review-candidates
python3 cli.py us-dividends --db us-dividends.sqlite review-document CANDIDATE_ID
python3 cli.py us-dividends --db us-dividends.sqlite sign-discovery signoff.json
python3 cli.py us-dividends --db us-dividends.sqlite review-candidates --all
```

Use the same `--cache` that discovery used when opening or signing documents.
The queue preserves the source, digest, run coverage and suggested fields.
`review-document` checks the cached bytes, shows the normalized document
alongside its suggestions and lists any signed evidence. `--offset` and
`--limit` page through the text. Preserve the original authorized snapshots
until review completes. If a refresh overwrote a queued snapshot, restore the
matching bytes from a permitted copy or queue the new version for review.

A signoff JSON object contains `submission_id`, `reviewer`, `source_id`,
`authorization_ref` and `decisions`. Choose a stable official feed ID for
`source_id`. Each decision contains `candidate_id`, `action` and an explanatory
`note`. Choose `insufficient` or `out_of_scope` to close a candidate without
creating an event. Choose `approve` to include:

- `parser_version` from `review-document` and a permission-based `retain_until`.
- `mirror_ids` if the reviewer confirmed other pending candidates for the same
  ticker reproduce this disclosure. These references do not create independent
  evidence or additional event records.
- `events`, with one object per distinct event. Each object contains `event`
  using the import contract above and `evidence` keyed by signed field. Keep the
  same `source_event_id` for later revisions or cancellations. Assign separate
  IDs to distinct events such as regular and special dividends.

For each event, cite `state`, `security_id`, `component` and `published_at`,
each supplied business date, and `amount`, `currency` and `amount_basis` for
an announcement. Each citation uses `{"quote":"exact original excerpt", "span": [start,end]}`
with zero-based character offsets into the **entire normalized document**.
The end is exclusive, and offsets from a paged view must include that view's
offset. The reviewer checks that each quote supports the field and that all
fields belong to the same event. A date excerpt alone does not prove its role.

Import commits the signoff, cursor, event versions and evidence references in
one transaction. An exact resubmission returns the original result. A version
conflict leaves the candidate pending. The database stores hashes and offsets
without storing submitted quotes or document bodies in the review tables.
Treat the `reviewer` value as an operator attestation. Restrict write access to
the local database and the signoff command to authorized operators.

After signing, use `reconcile` to compare the approved event list with the
licensed vendor batch. Single-source rows and discrepancies still need an
investigation outcome. Run the existing AI shadow workflow over separately
labelled samples to measure supplementation and token cost.

## Reproduce the first pilot

Run the AAPL and MAIN discovery example above and save its output as
`discovery.json`. Queue that report in the pilot database. Pass the returned
`run_id` to:

```bash
python3 cli.py us-dividends --db us-dividends.sqlite review-pilot RUN_ID
```

The report lists source coverage, priorities for pending candidates and an
evaluation manifest of signed event versions with evidence references.

The [first pilot report](../implementation_handoff/us_pilot_20261201.json)
records the historical snapshot run. Start with MAIN's ordinary monthly and
supplemental dividends. Compare the SEC exhibit and issuer release at the event
level before signing them as mirrors. Check the AAPL declaration separately.
The MAIN earnings documents and IR homepage need review for dates, scope and
possible duplicate disclosure. Document candidates are counted separately until
the reviewer resolves those relationships.

The [unsigned review draft](../implementation_handoff/us_pilot_review_draft_20261201.json)
records the evidence from the first review pass. It identifies three MAIN regular
monthly events, one MAIN supplemental event and one AAPL ordinary dividend.
The AAPL release establishes the record and payment dates. Its ex-date still
requires separate support or an explicitly recorded derivation. Bare dollar
symbols and SEC acceptance timestamps remain distinguishable from a quoted
ISO currency and the issuer’s publication time. Confirm those distinctions,
the security IDs and retention policy before constructing the signoff file.

## Score extraction against signed pilot events

```bash
python3 cli.py us-dividends --db us-dividends.sqlite evaluate-pilot RUN_ID
```

The command reloads each signed document and checks the digest, parser version
and signed evidence offsets. It extracts once per document and compares only
uniquely aligned candidates. Component and exact shared dates determine the
alignment. Gold values enter only after extraction. The report separates rule
coverage, AI field results, ambiguity and grounding rejections. It also lists
the field transitions on the same cases and separates reported, estimated and
simulated token use. Dates inferred by the production verifier are outside this
raw extraction benchmark. Cancellations and unsupported amount bases are counted
as excluded. A missing or invalid model response has no paired field score.

The default run is offline. Add `--live-model` only for documents approved for
the configured provider. It uses the existing QIS model environment settings.
`--max-documents` bounds the number of documents, in addition to the existing
per-document call and token budget. `--cache` identifies the snapshot location.
Review output can contain excerpts and labels, so store it with the associated
authorized evidence. This benchmark evaluates signed documents. Market coverage
and vendor disagreements remain separate measurements.
