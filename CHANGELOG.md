# CHANGELOG

For the current level, read only `README.md` §0 Current State. This file records
only "what changed in which version". The full experimental process, probes and
overturned judgements are in `docs/experiments.md`.

Execution dates for v1 / v2 were not recorded at the time and are not invented
here; those versions are listed in order only. The figures at the end of each
version are **that version's** numbers, not the present level.

---

## v3.3 — 2026-12-01

Documentation and tooling converted to English. **No behaviour change, no metric
change.**

- `README.md` rewritten in English, restructured around a single §0 Current State.
  Stale figures removed: the adverse-metric table now carries all 15 generated
  rows (it previously showed 3), and the `pending_review` count is corrected from
  12 to 16.
- `CHANGELOG.md`, `docs/data-compliance.md`, `docs/experiments.md` and
  `DESIGN-cross-source.md` translated to English.
- `cli.py`: the `consistency` row labels, section markers and scale regexes are now
  English, matching the new README; the `trace` generator emits English headings
  and table headers. All 17 files in `runs/traces/` regenerated.
- Dashboard review page: each card now has an explicit **Submit sign-off** button.
  The `signed` badge appears immediately on submit instead of waiting for a
  re-render. Editing either field after submitting revokes the signature, and only
  submitted sign-offs are exported. Verified by simulating the click sequence
  against a DOM stub.

**Not converted, deliberately:** `data/snapshots/` and the `documents[].text`
payloads inside `runs/*.json`. Those are fetched bytes; the apparent CJK in them is
compressed content decoded as UTF-8, not Chinese prose. Rewriting them would
falsify the evidence corpus. The three `.pages` reference documents and
`CA-Evidence_US-DIST_项目汇报.docx` are also unchanged — the report still holds first-round
data and needs a rebuild, not a translation.

---

## v3.2 — 2026-11-30

One access-control defect fixed. **0 verdict changes across 91 cases, 0 metric
drift.**

### robots.txt soft 404 misread as permissive

`_refresh` used to set `state="parsed"` on any HTTP 200. Some hosts return an HTML
error page or an SPA shell for `/robots.txt` with a 200; parsing yields zero
directives → `can_fetch` true everywhere → **the whole host allowed**. The defect
failed open, and silently.

Not hypothetical: `investors.pepsico.com` returns 112 KB of HTML, and the cache
recorded it as `parsed`. PEP is in holdout and is one of the five issuers that took
part in tuning.

The fix:

- New `looks_like_policy(body, content_type)`. HTML markup, or a non-empty body
  with not one valid directive → `not_a_policy`, denied.
- **`text/plain` is not required.** Many hosts serve a genuine robots file as
  `application/octet-stream` or with no content type; failing closed on all of
  them would block readable policies for no reason. The basis for denial is
  positive evidence of a page, not an insufficiently standard content type.
- An empty body, or a comments-only body, is still a legitimate "no rules" policy
  and remains allowed.
- `_load` **re-classifies on cache read**, so a `state="parsed"` cache written
  before the fix is corrected immediately, without waiting a week for expiry or
  refetching.
- `check()` gives `not_a_policy` its own reason, so diagnostics distinguish it from
  "host unreachable".

Measured: of 34 hosts only PEP flips; allowed 30 → **29**. SEC and data.sec.gov are
unaffected.

### Why no metric moved

The measure stage runs in replay: it reads local snapshots and issues no requests,
so it never passes the robots gate. This fix changes **what live fetching will be
allowed to do from now on**, not the adjudication of existing artifacts. Reading
"no metric moved" as "the fix was pointless" has it backwards.

### A forensic flaw this exposed (unresolved, disclosed)

The one `investors.pepsico.com` snapshot we hold (114 KB) was fetched while the
policy was being misread as permissive. **The snapshot is still usable in replay,
but whether it was obtained permissibly is unconfirmed.** Recorded in
`docs/data-compliance.md` rather than quietly retained. It was not deleted, because
deleting it would alter the replay corpus and the metrics derived from it.

### Tests

New `TestRobotsSoft404`, 6 tests: cached HTML denied; genuine policies still
accepted (including unusual content types); pages and prose rejected; content type
overrides the body; live fetch refuses without touching the network; replay still
reads a local snapshot. 174 → **180 tests, all passing**.

---

## v3.1 — 2026-11-30

Third review round. The reviewer accepted two P0 downgrades but raised four
specific doubts and one queue contradiction, and asked for a results-versus-docs
consistency check before any Word report or fresh test set. This version does only
that.

### Investigation result: EMR and PAYX were not "public sources lack the information"

Both cases were traced to an exact breakpoint. **Same class of root cause,
different symptoms:**

