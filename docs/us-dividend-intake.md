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
- `evaluation_complete: true` if the reviewer checked the document for all
  in-scope announcements and included them in the signoff.

For a negative evaluation sample, use `action: "no_new_dividend"` after reading
the entire document. Include the reason in `note`, plus `parser_version` and
`retain_until`. This signs the pinned snapshot for evaluation and creates no
official event. A historical payout listed for comparison can be a negative
sample if the document makes no new announcement.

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
Discovery signoff authenticates the effective OS user against the event store's
adjacent `reviewers.json`, including on repeated submissions. The submitted
`reviewer` must match that account. Protect the roster and database with local
filesystem permissions, as for claim review and window-reference signoff.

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

The command reloads each signed snapshot and checks its digest, parser version
and evidence offsets. It prepares one set of paragraph and table references
for both the rules and the reference model. The rules select expressly labelled,
current declarations; an unclassified amount/date candidate stays visible. AI
selects references independently. Signed values enter only after extraction.
The scorer matches on same-role dates and uses component to resolve ties. It
records incorrect amount/date values, wrong and missing classifications, missed
events and ambiguous matches. Extra candidates count as false positives only
on signed complete disclosures or signed negative samples. Older partial
signoffs can still measure recall against their known events.

The paired report shows additional correct events, recovered misses, lost
correct events, and the tokens per net additional correct event when that
denominator is positive. A missing currency lowers field completeness.
A conflicting currency also lowers event correctness. Unavailable responses
and truncations have separate status counts. Reported, estimated and simulated
usage stay separate. Cancellations and unsupported amount bases are excluded
from event scoring.

