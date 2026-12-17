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
