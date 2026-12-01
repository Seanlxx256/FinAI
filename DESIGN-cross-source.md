# Cross-source corroboration design (v2-corroborated)

Status: design document, partly implemented (see §18 for what actually landed). The
goal is to upgrade today's "one authoritative source agrees" into "several
**independent** sources cross-check each other", and to separate resolvable from
unresolvable conflicts, leaving a trace for every decision.

---

## 1. The problem today

What `VERIFIED` actually means now is: **one** authoritative source agrees with the
claim. That is weaker than the word suggests.

Three verified defects:

1. **Early stop discarded the second source.** The candidate route skips ISSUER as
   soon as fields are covered in the REGULATOR stage — triggered 16 times across 28
   cases. Of the 75 evidence items in the measure stage, 70 came from REGULATOR and
   5 from ISSUER; two authoritative sources hitting the same event almost never
   happened. The conflict-adjudication code was written but never stress-tested.
2. **Conflict adjudication was binary.** In `verify.py`, any two different values
   between authoritative sources became `CONFLICT` → BLOCKED. But "an 8-K/A
   corrected an 8-K", "regular 0.27 + supplemental 0.30" and "per-share versus total"
   are not genuine conflicts, and all were being marked BLOCKED — over-abstention.
3. **Dead-end semantics were conflated.** MAIN's IR page was recorded in
   `dead_paths`, yet that page plainly states `$0.27 Per Share` regular monthly plus
   `$0.30 Per Share Payable in December 2026` supplemental. The real cause was the
   extractor hitting its multi-amount ambiguity guard and returning nothing, which
   was treated as "this page has no content". The result: a genuinely useful page
   skipped forever after.

---

## 2. The core insight: independence is not a domain count

**SEC's EX-99.1 is the issuer's press release.** The issuer furnishes the release to
the SEC with the body unchanged. So "SEC hit + IR hit" is in most cases **two copies
of one document**, not two sources.

Treating that as cross-validation lets the issuer testify for itself twice. This is
the easiest trap in the whole design, and the reason it cannot simply be changed to
"force two sources and call it corroboration".

Combinations with real corroborative value are sources with **different production
processes**:

| Combination | Independence | Why |
|---|---|---|
| IR release + SEC EX-99.1 | none (echo) | one document |
| SEC EX-99.1 + 8-K body quoting it | none (echo) | same-source restatement |
| SEC EX-99.1 + 10-Q footnote | weak corroboration | same issuer, but different preparation process, review standard and legal liability |
| issuer announcement + exchange notice | strong corroboration | produced independently by different entities |

Good news: the weak tier is **genuinely obtainable**. PepsiCo's 10-Q contains
`Cash dividends declared per common share were $1.4800 ... for the 12 weeks ended
June 13, 2026`, matching the claim's 1.480. Bad news in §5.

---

## 3. The independence model

Tag every document with two labels.

**origin_class (who prepared it)**

```
ISSUER_RELEASE       press release / IR announcement / SEC EX-99.1
ISSUER_FILING_BODY   8-K body (may restate the release)
ISSUER_PERIODIC      10-Q / 10-K statements and footnotes
EXCHANGE_NOTICE      exchange notice
REGULATOR_DIRECT     content produced by the regulator itself
```

**origin_fingerprint (is it the same text)**

Hash the **declaration sentence** after normalisation, not the whole page. A
whole-page hash differs because of headers, footers, navigation and rendering, but
an identical declaration sentence means the same release.

```
fingerprint = sha256(normalize(declaration_sentence))
```

Merge rule: same `origin_class` **and** same fingerprint → one origin, counted once.

Fingerprints are computed only for QUOTATION evidence. A DERIVATION (inferring USD
from a bare `$`, or the ex-date from the record date) is not an independent source;
it is our own inference.

---

## 4. Corroboration grading: per field, not per case

The key refinement: **corroboration is field-level**. PEP's footnote corroborates
the amount, but a footnote carries no record or pay date. So the amount can be L3
while the dates remain L1.

| Level | Meaning |
|---|---|
| L0 NONE | no authoritative evidence |
| L1 SINGLE | one independent origin |
| L2 ECHO | ≥2 documents but identical fingerprints (echo, not corroboration) |
| L3 WEAK | two origins, same class of preparer (release + periodic footnote) |
| L4 STRONG | two origins, different classes of preparer (issuer + exchange/regulator) |

Case level = the **minimum over AF-critical fields** (`distribution_amount` /
`currency` / `ex_date`). Non-critical fields (record/pay date) are recorded
separately; they do not drag the case level down, but they must be disclosed.

