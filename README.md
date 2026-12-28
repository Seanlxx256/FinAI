# CA Evidence Corporate Actions Research and Verification

> **2026-12-24 status note.** The current 11-CA snapshot is the 229-reference
> review-candidate benchmark in [`reports/ca-11-blind-snapshot/README.md`](reports/ca-11-blind-snapshot/README.md):
> **219/229 = 95.63%** required completeness (A/B/C/D = 131/88/10/0),
> built by targeted repairs on a fixed live baseline rather than a fresh full
> live run; GT is **not frozen**. See also
> [`reports/ca-229-residual-repair-20261224/README.md`](reports/ca-229-residual-repair-20261224/README.md).
> Sections below retain the 2026-11-30 / earlier state; §0 is historical.
>
> **KPI policy (2026-12-24):** 219/229 is a combined **diagnostic upper bound**,
> not the agent's primary score. The primary KPI is the no-postprocessing live
> baseline from `tools/run_ca_live_baseline.py`; protocol in
> [`docs/ca-live-baseline-protocol-20261224.md`](docs/ca-live-baseline-protocol-20261224.md).
> The current clean no-postprocessing live baseline on `gpt-6.1-sol` is
> **209/229 = 91.27%** (A123/B86/C20/D0, 4 workers, pypdf + exchange-notice
> recovery + web-search fallback default-on; see
> [`reports/ca-live-baseline-20261225/README.md`](reports/ca-live-baseline-20261225/README.md)).
> The previous clean baseline was 206/229; historical `deepseek-v4.1-flash`
> raw live was 176/229.

CA Evidence is an independent Python project for finding, extracting, and verifying
corporate actions from documentary evidence. The implemented verification
scope is **US-DIST**, cash distributions on US-listed securities. The core
supports offline replay without third-party packages.

- **Execution core: pure rule-based Python.** Retrieval, extraction and
  verification are all deterministic. No LLM anywhere in the decision path.
- **Data: real public documents.** A public equity website's dividend table
  supplies the *claim to be validated*; SEC EDGAR and issuer IR sites supply the
  *authoritative evidence*.
- **Field contract:** CA Evidence defines the evidence and decision rules for cash
  distributions. Review reports include a separate illustrative impact calculation.

## 0. Current State (the only authoritative summary)

**v3.2 · 2026-11-30 · 91 cases / 841 snapshots / 636 unit tests / sentinel PASS**

The 636 tests include regression coverage for US event discovery, paired signed pilot evaluation, model setup, quote grounding, source references, merged table cells and version conflicts.
The figures below are from the frozen evaluation. See `implementation_handoff/04_IMPLEMENTATION_LOG.md`.

The US verifier blocks a matched announcement when the declaration prose exposes
competing dividend components or share classes. It records each candidate and its
source span, and the shadow route prioritizes the document for review. This check
covers supported prose patterns. Tables and unfamiliar wording still need broader
event binding and an independent review sample.

This section is the project's **only** statement of the current level. The design
notes from §10 onward were written during earlier rounds; every number in them is a **round-specific** figure and does not describe the present
state. The full round-by-round process is in `docs/experiments.md`; the change
summary is in `CHANGELOG.md`. Run `python3 cli.py consistency` to verify this
section cell-by-cell against `runs/comparison.json`.

> **v3.2 changed access control only. No metric moved.** When `robots.txt`
> returned HTTP 200 but the body was an HTML error page (a soft 404), the old
> implementation treated it as "no directives = allow everything" — it failed
> **open**, not closed. The policy is now classified from the body and the
> content type; a new `not_a_policy` state denies access. Cached policies are
> re-classified on load, so stale caches are corrected without a refetch.
> Across 91 cases: **0 verdict changes, 0 metric drift** — because evaluation runs
> in replay, and reading a local snapshot does not pass the gate. What changed is
> **what may be fetched from now on**.
>
> **A forensic flaw this exposed:** `investors.pepsico.com` is exactly the host
> that hit this bug. The one 114 KB snapshot we hold from it was fetched while the
> policy was being misread as permissive. That snapshot is still usable in replay,
> but **whether it was obtained permissibly is unconfirmed**. Recorded in
> `docs/data-compliance.md`. It was **not deleted**, because deleting it would
> alter the replay corpus and every metric derived from it.
>
> Replay CPU median is a wall-clock measurement and drifts between runs
> (this round 127.5→128.0 and 180.5→186.5). That is not a behaviour change.
> `consistency` compares that row strictly, so this section must be updated after
> any re-run.

### Headline (real events, denominator 23)

| Metric | baseline | candidate | Denominator |
|---|---|---|---|
| Real payer cases VERIFIED | 21.74% (5) | **52.17% (12)** | 23 real payer cases |
| Real complete-field coverage | 30.43% | **60.87%** | 23 real payer cases |
| Retrieval attempts (mean) | 15.09 | **12.68** | 68 scored cases |
| Retrieval attempts (total) | 1026 | **862** | 68 scored cases |
| Modelled live latency (median) | 12600 ms | **9000 ms** | 68 scored cases |
| Replay CPU (median) | 128.0 ms | 186.5 ms | 68 scored cases (**candidate is slower; this is cost, not latency**) |
| Appropriate abstention | 100% | **100%** | 43 should-abstain cases |
| Constructed conflict status accuracy | 90% | **100%** | 20 constructed conflict cases |
| False verification rate | 0% | **0%** | 14 VERIFIED outputs |
| False verification upper 95% (mixed) | 45.07% | 19.26% | 14 VERIFIED outputs |
| **False verification upper 95% (real events only)** | 45.07% | **22.09%** | **12 real VERIFIED outputs** |
| Over-abstention upper bound (real events) | 78.26% | **47.83%** | 23 real payer cases |

**When quoting the false-verification bound, quote 22.09% (real events), not
19.26%.** The latter puts 2 constructed releases in the denominator. Constructed
cases cannot fail in a way we did not design, so including them only makes the
interval falsely tight.

**52.17% is a release rate, not an accuracy rate.** All 23 real cases carry
`labelled=False`; their `expected=VERIFIED` is an assumption, not a verified
truth. Only constructed cases have a guaranteed expectation.

### Attribution: how much of the gain is not the routing improvement

v3.1 fixed the **extraction core shared by both routes**, so the baseline rose too:

| Measure | v3 | v3.1 / v3.2 |
|---|---|---|
| baseline real VERIFIED | 4.35% | 21.74% |
| candidate real VERIFIED | 43.48% | 52.17% |
| **Difference attributable to routing** | **39.13 pp** | **30.43 pp** |

**The candidate's absolute level went up, but routing's own contribution went
down.** The assignment assesses the routing improvement, so reporting must use
the 30.43 pp difference. 52.17% must not be presented as routing's achievement.

