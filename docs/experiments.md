# Round-by-round experiment and repair log (historical archive)

What is kept here are the experimental process and figures **as of each round**,
not the current level. For the current level read only the Current State at the top
of `README.md`; for a per-round change summary see `CHANGELOG.md`.

## 15. Fixing the problems the previous assessment exposed

The previous assessment raised four items. This section records the repair
process, **and two of the findings overturned the assessment's own judgements**.

### 15.1 Correction one: that 8% "extraction gap" was not real

The assessment said HD/JNJ/MAIN/O had 1/1/4/2 documents with "content present but
unreadable", and judged it an extraction-capability deficit. Opening and
re-extracting each one gave:

**All 8 documents extracted successfully. Zero genuine blanks.**

They were all **the wrong event from an adjacent period**:

| Issuer | Claimed event | What was actually fetched |
|---|---|---|
| HD | record 9/3, pay 9/17 | record 12/3, pay 12/17 |
| JNJ | record 11/24 | record 8/25, pay 9/8 |
| O | record 10/30, 0.2715 | record 11/30, 0.2740 (next month's raise) |
| MAIN | record 11/6, 0.265 | Q1 2027 announcement, 0.27 |

The root cause was in the diagnostic code: `content_no_extraction` put two
different things in one bucket —

- a field was not extracted → **genuinely cannot parse**
- it was extracted but the dates do not match → **read perfectly well, it simply
  describes a different event**

The latter is a **correct rejection**, and it points at a **retrieval-targeting**
problem, not a parser defect. It is now split into `content_no_extraction` and
`wrong_event_docs`, with separate metrics.

**After the split, the true extraction gap = 0%.** All of that 8% was wrong-period
documents.

### 15.2 Fix one: link ranking ignored dates

`rank_links` scored on keywords only, giving any `20xx` year a flat +2. The result:
**the newest link on the homepage always wins**. HD's homepage top link was the
19 November release, while the event we wanted was announced in August and paid in
September.

Keywords cannot tell two dividend releases apart; **dates can**. HD's URL contains
the date:

```
https://ir.homedepot.com/news-releases/2026/11-19-2026-211556176
                                            ^^^^^^^^^^ 19 November
```

New `link_date()` recognises three forms: `YYYY-MM-DD` and `MM-DD-YYYY` in the URL,
and SEC document names like `hd-20260818.htm`. Scoring on "declaration precedes the
ex-date by 0–75 days":

- inside the window +8
- later than the event −10 (it describes a **subsequent** event)
- too early −4

Measured effect on HD's homepage:

| Link | Naive ranking | Date-aware |
|---|---|---|
| 11-19 release | **16 (first)** | 6 (fourth) |
| dividend-history page | 11 | **11 (first)** |

**HD consequently moved from BLOCKED to VERIFIED**, all five fields coming from one
table row:

```
08/20/26 | 09/03/26 | 09/03/26 | 09/17/26 | $2.330000 | Cash, quarterly
```

This was two fixes stacking: date awareness found the page, and the numeric-date
parsing fixed in the previous round made the table readable. Neither alone sufficed.

The strategy applies to the candidate only; the baseline keeps naive ranking, so
the improvement is attributable.

### 15.3 Fix two: the early-stop criterion ignored the event

JNJ's issuer stage logged `SKIPPED_SUFFICIENT` — **it never went to the IR site**.

Because `_covered()` counted fields **pooled across all documents**. JNJ's 10-Q
supplied amount, currency, record date and pay date as a complete set, so retrieval
looked finished and stopped. But that set described the **August** event.
Verification rejected it and the case died — **every field present, not one usable
piece of evidence.**

Changed so that when claim dates are supplied, only documents that passed date
anchoring count toward sufficiency; amount-only channels (footnotes / structured
facts) never count.

After the change JNJ does explore the IR site (4 requests). It still does not pass,
but **the failure reason moved from "gave up early" to "genuinely could not find it"**.

### 15.4 Correction two: JNJ is not JS-rendered, it is a template shell

JNJ's dividend-history page has entirely correct headers:

```
Ex-Dividend date | Record date | Payable date | Amount per share | Currency
{{ExDate}}       | {{RecordDate}} | {{PayDate}} | ${{DividendAmount}} | {{Currency}}
```

**The data rows are client-side template placeholders.** Not one real value is in
the HTML; the current quarter arrives later from the Q4 platform's widget API. This
is a third failure shape:

| Shape | Structure | Values | What to do |
|---|---|---|---|
| genuine dead end | none | none | record as dead, skip next time |
| JS-rendered (with payload) | present | **in the bytes** | recover embedded JSON |
| **template shell** | **present** | **not in the bytes** | **neither a dead end nor a parser defect** |

New `is_template_shell()` found **9** across the corpus, including **Apple's IR
homepage** and **PG's IR site** — which finally characterises the two long-standing
"cannot crawl" entries.

The page also contains a `var olderDividends = [...]` JS array with 76 complete
records, but **only up to 1989**. Recent data really is not in the bytes; it is not
that we failed to dig it out.

### 15.5 Fix three: one slow host stalled a whole round

Warming stalled twice, once for 14 minutes and once for 30. `lsof` showed the socket
ESTABLISHED but no new snapshot being written.

Root cause: **`urlopen(timeout=25)` bounds a single socket operation, not the whole
response.** A server dripping bytes resets the timer on every read and can hang
indefinitely.

Two fixes:

1. **Total response deadline**: read in chunks and raise TimeoutError once
   cumulative wall clock exceeds 45 s
2. **Host circuit breaker**: after two timeouts on the same host, skip its remaining
   requests for the rest of the round

After the fix, warming completed in one pass, 100 documents, no stalls.

### 15.6 Fix four: a metric whose name did not match its content

`HUMAN_LABELS = ("constructed", "human_review")` lumped constructed cases together
with genuine human review, so the accuracy of 36 constructed cases entered the
report under the heading "Manually Reviewed". The assignment defines that metric as
**human review**.

Split into three non-substitutable sources:

| Label source | Meaning | Cases this round |
|---|---|---|
| `constructed` | the expected status follows from the construction | 36 |
| `human_review` | **a person read the quotation and judged** | **0** |
| `agent_review` | machine attestation, still not a person | 7 |

The report now lists them separately and **shows human-reviewed correctness honestly
as empty**, instead of borrowing the constructed cases' figure.

Also added an **over-abstention rate**: previously only "were the cases that should
be blocked actually blocked" was measured; the opposite direction, "blocked when it
should have passed", was not measured at all. The excluded unreviewed count is now
disclosed explicitly.

### 15.7 Results of that round

| Metric | candidate before | candidate after | baseline |
|---|---|---|---|
| Field coverage | 70.0% | **72.0%** | 4.0% |
| Constructed correctness | (mis-reported as human) 97.22% | 97.22% | 86.11% |
| **Human-reviewed correctness** | 97.22% (fictitious) | **empty (0 cases)** | empty |
| Machine-attested correctness | — | 100% | 14.29% |
| **Over-abstention rate** | not measured | **0%** | 88.89% |
| Appropriate abstention | 100% | 100% | 100% |
| False verification | 0% | 0% | 0% |
| Attempts mean | 11.38 | 11.44 | 15.08 |
| **True extraction gap** | 8.0% (fictitious) | **0%** | 0% |
| Wrong-period documents | not separated | 6.0% | 10.0% |
| Conflict diagnosis accuracy | 100% | 100% | 0% |

**Real 14 cases: baseline 1 VERIFIED → candidate 8** (7 before the fix). The only
status change across 50 cases was HD moving from BLOCKED to VERIFIED; no regressions.

103 tests passing (16 new). Sentinel PASS: 493 snapshots, 0 false positives, 7/7
harmless phrasings allowed, 4/4 dangerous shapes caught.

### 15.8 Still unresolved at that point

- **6 real cases still BLOCKED**: JNJ / MAIN / O / PEP / PG / VZ. Characterised:
  JNJ and PG are template shells (data not in the bytes); MAIN and O pay monthly and
  the announcements fetched were for adjacent months; PEP has an amount but no
  dates; VZ retrieval found nothing.
- **Human review still 0 cases.** Only a person can do this; code cannot fill it.
  `cli.py review --case X --mark VERIFIED` is the entry point.
- **No browser rendering, and the Q4 widget API is not called.** Template-shell
  sites can only fall through to the structured-facts rung.
- **Case-level corroboration still 0%.** A data-source limitation, unchanged.

---

## 16. A serious audit: eight holes, all fixed

In the previous round I said "Task 1 meets the bar, Task 2 is substantially
complete". This time I went through the code and data line by line and found eight
holes. **Two were created by my own repairs in the previous round, and one was a
misreading in my own assessment.**

The most important outcome after fixing them was not that the numbers improved, but
that **the numbers became trustworthy, and uglier**.

### 16.1 The 0% over-abstention rate was circular (introduced by me)

The `over_abstention_pct` added in the previous round used, as its denominator, the
cases in `reviewed` with expected=VERIFIED. And `reviewed` = human review (0 cases)
∪ **machine attestation**.

Machine attestation only stamps cases it itself judged VERIFIED — so by definition
those cases cannot be "should have passed but was blocked". The 0% was guaranteed by
the arithmetic. Every case that could genuinely be over-abstained sat in
`pending_review`, excluded from the denominator.

Two figures now sit side by side, each labelled clearly:

| Measure | Meaning | candidate |
|---|---|---|
| `over_abstention_reviewed_only_pct` | attested cases only, **circular** | 0% |
| `over_abstention_real_upper_bound_pct` | counts every blocked real public dividend | **60.87%** |

Rationale for the bound: the dividend on a real case does exist in the public
record, so blocking it is a miss. But the vendor row itself has not been confirmed
by a second party, so some "misses" may be vendor error rather than our strictness.

### 16.2 Coverage was propped up by the dataset mix

The original 50 cases covered only 15 distinct events. It became 82 cases (59 in the
correctness sample + 23 operational scenarios), **24 distinct events, one of which
(AAPL) spawned 16 cases, with constructed cases at 61%.**

So the report's headline moved to real payer cases:

| Metric | baseline | candidate |
|---|---|---|
| Real payer cases | 23 | 23 |
| **Real VERIFIED** | 4.35% (1/23) | **39.13% (9/23)** |
| **Real field coverage** | 21.74% | **52.17%** |
| Full-sample coverage (inflated by variants) | 8.47% | 67.80% |

`distinct_base_events` / `max_cases_from_one_event` / `constructed_share_pct` are now
explicit rows in the report. **59 cases are not 59 independent observations and
cannot be used to talk about confidence.**

### 16.3 holdout was contaminated — and the prettiest number was the dirtiest

The original holdout was PEP / XOM / HD / IBM / AVGO / CSCO. Five of them took part
in rule design:

| Issuer | Used to tune |
|---|---|
| PEP | embedded-JSON fallback, annualised-amount exclusion |
| XOM | period alignment (the L2_RATE tier) |
| HD | date-aware link ranking |
| AVGO / CSCO | positive-sample probing and selection |

**Splitting by issuer only prevents playbook path memory; it does not prevent tuning
rules on holdout documents.**

So a third split, `fresh`, was added: ADP / AFL / DUK / EMR / HSY / ITW / NUE / PAYX /
SYY. Nine issuers, none of which had ever appeared in this project. **All rules and
tests were frozen first (115 passing), then fetching, then evaluation, with no rule
changes afterwards.**

Selection disclosure: the initial picks CL / GPC / CTAS / KMB were replaced because
their IR homepages were unreachable or shells, swapped for SYY / PAYX. **The
criterion was reachability, not validation outcome.**

Results:

| Split | Real cases | baseline VERIFIED | candidate VERIFIED |
|---|---|---|---|
| dev (used for training) | 8 | 0% | 37.50% |
| holdout (**contaminated**) | 6 | 16.67% | **83.33%** |
| **fresh (genuinely out of sample)** | 9 | 0% | **11.11% (1/9)** |

**The gap between 83% and 11% is the amount of contamination.** The earlier
impression of "strong out-of-sample generalisation" was false.

Only AFL passed among the nine (evidence from a periodic report dated 11/05, before
the 11/18 ex-date, corroboration L1_SINGLE). The other eight failed in three classes,
**all left unfixed as work for the next round**:

- `EVENT_TYPE_CONFLICT`: DUK / NUE / PAYX / SYY (4)
- `EVENT_IDENTITY_UNMATCHED`: ADP / HSY / ITW (3, adjacent periods fetched)
- `FIELD_MISSING`: EMR (1)

### 16.4 Look-ahead bias: the evidence did not exist until after the event

Originally 47 of 50 cases used "today" as the as-of date, which tests **re-validating
the past with today's full information**. In production a decision is needed around
the ex-date, when the 10-Q may not be filed yet and the history page may not be
updated.

New `operational` scenario group: each real event is duplicated with **as-of set to
the ex-date**, and **web evidence with no publication time cannot settle a case**
(new `AVAILABILITY_UNPROVEN`). This is a case attribute applying equally to both
routes, not a routing policy.

These 23 cases **do not enter the correctness denominator** — "could it be validated
at the time" is a feasibility question, not a right/wrong one.

| Metric | Value |
|---|---|
| Operational scenario cases | 23 |
| VERIFIED at the operational as-of | 34.78% (39.13% under re-validation) |
| Blocked because evidence had no timestamp | 8 |
| Blocked because the filing was not yet public | 1 |

**HD moved from VERIFIED to BLOCKED**: all five of its fields came from a page
snapshot fetched on 11/29 with `published_at` null, so it cannot be shown that the
row was on the page on 9/3. That is the honest answer.

An over-strict definition of my own was corrected along the way: look-ahead used to
be judged by "the latest evidence is later than the ex-date", which misjudged CSCO —
it also had a 9/02 filing available. Changed to "**no evidence at all was public
before the ex-date**". After the change: 0 look-ahead cases and 1 undated case (HD),
which corroborates the operational-scenario result.

### 16.5 Two of the five metrics are the same improvement

`modeled_live_ms` = measured per-URL latency accumulated over requests, so it is
**essentially a function of retrieval attempts**. If attempts fall, latency must
fall. They are not two independent pieces of evidence, and the report now says so.

(My previous assessment's claim that "replay wall clock is not disclosed" was a
**misreading**: the report row is called `Replay CPU median` and has always been
there. The candidate really is slower, because it does extra XBRL / embedded-JSON /
sentinel parsing.)

### 16.6 There was no ablation — and adding one produced an uncomfortable result

The candidate bundled seven mechanisms. New `cli.py ablate` switches each off in
turn and re-measures on the same snapshots:

| Mechanism switched off | Real VERIFIED | Real coverage | Attempts mean |
|---|---|---|---|
| (all on) | **39.13%** | 52.17% | 11.81 |
| SEC exhibits | **4.35%** | 26.09% | 9.39 |
| date-aware ranking | 34.78% | 43.48% | 11.81 |
| event-aware early stop | 39.13% | 47.83% | 11.78 |
| structured facts (XBRL) | 39.13% | 52.17% | **9.73** |
| periodic-report footnote | 39.13% | 52.17% | **10.90** |
| playbook memory | 39.13% | 52.17% | 12.02 |
| embedded-JSON recovery | 39.13% | 52.17% | 11.81 |

How to read it:

1. **Almost all the gain comes from one thing: fetching exhibits (EX-99.1) inside
   the SEC date window.** Switch it off and 39.13% collapses to 4.35%. That is
   exactly the "one routing improvement" the assignment asks for, now nameable and
   quantified.
2. Date-aware ranking contributes one case (HD), 4.35 percentage points.
3. **XBRL and periodic footnotes produce no additional passing cases on this sample;
   they only add requests.** Their value is in corroboration grading, not releases.
4. **Switching off embedded-JSON recovery changes nothing** — the channel works but
   this batch has no row for the events in question.
5. Playbook memory saves less than 0.3 requests.

In other words: **I built more than was needed.** That sentence now has data behind
it.

### 16.7 The AF impact figure takes assumed inputs

`tax` defaults to 0 and price is fixed at 100, whereas 5.a requires the withholding
rate for the issuer's place of incorporation (0 for a short position). No rate table
is implemented. Every output now carries:

- `illustrative: true`
- `price_basis` / `tax_rate` / `tax_basis: assumed_zero_no_incorporation_rate_table`
- `holdings_error_pct_by_tax`: holdings error at tax rates 0 / 0.15 / 0.30

so the reader can see how much the assumption moves the answer instead of trusting a
lone number. **No tax rate was invented.**

### 16.8 The truth is whatever the vendor said

The basis for `expected_status=VERIFIED` on a real case is that stockanalysis.com
row. **The vendor is never evidence, yet it is used as truth.** Every case now
carries an explicit `truth_basis`:

| truth_basis | Meaning |
|---|---|
| `construction` | follows from the construction |
| `human` | a person read the quotation and judged |
| `agent_evidence` | machine attestation, still not a person |
| `vendor_asserted_unconfirmed` | **vendor assertion, unconfirmed** |

Until someone signs off, "we blocked it wrongly" and "the vendor recorded it wrongly"
cannot be separated. That is the fundamental reason over-abstention can only be given
as an upper bound.

### 16.9 That round's tally

- **115 tests passing** (12 new: 3 as-of anchoring, 5 metric honesty, 4 ablation and
  AF assumptions)
- Sentinel PASS: **704 snapshots, 0 false positives** / 7 harmless allowed / 4
  dangerous caught
- Case set 82 (59 correctness sample + 23 operational), 24 distinct events, 23 real
  payer cases
- Real VERIFIED 1/23 → **9/23**; real coverage 21.74% → **52.17%**
- Real over-abstention upper bound 95.65% → **60.87%**
- Appropriate abstention 100%, false verification 0%, conflict diagnosis 100%, true
  extraction gap 0%
- **Human review still 0**; `manually_reviewed_correctness_pct` honestly empty

### 16.10 The real level at that point

The engine is solid: evidence chains, diagnostics, corroboration grading, sentinel
and ablation all stand up to inspection.

But **generalisation had been overestimated**. Only 1 of 9 genuinely out-of-sample
issuers passed, which says the current rules work for issuers of the class "SEC has
an EX-99.1 or a periodic report stating this dividend", and do not work for the other
class (IR site triggers an event-type conflict, or only adjacent periods are
obtainable).

The next step is not more mechanisms but **targeted repairs for the three failure
classes the fresh split exposed, plus another batch of new issuers to validate on**.
The 23 cases awaiting human review can still only be done by a person.

---

## 17. Repairs against a third-party review: five items, plus a regression of my own

A 53-page external design review. Rather than following it directly, I first ran
every checkable assertion against the code and data. Most held up; one was more
serious than the review stated; three needed correcting. Below is only what I
actually changed and what I measured.

### 17.1 The most serious item: a faithful quotation does not mean the evidence supports the conclusion

The review's P0-6 said "Quote Faithfulness is not Claim Entailment". I built four
probe documents with amount, currency and dates all aligned to Apple's real
dividend, **changing only the announcement phrasing**, and ran verify end to end:

| Phrasing | Before | After |
|---|---|---|
| has declared (control) | VERIFIED | VERIFIED |
| expects to declare | **VERIFIED** | BLOCKED |
| proposed | **VERIFIED** | BLOCKED |
| recommends | **VERIFIED** | BLOCKED |

Only `subject to shareholder approval` had been caught by the shape sentinel, and
that is the least common phrasing in a press release. **"False verification 0%" held
in sample and failed out of sample** — the real corpus happened not to contain such
phrasing, so scanning 704 documents reported nothing.

Fix: `SHAPE_PATTERNS` gained `NON_FINAL_DECLARATION`, covering expects/intends/
anticipates/plans to declare, board proposed, proposed dividend, recommends a
dividend, for/pending shareholder approval, would be payable, if approved. A hit
means `UNRECOGNISED_EVENT_SHAPE` → BLOCKED.

**False positives were measured before adding any pattern**: eight candidate
criteria produced **zero hits** inside the declaration windows of all 704 real
snapshots before being written into the code. This is the same lesson learned twice
already (scanning full text produced 7.4% false positives). After the addition the
sentinel still PASSed; negative fixtures grew from 7 to 9 (adding "the board proposed
amending the articles" and "management expects revenue growth"), and positive
controls from 4 to 8.

### 17.2 Ex-date derivation: add a business calendar, refuse derivation for large special distributions

The original T+1 branch of `derive_ex_date` **returned the record date directly**,
with no business-day adjustment and no holiday calendar; only the pre-2024 legacy
branch did weekend rollback. The review was right.

Fix:
- New computed NYSE full-day closure calendar (MLK, Washington's Birthday, Good
  Friday, Memorial Day, Juneteenth, Independence Day, Labor Day, Thanksgiving,
  Christmas, New Year), with Saturday observed on Friday and Sunday on Monday; when
  New Year falls on a Saturday there is no holiday that year. **Columbus Day and
  Veterans Day are excluded** — the exchanges open normally. Easter is computed by
  computus, zero third-party dependencies.
- T+1 branch: equal to the record date if it is a business day, otherwise the
  preceding business day.
- **When a distribution reaches 25% or more of the security's value, the ex-date can
  fall after the pay date**, and the claim carries no price, so the threshold cannot
  be evaluated. Therefore derivation is **refused outright** for
  `SPECIAL_DIVIDEND / RETURN_OF_CAPITAL / STOCK_DISTRIBUTION`, returning
  `(None, reason)`, requiring an explicitly quoted ex-date, and recording
  `EX_DATE_UNRESOLVED`.
- Artifacts gained `ex_date_method`: `EXPLICIT` (quoted) / `RULE_DERIVED` (derived by
  convention) / `UNRESOLVED`, plus an `ex_date_provenance` check.

A known boundary is written in the code comments: **unscheduled closures (state
funerals, hurricanes) cannot be derived by rule** and need an externally published
calendar, which is out of scope. None of the 23 real cases has a record date on a
non-business day, so the calendar itself does not change existing figures; unit tests
lock it in. But **the refusal really did take effect**: PAYX (both routes), NUE and
XOM (baseline) triggered `EX_DATE_UNRESOLVED` in 4 places, dropping baseline real
coverage from 21.74% to **13.04%**. That is the normal cost of a safety tightening,
not a regression — the baseline had been deriving an ex-date for a special dividend
that it should not have derived.

### 17.3 The retrieval window's hard edge: the exact threshold was found

The review said a hard window edge would launder a date error into "no evidence". I
ran the date-perturbation experiment it suggested, scanning on the Apple case:

- ex-date shifted **20 days** earlier: still correctly reports `CONFLICTING_EVIDENCE`
- shifted **21 days**: degrades to `NO_EVIDENCE_FOUND`

The catch is the window's **+10-day trailing edge**, not the 75-day lead — Apple's
declaration is 10 days before the ex-date, sitting exactly on the boundary. The
review's "extend one round" direction was right, but only locating it here showed
which side to relax.

### 17.4 A regression of my own: the first relaxation pushed attempts past the baseline

The first relaxation (−180/+60, up to 3 supplementary filings, 2 documents each) did
rescue the diagnostics, and the real pass rate went 39.13% → 43.48% (NUE moved from
BLOCKED to VERIFIED). **But it inverted the metric the assignment requires**:

| Same 82 cases | baseline | candidate before | first relaxation |
|---|---|---|---|
| Retrieval attempts | 1229 | 983 | **1305 (above baseline)** |
| 23 real cases | 345 | 287 | **418 (above baseline)** |

The assignment explicitly requires retrieval attempts to fall. The first version
fired indiscriminately on 41 cases, wasting 9 attempts each on cases like
ADP/DUK/EMR/HSY where no evidence is obtainable at all. Three tightening steps:

1. **Relax only when no document matched the event at all.** If the event matched but
   fields are missing, that is an extraction gap and a wider window cannot cure it.
2. **One document per supplementary filing, at most one filing.**
3. **Order by distance from the ex-date**, not by recency. Newest-first walks back
   from the far end of the widened window and wastes the single slot on an unrelated
   late filing.

Step 3 was decisive: at the same cost, diagnostic quality actually improved. The nine
fixed perturbation cases ended as:

| Case | Final reason |
|---|---|
| AAPL −7 / −21 / −40 | `CONFLICTING_EVIDENCE` |
| KO −7 / −21 / −40 | `CONFLICTING_EVIDENCE` |
| PEP −7 / −21 / −40 | `EVENT_IDENTITY_UNMATCHED` (documents found, wrong event) |

**Zero cases still misdiagnosed as "no evidence".** PEP's declaration lives in a JS
page and a periodic-report footnote, out of reach of supplementary SEC retrieval, but
"found but not matching" is an honest diagnosis and more accurate than "nothing
found".

Final cost (denominators aligned, same cases):

| | baseline | before | after | after vs baseline |
|---|---|---|---|---|
| 82-case attempts | 1229 | 983 | 1081 | **−12.0%** |
| 23 real cases | 345 | 287 | 327 | **−5.2%** |

That is: **about 10% extra retrieval buys one more real pass plus date errors no
longer misdiagnosed**, with all five metrics still better than baseline. In the
ablation, switching off `window_retry` alone: real pass 43.48% → 39.13%, attempts mean
12.69 → 11.65. Both cost and benefit are visible.

### 17.5 Security class and amendment forms

- `Security` resolved only to the issuer (ticker/cik/name/resolved), which cannot
  prove "the distribution occurred on the security the claim refers to". New
  `security_class_flags()` recognises preferred/preference/depositary/Class B and
  above **inside the declaration window only**; a hit means
  `SECURITY_CLASS_MISMATCH` → BLOCKED. **"Class A common stock" is still common
  stock and deliberately does not trigger.** Measured first, as always: zero hits
  across 704 documents.
- `DEFAULT_FORMS` already included `8-K/A` (my earlier claim that amendments were
  "not checked at all" was overstated); this round added `10-Q/A` and `10-K/A`.

### 17.6 Denominator disclosure: the review caught a real defect in my reporting

The original report put the pass rate over 23 cases and the attempt count over 59
cases in the same table with no denominators. Fixed: every table in `markdown_report`
gained a **Denominator column**, labelling each metric's denominator (real payer
cases / released outputs / constructed cases / scenario cases / documents).

The direction of the false-verification confidence bound was also wrong. The review
computed 12.2% from 0/23, but **this metric's denominator is the number of released
outputs, not the number of cases**. New `false_verification_upper95_pct` computes the
one-sided 95% bound as `1 - 0.05 ** (1/n)`, reported only when there are zero failures
and n>0:

- 12 releases at the time → bound **22.09%**
- counting only the 9 real-case releases → 28.31%

Far more conservative than the review's 12.2%. **0/n is not 0%, and the counterexample
in 17.1 shows this is not merely a statistical issue.**

### 17.7 Three points where the review needed correcting

1. **Wrong denominator for the false-verification bound** (see 17.6); the reality is
   worse, not better.
2. **"9 recipes vs 8 training issuers" is not contamination**: the ninth is AMZN, a
   non-payer case in the dev split, and including it in training is correct.
3. **The specific scenario in P0-3 was already handled**: identity anchoring uses the
   record/pay dates, with the ex-date only as a fallback, so "the vendor's ex-date is
   wrong" already reports a value conflict correctly within ±20 days. But the review
   missed the real looseness — the **±3-day tolerance** in `_same_event`, which could
   merge a same-day or adjacent regular plus supplemental dividend into one event.
   That was **not fixed** at the time.

### 17.8 Final figures for that round (91 cases, 841 snapshots, 129 tests)

- Case set 82 → **91** (9 new ex-date perturbations, 3 each for AAPL/KO/PEP)
- Real VERIFIED 9/23 → **10/23 (43.48%)**; real coverage flat at 52.17%
- By split: dev flat at 37.5%; holdout flat at 83.33%; **fresh 11.11% → 22.22%**
- Real over-abstention bound 60.87% → **56.52%**; appropriate abstention 100%;
  constructed correctness 97.22% → **97.78%**
- False verification 0/12, **one-sided 95% bound 22.09%** (disclosed honestly for the
  first time)
- Sentinel PASS: **841 documents, 0 false positives** / 9 harmless allowed / 8
  dangerous caught; **129 tests passing**
- **Human review still 0**

### 17.9 Discipline statement: the fresh split is no longer a clean one-shot sample

The previous round's discipline was "no rule changes after the fresh split is
fetched". **Rules were changed this round, and that must be stated.**

The changes were driven by the external review plus Apple (dev) and synthetic probes;
**no fresh case's failure details were inspected in order to tune rules**. But the
objective outcome is that fresh moved from 1/9 to 2/9 (NUE passed because of the
window relaxation). So fresh is now "an out-of-sample split re-measured with changed
rules", **no longer a clean one-shot generalisation estimate**. Getting a clean figure
again requires another batch of issuers never touched before.

### 17.10 Still unresolved at that point

- The ±3-day tolerance in `_same_event` may merge adjacent regular/supplemental
  dividends; untested and unfixed
- Human review 0 cases; HD is VERIFIED but its label is still `pending_review`
- Case-level strong corroboration still 0% (dates are always single-source)
- `_SOURCE_RANK` grading by domain was known to be wrong; the code was not yet changed
- Three-state time anchoring, T1/T2 risk tiering and `AttemptRole=LEAD` still
  unimplemented
- The A/B contradiction in the 5.c split formula unresolved
- The review's suggested Agent Planner is **within already-rejected scope** (this
  project is defined as pure rules, no LLM); the review itself also argued against
  doing it first