"""Two routing policies over the same adapters, so the only difference is policy.

v0-naive (baseline)
    issuer homepage crawl -> broad SEC scan of the newest filings, primary
    documents only -> Nasdaq alert lookup. No form filter, no date window,
    no early stopping, no memory between events.

v1-playbook (candidate)
    playbook-aware source ordering -> SEC batch path (form filter + date window
    + filing index + EX-99 exhibits) -> issuer replay/explore only if still
    needed. Stops as soon as the required fields are evidenced. Skips known dead
    ends. Writes back what worked so the next event for the same issuer is cheaper.

Both policies call verify() with identical rules; the candidate is never allowed
to relax the evidence standard.
"""

import time
from datetime import date
from decimal import Decimal
from pathlib import Path

from .contract import REQUIRED_FIELDS
from .extract import extract_from_document
from .model import (Outcome, Reason, Security, SourceDocument, SourceType,
                    VerificationResult)
from .net import Fetcher, Recorder, now_iso
from .playbook import PlaybookStore
from .sources.issuer import IssuerAdapter
from .sources.sec import SecAdapter
from .verify import verify, _same_event

BASELINE = "v0-naive"
CANDIDATE = "v1-playbook"

NASDAQ_ALERT = "https://api.nasdaq.com/api/quote/{ticker}/dividends?assetclass=stocks"


def _covered(extractions, claim_fields: dict | None = None) -> bool:
    """Evidence sufficiency: are all required fields evidenced FOR THIS EVENT?

    With `claim_fields`, only documents that pass date anchoring contribute.
    Without it, fields are pooled across documents regardless of which event
    they describe -- and that is how Johnson & Johnson failed: its 10-Q supplied
    a complete-looking set of fields for the AUGUST payment, the search stopped
    early, and verification then rejected the document as the wrong event. The
    case died with a full field set and no usable evidence.

    Amount-only channels (footnote / structured fact) never count toward
    sufficiency: they carry no dates and cannot identify an event.
    """
    from .verify import _same_event, _CORROB_ONLY_EXTRACTORS
    have = set()
    for _doc, exs in extractions:
        if claim_fields is not None:
            if exs and all(e.extractor in _CORROB_ONLY_EXTRACTORS for e in exs):
                continue
            found = {e.field_name: e.value for e in exs}
            if not _same_event(claim_fields, found)[0]:
                continue
        for e in exs:
            have.add(e.field_name)
    need = {"distribution_amount", "currency", "record_date", "pay_date"}
    if not need.issubset(have):
        return False
    # ex_date is satisfied by a quotation or by derivation from record_date
    return "ex_date" in have or "record_date" in have