The default run is offline. Add `--live-model` only for documents approved for
the configured provider. See [Model environment setup](#model-environment-setup).
`--compare-legacy` adds the old quote-based model schema as a third arm on the
same snapshots, with separate usage and validity counts. Each model arm can
make one request per document, with no retry and a 700-token output cap.
`--max-documents` bounds the sample size. Use repeated `--exclude-sha256`
arguments for tuning snapshots. Keep alternate versions and mirrors of tuning
announcements out of a held-out run. `--cache` identifies the snapshot location.
Review output can contain excerpts and labels, so store it with the associated
authorized evidence. This benchmark evaluates signed documents. Market coverage
and vendor disagreements remain separate measurements.

## Model environment setup

To enter an OpenAI key without saving it to a file, run
`./tools/check_model.zsh` from a terminal. Paste the key at the hidden prompt
and press Enter. The script checks the configuration and then sends one neutral
probe using `gpt-4.1-mini` over the system curl on macOS. A key entered at the
script's prompt is scoped to that invocation. It reaches curl through standard
input.

To reuse a key in the current Zsh session, read it once at a hidden prompt and
export it. Both modes of `tools/check_model.zsh` reuse the exported value.

```zsh
read -rs 'CA_EVIDENCE_MODEL_API_KEY?OpenAI API key: ' && { print; export CA_EVIDENCE_MODEL_API_KEY; }
./tools/check_model.zsh --sec-shadow
```

Use `unset CA_EVIDENCE_MODEL_API_KEY` to remove the value from that shell before ending
the session.

The client sends Chat Completions requests with bearer authentication. Copy the
template when setting up a new checkout:

```bash
install -m 600 .env.ca-evidence.example .env.ca-evidence
```

Open `.env.ca-evidence` locally and fill in `CA_EVIDENCE_MODEL_ID` and `CA_EVIDENCE_MODEL_API_KEY`. The
template uses the OpenAI Chat Completions endpoint. For another approved,
compatible endpoint, set its full HTTPS URL and add its hostname to
`CA_EVIDENCE_MODEL_ALLOWED_HOSTS`. Put a key in the credential field, never in the
endpoint URL. The file is ignored by Git. The parser reads literal assignments
and applies process environment variables as overrides. It does not source the
file as a shell script.

- `CA_EVIDENCE_MODEL_PROFILE=completion_tokens` sends `max_completion_tokens` and leaves
  temperature unset. The sample file uses this profile.
- `CA_EVIDENCE_MODEL_PROFILE=chat` sends `max_tokens` and temperature `0`. It is the
  default for existing environment-only configurations.

Verify settings before sending the first request:

```bash
python3 cli.py model-check --model-env .env.ca-evidence
python3 cli.py model-check --model-env .env.ca-evidence --live
```

The first command performs local validation. The second makes one bounded
request asking for a fixed JSON object and sends no project documents. It
reports status, latency and reported token counts. An incomplete or rejected
configuration exits before any provider request.

On macOS, if Python has no default CA bundle or directory and no explicit
trust-store environment override, the client can load the system CA bundle
at `/etc/ssl/cert.pem`. Certificate and hostname verification remain active.
The local check reports the selected trust store and loaded CA count. A live
check distinguishes certificate, DNS, timeout and HTTP errors without showing
the provider's raw response or the credential.

If the network uses a certificate trusted by macOS but missing from Python's
bundle, set `CA_EVIDENCE_MODEL_TRANSPORT=macos_curl` on macOS. This uses the system curl's
native TLS trust, with certificate and hostname checks still enabled. The
interactive script already selects it. To use the same path in later shadow
runs, export that setting or add it to your private model environment file.

Try extraction on two pinned SEC exhibits after the connectivity check:

```bash
python3 cli.py sec-shadow-smoke    # offline preview and rule output
tools/check_model.zsh --sec-shadow
```

The script prompts with terminal echo disabled if the session has no key. To
use a private file instead, run
`python3 cli.py sec-shadow-smoke --live-model --model-env .env.ca-evidence`.
The live run sends selected original paragraphs and tables from the AAPL and
MAIN exhibits, with at most one request and 700 output tokens per exhibit and
no retries. In `ai-reference-1`, the model proposes a dividend component and
references a paragraph or a table row. For example:

```json
{"schema_version":"ai-reference-1","events":[{"table_id":"t2","row_id":"r1","component":"regular"}]}
```

CA Evidence parses the supported amount and dates from the identified paragraph or
from the columns of that exact row. The report includes the original snippet,
document span, and table, row, and column IDs for each supported field. A bare
dollar symbol leaves the currency unspecified. Invalid references and field
errors are recorded separately so independent proposals survive. The report
also lists eligible table rows the model did not resolve, and distinguishes
components corroborated by the source text from model proposals. Selection is
bounded, so its coverage reflects the excerpts sent to the model.

For prose, a paragraph reference can identify a bounded group consisting of
the declaration and its immediately linked terms. Each field keeps its own
original span, and the review records the sentence spans used for binding.
A distinct event, security mismatch, or historical context interrupts the
binding. Conflicting dates are omitted from the candidate, and an explicit
qualification leaves the declaration pending in shadow. The prompt version
identifies the updated reference inventory.

The US prose grounder validates paired written and numeric amounts, separates
explicit old rates from the newly declared rate, and checks board authorization
independently of amount and date roles. Amount conflicts and uncertain scopes
stay visible in research diagnostics.

The HTML parser maps original cells to their logical row and column ranges,
including `rowspan` and `colspan`. Rules and reference review use the same
header-to-cell binding. Each bound table field carries its own document span,
HTML boundary and supporting header span. Cross-role cells and incomplete
layouts stay visible with a specific reason. The report tracks detected,
aligned, summary and omitted rows within recognized dividend tables. Parser
version 3 retains the canonical evidence text from version 2, so existing text
pins remain valid when their quote hashes still match.
The SEC smoke run and signed pilot evaluation use this protocol in shadow.
This run reads the local snapshots and puts no claims or signed labels in the
prompt. It leaves verification results and the database untouched. Use signed
pilot evaluation below to measure extraction accuracy.

Live `model-check`, `sec-shadow-smoke` and `evaluate-pilot` runs automatically save one JSON
report per invocation under `runs/model-local/`. The terminal prints the
report path. File names include the command and a UTC timestamp. The directory
is Git-ignored and the reports contain sanitized diagnostics and extraction
results without API keys or raw provider bodies.

After the smoke check passes, signed pilot documents can be evaluated with:

```bash
python3 cli.py us-dividends --db us-dividends.sqlite evaluate-pilot RUN_ID \
  --model-env .env.ca-evidence --live-model --compare-legacy --max-documents 2
```

The historical `hybrid-eval` command accepts the same `--model-env` and
`--live-model` flags. The model remains in shadow for both entry points.

## Resumable US research batch

`us-batch` runs discovery, deterministic document review, and optionally
simulated model review as three persisted stages. Start with a whitespace-separated
universe and a date window. Discovery tries approved snapshot directories in
configuration order. The next directory is tried when a snapshot is missing,
unreadable, fails its digest check, or contains an invalid SEC index.
A same-window replay
manifest can supply known documents for selected tickers, including manually
pinned evaluation material.

```bash
DB=runs/model-local/us-batch/pilot.sqlite
python3 cli.py us-batch --db "$DB" init --ticker AAPL --ticker MAIN \
  --start 2026-10-01 --end 2026-11-30 --simulate-model
python3 cli.py us-batch --db "$DB" run --max-jobs 100 --max-seconds 30
python3 cli.py us-batch --db "$DB" run --total-model-calls 2 --total-model-tokens 4000
python3 cli.py us-batch --db "$DB" report
```

Each command writes a full dated JSON report beside the SQLite database and
prints the path. Run the same database again to resume work within its registered
scope. Discovery records candidate hits, coverage gaps, and no candidate in the
examined scope. It preserves every permitted cache attempt, the selected
snapshot digest, and the reason for fallback. The local hash chain ties the
batch inputs and saved stage results to the journal. Save its final head
outside the local database to independently checkpoint it.
Candidate links from multiple listings remain visible. The document stage runs
once per SHA-256, verifies the bytes and sidecar of the selected evidence URL,
and saves rule results for each associated publication date. The versioned parse
cache reuses content with matching transport metadata across discovery and
document review. If a pinned snapshot is restored, `run --retry-snapshots`
requeues unavailable document jobs.

The writer lock allows one active worker per database. `--max-jobs` and
`--max-seconds` limit work scheduled in a given invocation. A local discovery
or parse already in progress can extend past the time limit. The simulated
model budgets are cumulative and can be increased. A reservation covers one
call, estimated input and the output ceiling. Successful fixture calls settle
against simulated usage. An interrupted reservation becomes `uncertain` when
the job resumes and keeps its budget charge. The worker skips it on subsequent
runs. A fixture timeout likewise preserves the reservation and the worker
continues with the next eligible document.

The prototype prioritizes ambiguous or incomplete events, capped table
inventories, and documents with source references but no rule event. A stable
hash sample of otherwise complete results also enters the review queue.
Snapshots without eligible excerpts and securities outside the available
snapshot coverage remain visible in the report. A replay with no candidate
offers no market-wide absence conclusion. Simulated proposals exercise the
queue and grounding protocol. The signed pilot remains the accuracy test and
the event store retains its separate import and signoff boundary.

For a later window, initialize a new batch with the relevant snapshot scope.
This prototype covers local recovery and replay. Live intake cursors,
cross-window evidence reuse, and provider-wide budgets require their own
versioned state and coverage measurements before connecting the research queue
to real model calls.

## Historical disclosures for the same dividend

Reuse the same established official source and source event ID for each disclosure of a dividend installment. A later quarterly filing that reports the same published distribution can carry `disclosure_kind: report`. Include its real publication time and its own source document. Terms that agree attach as corroboration. A report may fill in previously unknown terms as supplemental evidence. A reported conflict over populated terms creates a review item against the applicable version. The original signed version and evidence remain in history. A report without a field does not remove that field.

Use `disclosure_kind: amendment` for a documented correction or cancellation. A newer material amendment creates a version and keeps previously known date roles when omitted. Formal release still requires valid evidence and signoff for all fields of that version. An authenticated batch that already issues explicit event revisions can keep using the existing intake contract. Identical documented official terms for the same event are recognized as corroboration even without the optional classification. For an unverified difference in a repeated disclosure, submit it as a report to retain the conflict for review.

Assign each installment or ordinary and special component its own source event ID. When cross-source identity is uncertain, retain separate candidates for review. In the BAC pattern, the first release and a later quarterly filing with identical terms should use the same confirmed event ID.

```bash
python3 cli.py us-dividends --db events.sqlite event-history --source official --event dividend-2026-12
python3 cli.py us-dividends --db events.sqlite event-history --source official --event dividend-2026-12 --as-of 2026-12-01T15:00:00Z
```

The view includes first documented public disclosure, evidence URLs and hashes, changes per version, and historical disagreements. The cutoff applies to both publication and observation timestamps. Reviewed corroborating documents have a separate review record. The release system continues to check the signature and proof of the selected formal version.

## Independent review of a vendor claim revision

Freeze the exact versions and store the blind file where the independent reviewer can read it. The freeze derives issuer CIKs from a pinned SEC identity map. Supply the approved issuer IR registry for the pilot. The command prints a semantic scope digest that the reviewer must return.

```sh
python3 cli.py decision-assurance --journal "$DECISION_JOURNAL" --scope "$BLIND_SCOPE" freeze --registry "$ISSUER_REGISTRY" --identity-cache "$IDENTITY_CACHE"
python3 cli.py decision-assurance --journal "$DECISION_JOURNAL" --scope "$BLIND_SCOPE" sign --reference "$REFERENCE_DB" --answer "$INDEPENDENT_ANSWER" --cache "$OFFICIAL_CACHE"
python3 cli.py decision-assurance --journal "$DECISION_JOURNAL" --scope "$BLIND_SCOPE" score --reference "$REFERENCE_DB"
```

Each answer names `reviewer`, `scope_sha256`, `claim_key`, `revision`, `expected_reference_version` (zero for an initial answer), `expected_status`, `reason` and a `comparisons` array. Each comparison names a frozen claim `field` and its literal `claimed` value, the field-level `result` (`supported`, `conflict` or `inconclusive`), official `url`, `sha256`, `published_at` as YYYY-MM-DD, `span` as two canonical character offsets and the exact `quote`. Repeat the `--cache` argument to use multiple approved snapshot stores. A reference of VERIFIED needs affirmative support for every populated critical field. PENDING_EVIDENCE and UNASSESSABLE need `coverage_gaps`. UNASSESSABLE stays outside the accuracy denominator. The independent reference database and its reviewer roster are separate from the production decision journal.

Use `us-coverage packets` to prepare a source-first inventory for the different task of finding every disclosure in a window. Use `us-coverage sign` for window-level answers. Signing a claim reference, approving an official event version and signing completeness of a disclosure window are three separate actions.

## Model usage accounting

Real model requests from the monitor, claim reviews, document batches, pilot, hybrid evaluation, SEC smoke test, model connectivity probe and recall experiments share a private SQLite ledger at `runs/model-local/llm-usage.sqlite`. Recording starts with the first call on this build. Historic run reports retain their original denominators. Fixtures and offline simulations have separate run reports.

For the single-stock live acceptance check, run `python3 tools/check_aapl_usage.py` in your terminal. It uses the configured client and prompts privately if only the key is missing. One AAPL SEC snapshot is submitted with a 256-token output limit. The numeric provider receipt, transport outcome and reconciliation are written to `runs/model-local/usage-ledger-acceptance/aapl-live/`. After a request is reserved, running the command again only reconciles that request. The day and AAPL contributions are calculated on a copy of the ledger by comparing the totals with and without that entry. An unfinished entry or a missing provider receipt leaves the result unconfirmed.

```sh
python3 cli.py model-usage --group day --day 2026-12-03
python3 cli.py model-usage --group day-ticker --day 2026-12-03
python3 cli.py model-usage --group events --ticker AAPL --limit 25
python3 cli.py model-usage --group events --task model-check
```

**Read a request.** Each detail row identifies the task and task ID, associated tickers, document where applicable, operation and attempt, provider and model, timestamps, token counts and estimated USD. Diagnostic probes have an empty ticker list. Use `--event ID` to open an individual entry, `--operation ID` to see its retry sequence and `--task-id ID` to list events for a case or batch. The ledger stores a request fingerprint. Prompt text, model output and credentials are omitted.

**Read a failure or cache hit.** A durable start entry is committed before transport. An interrupted worker can leave an unfinished `started` entry. A failure without returned usage keeps unknown token counts and cost as null. `input_estimate` and `output_limit` record preflight planning. When a successful response omits usage, the available text provides a token estimate. The input and output basis are recorded separately. A retry has its own row and links to the prior attempt. Local cache hits cost zero and identify their layer and origin event if available. Reuse of legacy caches retains the cache key even when the original request predates this ledger. A checkpoint or shared budget suppressing another attempt records a local outcome.

**Read a total.** Calendar dates use Asia/Shanghai by default; pass `--timezone America/New_York` or `--timezone UTC` to change the boundary. The top-level `distinct_api_attempts` counts dispatched or potentially dispatched attempts once. In stock groups, each linked ticker counts a shared document as an associated attempt. Its tokens and nanodollar cost are divided equally, with indivisible remainders assigned in sorted ticker order. Amounts add back to the daily total. A null ticker groups system requests such as the connectivity probe. `priced_subtotal_usd` covers priced events; `estimated_cost_usd` is null whenever any included event has unknown cost. Inspect `unpriced_events`, `unknown_usage_events` and the reported versus estimated token columns alongside totals.

**Price a request.** The versioned [price table](../data/model-prices.json) lists USD per million input, provider-cached input and output tokens for the configured host, model and service tier. The included standard GPT-4.1 mini rates come from the [provider's model page](https://developers.openai.com/api/docs/models/gpt-4.1-mini). Rates and the version are frozen on each completed attempt. If the provider omits the cached-input breakdown, the estimate uses the regular input rate. An unlisted model or tier yields null cost while retaining usage. Local cache reuse is recorded separately from a provider prompt-cache discount. Actual invoiced amounts can differ due to contract rates or credits.

Use `CA_EVIDENCE_MODEL_PRICES` to point workers to another price table of the same schema and `CA_EVIDENCE_MODEL_USAGE_DB` to set a shared ledger path. Configure them in the process environment or the private settings file used by the worker. For a custom ledger, set the same environment variable when querying or pass `model-usage --db PATH`. If pricing configuration is malformed or the ledger cannot reserve a durable entry, the API request is skipped.
