"""Source tiers for corporate-action evidence.

The research goal is the MOST OFFICIAL data, so a candidate is only admissible
when it comes from a primary source:

    tier 1  sec.gov, or the issuer's own official host (IR site / newsroom)
    tier 2  a press-release distribution wire (Nasdaq, BusinessWire, ...)
    tier 3  an aggregator or an analysis article

Tier 1 is the target. Tier 2/3 are recorded only so a reviewer can see what was
rejected and why; they are never used to answer.
"""

from urllib.parse import urlsplit

PRESS_WIRES = {"nasdaq.com", "businesswire.com", "prnewswire.com", "globenewswire.com",
               "accesswire.com", "newsfilecorp.com", "stocktitan.net"}
AGGREGATORS = {"yahoo.com", "finance.yahoo.com", "reuters.com", "bloomberg.com",
               "marketwatch.com", "wsj.com", "cnbc.com", "seekingalpha.com",
               "investopedia.com", "fool.com", "benzinga.com", "zacks.com",
               "stockanalysis.com", "macrotrends.net", "dividend.com",
               "dividendinvestor.com", "simplywall.st", "wisesheets.io"}


def _host(url: str) -> str:
    try:
        return (urlsplit(url).netloc or "").lower()
    except ValueError:
        return ""


def _matches(host: str, domains: set[str]) -> bool:
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def source_tier(url: str, issuer_hosts: set[str] | None = None) -> int:
    """1 = primary, 2 = press wire, 3 = aggregator/article."""
    host = _host(url)
    if not host:
        return 3
    if host == "sec.gov" or host.endswith(".sec.gov"):
        return 1
    if issuer_hosts and _matches(host, {h.lower() for h in issuer_hosts if h}):
        return 1
    if _matches(host, PRESS_WIRES):
        return 2
    if _matches(host, AGGREGATORS):
        return 3
    # An unknown host is not automatically primary; it is unclassified and is
    # treated as non-primary until an issuer host list confirms it.
    return 3


def is_primary(url: str, issuer_hosts: set[str] | None = None) -> bool:
    return source_tier(url, issuer_hosts) == 1
