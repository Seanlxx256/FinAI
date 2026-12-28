"""GT-free extraction adapter; every accepted field has a document-bound observation."""
from __future__ import annotations
import re
from decimal import Decimal
from .ca_blind_router import route_ca_families
from .ca_profiles import get_profile, extract_profile_fields, find_field_span
from .ca_resolution import _normalize_engine_prediction, ca_semantic_check
from .ca_followup_reextract import extract_ex_dividend_date
from .ca_official_policy import ROLE_PATTERNS


def extract_documents(*, ticker, cutoff, documents, policy=None, model=None):
    policy = policy or {}
    proposals = []
    for document in documents:
        text = document["text"]
        routing = route_ca_families(ticker, cutoff[:10], [dict(document, filed=document["published_at"], sha256=document["text_sha256"])], model=model)
        for action in routing["families"]:
            if action in {"DELISTING", "TRADING_SUSPENSION"}:
                continue
            profile = get_profile(action)
            fields = extract_profile_fields(profile, text, ticker, cutoff[:10])
            quotes = {k: find_field_span(text, v)[0] for k,v in fields.items()}
            # Normalization only proposes values. The common gate does not trust its
            # old default missing/NA classifications or its implicit date aliases.
            issuer = policy.get("issuers", {}).get(ticker, {})
            proposal = _normalize_engine_prediction(profile,ticker,issuer.get("cik"),issuer.get("name"),
                        fields,quotes,set(),[],"rule","pending_validation",[],announcement_date=cutoff[:10])
            if model is not None:
                review=ca_semantic_check(model,ticker,document["document_id"],
                         dict(url=document["url"],publication_date=document["published_at"]),text,profile)
                proposal["semantic_review"]=review
                if review.get("status")=="grounded_proposal" and review.get("kind")=="current":
                    for key,term in (review.get("proposed_terms") or {}).items():
                        if key in proposal["fields"] and proposal["fields"][key] not in (None,"",[],{}) and proposal["fields"][key]!=term["value"]:
                            proposal.setdefault("semantic_conflicts",[]).append(key)
                        else:
                            proposal["fields"][key]=term["value"]
                            proposal.setdefault("quotes",{})[key]=term["quote"]
                elif review.get("kind") in {"historical","other_security","conditional","unclear"}:
                    proposal.setdefault("semantic_conflicts",[]).append("event_context")
            if action in {"SPECIAL_CASH_DIVIDEND", "REGULAR_CASH_DIVIDEND"}:
                explicit_date, quote = extract_ex_dividend_date(text)
                if explicit_date:
                    proposal["fields"]["ex_date"] = explicit_date
                    proposal.setdefault("quotes", {})["ex_date"] = quote
                # Keep distinct amount/record/payment observations. Never copy a
                # cash payable date into a stock-dividend ex-date.
                if "record_date" in fields:
                    proposal["fields"]["record_date"] = fields["record_date"]
                if "payment_date" in fields or "pay_date" in fields:
                    proposal["fields"]["payment_date"] = fields.get("payment_date",fields.get("pay_date"))
                # Record-date clauses can have long intervening share-class text.
                # Bind the whole role clause, not a 60-character date-only snippet.
                from .sources.ca_extract import dates_in
                for role in re.finditer(r"(?:holders?|stockholders?|shareholders?)\s+of\s+record",text,re.I):
                    section=text[role.start():role.start()+300]
                    dates=list(dates_in(section))
                    if dates:
                        _lo,hi,value=dates[0]
                        proposal["fields"]["record_date"]=value
                        proposal.setdefault("quotes",{})["record_date"]=section[:hi+20]
                        break
            evidence = {}
            for field,value in proposal["fields"].items():
                if value in (None,"",[],{}):
                    continue
                quote = proposal.get("quotes", {}).get(field)
                if field == "amount_per_share":
                    for match in re.finditer(r"(?:US\$|\$|USD\s*)([\d,]+(?:\.\d+)?)\s+per\s+(?:common\s+)?share",text,re.I):
                        if Decimal(match.group(1).replace(",","")) == Decimal(str(value)):
                            quote = text[max(0,match.start()-60):match.end()+60]
                            break
                if not quote or quote not in text:
                    quote,_ = find_field_span(text, value)
                if field in ("issuer_identity", "parent_identity"):
                    quote,_ = find_field_span(text, issuer.get("name") or ticker)
                if field == "currency" and value == "USD" and "$" in text and not re.search(r"\bUSD\b",text):
                    quote,_ = find_field_span(text, "$" + str(proposal["fields"].get("amount_per_share", "")))
                    if not quote:
                        quote,_ = find_field_span(text, "$")
                if not quote:
                    continue
                lo = text.find(quote)
                item = dict(document_id=document["document_id"],source_url=document["url"],
                            quote=quote,span=[lo,lo+len(quote)],source_published_at=document["published_at"],
                            text_sha256=document["text_sha256"],status="PRESENT")
                if field == "currency" and value == "USD" and not re.search(r"\bUSD\b",quote):
                    item.update(status="DERIVED",derivation=dict(rule_id="us_symbol_currency_v1",
                                inputs=[document["document_id"]],policy_version=policy.get("version")))
                evidence[field] = item
            proposal["field_evidence"] = evidence
            proposal["component_key"] = "|".join(str(proposal["fields"].get(k) or "") for k in ("record_date","payment_date","event_date"))
            # A narrow, auditable document-level absence rule; missing extraction
            # elsewhere stays UNRESOLVED, not automatically NOT_DISCLOSED.
            proposal["reviewed_absences"] = {}
            if action in {"SPECIAL_CASH_DIVIDEND", "REGULAR_CASH_DIVIDEND"} and not re.search(ROLE_PATTERNS["ex_date"],text,re.I):
                proposal["reviewed_absences"]["ex_date"] = dict(document_id=document["document_id"],
                    method="full_document_no_ex_date_role_expression",scope="this_announcement_only")
            proposals.append(proposal)
    return proposals