### By split

| Split | Real cases | baseline VERIFIED | candidate VERIFIED | Routing delta | Status |
|---|---|---|---|---|---|
| dev | 8 | 0% | 37.5% | 37.5 pp | used for rule tuning — **contaminated** |
| holdout | 6 | 33.33% | 83.33% | 50.0 pp | 5 issuers took part in tuning — **contaminated** |
| fresh | 9 | 33.33% | 44.44% | 11.11 pp | rules changed after fetching — **no longer a clean one-shot sample** |

The `fresh` delta of 11.11 pp is the closest thing here to real generalisation,
and it is a third of the headline delta.

Operational as-of scenarios add 23 further cases, VERIFIED 4.35% → 39.13%. They
are **excluded** from the correctness denominators above.

### Where the candidate is worse

Generated by comparing every directional metric, not by picking a few. See
`runs/report.md`, "Where the candidate is WORSE".

| Split | Metric | baseline | candidate |
|---|---|---|---|
| all | Modelled live latency (P95 ms) | 13500.0 | 15677.0 |
| all | Replay CPU (median ms) | 128.0 | 186.5 |
| all | Replay CPU (P95 ms) | 207 | 396 |
| dev | Modelled live latency (P95 ms) | 13500.0 | 15300.0 |
| dev | Replay CPU (median ms) | 127 | 203 |
| dev | Replay CPU (P95 ms) | 144 | 411 |
| holdout | Modelled live latency (P95 ms) | 12600.0 | 13500.0 |
| holdout | Replay CPU (P95 ms) | 210 | 230 |
| fresh | Retrieval attempts (mean) | 14.56 | 15.89 |
| fresh | Retrieval attempts (total) | 131 | 143 |
| fresh | Modelled live latency (mean ms) | 12200.0 | 12517.9 |
| fresh | Modelled live latency (median ms) | 11700.0 | 14400.0 |
| fresh | Modelled live latency (P95 ms) | 12600.0 | 16200.0 |
| fresh | Replay CPU (median ms) | 69 | 213 |
| fresh | Replay CPU (P95 ms) | 154 | 341 |

**A falling overall mean hides a regression on unfamiliar issuers.** Five of the
fifteen adverse rows are in `fresh`. These are modelled costs, not a measured
network SLA, but they point at a concrete engineering task: a hard fallback budget
for issuers with no playbook.

### Ablation (one flag off at a time, candidate route)

| Variant | Real VERIFIED | Attempts mean |
|---|---|---|
| full | 52.17% | 12.69 |
| playbook off | 52.17% | 12.87 |
| date_aware off | 47.83% | 12.69 |
| event_aware off | 47.83% | 12.47 |
| xbrl off | 52.17% | 10.62 |
| **exhibits off** | **21.74%** | 9.40 |
| periodic_footnote off | 52.17% | 11.75 |
| embedded off | 52.17% | 12.69 |
| window_retry off | 52.17% | 11.65 |

**Reading filing exhibits is the decisive switch: −30.43 pp.** Everything else
moves cost or a few points. Turning the playbook off costs nothing in release
rate — see §4.3.

### Six things that must be said out loud

1. **Human review is still 0 cases.** Every "correctness" figure comes either from
   construction or from machine attestation. `cli.py review --export` produces the
   signing queue (P1: 12 real releases, P2: 11 real non-releases) and the dashboard
   has a working sign-off entry point. What is missing is a human, not code.
2. **24 distinct base events; constructed cases are 66.18% of the set.** 91 does
   not mean 91 independent observations. One event contributes up to 19 cases.
3. **All three splits have been touched by rule changes.** A clean generalisation
   number requires a batch of issuers never seen before.
4. **Case-level strong corroboration is still 0%.** The amount has a second
   source in some cases; the full five-field set never does.
5. **Data compliance is not finished.** robots.txt access control is implemented.
   Four questions remain unconfirmed: whether the crawler exception applies to an
   internal research program, full-text retention and republication, the
   competing-database and model-training restrictions, and institutional internal
   use. See `docs/data-compliance.md`. The agreed external wording is:
   **"robots.txt access control is implemented; data-use rights still need to be
   confirmed for each specific purpose."**
6. **One snapshot has an unconfirmed provenance.** The PEP snapshot described
   above. It is disclosed, not quietly removed.

---

## 1. System boundary

```
Public dividend table  ──►  Claim (a record to be verified)
                                │
                           Router (chooses the research path)
                                │
                ┌───────────────┴───────────────┐
           SEC EDGAR                      Issuer IR
           (regulator evidence)           (issuer evidence)
                └───────────────┬───────────────┘
                           Extraction (deterministic, with source spans)
                                │
                           Evidence gate (same security and event)
                                │
                Unmet: PENDING_EVIDENCE (research status)
                Met: compare claimed fields with cited evidence
                     → VERIFIED / INDICATIVE / BLOCKED + audit trail
```

**The claim source is never evidence.** This is the system's first hard rule.

The example claim adapter reads a public dividend table. Offline replay uses
local cases and snapshots. The separate event store can also import JSON
batches from authorized vendor and official sources. Review access, retention
and redistribution rights for each source and use case.

Historical freeze manifests record the input hashes from their original
revisions. The current project can be replayed without an enterprise system,
vendor account, or model credential. Live model shadow evaluation is optional
and accepts an explicitly configured compatible endpoint.

For live sources that require an identified crawler, set
`CA_EVIDENCE_HTTP_USER_AGENT` to your project name and contact email.
The [architecture and rollout report](implementation_handoff/architecture/CA-Evidence%20公司行动架构与实施报告.docx)
describes the current US workflow and the planned corporate action coverage.
The [runtime flow diagrams](docs/runtime-flow.md) show data dependencies and
the decision and recovery branches for each module.

---

## 2. The cash distribution evidence contract

The illustrative cash dividend adjustment model:

    AF_{t-1}^i = Price_{t-1}^i / (Price_{t-1}^i − Dist_t^i × (1 − Tax_t^i))

Three event fields determine whether the calculation applies: amount, currency,
and effective date. Currency determines comparability and the date anchors the
reference price. The price and tax rate are assumed inputs in the review report.
The evidence contract determines the verification status.

Accordingly the US-DIST required fields split into two tiers
(`d2d/contract.py`):

| Field | Tier | Consequence if missing |
|---|---|---|
| `distribution_amount` | AF-critical | BLOCKED |
| `currency` | AF-critical | BLOCKED |
| `ex_date` | AF-critical | BLOCKED |
| `record_date` | cash-timing | INDICATIVE |
| `pay_date` | cash-timing | INDICATIVE |

### Two design constraints found in real data

**(1) The ex-date is not in the announcement.** Apple's 2026-11-02 EX-99.1 says
only:

