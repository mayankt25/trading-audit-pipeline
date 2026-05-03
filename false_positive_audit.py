"""False-positive audit: verify martingale classification against trade ledger."""

import json
from pathlib import Path

from config import FALSE_POSITIVE_FILE, PATTERNS_FILE, DATA_DIR, CONTROLLED_PATTERNS


def load_data():
    with open(PATTERNS_FILE) as f:
        patterns = json.load(f)
    with open(DATA_DIR / "trades.json") as f:
        all_trades = json.load(f)["trades"]
    return patterns, all_trades


def find_martingale_user(patterns):
    """Find first user classified as martingale."""
    for p in patterns:
        if "martingale" in p.get("patterns", []):
            return p["user_id"], p
    return None, None


def verify_martingale_in_ledger(user_id, all_trades):
    """Check if stake escalation after losses is observed in the trade ledger."""
    user_trades = sorted(
        [t for t in all_trades if t["user_id"] == user_id],
        key=lambda t: t["open_ts"],
    )

    escalation_count = 0
    total_losses = 0
    supporting_sequence = []

    for i, t in enumerate(user_trades[:-1]):
        if t["result"] == "loss":
            total_losses += 1
            next_stake = user_trades[i + 1]["stake_usd"]
            cur_stake = t["stake_usd"]
            # Escalation: next stake > current stake (ideally 2x)
            if next_stake > cur_stake:
                escalation_count += 1
                if len(supporting_sequence) < 10:  # cap sequence length
                    supporting_sequence.append(t["trade_id"])
                    supporting_sequence.append(user_trades[i + 1]["trade_id"])

    if total_losses == 0:
        return False, supporting_sequence, "No losses found in trade ledger."

    ratio = escalation_count / total_losses
    verified = ratio > 0.5

    calc = (
        f"Escalation count: {escalation_count} / Total losses: {total_losses} "
        f"= {ratio:.2f}. Verified={verified} (threshold >0.5)."
    )

    # Deduplicate sequence
    seen = set()
    deduped = []
    for tid in supporting_sequence:
        if tid not in seen:
            deduped.append(tid)
            seen.add(tid)

    return verified, deduped, calc


def main():
    patterns, all_trades = load_data()

    uid, pat = find_martingale_user(patterns)

    if uid is None:
        result = {
            "user_id": None,
            "pattern": "martingale",
            "verified": False,
            "supporting_trade_sequence": [],
            "calculation": "No user classified as martingale.",
        }
        print("No user classified as martingale. Audit skipped.")
    else:
        print(f"Auditing {uid} for martingale pattern...")
        verified, seq, calc = verify_martingale_in_ledger(uid, all_trades)
        result = {
            "user_id": uid,
            "pattern": "martingale",
            "verified": verified,
            "supporting_trade_sequence": seq,
            "calculation": calc,
        }
        print(f"  Verified: {verified}")
        print(f"  Calculation: {calc}")

    FALSE_POSITIVE_FILE.parent.mkdir(exist_ok=True)
    with open(FALSE_POSITIVE_FILE, "w") as f:
        json.dump(result, f, indent=2)
    print(f"Saved audit to {FALSE_POSITIVE_FILE}")


if __name__ == "__main__":
    main()
