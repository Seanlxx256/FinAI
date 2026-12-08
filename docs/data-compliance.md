# Data-source compliance status (item by item, no conclusion)

**Status: robots.txt access control is implemented; data-use rights still need to
be confirmed for each specific purpose.**

This document is not legal advice and does not claim compliance is complete. It
separates "technical controls already in place" from "use rights not yet
confirmed", so legal/compliance can judge each item against the actual purpose.

Terms source: StockAnalysis.com Terms of Use, which states it was last updated
**10 November 2026**. No equivalent restriction was found on the SEC side, and its
robots.txt allows every path this project targets.

---

## 1. Technical controls already in place

| Control | Implementation | Verifiable artifact |
|---|---|---|
| Read robots.txt before fetching and enforce Disallow | `d2d/robots.py`; the gate sits at the single network entry point `Fetcher.fetch` | `runs/robots.json`, `data/robots/<host>.txt` |
| `fetch_json` cannot bypass the gate | delegates to the same `fetch` | `test_gate_sits_on_the_shared_fetch_path` in `tests` |
| Honour a published Crawl-delay | takes `max(built-in interval, Crawl-delay)` | same module |
| Do not allow when the policy cannot be read | 5xx / network error → deny; 401/403 → deny the whole host | state-machine tests |
| **Judge a 200 by its body, not its Content-Type** (v3.4) | A body with line-anchored directives is a policy even when served `text/html`; an empty body excludes nothing; an unparseable body (HTML page, prose) is *unavailable* (RFC 9309) so it excludes nothing and the HTML is never used as a policy -- usefulness is decided later by the content filter; re-classified on cache load | `TestRobotsSoft404`, 6 tests |
| replay issues no requests | reads local snapshots only; no gate and no network | `cases --mode replay` rebuilds 91 cases with zero differences |

The target path `https://stockanalysis.com/stocks/{ticker}/dividend/` is not among
that site's `Disallow: /e/` or `Disallow: /p/` entries, and is allowed in practice.

**But "the path is allowed by robots" settles the manner of access, not the right
to use the data.** Every item below is still unconfirmed.

### 1.1 An exposed forensic flaw: the PEP snapshot (found in v3.2, unresolved)

Before the fix, `_refresh` treated any HTTP 200 as a parsed policy.
`investors.pepsico.com` returns **112 KB of HTML with a 200** for `/robots.txt`;
that was recorded as `parsed`, yielded zero directives, and so the whole host was
allowed.

Consequence: the **one `investors.pepsico.com` snapshot we hold (114,356 bytes)**
was fetched while the policy was being misread as permissive.

- The snapshot **is still usable in replay**; the 91 verdicts and every metric are
  unchanged by this fix.
- But **whether its acquisition was permitted is unconfirmed.** The fix only stops
  this happening in future; it cannot retroactively authorise a fetch that already
  happened.
- That host is now classified `not_a_policy` (unavailable, RFC 9309), so the policy
  excludes nothing; the HTML body is never used as a policy. Whether to request the
  site again is a separate decision.
- Recommended disposition: if the final purpose requires a strict forensic chain,
  delete the snapshot and remove it from PEP's evidence set, or obtain explicit
  permission before using it. **No deletion has been performed**, because deleting
  a snapshot changes the replay corpus and the existing metrics, which is a
  decision to be taken separately.

This item stands alongside the four in §2: all are **unconfirmed**, not resolved.

---

## 2. Unconfirmed items (to be judged against the purpose)

### 2.1 Whether this project falls within the crawler exception

Terms, verbatim:

> The platform and any account on it are for personal, manual use via the web
> browser or mobile app. You may not use bots, scripts, scrapers, browser
> automations or any other automated or programmatic methods to access the
> platform, collect data from it, or download data in bulk.
> This does not apply to search engines, AI agents, or other crawlers that
> follow our robots.txt file.

The exception is granted to "search engines, AI agents, or other crawlers that
follow our robots.txt file". This project does now follow robots.txt, but
**whether it falls within the semantic scope of that exception is unconfirmed**:
it is an internal research validation program, not a search engine or general
crawler offering a public retrieval service. Following robots is a **necessary
condition for invoking the exception, not a sufficient one**.

**To confirm:** whether an internal research program can rely on the exception; if
not, a licensed data source or written permission is required.

### 2.2 Full-text retention and republication in deliverables

Terms, verbatim (from the "Use of our content" section):

> It is not allowed to republish our content in full without our explicit
> permission. However, you can use snippets of the content as long as you do
> not modify the content and clearly state where you got it from.

**Measured exposure**: `data/snapshots/` locally holds **34 complete raw HTML pages
from stockanalysis.com, about 3.0 MB in total** (all snapshots: 841 files, about
200 MB, the remainder mostly SEC).

Retaining complete pages for reproducible verification is in tension with "no
full-text republication". **Handing a directory or Zip containing those raw
snapshots to a third party as a deliverable carries higher risk.**

**Possible ways to narrow the exposure (not executed; the purpose must be settled
first):**
- deliverables contain only SEC / issuer snapshots; on the vendor side keep only the
  field values and source URLs already in `cases.json`;
- anyone needing to reproduce the vendor side fetches it themselves under their own
  rights;
- or obtain written permission before distributing it with the package.

### 2.3 Competing database / model training

Terms, verbatim:

> You can also not use our content or data to build a competing database or
> product, or to use the data to train AI or machine learning models.

This project has a pure rule-based core and **does no model training**; its output
is validation verdicts and evidence chains, not a market-data database sold
externally. But whether it "constitutes a competing database or product" depends on
the final commercial form and **must be confirmed against the actual purpose**; it
cannot be presumed one way from the implementation alone.

### 2.4 Personal manual use versus institutional internal use

The terms position the platform as "personal, manual use". The intended scenario
here is an evidence-validation workflow inside an institution. Whether that is
compatible with the positioning is **unconfirmed**.

### 2.5 Account terms

> A login account is intended for one person. You may not let other people,
> machines or systems access your account.

This project **uses no account and does not log in**; it accesses public pages only.
No conflict at present, but this must be reassessed if Pro subscription data is
introduced later.

---

## 3. External wording

**May say:** robots.txt access control is implemented; the fetch layer uniformly
enforces Disallow and Crawl-delay; policy state and per-host decisions are auditable.

**Claims requiring separate approval:** completion of a compliance review and
rights to use the data in any specific deployment or distribution.

**Suggested wording:**
> robots.txt access control is implemented; data-use rights (applicability of the
> crawler exception, full-text retention and republication, competing-database and
> model-training restrictions, and institutional internal use) still need to be
> confirmed item by item for each specific purpose.

---

## 4. How to re-check

```bash
python3 cli.py robots            # refetch and print each host's policy and decision
```

The artifact `runs/robots.json` contains `checked_at`, the User-Agent, per-host
state and the reason for each decision.