# CA Evidence | Executive briefing

**2 December 2026 · US common-stock cash dividend pilot**

[Open the interactive briefing](index.html). Start on **Executive view**, follow one claim through **Operating model**, inspect an AAPL filing in **Disclosure explorer**, then close on **Discovery coverage**.

### The decision

Keep the first release focused on US cash dividends. Selective AI recovered 10 additional exact events on the fixed pilot. The larger business risk is upstream. We cannot yet quantify how many announcements the system finds across a watchlist. Prioritize controlled publication and a measurable discovery trial before adding markets or event types.

### The operating model

A corporate action changes a security or an investor’s entitlement. For a cash dividend, knowing the amount alone is insufficient. The system must establish which security and distribution the amount belongs to, which date determines entitlement, when payment occurs and what the issuer actually announced. A vendor record is a claim. A filing or issuer announcement supplies evidence. A decision records the comparison as of a specified time.

```mermaid
flowchart TD
  V[Vendor claim or amendment] --> T[Targeted investigation]
  W[Watchlist and disclosure window] --> I[Independent official discovery]
  T --> S[Capture SEC or issuer source and hash original]
  I --> S
  S --> R[Parse and bind cited terms to security and event]
  S -->|Access gap| G[Record open coverage gap and schedule recovery]
  G -. planned retry .-> I
  V --> C[Compare claim fields with same-event official evidence]
  R --> C
  R --> E[Independent official candidate]
  E --> H[Human sign-off]
  H --> B[Official event version]
  B --> M[Reconcile against authorized vendor batch]
  V -. authorized batch .-> M
  C --> K[Case coordinator]
  R --> A[Risk-routed operational AI review with citations]
  A --> K
  M -. planned impact routing .-> K
  K -->|No comparable evidence| P[Pending evidence]
  P --> T
  K -->|Supported disagreement| F[Freeze and request human review]
  F -. signed resolution and re-evaluation planned .-> K
  K -->|Comparable evidence and cleared controls| D[Verified / Indicative / Blocked]
  D -. planned atomic publication .-> L[One current claim decision and retained history]
  L -. revision or correction reopens claim .-> T
  S --> X[Research shadow replay]
  R --> X
  X --> Y[Compare against reference answers and record cost]
  Y -. reproduce material finding on live evidence .-> A
```

**Talk track.** Begin with the two arrows at the top. A vendor alert brings a claim forward. Independently, a due watchlist window opens a search even if the vendor has reported nothing. Both routes can use the same saved official disclosure. A snapshot retains the document content and fingerprint so a reviewer can replay exactly what was available. An issuer release mirrored by the SEC still traces back to one original disclosure.

Follow the claim branch. Rules match identity, event component, amount, currency and date roles to citations. This matters when one announcement contains regular and special dividends. The deterministic verifier consumes those extracted fields alongside the original claim. Without a comparable field for the same event, the claim stays **pending evidence**. After comparison, **verified** means the required checks pass, **indicative** means only noncritical information is missing, and **blocked** records a blocking condition such as a conflicting or missing critical term. An evidence-backed disagreement between operational AI review and the rule finding freezes the case for human review. Research shadow separately measures model behavior on pinned inputs.

Follow the official event branch. A reviewer can approve an independently discovered event even if there is no vendor claim. The resulting official version can later reveal an omission or mismatch in an authorized vendor batch. An official event version and a claim verdict answer different questions. The planned release transaction gives each claim one current decision at the observation time. Review closure, reopening affected claims after corrections and notifying consumers are outstanding engineering work.

### What the pilot establishes

| Fixed set of 36 disclosures, 16 expected events | Exact events | Model calls | Reported tokens |
| --- | ---: | ---: | ---: |
| Rules alone | 6/16 | 0 | 0 |
| Rules plus risk-routed AI | 16/16 | 15 | 5,840 |
| AI on every eligible document | 16/16 | 32 | 12,790 |

The two AI routes produced the same exact-event count. Selective routing used 6,950 fewer tokens (54.3%) and 17 fewer calls. The risk-routed run recorded zero unexpected candidates and zero negative documents flagged. These are retrospective extraction results on supplied documents. They establish neither discovery coverage nor the accuracy of published claim verdicts.

**Example to show on screen.** Open AAPL dated 30 July 2026. Rules recovered the amount of 0.27, the record date of 10 August and the payment date of 13 August. The rule candidate lacked a component classification, so it scored incomplete. The risk-routed result matched the expected event. The explorer links the original disclosure and identifies the exact snapshot used.

### What remains open

The separate forward trial registered 36 issuers in each of two windows, 4–17 November and 18 November–1 December 2026. All 72 issuer-windows recorded a source gap in the offline run. A zero occurrence count here cannot tell management whether any issuer declared a dividend. No windows had a signed denominator for calculating discovery recall.

| Delivery gate | What management should ask to see |
| --- | --- |
| One release authority | A disagreement freezes publication. A signed resolution creates one current version with a reproducible evidence trail, including after retry or crash. |
| Independent discovery | Acquire official source material, log remaining gaps and independently sign the reference events and coverage for each window. Report discovery recall only for scorable coverage and disclose excluded windows. |
| Persistent operation | Demonstrate polling and backfill after a missed run, a shared model budget, bounded retries and correction propagation. Measure detection latency and cost per covered issuer-window. |
| Broader coverage | Qualify additional action types and markets separately. Splits require ratios and effective dates. Mergers require treatment of consideration and elections. Each market needs its own accepted sources, calendars and test evidence. |

### Reproducibility

The Web app opens locally and uses a saved snapshot. Its source panel lists SHA-256 hashes of the following inputs. Refresh the display data from the repository root with `python3 dashboard/executive/build_snapshot.py`. When using a new run, review the dated briefing narrative before presenting it.

- [Fixed extraction run](../../runs/model-local/us-batch-recall/terms-live.json)
- [Forward review queue](../../runs/model-local/us-forward-discovery/review-queue.json) and [audited report index](../../runs/model-local/us-forward-discovery/report-index.json)
- [Runtime diagrams](../../docs/runtime-flow.md) and [operating guide and delivery gates](../../implementation_handoff/operating_guide/README.md)