L2 must exist as its own tier and must not be folded into L1. Otherwise "fetched 5
documents" reads as ample corroboration when all 5 are the same release.
**Echo Rate is this mechanism's honesty metric.**

---

## 5. The real ceiling: L4 has essentially no sources

This must be stated, or the design creates a tier nothing can feed:

- Nasdaq's `api/quote/{ticker}/dividends` timed out in testing and is marked a dead end.
- NYSE / Nasdaq corporate-action notices are mostly non-public or licensed.
- Bloomberg / Reuters are licensed and paywalled, and the project's own
  data-governance section forbids redistribution and caching.

So **L4 is effectively unreachable for US-DIST**, and the attainable ceiling is L3
via periodic-report footnotes.

Design handling: L4 stays in the enum but is **never an admission condition for any
tier**, and the report states explicitly "no available source for L4". Do not connect
a source that cannot be used legally just to fill an attractive tier.

---

## 6. Conflict taxonomy and adjudication rules

Nine classes, each detected and handled differently. **Anything resolvable must be
resolved by an explicit rule, never by source-authority ranking.**

| # | Class | Detection | Handling | Resulting status |
|---|---|---|---|---|
| 1 | PRECISION_EQUIVALENT | Decimal equality (0.270 vs 0.27) | treat as the same value | no effect |
| 2 | UNIT_MISMATCH | ratio of the two values ≈ shares outstanding | normalise units, record DERIVATION | no effect |
| 3 | DATE_ROLE_SWAP | ex and record differ by exactly the settlement days | use `derive_ex_date`, mark DERIVATION | no effect |
| 4 | SUPERSEDED | same event identity, later filing or 8-K/A | keep the latest, record the supersession chain | no effect |
| 5 | SCOPE_DIFFERENCE | one value equals the sum of line items in another document | decompose, require evidence for every item | no effect |
| 6 | CURRENCY_AMBIGUITY | bare `$` (DERIV) vs explicit USD (QUOT) | QUOTATION wins, DERIV is not a conflict | no effect |
| 7 | TEMPORAL_UNANCHORED | document has no `published_at` | excluded from supersession ordering, at most L2 | downgrade, see §8 |
| 8 | GENUINE_VALUE_CONFLICT | none of the above applies | **do not pick a side automatically**, escalate to a human | BLOCKED |
| 9 | IDENTITY_MISMATCH | no date anchor matches | exclude the whole document, not a conflict | no effect |

Class 5 has real material: MAIN's IR page carries the regular monthly `$0.27`, a
supplemental `$0.30`, and a quarterly total `$0.81 per share for the first quarter of
2027`. Today's multi-amount ambiguity guard simply gives up; the correct behaviour is
to **select the row by the claim's date anchor and recognise the line-item structure**.

Class 4 also has material: the cached submissions contain **26** 8-K/A, 10-Q/A and
10-K/A filings.

The hard constraint is unchanged: **event identity is anchored on dates only, never
on the amount being validated.** Where classes 2 and 5 need a share count or line
items, the share count must come from reference data and must not be back-solved from
the claim amount.

Every adjudication writes a `ResolutionRecord`: rule id, input evidence_id list,
output value, justification. An adjudication without a trace counts as unadjudicated
and falls back to class 8.

---

## 7. The adjudication pipeline (order matters)

```
1  identity filter     exclude documents whose date anchors do not match (class 9)
2  temporal filter     as-of adjudication, including interval logic (§8)
3  supersession        collapse amendment chains (class 4) — MUST precede conflict detection
4  normalisation       units / date roles / line items / currency (classes 2, 3, 5, 6)
5  independence groups merge echoes by origin_class + fingerprint
6  field-level grading compute L0–L4
7  residual conflict   still several distinct values → class 8 → BLOCKED
8  tier policy         final three-state decision by risk tier
```

Step 3 must precede step 7. Otherwise an 8-K/A and its original 8-K are treated as
authoritative sources contradicting each other, and a normal correction is misjudged
as BLOCKED. This is a place where wrong ordering fails silently.

---

## 8. Time anchoring: three states, not present/absent

All 5 ISSUER evidence items currently have `published_at` **None**. The consequence
is that as-of adjudication fails — there is no way to establish whether the page said
this figure "as of 28 November". An IR page can be edited or withdrawn at any time.

Changed to three states:

| temporal_class | Condition | Capability |
|---|---|---|
| EXACT | a definite publication date (SEC filing date, a dateline in the release) | as-of exclusion and supersession ordering both possible |
| BOUNDED | only upper and lower bounds | interval as-of adjudication possible; no supersession ordering |
| UNANCHORED | not even bounds | value echo only; cannot support VERIFIED alone |