| Case | Breakpoint | Evidence |
|---|---|---|
| EMR | `declaration_windows` returned 0 windows → the amount channel never opened | SEC EX-99.1 says "dividend **increase to** $0.595 per share", while `INCREASE_RX` required a following "from Y" |
| PAYX | same; the amount regex did not match | the IR release says "dividend **on Paychex common stock of** $1.19 per share", with a qualifier inserted in the middle |
| PAYX (second layer) | still blocked after the amount was recovered | `classify_event` scanned the whole document, hit the IR navigation link **"Stock Split History"** → misclassified as STOCK_DISTRIBUTION → refused to derive the ex-date |

Date regexes are independent of amount regexes in both cases, which is why both
showed the signature "dates SUPPORTED, amount MISSING". Two further findings: the
2026-10-15 PAYX 8-K is actually Item 5.07 shareholder-meeting voting results, with
no dividend content; and the $1.19 in the September EX-99.1 comes from "**Paid**
dividends" (cash already paid), so identity anchoring was **right** to reject it.

### What changed

| # | Change | Effect |
|---|---|---|
| 1 | `INCREASE_RX` no longer requires "from"; new `STOCK_QUALIFIED_RX` | 841-document scan: **8 changed, all None→value, zero existing values altered** |
| 2 | `classify_event` anchored to the window; still scans the full text when there is no window (conservative direction) | 53 classifications changed, all navigation / historical tax-statistic misreads removed |
| 3 | verify records `no_extraction_docs` | closes a diagnostic blind spot: an authoritative page that was fetched but unreadable used to vanish silently, indistinguishable from "the source has no information" |
| 4 | report denominators switched to `scored cases` | 1026/68 = 15.09; previously mislabelled as labelled (45) |
| 5 | `Agent-attested` → `Machine-attested` (including internal keys) | consistent with the `machine_attestation` label |
| 6 | fresh-split description rewritten | removed two statements that contradicted the facts: "never used for development" and "no rule changes after fetching" |
| 7 | new generated "Where the candidate is WORSE" table | iterates every directional metric, so adverse rows cannot be cherry-picked away |
| 8 | P2 queue excludes constructed cases | AMZN-NOPAYOUT moved to P4; P1/P2 and the import validation no longer contradict each other |
| 9 | new `docs/data-compliance.md` | compliance downgraded to "access control implemented, use rights unconfirmed", four items listed individually |
| 10 | new `cli.py consistency` | checks README §0 against comparison.json, 38 claims; a reverse test confirmed it catches value and denominator drift and exits 1 |
| 11 | new `cli.py freeze` | code/test/data hashes + metric snapshot + reproduce commands + known limitations |

### The attribution correction that must be disclosed

The extraction fix lives in the **core shared by both routes**, so the baseline
rose too:

| Measure | v3 | v3.1 |
|---|---|---|
| baseline real VERIFIED | 4.35% | 21.74% |
| candidate real VERIFIED | 43.48% | 52.17% |
| **Difference attributable to routing** | **39.13 pp** | **30.43 pp** |

**The candidate's absolute level rose, but routing's contribution fell.** The
assignment assesses the routing improvement, so the difference must be used, not
the level.

### That version's figures

91 cases / 841 snapshots / **174 tests** / sentinel PASS (841 with zero false
positives, 11 negative fixtures, 8 positive controls, 3 standalone controls).
Real 23 cases VERIFIED 21.74% → 52.17%, coverage 30.43% → 60.87%, attempts mean
15.09 → 12.68 (unchanged), appropriate abstention 100%, conflict adjudication 100%,
false verification 0% (real-events bound 22.09%, n=12). **Human review still 0.**

Adverse rows: all-sample modelled P95 13500→15677 ms; fresh attempts mean
14.56→15.89 and modelled P95 12600→16200 ms. All modelled costs, not a network SLA.

### Known boundary (new, not a regression)

The shape window is a ±420-character anchor, not DOM parsing, so **navigation text
sitting right next to an amount is still read**. Fixed as
`test_known_limit_chrome_inside_the_window_still_fires` — recorded, not hidden.

---

## v3 — 2026-11-30

Second external review round. Several comments were raised; each was verified
before acting. Two P0 items were overturned by measurement, and the valid
remainder was fixed in priority order.

### What changed

| # | Change | Effect |
|---|---|---|
| 1 | new `d2d/robots.py`; the fetch layer honours robots.txt and Crawl-delay at the single network entry point | zero verdict changes across 91 cases. **Access control only, not compliance complete**; four use rights unconfirmed, see `docs/data-compliance.md` |
| 2 | `cases --mode replay` offline fixture | rebuilds 91 cases from local snapshots only, zero field differences, zero network |
| 3 | new `false_verification_real_upper95_pct` | that round's bound moved 22.09% → **25.89%** (denominator changed from 12 mixed releases to 10 real releases) |
| 4 | `review --export` / `--import` human-review loop | 91-case signing queue (P1: 10 real releases, P2: 14 real non-releases); empty notes, illegal verdicts and constructed cases rejected |
| 5 | negation and historical-context suppression (`_NEGATED_OR_CLOSED_RX` + `_has_final_declaration`) | fixed the "real declaration + already-rejected aside" false block; zero verdict changes across 841 snapshots |
| 6 | `_SOURCE_RANK` → `provenance.display_rank` | ranking now considers finality / revision / legal character / publisher / time; display only, zero status changes across 91 cases |
| 7 | `agent_review` → `machine_attestation` | old spelling still readable, no longer written; 7 records migrated in cases.json |
| 8 | README consolidated | a single §0 Current State; §15–§17 moved to `docs/experiments.md`; the stale "63 tests" in the usage section replaced with the actual count |