> The dividend is payable on November 16, 2026, to shareholders of record as of
> the close of business on November 12, 2026.

There is no ex-date — the exchange's settlement rule determines it. So `ex_date`
may be established by **explicit derivation** (under T+1 the record date equals
the ex-date) rather than a quotation when the documented market rule applies. The evidence
record's `method` field distinguishes `QUOTATION` from `DERIVATION`.

**(2) The declaration hides in an exhibit.** Apple's 2026-11-09 8-K is a notes
issuance; the dividend sits in **EX-99.1** of the 2026-11-02 earnings 8-K. A
primary-document-only strategy misses the declaration. The route examines
relevant exhibits as well as primary filings.

---

## 3. Three-state decision rules

The three business verdicts require a resolved security and a comparison
between at least one claimed field and independent, same-event official
evidence. A vendor claim is the comparison input. Missing sources, failed
retrieval, or evidence for another event leave the claim at
`PENDING_EVIDENCE`. The audit records the gate, source references and the
comparison evidence IDs.

```
Any field CONFLICT                          → BLOCKED
Evidence identifies an unsupported event   → BLOCKED
Any AF-critical field without evidence      → BLOCKED
Only cash-timing fields missing             → INDICATIVE
All required fields evidenced and agreed    → VERIFIED
```

Three further hard constraints:

- **Event identity is anchored on dates, never on the amount being validated.**
  Otherwise a wrong amount would go looking for a document that "confirms it".
- **Evidence published after the as-of date is always excluded**
  (`FUTURE_EVIDENCE_EXCLUDED`), based on `published_at`, not `fetched_at`.
- **Retrieval failure ≠ the event does not exist.** `RETRIEVAL_FAILED`,
  `NO_EVIDENCE_FOUND` and `ACCESS_DENIED` are recorded separately.

Coverage is defined as "required fields **have evidence**". A CONFLICT still
counts as having evidence, which is why coverage (60.87%) exceeds the release
rate (52.17%).

---

## 4. The two routes

This is the routing improvement being measured.

| | `v0-naive` (baseline) | `v1-playbook` (candidate) |
|---|---|---|
| Source order | fixed: IR homepage → SEC → Nasdaq | playbook decides; known-unproductive sources skipped |
| SEC search | newest 10 filings, **no form filter, no date window** | form filter + ex-date window |
| Which file | primary document only | reads the filing index, **prefers EX-99 exhibits** |
| Nasdaq alert | attempted every time | marked `SKIPPED_DEAD_END`, zero requests |
| Early stop | none, runs every step | stops as soon as required fields are evidenced |
| Cross-event memory | none | **writes back a per-issuer playbook** |

`verify()` sits **outside** the branch: both routes share the same extraction and
adjudication core. Synthetic perturbations are injected identically into both.
Only the candidate, and only with `learn=True`, writes a playbook.

### 4.1 SEC retrieval, step by step

Four public endpoints, no API key:

1. `https://www.sec.gov/files/company_tickers.json` — ticker → CIK, fetched once
2. `https://data.sec.gov/submissions/CIK{cik:010d}.json` — the filing list
3. `https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/index.json` — one filing's directory
4. `https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/{concept}.json` — structured facts

`filings.recent` is **16 parallel arrays**, not a list of objects; a record is a
cross-section at one index. The adapter keeps five keys: `form`, `filingDate`,
`accessionNumber`, `primaryDocument`, `items`.

The candidate then:

1. filters forms to `8-K / 8-K/A / 10-Q / 10-Q/A / 10-K / 10-K/A / 6-K / 20-F`
2. keeps filings dated within `[ex_date − 75d, ex_date + 10d]`, newest first, max 6
3. fetches `index.json` and scores every filename
4. fetches the top 2 non-negative files

Scoring (`score_document`): EX-99.1 **+14**; EX-99.2 / EX-99 **+10**; a trailing
`99.1.htm` with no `ex` prefix **+8** (ExxonMobil names files that way);
press / release / earnings / dividend **+6**; is the primary document **+1**;
`index` in the name **−8**; SOX certifications and auditor consents
(EX-31/32/23) **−15**; xml / jpg / pdf / js and viewer artefacts
(`R\d+.htm`, `FilingSummary`, `MetaLinks`, `Show.js`) **−100**.

**The submissions JSON never names the exhibit.** It gives the accession number
and the cover document only. The exhibit filename first appears in `index.json`.
That extra request is the whole difference between seeing a 38 KB 8-K cover and a
172 KB press release.

Worked example, `AAPL-2026-11-12`: 1008 filings → 149 after the form filter →
4 inside the window. The 2026-11-09 8-K (items 8.01) yields a notes prospectus;
the 2026-11-02 8-K (items 2.02) yields `a8-kex991q4202609262026.htm` at score 14,
which carries all five fields. The fourth filing is never opened — early stop.
17 attempts, VERIFIED. The baseline spends the same 17 attempts, never opens that
exhibit, and ends BLOCKED with all five fields missing.

### 4.2 Issuer IR retrieval

The IR homepage is **reference data** from `data/issuers.json` (the Security Master
in a real system). What the adapter learns is the navigation recipe inside the
site, not the URL.

There is no search engine, no site-search API and no browser. `explore` fetches
the homepage once, regex-extracts every `<a href>`, drops a blacklist
(social icons, privacy, careers, login, PDFs, template placeholders), scores the
rest, and fetches the top K.

Scoring: keyword in the URL **+3** each; keyword in the anchor text **+2** each;
`dividend` anywhere **+6**; a year in the URL **+2**; and, when date-aware, link
date within `[ex_date − 5d, ex_date + 75d]` **+8**, a link describing a later event
**−10**, a link too old **−4**. Link dates are read from three URL formats
(`2026-11-19`, `20261119`, `11-19-2026`) with anchor text as fallback.

**Why the date terms exist:** Home Depot's homepage top link was the November
release while the case's ex-date was in September. Keyword relevance cannot tell
two dividend releases apart; their dates can. Measured on the cached homepage,
date awareness moves that link from 16 points to 6 and out of the top three.

A fetched page ends in one of four states, not two:

- extraction produced fields → `productive_url`, stop
- page has distribution content but the extractor failed → `extraction_gaps`,
  **still revisitable** (our defect, not the site's)
- page is a JS shell or a template shell → `js_shell_paths` / `template_shell_paths`
- page genuinely has no content → `dead_paths`, skipped permanently

Conflating the last two teaches the playbook to avoid a live site forever.

### 4.3 Playbook — and what it has actually learned

`playbooks/<TICKER>.json` records which source produced evidence, which forms and
exhibit naming conventions worked, which IR paths are dead ends, and whether the
IR site is JS-driven. `productive_paths` is capped at 20, `dead_paths` and
`extraction_gaps` at 40. A path that once worked is removed from both negative
lists.

**Honest status:** across all 9 playbooks, `productive_paths` is empty everywhere
and `dead_paths` holds a single entry. The learning that is actually in effect is
negative: four issuers (AMZN, JNJ, PG, VZ) are flagged `issuer_unproductive` and
skipped entirely. Successful cases mostly resolved through SEC; the cases that
reached the issuer stage mostly failed. Only 9 playbooks exist because `train`
runs on the dev split alone.

The ablation agrees: switching the playbook off leaves the release rate unchanged
at 52.17% and moves the attempts mean only from 12.69 to 12.87. **The mechanism is
implemented and tested; the sample is not yet large enough to show it works.**

---

## 5. Evaluation protocol

```
warm     live    both routes × all cases   learn=False  → build the snapshot union
train    replay  candidate × dev split     learn=True   → learn only on dev issuers
measure  replay  both routes × all cases   learn=False  → same bytes, differences
                                                          attributable to policy
```

**Why replay is mandatory:** if each route fetched live, the comparison would
measure website response speed, not routing policy. After warming, both routes
read identical snapshots, so differences in attempts and elapsed time are
attributable.

**Held-out is split by issuer, not by case** — otherwise variants of the same
issuer would leak the playbook.

The protocol prevents playbook leakage. It does **not** prevent a human editing
the rules between rounds, which is why all three splits are contaminated.

### Metrics

The five the document asks for, plus safety metrics:

| Metric | Definition |
|---|---|
| Complete-field Coverage | share of cases where every required field **has evidence** (a CONFLICT still counts) |
| Manually Reviewed Correctness | **only** human_review cases; `None` while nobody has reviewed |
| Evidence-reviewed Correctness | adds machine_attestation cases; **not interchangeable with the row above** |
| Retrieval Attempts | retrieval steps the policy actually took, **including cache reads**, excluding only deliberate skips |
| Modelled Live Latency | per-URL live cost measured during warm, summed over the URLs a route requested |
| Replay CPU | parsing and verification CPU time, reported separately; **not real latency** |
| Appropriate Abstention | share of should-abstain cases not judged VERIFIED |
| False Verification Rate | share of VERIFIED outputs that should not have been VERIFIED |
| Evidence Citation Accuracy | whether evidence carries a real quotation and a locatable span |

The two time measures must be read separately. This was the first report's mistake:

- **Counting only real socket requests** would make every replay run score 0
  attempts. The object under test is the decision "should I fetch this document";
  a cache hit is still a decision.
- **Replay CPU is not latency.** The candidate reads more documents (and more
  relevant ones), so its CPU is higher. Reading that as latency yields the false
  conclusion "the improvement is slower". Hence a separate URL→measured-cost map:
  both routes pay the same price for the same URL. URLs with no measured sample
  are costed at 900 ms, disclosed in the report.

### Ground truth, handled honestly

A vendor claim is **not** ground truth. Every case carries a `label_source`:

- `constructed` (45) — a verified case perturbed along one dimension; the
  expectation follows from the construction.
- `human_review` (0) — a person read the cited evidence and judged the outcome
  (`cli.py review --import`, or the dashboard's sign-off form).
- `machine_attestation` (7) — **machine** attestation, not human review
  (`cli.py attest --case X --apply`). Admission criteria: status VERIFIED, every
  field SUPPORTED/DERIVED, every evidence item from an authoritative source,
  QUOTATION carrying source tokens and a publication date, DERIVATION carrying an
  explicit rule. **Both routes are checked**, so the sample is not chosen from the
  candidate's successes alone.
- `pending_review` (16) — a real claim with neither attestation nor human
  confirmation.
- `scenario_unlabelled` (23) — operational as-of scenarios, excluded from
  correctness denominators.

Correctness and abstention are computed only on labelled cases, and the report
discloses the unreviewed count alongside.

**Attestation has a selection effect that must be stated:** a real claim earns
`machine_attestation` only when at least one route produced a VERIFIED with
checkable citations. Cases where both routes failed stay `pending_review` and sit
outside the denominator. So the **absolute level** of Evidence-reviewed
Correctness is inflated — the hard cases are absent. Read the v0→v1 **difference**,
not the level.

---

## 6. Usage

```bash
python3 cli.py cases --as-of 2026-11-28   # build the case set (real + constructed)
python3 cli.py cases --mode replay        # offline fixture: rebuild from snapshots, zero network
python3 cli.py warm                       # live snapshot warming (minutes)
python3 cli.py train --reset              # learn playbooks on dev issuers
python3 cli.py eval                       # paired evaluation → runs/report.md

python3 cli.py run --ticker AAPL --route v1-playbook   # full single-case trace
python3 cli.py review --export                       # signing queue + evidence dossier
python3 cli.py review --import review_queue_signed.csv # apply human verdicts
python3 cli.py review --case AAPL-2026-11-12         # inspect one case and label it
python3 cli.py attest --case AVGO-2026-09-21 --apply # machine attestation (not human review)
python3 cli.py trace --case AAPL-2026-11-12          # the Task 1 five-part walkthrough
python3 cli.py corroborate --case XOM-2026-11-16     # spend one extra IR visit, test independence
python3 cli.py sentinel-check                        # mandatory after any pattern change
python3 cli.py robots                                # per-host policy state and allow/deny
python3 cli.py consistency                           # verify README §0 against the report
python3 cli.py freeze --tag v3.2                     # pin code/data/metric hashes
python3 -m unittest discover -s tests -q             # 636 unit tests; pypdf comparison skips if absent
python3 cli.py hybrid-baseline --run-id r0-20261201  # P0 baseline, taxonomy, review packets
python3 cli.py hybrid-eval --run-id <new-run-id>     # document and model offline; add --live-model for provider calls
python3 cli.py optimize-shadow runs/hybrid/r0-20261201/H1/ai_shadow.json
python3 cli.py model-check --model-env .env.ca-evidence     # offline settings check
python3 cli.py model-usage --group day                     # project-wide model usage and estimated USD
python3 cli.py model-usage --group ticker                  # tokens and cost attributed to each stock
python3 cli.py model-usage --group events --ticker AAPL    # individual attempts, failures, retries and cache hits
python3 cli.py sec-shadow-smoke                      # offline SEC preview; live via tools/check_model.zsh --sec-shadow
python3 tools/build_dashboard.py                     # rebuild the self-contained dashboard
```

See [US dividend feed intake](docs/us-dividend-intake.md) for the SQLite import, reconciliation and retention workflow.
The [model usage guide](docs/us-dividend-intake.md#model-usage-accounting) explains daily totals, unknown charges and shared-document allocation.

`review --import` rejects an empty note, an illegal verdict, an unknown case id,
and any `constructed` case ("fix the construction instead"). It writes only when
at least one label was applied.

Artifacts:

- `runs/report.md` — evaluation report (all / dev / holdout / fresh tables + per-case detail)
- `runs/comparison.json` — structured comparison
- `runs/measure/<case>__<route>.json` — full evidence chain and per-attempt log
- `runs/ablation.json` — one-flag-off variants
- `data/snapshots/` — raw document snapshots + sha256 + fetch time
- `playbooks/` — learned per-issuer retrieval recipes
- `runs/traces/*.md` — Task 1 walkthroughs, including constructed conflicts
- `runs/corroboration/*.json` — second-source probe results
- `runs/sentinel-check.json` — two-sided sentinel safety check
- `runs/robots.json` — per-host robots state and allow/deny decisions
- `runs/review_queue.csv` / `runs/review_dossier.md` — signing queue and dossier
- `runs/freeze-v3.2.json` — reproducibility pin
- `dashboard/ca-evidence-dashboard.html` — self-contained English dashboard, six views plus case detail
- `data/robots/` — robots.txt cache

---

## 7. Layout

```
d2d/
  model.py        data objects, three states, reason codes, evidence methods
  contract.py     US-DIST evidence contract and illustrative dividend impact
  textutil.py     deterministic text and date parsing
  net.py          rate-limited HTTP, snapshot cache, live/replay, attempt log
  robots.py       robots.txt policy state machine, enforced at the single entry point
  extract.py      regex extraction + source spans
  embedded.py     recover HTML fragments from JS payloads
  verify.py       four-layer verification and three-state adjudication
  provenance.py   origin class, declaration key, legal character, display rank
  router.py       v0-naive / v1-playbook strategies
  playbook.py     per-issuer recipe distillation and reuse
  cases.py        case-set construction and ground-truth labelling
  evaluate.py     three-stage protocol, metrics, report
  sentinel_check.py  two-sided pattern safety check
  sources/
    vendor.py     public dividend table → Claim
    sec.py        EDGAR batch / naive retrieval
    issuer.py     IR explore / replay
    xbrl.py       structured facts
    synthetic.py  perturbation on copies, never on real snapshots
```

---

## 8. Known boundaries

- **Source availability is the ceiling.** Better routing removes wasted searches
  and abstains correctly; it cannot conjure an announcement that does not exist.
  Do not present it as a coverage-raising technique.
- **Sample size.** Constructed cases are controllable, but real BLOCKED samples
  are few, so abstention denominators are small and one case moves several
  percentage points. Numerator and denominator are always reported together.
- **Elapsed time is policy cost, not real-world latency.** Replay excludes network
  time; real latency is dominated by source response variance, which is exactly
  why replay is used. Real latency is reported separately as a modelled figure.
- **Coverage and correctness diverge.** XOM is the example: both routes found
  evidence (same coverage), but the baseline took it from an IR page and hit
  `EVENT_TYPE_CONFLICT` — the same release announced a dividend and a $20bn
  buyback — so it ended BLOCKED, while the candidate locked onto SEC EX-99.1 and
  reached VERIFIED. Coverage alone would miss this improvement.
- **Real-case correctness is not counted yet.** 16 real claims remain
  `pending_review`, so a status improvement on a real case does **not** appear in
  the correctness figures, only in the per-case table. This is deliberate: machine
  adjudication is not passed off as human review.
- **Planned:** additional event contracts for mergers, splits, and rights,
  together with versioned downstream delivery.
- **The IR registry is curated reference data.** In a real system it comes from
  the Security Master.
- **No per-case total deadline.** A single URL times out at 25 s with one retry;
  a slow host can stall a whole case. One ~8-minute stall was observed during warm.
- **Split modeling requires explicit ratio direction.** A one-for-ten reverse
  split means one new share for ten old shares. The future split contract
  must store both counts and distinguish holdings from price adjustments.

---

## 9. Retrieval lessons fixed as regression tests

None of these were guessed. Each was exposed by a held-out issuer and then fixed.

1. **Exhibit naming styles are far more varied than expected.** `ex991` (Apple),
   `exhibit991` (PepsiCo), `hd_exhibit991x...` (Home Depot), `livef8k3q26991`
   (ExxonMobil — no `ex` prefix at all). A regex that only knows `ex99` scores the
   last three at 0 and lets other exhibits eat the budget.
2. **SOX certification exhibits never carry a declaration.** `exhibit31x` /
   `exhibit32x` must be demoted, or three certifications in one 10-Q exhaust
   `max_docs`.
3. **Record-date phrasing inserts security qualifiers.** XOM writes
   "shareholders of record **of common stock at** the close of business on ..."
   rather than the usual "as of". KO says shareowners; MSFT uses a table.
4. **A per-share figure in an earnings footnote is not a declaration.** PepsiCo's
   10-Q says "Cash dividends declared per common share were $1.4800" but gives no
   record or pay date, so event identity cannot be anchored and it must be
   refused. Extracting an amount is not the same as holding evidence.

---

> **§10 onward are design notes appended round by round.** They are kept because
> they record *why* the design is what it is and which mistakes were made. Every
> number in them is round-specific. The current level is always §0.

## 10. Design notes

### 10.1 Two websites are not two sources

SEC's EX-99.1 **is the issuer's press release**. sec.gov and the company site are
usually two copies of one document. Counting sources by domain would count one
release as two independent pieces of evidence.

`d2d/provenance.py` therefore judges on three layers, not on domains:

1. **origin_class** — who made the statement (issuer release / issuer periodic
   report / exchange / regulator-direct)
2. **declaration_key** — a hash of `(amount, pay_date, record_date)`. Same amount
   and same two dates means the same declaration, regardless of page decoration.
3. **legal_character** — `FILED_CERTIFIED` > `FILED` > `FURNISHED` > `UNFILED_WEB`,
   read from the 8-K `items` field, **not from the domain**.

Layer 3 has a measured counterexample: the AAPL / XOM / PEP dividend 8-Ks carry
items 2.02 or 7.01, so they are **furnished**, not SOX-certified; KO's dividend
evidence is in a 10-Q, which is **filed and certified**. Treating sec.gov as
uniformly top-tier would overstate the legal standing of those three.

Corroboration has five levels, assigned **per field**; the case level takes the
**minimum** over AF-critical fields, not the average:

| Level | Meaning |
|---|---|
| L0_NONE | no quotation-type evidence |
| L1_SINGLE | one source only |
| L2_ECHO | several documents, one declaration — **not** cross-validation |
| L2_RATE | two documents, but the second states only the standing rate |
| L3_WEAK | two independent sources, same author family, both on this event |
| L4_STRONG | two independent sources, different families, both on this event |

The three states are unchanged. Corroboration is **independent metadata**; there
is no fourth state.

### 10.2 Constructed conflicts: copies only, never touch a real snapshot

The real corpus contains zero genuine cross-source conflicts, so the adjudication
code had never been stress-tested. `d2d/sources/synthetic.py` copies a real
document, perturbs it, gives it a new `synthetic://` URL and a new doc id, marks
`is_synthetic=True`, and **does not change a byte of the original snapshot**.
Synthetic evidence never counts toward corroboration — a forged second source
cannot promote a case to "multi-source". Injection is symmetric across both
routes, so only the adjudication layer is under test.

`UNIT_MISMATCH` (only a total is reported) and `SCOPE_DIFFERENCE` (includes a
supplemental dividend) are **detected but not auto-adjudicated**: conversion needs
share count or line-item evidence, which this version does not have. Guessing a
conversion is worse than abstaining, so the case stays BLOCKED with a dedicated
reason code.

### 10.3 The honest statement: this is single-source validation

Every VERIFIED output is `single_source_verified_pct = 100%`. Echo rate and
corroboration rate are both 0 — not because independence is good, but because
**the default route stops as soon as fields are covered, so a second source never
enters**.

`cli.py corroborate` is the probe added for this: after fields are covered, spend
one deliberate extra IR visit. XOM was the only case where the probe succeeded,
and the result is instructive:

- amount / record_date / pay_date: L1_SINGLE → **L2_ECHO** (not L3)
- case level stays **L1_SINGLE**, because currency and ex_date are derived only
- status VERIFIED → **BLOCKED**, `EVENT_TYPE_CONFLICT` (the same release also
  announced a buyback)

One extra IR visit bought no independence and turned the case BLOCKED.
AAPL / KO / AVGO returned `no issuer evidence` (JS-driven sites). One success out
of four probes is itself the finding.

**Calling this system "multi-source cross-validation" is not defensible.** It is a
single-source authoritative validation system, plus an independence model that is
built but does not yet have enough real samples to exercise.

### 10.4 Unseen event shapes: the sentinel

Seven real corporate-action shapes the system had not modelled were tested; four
were **silently released**: optional dividends (DRIP electing new shares), scrip
dividends, instalment payments, and declarations pending approval. Their amount,
currency and both dates all matched, so all four layers passed. A scrip
dividend requires its own evidence contract and adjustment model.

**Root cause: the architecture abstained when fields disagreed, not when the
nature of the event changed.**

`extract.event_shape_flags()` is a **veto layer, not an extractor**: it decides
only whether to abstain and never produces a field value. A hit means
`UNRECOGNISED_EVENT_SHAPE` → BLOCKED, however complete the fields look.

Two designs were overturned by measurement:

1. **Scanning the whole document does not work.** 474 real snapshots produced 35
   hits (7.4%), all of them director compensation elections, Form 4 insider buys,
   severance instalments and IR navigation links. Restricting the scan to a window
   around a per-share amount, and requiring the hit sentence to mention
   dividend/distribution, took it from 35 to 1.
2. **An ordinary DRIP is not an anomaly.** The remaining hit was a transfer
   agent's service description. Most DRIPs buy in the secondary market and do not
   change the cash nature of the dividend. Only electing **newly issued shares**
   instead of cash is anomalous. Removing that criterion gave **zero false
   positives**.

"Annual dividend paid in four quarterly installments" is excluded for the same
reason: normal quarterly practice.

The sentinel is checked against the full corpus on every change: currently
**841 documents scanned, 0 false positives, 11/11 negative fixtures,
8/8 positive controls, 3/3 standalone controls — PASS**.

### 10.5 `sentinel-check`: the safety rope for a hand-written pattern list

The pattern list is hand-written and will be extended by hand. Every edit can
block a healthy case. This check used to be run manually, and manual steps
eventually get skipped, so it became a command.

```bash
python3 cli.py sentinel-check          # full corpus + fixtures
python3 cli.py sentinel-check --quick  # fixtures only, sub-second
```

**Checking only false positives is gameable: delete every pattern and you get
zero.** So both sides must pass — known-harmless phrasings must not be blocked, and
known-dangerous shapes must still be caught. Either side failing exits 1.

Every harmless fixture is taken verbatim from the real corpus, from the text that
originally caused a false positive. Each fixture **prepends a real declaration
sentence** before appending the harmless text, so a per-share amount exists and
the declaration window genuinely opens — otherwise the fixture would pass simply
because there was nothing to scan.

The guard itself has regression tests: deleting all patterns, and relaxing to the
bare word `elect`, must both be judged FAIL.

### 10.6 Extraction gaps hid misreads, not failures to read

The 52% gap rate, examined document by document, came down to **12 distinct
documents** (one 10-K was counted repeatedly across AAPL variants). Opening them
showed something worse than "cannot read":

| Document | Extracted | Should have been |
|---|---|---|
| PEP 10-Q | currency **EUR** | USD |
| O 10-Q | amount **3.258** | 0.2715 (monthly) |
| MAIN release | amount **0.30** | 0.27 (regular monthly) |

PEP's EUR came from a **euro-denominated notes** table — "these notes, issued in
euros" — nothing to do with the dividend. O's 3.258 was an **annualised** figure.
MAIN's 0.30 was a **supplemental** dividend, not the regular monthly one.

**Same root cause as the sentinel's first version: code scanning the whole file
where it should have looked only at the declaration sentence.** The sentinel was
fixed; currency and amount extraction had not been.

These wrong values caused no wrong verdicts at the time, purely because those
documents carried no dates and were rejected by identity anchoring.
**That was luck, not design.**

The fix: anchor currency extraction to the declaration window and require
dividend/distribution in the hit sentence; anchor the supplemental/special
criteria the same way; exclude annualised phrasing (annualized / per annum /
full-year); add raise phrasing `dividend to X per share from Y` (Realty Income's
137th consecutive increase was missed entirely for want of it); and when several
per-share amounts sit side by side, use the **declaration verb**
(declared/announced) to identify which one is this declaration.

The annualised exclusion was bitten out of the code itself: right after adding
the raise phrasing, PEP immediately extracted 5.92 — an annual figure.

Gap rate 52% → 8%, zero status changes across 50 cases, false verification still 0.

One unrealistic fixture was fixed along the way: the CAD conflict case appended
the currency sentence at the end of the document, which no real announcement does.
After anchoring it was out of reach; it was moved inside the declaration sentence.
The fixture was wrong, not the anchoring.

### 10.7 Periodic-report footnotes: the first genuine second source

A 10-Q/10-K is **filed and SOX-certified**, and it is a **different document** from
the 8-K release, not a copy of it. This is the only realistic independence path in
this corpus.

But a footnote states an amount **for a period**, with no dates. So this channel:

- **yields amounts only, never dates**
- **never participates in identity anchoring** (otherwise last year's figure could
  claim this year's event)
- enters the evidence pool on a separate track, **after** identity anchoring
- can never on its own promote a case to VERIFIED

On the routing side: when the winner is a release (8-K / EX-99.1), spend **at most
one extra request** on a periodic report. If the winner already is a periodic
report, skip.

Derived fields explicitly inherit their parent's level: ex_date inherits
record_date, currency inherits distribution_amount. They make no independent
claim and should not display as an unsourced L1.

### 10.8 Period scope: `EXACT` versus `RATE_ONLY`

An earlier round claimed AAPL's amount had reached L3_WEAK with two independent
sources. **That claim was too strong**, and ExxonMobil overturned it: the
structured fact for XOM's latest period said **1.03** while the claim under test
was **1.07**. Four cents is not a contradiction — it is a **raise**.

> Another document saying "this company pays 1.03 per share" is not the same
> statement as "this event pays 1.07". The former is a **standing rate**, the
> latter is **this event**. Rates change.

Re-reading AAPL: the 10-K footnote says `As of September 26, 2026, the Company's
quarterly cash dividend was $0.27 per share` — a rate **as of 26 September**, while
the event under test is the **November** payment. Same number, different period.
PepsiCo likewise: the footnote covers `12 weeks ended June 13, 2026`, the event is
in September.

So every evidence item now carries a `period_scope`:

| Value | Meaning | Who can supply it |
|---|---|---|
| `EXACT` | speaks about **this event** | a declaration that passed date anchoring; a structured fact whose period contains the event date |
| `RATE_ONLY` | a **standing rate** only; period differs or is unstated | footnotes, period-mismatched facts |

**Only `EXACT` evidence counts toward independence.** Measured effect: the true
amount corroboration rate fell from 22.22% to **11.11%**, with 22.22% reclassified
as rate-agreement-only. Half of it had been miscounted.

**A stale rate must never become a "conflict".** If XOM's 1.03 were pushed into the
adjudication pool it would fight 1.07 → CONFLICT → BLOCKED, and a normal raise
would be reported as a data contradiction. So `RATE_ONLY` evidence **never enters
the adjudication pool**; it participates only in corroboration grading and is
listed separately in `diagnostics.rate_only_evidence`. The regression test
`test_stale_rate_must_not_manufacture_a_conflict` locks this down.

The same trap in another costume: an XBRL fact and the 10-Q HTML from the **same
accession number** are one document in two formats, not two sources. The periodic
source fingerprint therefore uses the accession number, not the quotation text:

```python
if form.startswith(("10-Q", "10-K")) and doc.accession:
    return "accession:" + doc.accession.replace("-", "")
```

Same accession → collapse to `L2_ECHO`. Different accessions → two sources.

### 10.9 Retrieval fallback: a three-rung ladder

Originally there was one path: read the page, parse the HTML, and give up if
unreadable. Now there are three rungs:

| Rung | Channel | Requires |
|---|---|---|
| 1 | SEC filing / issuer page | parseable HTML |
| 2 | **embedded JSON recovery** | page is JS-rendered but the data is in the payload |
| 3 | **SEC structured facts (XBRL)** | a CIK, no DOM |

Rung 3 solves three things at once: no HTML parsing, so JS rendering cannot block
it; **currency is explicit** (the unit key is `USD/shares`, no inferring from a
bare `$`); and it carries a filing date, giving as-of adjudication a real anchor.

**But it is not a third independent source.** An XBRL fact is a tag the issuer
placed in the same 10-Q/10-K; it belongs to the `ISSUER_PERIODIC` family and is an
echo of the footnote. Treating it as a new source would inflate corroboration.

**The fallback was initially wired backwards.** The first version put the XBRL
probe inside `if _covered(extractions)` — it ran **only on success**, so the case
that actually needed a fallback never triggered it. After moving it to run on
failure, PEP changed from `NO_EVIDENCE_FOUND` with no evidence to
`EVENT_IDENTITY_UNMATCHED` with an amount of 1.48 from a certified filing and an
explicit USD currency. Status stayed BLOCKED, correctly, because dates were still
missing. This is exactly the document's lesson about distinguishing **retrieval
failure** from **no evidence**.

**Period filtering matters because structured facts mix cumulative figures.** Under
one tag Apple reports 0.27 for a quarter, 0.79 for nine months and 1.06 for a year.
Taking the newest entry yields 1.06, badly wrong. So facts are filtered by
**period length**: monthly 20–40 days, quarterly 75–105, half-year 160–200;
everything else discarded. And `select()` **re-validates itself** rather than
trusting the caller, because an annual period **also contains** the event date.
The test `test_selection_uses_period_not_amount` caught that hole.

### 10.10 What is actually inside a JS page: PepsiCo

`https://www.pepsico.com/investors/dividend-information` returns 200 and 201 KB
with not one dividend word in the visible DOM. Its `__NEXT_DATA__` holds a complete
HTML table:

```
Declared | Amount | Record | Payable | Type
05/06/26 | $1.48  | 06/05/26 | 06/30/26 | Regular Cash
02/04/26 | $1.4225| 03/06/26 | 03/31/26 | Regular Cash
... 103 rows
```

**No browser is needed; the bytes were already in the snapshot.** `d2d/embedded.py`
digs the HTML fragments out of the JSON and hands them to **the same extractor and
the same rules** — date anchoring, as-of exclusion and conflict adjudication all
still apply.

Recovering the text then exposed two real, general bugs in the table channel:

1. **Date parsing did not recognise numeric formats at all.** `05/06/26` and
   `1/8/2027` parsed to nothing; 103 history rows yielded **0 dates**, so the whole
   table channel was silently dead. `MM/DD/YY` and `MM/DD/YYYY` are now supported,
   and a first component above 12 is **rejected** rather than guessed as DD/MM.
2. **Header aliases lacked short forms and hyphens.** PEP uses
   `Declared/Amount/Record/Payable`; MAIN uses `Ex-Dividend Date`, which keeps a
   hyphen after normalisation and was absent from the map. Aliases were added and
   normalisation changed from "strip spaces" to "strip all non-alphanumerics".

That explains the long-standing "MAIN's table has every column but nothing is
extracted". After the fix, PEP's June row yields amount, record date, pay date and
currency together.

**Embedded recovery still hits 0% of the current case set** — because those pages
have no row for the event in question (PEP's table ends in June, the case is in
September). The channel works; the data does not cover it. Reported as 0, honestly.

### 10.11 Where the system can learn the wrong lesson

A JS page's body contains no dividend phrasing → the old logic filed it under
`dead_paths` → the playbook learned "this site is dead" → **it avoided a live site
permanently**. Rendering technology is not site death. JS shells now go to a
separate `js_shell_paths` list and never into the dead-end list.

This is the boundary of what may self-learn:

- **May learn:** retrieval paths, dead ends, page structure, which issuer discloses
  only in a 10-Q. The cost of being wrong is retrieval cost, and it is reversible.
- **May not learn:** event semantics, AF formula mapping, tax rates. The cost of
  being wrong is a holdings amount, and it is not reversible.

Split ratio direction belongs in the event contract. A one-for-ten reverse
split must explicitly identify which count applies to old shares and which
applies to new shares. That mapping requires reviewed evidence and versioned tests.

### 10.12 Drift monitoring: four leading indicators visible the same day

Accuracy only moves once someone labels a case. These four move immediately, and
they move **before** accuracy does:

| Indicator | Meaning |
|---|---|
| UNKNOWN classification rate | the classifier no longer understands the document |
| Extraction gap rate | content present but not extractable (≠ dead end) |
| Shape interception rate | the sentinel saw an unmodelled shape |
| Novel evidence domain rate | evidence came from a site not seen in training |

They are reported separately and never folded into accuracy. A rise means "go and
look", not proof of an error rate.

---

## 11. History

- `CHANGELOG.md` — per-version change summary.
- `docs/experiments.md` — the full experimental record of three review rounds:
  probes, round-specific numbers, and judgements that were later overturned.
- `docs/data-compliance.md` — item-by-item data-use status, including the PEP
  snapshot's unconfirmed provenance.
- `DESIGN-cross-source.md` — the cross-source design record.

These were moved out of the README for a direct reason: every section carried its
own round's "final data", and side by side at the top a reader could not tell which
figure was current. The README now has exactly one Current State.

Two review comments were overturned by measurement and are worth remembering:

- **"Event confusion will cause false releases."** Five constructed scenarios
  (same-day regular/special, adjacent days with equal amounts, four-day gaps) all
  ended BLOCKED: even when identity merges under a ±3-day tolerance, field-by-field
  comparison still catches the date difference. Across the whole corpus, **zero
  cases matched an event via the tolerance**. Downgraded to P2.
- **"Non-final phrasing is over-conservative."** The cited example,
  `previously proposed and has now been approved`, does not trigger in practice.
  The real gap was negation and historical context: a sentence like "last year
  shareholders rejected the proposed dividend" beside a real declaration used to
  block the whole case. Now a double gate — suppress the aside only when an
  un-negated final declaration exists in the same region; a standalone sentence
  still blocks. A full 841-snapshot scan showed **zero verdict changes**; the fix
  addresses a latent path.

## Watchlist history and US acceptance report

Use `python3 cli.py ca-history --help` for market-date, date-role and point-in-time queries. The [46-stock acceptance report and operating guide](reports/jglo-us-46/latest-2026-12-03/README.md) includes the frozen research catalog, the autonomous discovery result, and the separate signed event view.

Use [`python3 cli.py us-t1`](docs/us-t1-report.md) for a formal business-date report. Its default event sections, `ca-history --signed-store` and `us-event-export` share the same original-document, signed-version and conflict checks. A dispute holds only the related distribution. The `--operational` option on `us-t1` shows source-reported schedules for investigation. Downstream systems can use `us-event-export` to replace a source's released events with a complete snapshot at a fixed cutoff. The [integration review and next acceptance steps](docs/merge-review-2026-12-07.md) explain the scope of the combined branch.

### Independent US dividend discovery acceptance

The [frozen US dividend acceptance cohort](reports/us-dividend-acceptance-01/README.md) separates source acquisition, event and field matching, negative coverage, publication authority, and model usage.

The [active research agent report](reports/active-research-agent/README.md) separates official documents found, field agreement, unresolved evidence and model usage. To research a single stock with the configured provider, run:

```sh
python3 tools/run_independent_discovery.py --ticker ADP --query latest-known \
  --lookback-days 90 --research-policy agent --model required \
  --out runs/model-local/adp-latest
python3 tools/research_cases.py --db runs/model-local/adp-latest/events.sqlite show --ticker ADP
```

Use a new output directory for each capture. Supply `--resume` to continue the same protocol and implementation. An explicitly installed local Ollama model can be selected with `--local-model MODEL_TAG` in place of `--model required`. Each run records which provider actually answered. The fixed lookback is part of the answer's scope.

For a web-search fallback, supply `BRAVE_SEARCH_API_KEY` through your terminal environment and add `--web-search brave`. The fallback searches when sitemap navigation repeats, an article returns a template, or the official navigation runs out. Ranked hits and the search response digest are saved in the case journal. Results on registered official origins go through the usual original-document reader. Results on other origins remain journaled leads for source review.

Use `--web-search openai` with a configured OpenAI model that supports Responses web search to use the existing OpenAI key for both planning and search. Each search request is limited to one built-in tool call and shares the planner's call and token budgets. The case journal records the provider links and usage receipt. Search remains a discovery tool. Official excerpts still come from pinned issuer or regulator originals. The web-search tool charge is included in the known per-request estimate.

Independent discovery can extend issuer scope using a website from the pinned SEC ticker and CIK record, or a newsroom link to a corporate sibling host found on an already approved issuer page. The case journal records the source URL and digest. A dated release wrapper can also authorize a uniquely linked PDF for that same release. This grants access to the exact PDF, while the normal discovery and review stages still check the content. New linked destinations use only public addresses and direct TLS without redirects.

When a search produces an unknown company-site lead, independent discovery also checks the listing exchange profile and, where accessible, the issuer's primary SEC annual filing. An explicit website from those pinned originals can authorize subsequent reads for that issuer. Search hits and profiles without proof remain review leads. A confirmed site still goes through its own robots policy and disclosure checks.

OpenAI discovery reserves capacity for one web search per ticker before permitting optional planning. Each search reserves 16,000 local tokens or the larger prompt estimate, and the ledger reconciles with actual provider usage. The reservation is an estimate. A batch whose research budget cannot cover the initial search reservations fails before sending model requests.

The long-running monitor uses the same official-source confirmation and download paths. OpenAI search is opt-in through `us-monitor --live-model --web-search openai` with `--total-model-calls` and `--total-model-tokens`. Its planning and web search share the monitor's persistent research allowance. The independent batch runner reserves searches across a fixed input list.

[Discovery protocol, observed gaps and evaluation results](reports/independent-discovery-repair/README.md).
The capture command takes symbols and a disclosure window, uses registered identities and official landing pages, and seals its results before a separate grader reads reference observations. An incomplete source search stays open. The 46-stock research set is a development comparison. Prospective evaluation uses a separate, pre-registered disclosure window.