Where BOUNDED's bounds come from:

- upper = `fetched_at` (it existed when we fetched it)
- lower = max(page dateline, HTTP `Last-Modified`, sitemap `lastmod`)

as-of adjudication:

- `published_upper <= as_of` → usable
- `published_lower > as_of` → excluded (`FUTURE_EVIDENCE_EXCLUDED`)
- as_of inside [lower, upper] → `TEMPORAL_INDETERMINATE`

Handling `TEMPORAL_INDETERMINATE`: the document may support a **value** but cannot
prove "already public at the as-of date". If an EXACT authoritative source exists with
`published_at <= as_of`, that source carries the temporal assertion and this one is
only a value echo; if it is the only source → INDICATIVE, not VERIFIED.

Note: **exclusion must be based on published_at, never on fetched_at.** This is
historical research; fetching later than the as-of date is normal. The existing code
has this right — do not break it.

---

## 9. Risk tiering and budget

Forcing two sources doubles attempts. Use a risk tier to decide whether to pay.

The risk driver hangs directly on Ulysses 5.a. The dividend adjustment factor:

```latex
AF_{t-1}^i = \frac{Price_{t-1}^i}{Price_{t-1}^i - Dist_t^i \times (1 - Tax_t^i)}
```

Readable form: AF = previous day's price ÷ (previous day's price − dividend per share
× (1 − tax rate)).

Differentiating with respect to the dividend shows how much a small amount error is
amplified:

```latex
\frac{\partial AF}{\partial Dist} = \frac{Price \times (1 - Tax)}{\left(Price - Dist \times (1 - Tax)\right)^2}
```

Readable form: sensitivity = price × (1 − tax rate) ÷ (price − dividend × (1 − tax
rate))².

Conclusion: risk rises with **Dist / Price**, and the smaller the denominator the
fiercer the amplification. Hence:

| Tier | Trigger (any of) | Requirement |
|---|---|---|
| T1 high | special/supplemental dividend; first dividend; Dist/Price above threshold; ambiguous event type; identity anchoring failed on any field | L3+; if unattainable → INDICATIVE |
| T2 routine | regular quarterly/monthly dividend, the issuer already has ≥N successful corroborations, and the amount is inside its historical band | L1 acceptable, but the level must be recorded |

The reference price comes from the Security Master; if unavailable, **default to T1**
(conservative), never to T2.

Budget control:

- set `corroboration_target` before retrieval, not adjust it mid-run
- order sources by the playbook's `mean_attempts` / `preferred_source`, cheapest first
- stop on reaching the target or exhausting the budget
- budget exhausted at only L1 → INDICATIVE, with `budget_exhausted=true`

"The policy chose not to corroborate" and "wanted to corroborate but could not" must
be recorded separately, or the metrics cannot be attributed.

---

## 10. Three-state mapping: no fourth state

The assignment defines exactly VERIFIED / INDICATIVE / BLOCKED; a fourth cannot be
invented. Corroboration attaches to the result as **independent metadata** and does
not change the status enum.

```
any GENUINE_VALUE_CONFLICT                         → BLOCKED
any AF-critical field MISSING                      → BLOCKED
T1 and corroboration < L3                          → INDICATIVE
only cash-timing missing                           → INDICATIVE
sole source TEMPORAL_INDETERMINATE                 → INDICATIVE
everything else (including T2 at L1)               → VERIFIED + corroboration metadata
```

Why T2 at L1 still gets VERIFIED: the document defines VERIFIED as "supported by
official evidence" and does not require two sources. Corroboration is an **additional**
assurance dimension, reported separately, not a quiet raising of the VERIFIED bar.
This keeps the original five metrics comparable between v1 and v2.

---

## 11. Data-model additions

```python
class OriginClass(Enum):
    ISSUER_RELEASE = "ISSUER_RELEASE"
    ISSUER_FILING_BODY = "ISSUER_FILING_BODY"
    ISSUER_PERIODIC = "ISSUER_PERIODIC"
    EXCHANGE_NOTICE = "EXCHANGE_NOTICE"
    REGULATOR_DIRECT = "REGULATOR_DIRECT"

@dataclass
class DocumentProvenance:
    doc_id: str
    origin_class: OriginClass
    origin_fingerprint: str          # sha256(normalize(declaration sentence))
    temporal_class: str              # EXACT | BOUNDED | UNANCHORED
    published_at: str | None
    published_lower: str | None
    published_upper: str | None
    supersedes: list[str]            # doc_id chain

@dataclass
class ResolutionRecord:
    rule_id: str                     # corresponds to a class in §6
    inputs: list[str]                # evidence_id
    output_value: Any
    justification: str

@dataclass
class FieldCorroboration:
    field_name: str
    level: str                       # L0..L4
    independent_origins: list[str]
    echo_docs: list[str]
    resolutions: list[ResolutionRecord]
    temporal_class: str
```