### New tests and fixtures

- Unit tests 129 → **152**
- Sentinel negative fixtures 9 → **11**, plus **3** new standalone positive
  controls (previously every positive fixture prepended a real declaration, so the
  "sentence on its own" case was never tested)
- New `cli.py robots`, writing `runs/robots.json`

### Review comments overturned by measurement

- **Event confusion causes false releases**: all 5 constructed scenarios ended
  BLOCKED; across the whole corpus, zero cases matched an event via the ±3-day
  tolerance. Downgraded to P2.
- **Non-final phrasing is over-conservative** (the reviewer's example):
  `previously proposed and has now been approved` does not trigger at all. The real
  gap was negation and historical context.

### That version's figures

91 cases / 841 snapshots / 152 tests / sentinel PASS.
Real 23 cases VERIFIED 4.35% → 43.48%, coverage 13.04% → 52.17%, attempts mean
15.09 → 12.68, appropriate abstention 100%, false verification 0% (real bound
25.89%). **Human review 0.**

---

## v2 — date not recorded

First external review round (53 pages). After verification, five items were fixed
in order; one of them was a regression I had introduced in the previous round.

### What changed

1. **Evidence-entailment gap** (the most serious). A probe proved that
   `expects to declare` / `proposed` / `recommends` — three non-final phrasings —
   could all reach VERIFIED end to end. Added the `NON_FINAL_DECLARATION` shape
   criterion; before adding any pattern, the declaration windows of 704 real
   snapshots were scanned and the pattern was only written in after zero hits.
2. **Ex-date derivation.** Added a computed NYSE full-day holiday calendar
   (computus for Easter, zero dependencies) and non-business-day rollback; refused
   derivation for SPECIAL_DIVIDEND / RETURN_OF_CAPITAL / STOCK_DISTRIBUTION;
   emitted `ex_date_method`. Baseline real coverage fell from 21.74% to 13.04% —
   **getting worse was the correct outcome**.
3. **Retrieval window relaxation, tiered.** The first relaxation pushed retrieval
   on the same 82 cases from 983 to 1305, above the baseline's 1229, violating the
   assignment's "fewer retrieval attempts" requirement. Three tightening steps
   brought it back to 1081.
4. **Security-class validation + amendment forms.** Added `security_class_flags()`;
   `DEFAULT_FORMS` gained 10-Q/A and 10-K/A.
5. **Denominator disclosure.** Every table gained a Denominator column; added
   `false_verification_upper95_pct`.

### That version's figures

91 cases / 841 snapshots / 129 tests / sentinel PASS (9 negative, 8 positive).
Real VERIFIED 9 → 10/23 (43.48%); fresh 1/9 → 2/9; retrieval on the same 82 cases:
baseline 1229 / pre-fix 983 / final 1081.

### Problems this version left behind

- The fresh split moved from 1/9 to 2/9 because rules changed, so it is **no longer
  a clean one-shot sample**.
- The false-verification bound was then computed over 12 mixed releases, giving
  22.09%; v3 corrected it to the real-events figure of 25.89%.

---

## v1 — date not recorded

Implemented from scratch. Fetch layer (SEC EDGAR / issuer IR / vendor claims),
four-layer verification engine, paired-evaluation harness for two routes, shape
sentinel, corroboration grading, ablation experiments, a fresh out-of-sample split,
and operational as-of scenarios.

### On the scale figures in this version

Numbers such as 42 cases, 50 cases and 474 snapshots appear throughout the early
records. **All are intermediate figures from the v1 period** and are not directly
comparable with the 91 cases / 841 snapshots of v2 and v3.
## Unreleased

- `looks_like_policy` now decides from the response **body**, not the
  `Content-Type`. A genuine robots.txt served as `text/html` (a common server
  misconfiguration) is accepted; an HTML page, or prose without a line-anchored
  directive, is still rejected. Recovered AMD, BAC, MMM, XOM and INTC sources
  that were previously denied as `not_a_policy`.
- An unparseable 200 for `/robots.txt` (HTML page, prose) is now treated as an
  *unavailable* policy (RFC 9309): it excludes nothing and the body is never used
  as a policy. Useful content is still judged later by the content filter.
- `tools/diagnose_sources.py` re-probes every `home_unavailable` host and
  classifies the real cause (`genuine_block`, `accepted_now`, `html_page`,
  `transient_unreachable`, `cert_error`) so a rules-only run records evidence
  instead of stopping at "unavailable".