class Router:
    # Ablation switches. Default = every mechanism on. Turning one off must not
    # touch the other route, so attribution stays with the candidate policy.
    DEFAULT_FLAGS = {"playbook": True, "date_aware": True, "event_aware": True,
                     "xbrl": True, "exhibits": True, "periodic_footnote": True,
                     "embedded": True, "window_retry": True}
    # P1 capabilities are a separate switch set. They are NOT ablations of the
    # frozen candidate: they start OFF so R0 reproduces exactly, and R1 turns
    # them on. Keeping them out of DEFAULT_FLAGS preserves the invariant that
    # every frozen mechanism is on by default.
    P1_FLAGS = {"content_parse": True, "pdf_candidates": True, "memory_ttl": True}

    def __init__(self, fetcher: Fetcher, playbooks: PlaybookStore,
                 registry: dict[str, dict]):
        self.f = fetcher
        self.pb = playbooks
        self.registry = registry
        self.flags = dict(self.DEFAULT_FLAGS)
        self.flags.update({k: False for k in self.P1_FLAGS})
        self.sec = SecAdapter(fetcher)
        self.issuer = IssuerAdapter(fetcher, registry)
        self.content_observations: list[dict] = []
        self.operational_journal = None

    def enable_p1(self) -> None:
        """Turn on the P1 acquisition/parse layer for this router instance."""
        self.flags.update(self.P1_FLAGS)
        self.f.content_parse = True

    # ---------------- shared identity step ----------------
    def _resolve(self, ticker: str) -> Security:
        row, _ = self.sec.resolve(ticker)
        if row:
            return Security(ticker=ticker.upper(), cik=str(row["cik_str"]).zfill(10),
                            name=row.get("title"), resolved=True,
                            resolution_note="ticker->CIK via SEC company_tickers.json")
        reg = self.registry.get(ticker.upper())
        if reg:
            return Security(ticker=ticker.upper(), name=reg.get("name"), resolved=False,
                            resolution_note="not in SEC mapping; registry name only")
        return Security(ticker=ticker.upper(), resolved=False,
                        resolution_note="unresolved")

    # ---------------- public entry ----------------
    def run(self, claim, route_version: str, learn: bool = True, *, captured=(), retired=()) -> VerificationResult:
        """learn=False runs the policy without writing playbooks. Used when
        warming the snapshot cache, so that held-out issuers stay unseen."""
        rec = Recorder(route_version)
        self.f.recorder = rec
        t0 = time.monotonic()
        started = now_iso()

        security = self._resolve(claim.ticker)
        docs: list[SourceDocument] = []
        extractions: list[tuple[SourceDocument, list]] = []
        pb_used = None
        pb_written = False
        dead_paths: list[str] = []
        issuer_unproductive = False
        gaps: list[str] = []

        if route_version == BASELINE:
            self._run_baseline(claim, security, docs, extractions, rec)
        else:
            pb_used, pb_written, dead_paths, gaps, issuer_unproductive = self._run_candidate(
                claim, security, docs, extractions, rec)

        # Constructed second source: injected identically for both routes, so
        # this exercises adjudication only and cannot flatter either policy.
        spec = getattr(claim, "synthetic", None) or {}
        if spec.get("kind") and extractions:
            from .sources.synthetic import build_synthetic
            # The base must be the document that actually carries the field being
            # perturbed, not merely the first document that yielded anything.
            want = ("pay_date" if spec["kind"] == "pay_plus7"
                    else "distribution_amount")
            base = next((d for d, ex in extractions
                         if any(x.field_name == want for x in ex)), extractions[0][0])
            syn = build_synthetic(base, spec["kind"], claim.case_id)
            replace_base = spec["kind"].startswith("shape_")
            if syn is not None and replace_base:
                # One source, genuinely describing an elective distribution --
                # not two sources disagreeing. Swap the copy in for the base.
                docs[:] = [syn if d.doc_id == base.doc_id else d for d in docs]
                extractions[:] = [(syn, extract_from_document(syn, claim.fields))
                                  if d.doc_id == base.doc_id else (d, ex)
                                  for d, ex in extractions]
                rec.add("synthetic_shape_variant", syn.source_type.value, syn.url,
                        Outcome.OK, 0,
                        detail=f"event-shape clause injected into a COPY of the "
                               f"declaration; original snapshot untouched")
            if syn is None:
                rec.add("synthetic_second_source", base.source_type.value, base.url,
                        Outcome.SKIPPED_DEAD_END, 0,
                        detail=f"perturbation {spec['kind']} not constructible from "
                               f"this document; case cannot exercise adjudication")
            if syn is not None and not replace_base:
                sex = extract_from_document(syn, claim.fields)
                docs.append(syn)
                if sex:
                    extractions.append((syn, sex))
                rec.add("synthetic_second_source", syn.source_type.value, syn.url,
                        Outcome.OK, 0,
                        detail=f"constructed perturbation {spec['kind']}; "
                               f"original snapshot untouched")

        known = {(doc.url,doc.sha256) for doc in docs if doc.ok}
        for doc in captured:
            if (doc.url,doc.sha256) not in known:
                docs.append(doc)
                extractions.append((doc,extract_from_document(doc,claim.fields)))
                known.add((doc.url,doc.sha256))
                rec.add("monitor_snapshot",doc.source_type.value,doc.url,Outcome.CACHED,0,
                        detail=f"pinned monitor capture {doc.sha256}",from_cache=True)
        if retired:
            for doc in docs:
                if doc.sha256 in retired:
                    rec.add("superseded_source",doc.source_type.value,doc.url,Outcome.NO_FIELD_EVIDENCE,0,
                            detail=f"retired snapshot {doc.sha256}",from_cache=True)
            docs = [doc for doc in docs if doc.sha256 not in retired]
            extractions = [(doc,fields) for doc,fields in extractions if doc.sha256 not in retired]
        outcome = verify(claim, security, docs, extractions)

        if learn and route_version == CANDIDATE and outcome["status"].value in ("VERIFIED", "INDICATIVE"):
            src = self._winning_source(extractions)
            if src:
                self.pb.record_success(
                    claim.ticker, issuer_name=security.name or "",
                    cik=int(security.cik) if security.cik else None,
                    ir_home=self.issuer.home(claim.ticker), source=src,
                    attempts=len(rec.attempts), url=self._winning_url(extractions),
                    forms=["8-K", "8-K/A", "10-Q", "10-K"],
                    dead_paths=dead_paths, extraction_gaps=gaps,
                    issuer_unproductive=issuer_unproductive,
                    observations=self.content_observations or None)
                pb_written = True
        elif learn and route_version == CANDIDATE:
            issuer_obs = None
            if self.flags["memory_ttl"] and issuer_unproductive:
                from .memory import observe
                types = [o.get("failure_type") for o in self.content_observations]
                issuer_obs = observe(self.issuer.home(claim.ticker),
                                     types[0] if types else "no_distribution_content",
                                     "no issuer document produced evidence this run").to_dict()
            self.pb.record_failure(claim.ticker, dead_paths=dead_paths,
                                   extraction_gaps=gaps,
                                   issuer_unproductive=issuer_unproductive,
                                   observations=self.content_observations or None,
                                   issuer_observation=issuer_obs)

        elapsed = int((time.monotonic() - t0) * 1000)
        return VerificationResult(
            case_id=claim.case_id, route_version=route_version,
            status=outcome["status"], reason_codes=outcome["reasons"],
            security=security, fields=outcome["fields"], evidence=outcome["evidence"],
            documents=docs, attempts=rec.attempts, elapsed_ms=elapsed,
            started_at=started, finished_at=now_iso(),
            playbook_used=pb_used, playbook_written=pb_written,
            diagnostics=outcome.get("diagnostics") or {},
            downstream_impact=(outcome.get("diagnostics") or {}).get(
                "downstream_impact_at_price_100"),
            claim_provenance=dict(getattr(claim, "provenance", None) or {}),
            corroboration=outcome.get("corroboration") or {},
            case_corroboration_level=outcome.get("case_corroboration_level", ""))

    # ---------------- baseline ----------------
    def _run_baseline(self, claim, security, docs, extractions, rec):
        # 1. issuer homepage crawl, no memory
        d, ex, info = self.issuer.explore(claim.ticker, security.name, top_k=3, anchor=claim.fields)
        docs.extend(d)
        if ex:
            src = next((x for x in d if x.ok and extract_from_document(x, claim.fields)), None)
            if src:
                extractions.append((src, ex))

        # 2. broad SEC scan, primary documents only
        if security.cik:
            sub, sdoc = self.sec.submissions(int(security.cik))
            docs.append(sdoc)
            if sub:
                filings = self.sec._recent(sub)
                for f in self.sec.candidates_naive(filings, limit=10):
                    for doc in self.sec.filing_documents(int(security.cik), f,
                                                         exhibits=False, max_docs=1):
                        docs.append(doc)
                        if doc.ok:
                            ex = extract_from_document(doc, claim.fields)
                            if ex:
                                extractions.append((doc, ex))
        # 3. known-unproductive Nasdaq alert lookup, still attempted
        self.f.fetch(NASDAQ_ALERT.format(ticker=claim.ticker.lower()),
                     source_type=SourceType.EXCHANGE, step="nasdaq_alert_lookup",
                     timeout=8.0)

    # ---------------- candidate ----------------
    def _run_candidate(self, claim, security, docs, extractions, rec):
        F = self.flags
        hint = None
        if self.operational_journal is not None:
            from .publication import route_hint
            pb = None
            if F["playbook"] and security.resolved:
                hint = route_hint(self.operational_journal, claim.ticker, security.cik, as_of=claim.as_of_date)
        else:
            pb = self.pb.load(claim.ticker) if F["playbook"] else None
        pb_used = pb.ticker if pb else None
        if hint:
            pb_used = f"publication:{hint['claim_key']}:{hint['revision']}"
            rec.add("official_source_preference", hint["source"], "", Outcome.MEMORY_CHECK, 0,
                    detail=f"{pb_used} snapshot={hint['doc_sha256']}", from_cache=True)
        dead: list[str] = []
        gaps: list[str] = []
        issuer_unproductive = bool(pb.issuer_unproductive) if pb else False
        if F["memory_ttl"] and pb is not None:
            from .memory import issuer_suppressed
            issuer_unproductive, why = issuer_suppressed(pb.issuer_memory)
            rec.add("issuer_memory_check", SourceType.ISSUER.value, "",
                    Outcome.MEMORY_CHECK, 0,
                    detail=f"{pb.ir_home or 'issuer'}: {why}")
        self.content_observations = []
        ex_date = claim.fields.get("ex_date")
        cf = claim.fields if F["event_aware"] else None

        # Known dead end: never spend a request on it.
        rec.add("nasdaq_alert_lookup", SourceType.EXCHANGE.value,
                NASDAQ_ALERT.format(ticker=claim.ticker.lower()),
                Outcome.SKIPPED_DEAD_END, 0,
                detail="playbook/route policy: alert id lookup historically unproductive")

        order = ["REGULATOR", "ISSUER"]
        if (pb and pb.preferred_source == SourceType.ISSUER.value) or (hint and hint["source"]=="ISSUER"):
            order = ["ISSUER", "REGULATOR"]
        if issuer_unproductive:
            order = [s for s in order if s != "ISSUER"]

        for src in order:
            if _covered(extractions, cf):
                rec.add(f"{src.lower()}_stage", src, "", Outcome.SKIPPED_SUFFICIENT, 0,
                        detail="all required fields already evidenced; early stop")
                continue

            if src == "REGULATOR" and security.cik:
                sub, sdoc = self.sec.submissions(int(security.cik))
                docs.append(sdoc)
                if not sub:
                    continue
                filings = self.sec._recent(sub)
                cands = (self.sec.candidates_batch(filings, ex_date, limit=4)
                         if F["exhibits"] else
                         self.sec.candidates_naive(filings, limit=4))
                tried: set[str] = set()

                def consume(f: dict, max_docs: int = 2) -> bool:
                    tried.add(f.get("accessionNumber", ""))
                    for doc in self.sec.filing_documents(int(security.cik), f,
                                                         exhibits=F["exhibits"],
                                                         max_docs=max_docs):
                        docs.append(doc)
                        if not doc.ok:
                            continue
                        ex = extract_from_document(doc, claim.fields, embedded=F["embedded"])
                        if ex:
                            extractions.append((doc, ex))
                        if _covered(extractions, cf):
                            return True
                    return _covered(extractions, cf)

                done = False
                for f in cands:
                    if consume(f):
                        done = True
                        break

                # ---- Graded window widening ---------------------------------
                # The window is anchored on the VENDOR's ex-date, which is the
                # very field under test. Measured on Apple: a vendor ex-date 20
                # days early still surfaced the declaration and reported a value
                # conflict; 21 days early dropped it out of the window entirely
                # and the case was reported as NO_EVIDENCE_FOUND. A date error
                # was being laundered into "no evidence exists".
                #
                # The binding edge is the +10 trailing margin, not the 75-day
                # lead: the declaration sits ~10 days before the ex-date. So the
                # retry widens the trailing edge much harder than the lead, and
                # only fires when the first pass came up short. Budget: 3 extra
                # filings, one retry, never repeated.
                # Trigger discipline, added after the first version REGRESSED the
                # retrieval metric: firing on every uncovered case pushed the
                # candidate above the naive baseline (1305 vs 1229 attempts on
                # the same 82 cases), which breaks the assignment's "fewer
                # attempts" requirement.
                #
                # A window problem means NOTHING matched the event. If a document
                # did match and a field is still missing, that is an extraction
                # gap, and a wider window cannot fix it. So the retry fires only
                # when no document matched, and it buys at most 2 further filings
                # at one document each.
                matched_any = any(
                    _same_event(cf, {e.field_name: e.value for e in exs})[0]
                    for _d, exs in extractions) if cf else False
                if F["window_retry"] and F["exhibits"] and not done and not matched_any:
                    wide = self.sec.candidates_batch(filings, ex_date,
                                                     before=180, after=60, limit=10)
                    extra = [f for f in wide
                             if f.get("accessionNumber", "") not in tried]
                    # A declaration is a release, not a periodic report. Ordering
                    # the retry newest-first spent three requests on a 10-Q that
                    # only carries dates before reaching the 8-K that carries the
                    # amount. Release forms first, then newest within each group
                    # (Python's sort is stable, so two passes give exactly that).
                    extra.sort(key=lambda f: f.get("filingDate", ""), reverse=True)
                    extra.sort(key=lambda f: 0 if str(f.get("form", "")).startswith("8-K")
                               else 1)
                    if ex_date is not None:
                        # Nearest the claimed ex-date first. Newest-first walks
                        # backwards from the far edge of the widened window and
                        # spends its single slot on an unrelated later filing.
                        def _lag(f):
                            try:
                                return abs((date.fromisoformat(f["filingDate"])
                                            - ex_date).days)
                            except (ValueError, TypeError, KeyError):
                                return 10 ** 6
                        extra.sort(key=_lag)
                    extra = extra[:1]
                    if extra:
                        rec.add("sec_window_widened", src, "", Outcome.OK, len(extra),
                                detail="no document matched this event in the first "
                                       "window; retry -180/+60 days, 1 further "
                                       "filing, release forms first")
                        for f in extra:
                            if consume(f, max_docs=1):
                                break
                    else:
                        rec.add("sec_window_widened", src, "", Outcome.SKIPPED_DEAD_END, 0,
                                detail="no further filings even in the widened window")
                elif F["window_retry"] and F["exhibits"] and not done and matched_any:
                    rec.add("sec_window_widened", src, "", Outcome.SKIPPED_SUFFICIENT, 0,
                            detail="event already matched; gap is extraction, not window")

            elif src == "ISSUER":
                if pb and pb.preferred_source == SourceType.ISSUER.value:
                    d, ex, info = self.issuer.replay(claim.ticker, security.name, pb, anchor=claim.fields)
                else:
                    known_dead = set(pb.dead_paths) if pb else None
                    if F["memory_ttl"] and pb is not None:
                        from .memory import dead_path_active
                        known_dead = {u for u in (known_dead or set())
                                      if dead_path_active(u, pb.path_memory)}
                        # A legacy list with no matching observation is not a
                        # licence to skip forever; only active entries survive.
                        known_dead |= {r["url"] for r in pb.path_memory
                                       if dead_path_active(r["url"], pb.path_memory)}
                    d, ex, info = self.issuer.explore(
                        claim.ticker, security.name, top_k=2,
                        known_dead=known_dead,
                        anchor=claim.fields,
                        productive=list(pb.productive_paths) if pb else None,
                        date_aware=F["date_aware"],
                        allow_pdf=F["pdf_candidates"],
                        memory_aware=F["memory_ttl"])
                docs.extend(d)
                dead.extend(info.get("dead_paths", []))
                gaps.extend(info.get("extraction_gaps", []))
                self.content_observations.extend(info.get("observations", []))
                if ex:
                    src_doc = next((x for x in d if x.ok and extract_from_document(x, claim.fields, embedded=F["embedded"])), None)
                    if src_doc:
                        extractions.append((src_doc, ex))
                elif d and not ex and not info.get("extraction_gaps"):
                    # Only a genuine content absence justifies skipping the whole
                    # issuer site next time. An extractor gap does not.
                    if F["memory_ttl"]:
                        from .memory import may_suppress
                        types = [o.get("failure_type") for o in info.get("observations", [])]
                        issuer_unproductive = bool(types) and all(may_suppress(t) for t in types)
                    else:
                        issuer_unproductive = True

        # ---- Bounded corroboration probe ------------------------------------
        # Fields being covered is not the same as being cross-checked. When the
        # winner is a release (8-K / EX-99.1), spend ONE extra request on a
        # periodic report: it is filed and SOX-certified, and it is a genuinely
        # different document, not another copy of the same press release.
        # Amount only -- a footnote states a period figure, never dates.
        if security.cik:
            if _covered(extractions, cf):
                winner_form = ""
                for d, ex in extractions:
                    if any(x.field_name == "distribution_amount" for x in ex):
                        winner_form = (d.form or "").upper()
                        break
                if winner_form and not winner_form.startswith(("10-Q", "10-K")):
                    if F["periodic_footnote"]:
                        self._periodic_probe(claim, security, docs, extractions, rec)
                if F["xbrl"]:
                    self._xbrl_probe(claim, security, docs, extractions, rec)
            else:
                # FALLBACK. The page-reading path produced nothing usable --
                # JS-rendered site, dead link, or phrasing we cannot parse.
                # Structured facts need no DOM, so they are the next rung, not
                # an optional extra. Running this only on success (as the first
                # version did) meant the fallback never fired when it was needed.
                if F["xbrl"]:
                    self._xbrl_probe(claim, security, docs, extractions, rec)

        return pb_used, False, dead, gaps, issuer_unproductive

    def _periodic_probe(self, claim, security, docs, extractions, rec) -> None:
        """At most one periodic report, amount-only, never overrides the winner."""
        from .extract import extract_periodic_amount
        sub, sdoc = self.sec.submissions(int(security.cik))
        if not sub:
            return
        filings = self.sec._recent(sub)
        cands = self.sec.candidates_batch(filings, claim.fields.get("ex_date"),
                                          forms=("10-Q", "10-K"), limit=1)
        if not cands:
            rec.add("corroboration_probe", SourceType.REGULATOR.value, "",
                    Outcome.SKIPPED_DEAD_END, 0,
                    detail="no periodic report inside the date window")
            return
        for doc in self.sec.filing_documents(int(security.cik), cands[0],
                                             exhibits=False, max_docs=1):
            if not doc.ok:
                continue
            ex = extract_periodic_amount(
                doc.text or "",
                anchor=claim.fields.get("record_date") or claim.fields.get("pay_date"))
            rec.add("corroboration_probe", SourceType.REGULATOR.value, doc.url,
                    Outcome.OK if ex else Outcome.NO_FIELD_EVIDENCE, 0,
                    detail=("periodic report supplies amount-only corroboration; "
                            "cannot anchor identity or supply dates")
                           if ex else "periodic report carries no per-share figure")
            if ex:
                docs.append(doc)
                extractions.append((doc, ex))
            return

    def _xbrl_probe(self, claim, security, docs, extractions, rec) -> None:
        """Structured SEC facts: one request, no HTML, explicit currency.

        Doubles as the retrieval fallback when pages cannot be read at all.
        Only a fact whose PERIOD contains this event becomes evidence. A fact
        that merely reports the standing rate is recorded as a diagnostic and
        never enters adjudication -- rates change between periods.
        """
        from .extract import RawExtraction
        from .sources.xbrl import XbrlAdapter
        if not security.cik:
            return
        facts, fdocs = XbrlAdapter(self.f).facts(int(security.cik))
        docs.extend(d for d in fdocs if d.ok)
        anchor = claim.fields.get("record_date") or claim.fields.get("pay_date")
        hit = XbrlAdapter.select(facts, claim.fields, claim.as_of_date)
        if not hit:
            rate = XbrlAdapter.rate_only(facts, claim.as_of_date)
            rec.add("xbrl_probe", SourceType.REGULATOR.value,
                    fdocs[0].url if fdocs else "",
                    Outcome.NO_FIELD_EVIDENCE if facts else Outcome.SKIPPED_DEAD_END,
                    0, detail=(f"no fact period contains {anchor}; latest standing "
                               f"rate {rate['val']} for period ending {rate['end']} "
                               "is not confirmation of this declaration")
                              if rate else "no per-share dividend facts for this CIK")
            return
        doc = next((d for d in fdocs if d.ok), None)
        if doc is None:
            return
        doc.form = hit.get("form", "")
        doc.accession = hit.get("accn", "")
        doc.published_at = hit.get("filed")
        quote = (f"{hit['concept']} = {hit['val']} {hit['unit']} for the period "
                 f"{hit['start']} to {hit['end']}, reported on form "
                 f"{hit.get('form')} filed {hit.get('filed')} "
                 f"(accession {hit.get('accn')})")
        ex = [RawExtraction("distribution_amount", Decimal(str(hit["val"])),
                            str(hit["val"]), quote, (0, len(quote)),
                            "amount_xbrl_fact_v1", "EXACT"),
              RawExtraction("currency", hit["currency"], hit["unit"], quote,
                            (0, len(quote)), "currency_xbrl_unit_v1", "EXACT")]
        docs.append(doc)
        extractions.append((doc, ex))
        rec.add("xbrl_probe", SourceType.REGULATOR.value, doc.url, Outcome.OK, 0,
                detail=f"period {hit['start']}..{hit['end']} contains the event; "
                       "explicit unit gives currency without inference")

    # ---------------- helpers ----------------
    @staticmethod
    def _winning_source(extractions) -> str:
        for doc, ex in extractions:
            if ex:
                return doc.source_type.value
        return ""

    @staticmethod
    def _winning_url(extractions) -> str:
        for doc, ex in extractions:
            if ex:
                return doc.url
        return ""
