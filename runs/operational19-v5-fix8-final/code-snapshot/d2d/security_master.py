"""Pinned US security identities and reviewed public issuer landing pages. Contains no event terms."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'data'/'security_master'

def defaults():
    ids=json.loads((ROOT/'us-identities.json').read_bytes())['symbols']
    homes=json.loads((ROOT/'us-official-origins.json').read_bytes())['origins']
    return ids,homes


def historical_identities():
    """Return historical ticker-to-CIK identity mappings for delisted/acquired/renamed issuers."""
    path = ROOT / 'us-historical-identities.json'
    if not path.is_file():
        return {}
    return json.loads(path.read_bytes()).get('symbols', {})


def merged_ir_origins():
    """Merge upstream audited IR registries with local US official origins.

    Priority (lowest -> highest):
      1. data/watchlists/us-dividend-holdout-20-2026-12-16/auto_registry/ir_merged.json
      2. data/watchlists/jglo-us-46/ir_merged.json
      3. data/security_master/ca-open-origins-20261216.json
      4. data/security_master/us-official-origins.json (built-in verified defaults)
    """
    repo_root = ROOT.parent.parent
    merged = {}
    candidates = [
        repo_root / 'data' / 'watchlists' / 'us-dividend-holdout-20-2026-12-16' / 'auto_registry' / 'ir_merged.json',
        repo_root / 'data' / 'watchlists' / 'jglo-us-46' / 'ir_merged.json',
        ROOT / 'ca-open-origins-20261216.json',
    ]
    for path in candidates:
        if not path.is_file():
            continue
        try:
            raw = json.loads(path.read_bytes())
        except (OSError, ValueError):
            continue
        entries = raw.get('origins', raw) if isinstance(raw, dict) else {}
        if not isinstance(entries, dict):
            continue
        for ticker, info in entries.items():
            if isinstance(info, dict) and info.get('ir_home'):
                merged[str(ticker).upper()] = dict(info)
    _ids, builtin_homes = defaults()
    for ticker, info in builtin_homes.items():
        if isinstance(info, dict):
            key = str(ticker).upper()
            base = dict(merged.get(key) or {})
            base.update(info)
            merged[key] = base
    return merged
