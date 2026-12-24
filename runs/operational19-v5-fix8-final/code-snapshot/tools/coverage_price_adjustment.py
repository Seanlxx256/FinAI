import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
refs = json.loads((root / "data/ca-all-groundtruth-20261215.json").read_text(encoding="utf-8"))["references"]

fields = {
    "REGULAR_CASH_DIVIDEND": ["amount_per_share", "record_date", "payment_date", "ex_date", "currency", "share_class"],
    "SPECIAL_CASH_DIVIDEND": ["amount_per_share", "record_date", "payment_date", "ex_date", "final_amount_per_share", "currency", "share_class"],
    "RETURN_OF_CAPITAL": ["amount_per_share", "record_date", "distribution_date", "distribution_nature", "tax_year"],
    "STOCK_OR_BONUS_DIVIDEND": ["ratio", "ratio_basis", "security_issued", "record_date", "distribution_date"],
    "STOCK_SPLIT_REVERSE": ["split_ratio", "effective_date", "market_effective_date", "record_date", "direction", "share_class"],
    "MERGER_AND_ACQUISITION": ["cash_per_share", "exchange_ratio", "completion_date", "consideration_type", "acquirer", "target", "currency"],
    "DEMERGER_OR_SPIN_OFF": ["distribution_ratio", "distribution_ratio_basis", "distribution_date", "record_date", "parent", "subsidiary"],
    "DELISTING": ["last_trading_date", "effective_date"],
    "TRADING_SUSPENSION": ["suspension_start", "suspension_end"],
    "BUYBACK_OR_TENDER": ["event_stage", "authorization_amount", "price_range", "expiration_date", "program_term",
                          "actual_shares_repurchased", "actual_cash_spent"],
    "RIGHTS_ISSUE": ["subscription_ratio", "subscription_price", "record_date", "subscription_period", "transferable"],
}
for action, names in fields.items():
    subset = [r for r in refs if r["action_type"] == action]
    print(action, len(subset))
    for name in names:
        present = sum((r.get("required_fields") or {}).get(name) not in (None, "", [], {}) for r in subset)
        print(f"  {name}: {present}/{len(subset)}")