`VerificationResult` gains: `corroboration` (per field), `case_corroboration_level`,
`risk_tier`, `corroboration_target`, `budget_exhausted`, `escalations`.

---

## 12. Retrieval-strategy changes

**a. Early stop becomes a two-condition test.** `_covered()` currently looks only at
whether fields are complete. Change to "fields complete **and**
`corroboration_target` reached".

**b. Add a periodic-report footnote channel.** `ISSUER_PERIODIC` is the only realistic
source of L3. A 10-Q/10-K is large (PEP's normalises to 175,000 characters), so the
whole text cannot be fed to regexes. Approach:

- locate candidate paragraphs by keyword first: `dividends declared per`,
  `declared per common share`, `cash dividends declared`
- extract amount and period only inside a window around a hit
- a footnote usually carries **only an amount and an accounting period, no record or
  pay date** → it can corroborate the amount only and must never participate in event
  identity anchoring. This must be hard-coded, or a footnote amount would be used to
  anchor an event, violating the hard rule.

**c. Split dead-end semantics in two.** This is the real problem MAIN exposed:

| Marker | Meaning | Next-run behaviour |
|---|---|---|
| `NO_CONTENT` | the page genuinely has no dividend-related content | skip |
| `UNPRODUCTIVE_EXTRACTION` | the page has content but the extractor failed | **still visit**, and add to the extractor fix list |

Both currently go into `dead_paths`, which is why MAIN's genuinely useful page is
skipped permanently. `issuer_unproductive` (skip the whole site) may only be triggered
by `NO_CONTENT`.

**d. Clean up two dead fields while here.** `productive_paths` was declared but never
written; `sec_exhibit_hint` was written but never read. Wire the former into explore's
priority paths; wire the latter into scoring or delete it.

---

## 13. New metrics and evaluation protocol

The original five definitions stay untouched so v0/v1/v2 remain comparable. Six added:

| Metric | Definition | Why |
|---|---|---|
| Corroboration Rate | share of VERIFIED cases reaching L3+ | did corroboration actually happen |
| Echo Rate | share of multi-document cases that are really L2 echoes | catches fake corroboration; the higher it is, the more necessary the independence model |
| Independent-source Yield | attempts spent per additional independent origin | marginal cost of corroboration |
| Conflict Resolution Precision | share of auto-adjudicated conflicts judged correctly (against human labels) | adjudication rules must not guess |
| Unanchored Evidence Rate | share of evidence whose time anchor is BOUNDED/UNANCHORED | credibility of temporal assertions |
| Escalation Rate | share of cases escalated to a human for a genuine conflict | human workload |

**Protocol changes (critical — do not break comparability):**

1. v2 is a **third route**, not a modification of v1. v0/v1 are frozen.
2. The warm stage must fetch second sources for **all** cases (including held-out)
   with `learn=False`, so held-out issuers remain unlearned.
3. train still uses dev only; held-out is split by **issuer**.
4. measure runs all three routes over the same snapshots, paired.
5. The added cost must be disclosed separately: v2's attempts will necessarily exceed
   v1's. **That is the price of buying corroboration, not a regression.** The report
   must place "extra attempts spent" beside "extra independent origins obtained".

---

## 14. Test-case plan

The number of genuine conflict cases was **0**, so conflict adjudication was entirely
untested. This must be filled, with sources labelled honestly.

**Real cases (directly obtainable)**

| Scenario | Material | What it verifies |
|---|---|---|
| weak corroboration L3 | PEP 10-Q footnote `$1.4800` + claim 1.480 | amount corroborated across preparation processes; the footnote must not anchor identity |
| line-item structure | MAIN IR page `$0.27` regular + `$0.30` supplemental + `$0.81` quarterly total | SCOPE_DIFFERENCE adjudication; false dead-end corrected |
| echo recognition | AAPL EX-99.1 + the IR copy of the same release | must be judged L2, never L3 |
| supersession | the 26 cached 8-K/A / 10-Q/A / 10-K/A filings | amendment chains collapse without a false BLOCKED |
| no time anchor | the existing 5 ISSUER evidence items | fall to UNANCHORED/BOUNDED, cannot support VERIFIED alone |

**Constructed cases (must be explicitly marked synthetic)**

Take a real corroborated event, **copy** the snapshot and perturb the second source,
generating an independent synthetic doc_id. **Never overwrite a real snapshot**;
`label_source=constructed`, listed separately in the report.

- second-source amount ×10 → GENUINE_VALUE_CONFLICT → BLOCKED
- second-source pay date +7d → genuine conflict (not DATE_ROLE_SWAP) → BLOCKED
- second source gives a total instead of per-share → UNIT_MISMATCH → resolvable
- second-source currency changed to CAD → genuine conflict → BLOCKED
- second-source published_at later than as-of → FUTURE_EVIDENCE_EXCLUDED, not a conflict

Without this batch, the nine adjudication classes in §6 are untested code.

---

## 15. Known infeasibilities and trade-offs

- **L4 has no available source.** Exchange notices are non-public or licensed; the
  Nasdaq endpoint is dead. The realistic ceiling is L3. Do not connect a non-compliant
  source to fill a tier.
- **Corroboration necessarily raises cost.** Rising attempts is the price of buying
  assurance. Whether to pay is decided by the risk tier in §9, not forced globally.
- **IR sites have no revision history.** Bitemporality on the ISSUER side can only be
  approximated by intervals, not achieved as a true dual timeline. That is a
  limitation of the source, not implementation laziness.
- **12 real cases were still unlabelled by a human.** Conflict Resolution Precision
  needs human labels; until then only numerator and denominator can be reported, not
  a percentage.
- **The 5.c split-formula contradiction is unresolved** (A/B applied to a reverse
  split is off by 11×). This design covers 5.a dividends only; the convention must be
  confirmed with the counterparty before extending to splits.

---

## 16. Suggested implementation order

Ordered "make it verifiable first, make it cheap second":

1. Split dead-end semantics + clean the two dead fields (smallest change, stops the
   bleeding, MAIN benefits immediately)
2. `DocumentProvenance` + fingerprint + independence grouping + Echo Rate (recognise
   fake corroboration first)
3. Three-state time anchoring + interval as-of adjudication
4. The first 6 conflict classes + `ResolutionRecord` + constructed cases
5. Periodic-footnote channel + two-condition early stop + risk tiers
6. Wire v2 into evaluation and run three routes paired

Steps 1 and 2 change no verdicts, only records and metrics, so a round can be run to
confirm the original five figures do not move before proceeding. Each step can then
demonstrate that existing capability was not broken.

---

## 17. Source grading: admission, retrieval order and adjudication authority are three different things

"Sources should be graded" is the right direction, but it must be split into three
distinct questions. Grading is valid only for the second.

| Question | Graded? | Basis |
|---|---|---|
| **Admission**: may it be evidence | **binary, not graded** | the `AUTHORITATIVE` set |
| **Retrieval order**: who to query first | **graded** | expected yield / cost, unrelated to truth |
| **Adjudication authority**: who wins a conflict | **not graded** | a genuine conflict is always BLOCKED |

### 17.1 Admission must not become "lower-grade evidence"

A financial website is not "lower-grade evidence"; it is **not evidence at all**. Once
admitted as lower-grade evidence it could fill a missing field or cast the deciding
vote when two authoritative sources tie — and the entire evidence-based argument
collapses. `SourceType.VENDOR` only ever produces a claim.

### 17.2 "Financial website" is a channel category, not a source category

This is the easiest thing to get wrong. Two entirely different things sit under the
same "financial website" label:

- **issuer press releases** on Business Wire / PR Newswire / GlobeNewswire: the content
  was prepared by the issuer, so it is `ISSUER_RELEASE`, with the **same fingerprint as
  the IR page and SEC EX-99.1 → L2 echo**, not an independent source.
- dividend tables computed by stockanalysis / Yahoo themselves: vendor-processed
  content, **not admitted**.

The criterion is **who prepared the content**, not whose domain hosts it. That is why
"website type" is not one of the grading dimensions.

### 17.3 The existing `_SOURCE_RANK` was wrong: it graded by domain

It was `REGULATOR: 3, EXCHANGE: 3, ISSUER: 2`. The problem is that the sec.gov domain
hosts content with very different legal weight.

**Measured counterexamples** (decidable directly from the `items` field in
`submissions`):

| Case | Carrier | items | Legal character |
|---|---|---|---|
| AAPL dividend EX-99.1 | 8-K 2026-11-02 | `2.02,9.01` | **furnished**, not filed |
| XOM 3Q26 | 8-K 2026-10-30 | `2.02,7.01` | **furnished** (both items) |
| PEP 2Q26 | 8-K 2026-07-09 | `2.02,9.01` | **furnished** |
| KO dividend | **10-Q** 2026-07-29 | — | **filed**, with s.302/906 certifications |

Items 2.02 (results of operations) and 7.01 (Reg FD) are by rule **furnished, not
filed**, and do not carry s.18 liability. In other words: AAPL's "SEC document" is the
same release as the one on its own site, and hosting it on sec.gov **added no legal
weight**; whereas KO's evidence sits in a 10-Q and is substantively weightier.

Grading by domain ranks the former above the latter — exactly backwards.

### 17.4 The correct grading dimensions

Inside the admission set, weight is set by three orthogonal dimensions, **ignoring the
domain**:

```
origin_class        who prepared it (see §3)
legal_character     FILED_CERTIFIED > FILED > FURNISHED > UNFILED_WEB
temporal_class      EXACT > BOUNDED > UNANCHORED (see §8)
```

Rules for `legal_character` (implementable; the data is already in hand):

- 10-Q / 10-K body and footnotes → `FILED_CERTIFIED`
- 8-K whose items contain neither 2.02 nor 7.01 → `FILED`
- 8-K whose items contain 2.02 or 7.01 → `FURNISHED`
- IR page / release distribution channel → `UNFILED_WEB`

The **only** use of weight is retrieval ordering and choosing which value to display
in a conflict. **It does not participate in adjudication**: two different values inside
the admission set still mean `CONFLICT` → BLOCKED, and `FILED_CERTIFIED` being higher
than `FURNISHED` is not a reason to believe the former.

### 17.5 A third legitimate role for financial websites: LEAD

Not implemented at the time, but worth adding. A financial website may **decide where
to look**; it may never **decide what is true**.

- Add `AttemptRole = LEAD`, separate from `EVIDENCE`
- A LEAD may only produce a retrieval lead (e.g. "this company has a dividend in
  November" → trigger a targeted SEC search)
- A LEAD **must not** satisfy any field, enter the `evidence` list, or affect status
- It must leave a trace: `lead_url` → the subsequent attempts it triggered, so
  "who pointed the way to this hit" is attributable

This uses the informational value of financial websites without letting them
contaminate the evidence chain. New metric `Lead Conversion Rate`: the share of
LEAD-triggered searches that ultimately produced authoritative evidence.

---

## 18. Implementation status and measured conclusions (v3, the parts that landed)

§1–§17 are design. This section records only what **was written into the code and
tested against data**, plus the parts of the design that measurement overturned.

### 18.1 Implemented

| Design section | Location | Status |
|---|---|---|
| §3 origin_class / family merging | `d2d/provenance.py` | implemented |
| §3 declaration-identity fingerprint | `declaration_key()` | **convention changed**, see 18.3 |
| §4 L0–L4 per-field grading | `corroboration_level()` | implemented |
| §4 case level takes the minimum | `case_level()` | implemented; minimum over AF-critical, not average |
| §6 conflict classification | `verify._classify_disagreement()` | partly implemented, see 18.4 |
| §7 supersession collapse | inside `verify()`, **before conflict detection** | implemented |
| §14 constructed conflict cases | `d2d/sources/synthetic.py` | implemented, 12 cases |
| §13 Echo / Corroboration metrics | `evaluate.independence_metrics()` | implemented |
| §13 conflict diagnosis precision | `evaluate.conflict_metrics()` | implemented |
| §17 four legal_character tiers | `provenance.legal_character()` | implemented; reads items, not domains |

Not implemented at that point: §8 three-state time anchoring, §9 T1/T2 risk tiering,
§12b periodic-footnote channel, §17 `AttemptRole=LEAD`, and replacing the known-wrong
domain-based `_SOURCE_RANK`.

### 18.2 Constructed conflicts: why they must be copies

The real corpus contains **zero genuine cross-source conflicts**, so the adjudication
code had never been stress-tested. Constructing a conflict must not modify a real
snapshot — that would destroy the evidence chain.

Rule: a perturbation produces only a **copy**. New URL (`synthetic://`), new doc_id,
`is_synthetic=True`, and not one byte of the original snapshot changes. Synthetic
evidence **does not count toward corroboration**, so a forged second source can never
promote a case to "multi-source".

The injection point is **exactly symmetric** across both routes: it stress-tests the
adjudication layer only and flatters neither route.

12 cases (6 each for AAPL and AVGO) measured: status accuracy 100%, **diagnostic
reason-code accuracy 100%**. Looking only at status would hide "BLOCKED for the wrong
reason", so the two metrics are reported separately.

| Perturbation | Expected reason code | Measured |
|---|---|---|
| amount ×10 | `GENUINE_VALUE_CONFLICT` | hit |
| pay date +7d | `GENUINE_VALUE_CONFLICT` | hit |
| explicit CAD vs a USD declaration | `CURRENCY_MISMATCH` | hit |
| total only, no per-share | `UNIT_MISMATCH_UNRESOLVED` | hit |
| appended supplemental dividend | `SCOPE_DIFFERENCE_UNRESOLVED` | hit |
| publication later than as-of | `FUTURE_EVIDENCE_EXCLUDED` | hit, and **no** conflict produced |

### 18.3 Overturned by measurement: fingerprinting the quotation text is unreliable

Design §3 originally intended to hash the normalised **declaration sentence text**.
It failed in practice:

For the same ExxonMobil release, the sec.gov version and the IR version have different
surrounding boilerplate, so `_sentence_around()` captured different sentences →
different fingerprints → two copies judged independent sources. That is precisely the
error the independence model exists to prevent, and it committed it itself.

The quotation boundary was fixed first (releases list declarations as bullet points
with no terminal period, and splitting only on `. ` swallowed adjacent marketing
text). It was still unstable across sites.

The final convention is a **declaration semantic key**: a hash of the
`(amount, pay_date, record_date)` triple. Two documents stating the same amount and the
same two dates are stating the same declaration, regardless of page decoration.

This convention is **deliberately conservative**: two genuinely independent sources
with identical values will also be counted as one. Better to under-report
corroboration than to over-report it.

### 18.4 Two classes detected but not adjudicated

`UNIT_MISMATCH` and `SCOPE_DIFFERENCE` can be detected but are **not auto-normalised**.
Conversion needs a share count or line-item evidence, and this version has no such
reference data. Guessing a conversion is worse than abstaining, so the case stays
BLOCKED with a dedicated reason for human handling.

### 18.5 The second-source probe: what one extra visit bought

The default route stops as soon as fields are covered, so every VERIFIED is
single-source. `cli.py corroborate --case X` **deliberately spends one extra IR visit**
after fields are covered, purely to test independence; it does not enter the route
comparison.

XOM measured (the only case whose IR page yields a declaration from the cache):

- `distribution_amount` / `record_date` / `pay_date`: L1_SINGLE → **L2_ECHO**
- case level still **L1_SINGLE** (currency and ex_date are derived only; minimum wins)
- status VERIFIED → **BLOCKED**, reason `EVENT_TYPE_CONFLICT`

In other words: one extra IR visit **bought no independence at all** (same release),
and turned the case BLOCKED because the same release also announced a buyback.

AAPL / KO / AVGO probes returned `no issuer evidence` — their IR pages are JS-driven
and nothing can be extracted. One success out of four probes must be reported as such.

### 18.6 Metrics at that point (42 cases)

| Metric | v0-naive | v1-playbook |
|---|---|---|
| Complete-field Coverage % | 4.76 | 64.29 |
| Reviewed Correctness % | 82.14 | 96.43 |
| Evidence-reviewed Correctness % | 68.57 | 97.14 |
| Retrieval Attempts (mean) | 15.29 | 8.36 |
| Conflict Diagnosis Precision % | 16.67 | 100.00 |
| Single-source VERIFIED % | 100.00 | 100.00 |
| Echo Rate % | 0.00 | 0.00 |
| Corroboration Rate % | 0.00 | 0.00 |

**The last three rows are the part of that report most worth reading**: every VERIFIED
output was single-source validation. Echo Rate and Corroboration Rate were both 0 —
not because independence was good, but because **no second source ever entered the
default flow**. Calling this system "multi-source cross-validation" was not defensible.

---

## 19. Facing the unseen: shape sentinel and drift monitoring (implemented)

### 19.1 The hole, measured first

Seven real corporate actions the system had not seen were fed in:

| Input | Reaction | Safety |
|---|---|---|
| 4-for-1 split / 1-for-10 reverse split / rights issue | UNKNOWN + flagged, abstained | safe |
| return of capital disguised as a dividend | UNKNOWN + RETURN_OF_CAPITAL, abstained | safe |
| HKD-denominated / new phrasing | amount not extracted, abstained | safe by luck |
| **optional dividend / scrip / instalment** | **VERIFIED** | **silent misrecognition** |

Root cause: **the architecture abstained when fields disagreed, not when the nature of
the event changed.** An optional dividend's amount, currency and both dates are all
clean and all four layers pass, but the Ulysses 5.a cash formula does not apply at all.
**Field agreement does not mean the event type is right.**

"Amount pending approval" was blocked at the time, but not because
`subject to approval` was recognised — it was because amount extraction failed.
**That is "did not see it", not "understood it and refused".**

### 19.2 The sentinel is a veto layer, not an extractor

`extract.event_shape_flags()` decides only whether to abstain; it **never produces a
field value and never participates in adjudication**. Same design principle as
`has_distribution_content()`: recognition may be loose, value extraction may not.

It stands as its own layer `event_shape_supported` inside `verify()`; a hit means
`UNRECOGNISED_EVENT_SHAPE` → BLOCKED, **however complete the fields are**.

### 19.3 A design overturned twice by measurement

**First: scanning the full text.** On 474 real snapshots it hit 35 (7.4%). Reading the
quotations one by one, almost all were false positives:

- director compensation elections ("directors may elect to receive the annual cash
  retainer")
- Form 4 insider purchases under a DRIP
- severance instalments, quarterly loan repayments
- "Dividend Reinvestment Plan" in IR navigation links
- vendor options in supplier-finance arrangements

A 7.4% false-positive rate would block healthy cases. Unacceptable.

**Fix: anchor to the declaration window.** Scan only text **around a per-share amount**
(`declaration_windows()`, ±420 characters), and require the hit sentence itself to
mention dividend / distribution. **No amount, no scan.** 35 → 1.

**Second: the remaining hit forced the semantics to be thought through.** Microsoft's
transfer-agent page says "a direct stock purchase and dividend reinvestment plan". An
ordinary DRIP is a **secondary-market purchase** and does not change the cash nature of
the dividend at all. Mentioning a DRIP is not anomalous; **being able to elect newly
issued shares instead of cash is**. So the standalone DIVIDEND_REINVESTMENT veto was
removed, keeping only the election / scrip criteria.

Final: **zero false positives across 474 real snapshots**, all four target shapes
caught.

One more exclusion for the same reason: WMT's "annual dividend ... paid in four
quarterly installments" is normal quarterly practice, not an anomaly, excluded via
`_ANNUAL_TOTAL_RX`.

### 19.4 Shape cases: replacement, not addition

Conflict cases **add a second source**; shape cases **replace the base document** —
the clause is added to a copy and the copy takes the original's place in adjudication.
Because in reality that sentence sits in the same announcement, not in two sources
fighting. The original snapshot still does not change by a byte.

8 cases (4 each for AAPL and AVGO) all BLOCKED, all reason codes correct.
**Zero status changes across the existing 42 cases, and zero sentinel triggers on real
cases.**

### 19.5 Drift monitoring: four leading indicators visible the same day

Accuracy only moves once a human labels a case, possibly weeks later. These four move
the same day, and **before accuracy does**:

| Metric | Meaning | Value then (v1) |
|---|---|---|
| `unknown_event_class_rate_pct` | the classifier no longer understands | 2.0 |
| `extraction_gap_rate_pct` | content present but not extractable (≠ dead end) | 52.0 |
| `unrecognised_shape_rate_pct` | the sentinel saw an unmodelled shape | 16.0 |
| `novel_evidence_domain_rate_pct` | evidence came from a site unseen in training | 0.0 |

**The 52% extraction gap rate was the most uncomfortable number in that report.** It
had always been there; it simply had not been measured. It says half the cases
encountered "the page has dividend content but we cannot read it" — the earliest
observable signal of a change in phrasing or page structure.

The four are **reported separately and never folded into accuracy**: a rise is a signal
to go and look, not proof of an error rate.

One implementation trap: when computing per-split tables, the holdout slice contained
no dev rows, so the domain baseline became an empty set and every holdout domain was
counted as "novel". The baseline must come from **the full dev set**, and both routes
must share it — otherwise the weaker route looks "more novel" simply because it found
less evidence.

### 19.6 The boundary: what may self-learn and what may not

- **May self-learn:** where to look, which path is dead, which page structure yields
  values, which company discloses only in a 10-Q. The cost of being wrong is retrieval
  cost, and it is reversible. Everything the current playbook learns is in this class.
- **May not self-learn:** what event this is, which AF formula applies, how tax is
  withheld. The cost of being wrong is a holdings amount, and it is not reversible.

The living evidence is in the document itself: Ulysses 5.c writes both `1+SplitRatio`
and the A/B convention for the split formula; a 10-for-1 reverse split reads literally
as 1.1 where 0.1 is correct — **an 11× difference in holdings**. If a human-written
spec is not self-consistent, letting the system induce the correct convention from data
is gambling with money.

**Do not extend the playbook's learning ability into the second class.** The value of a
pure rule-based core is precisely that its failure modes are predictable and
enumerable.