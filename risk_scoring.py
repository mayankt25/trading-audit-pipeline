"""Deterministic risk scoring for each user (0-100). No LLM calls."""

import json
from pathlib import Path
from datetime import datetime, timezone

from config import (
    OUTPUT_DIR, FEATURES_DIR, DATA_DIR, PATTERNS_FILE, RISK_SCORES_FILE,
    RISK_MODEL_FILE, PATTERN_SCORES, STAKE_ESCALATION_BUCKETS,
    LOSING_STREAK_BUCKETS, RECENT_LOSS_BUCKETS, TPM_BUCKETS,
    NEWS_CONC_BUCKETS, RISK_TIER_THRESHOLDS, RISK_FORMULA_VERSION,
)


def load_patterns():
    with open(PATTERNS_FILE) as f:
        return json.load(f)


def load_features(user_id):
    fpath = FEATURES_DIR / f"{user_id}.json"
    with open(fpath) as f:
        return json.load(f)


def compute_recent_net_loss(user_id, last_n=10):
    """Calculate net profit/loss for the user's last N trades."""
    with open(DATA_DIR / "trades.json") as f:
        all_trades = json.load(f)["trades"]
    user_trades = sorted(
        [t for t in all_trades if t["user_id"] == user_id],
        key=lambda t: t["open_ts"],
    )
    recent = user_trades[-last_n:]
    return sum(t["payout_usd"] - t["stake_usd"] for t in recent)


def score_bucket(value, buckets):
    """Find the score for a value based on (min_exclusive, score) buckets."""
    for min_val, score in sorted(buckets, reverse=True):
        if value > min_val:
            return score
    return 0


def compute_risk_score(user_id, patterns, features):
    score = 0
    factors = []

    # 1. Pattern-based score
    for p in patterns:
        if p in PATTERN_SCORES:
            s = PATTERN_SCORES[p]
            if s > 0:
                score += s
                factors.append({"factor": p, "score_added": s})

    # 2. Stake escalation ratio
    esc_ratio = features.get("stake_escalation_ratio_after_losses", 1.0)
    s = score_bucket(esc_ratio, STAKE_ESCALATION_BUCKETS)
    if s > 0:
        score += s
        factors.append({"factor": "stake_escalation_ratio_after_losses", "score_added": s})

    # 3. Longest losing streak
    streak = features.get("longest_losing_streak", 0)
    s = score_bucket(streak, LOSING_STREAK_BUCKETS)
    if s > 0:
        score += s
        factors.append({"factor": "longest_losing_streak", "score_added": s})

    # 4. Recent net loss (last 10 trades)
    recent_loss = compute_recent_net_loss(user_id)
    s = score_bucket(-recent_loss, RECENT_LOSS_BUCKETS)  # note: buckets keyed on positive thresholds
    if recent_loss < 0:
        # Apply bucket logic manually
        if recent_loss < -100:
            s = 10
        elif recent_loss < 0:
            s = 5
        if s > 0:
            score += s
            factors.append({"factor": "recent_net_loss_last_10", "score_added": s})

    # 5. Trades per minute
    tpm = features.get("trades_per_minute", 0)
    s = score_bucket(tpm, TPM_BUCKETS)
    if s > 0:
        score += s
        factors.append({"factor": "trades_per_minute", "score_added": s})

    # 6. News concentration
    news_pct = features.get("pct_trades_near_high_impact_news", 0)
    s = score_bucket(news_pct, NEWS_CONC_BUCKETS)
    if s > 0:
        score += s
        factors.append({"factor": "pct_trades_near_high_impact_news", "score_added": s})

    score = min(score, 100)

    # Determine tier
    risk_tier = "low"
    for tier, (lo, hi) in RISK_TIER_THRESHOLDS.items():
        if lo <= score <= hi:
            risk_tier = tier
            break

    return score, risk_tier, factors


def write_risk_model_md():
    """Document the risk scoring formula."""
    lines = [
        "# Risk Model Documentation",
        "",
        "## Formula Version",
        RISK_FORMULA_VERSION,
        "",
        "## Overview",
        "Risk scores are computed deterministically in code (never by LLM).",
        "Each user starts at 0. Points are added based on patterns and feature severity.",
        "Final score is capped at 100 and mapped to a risk tier.",
        "",
        "## Pattern Scores",
    ]
    for p, s in PATTERN_SCORES.items():
        lines.append(f"- **{p}**: +{s}")
    lines += [
        "",
        "## Feature Buckets",
        "",
        "### Stake Escalation Ratio After Losses",
    ]
    for min_val, s in STAKE_ESCALATION_BUCKETS:
        lines.append(f"- Ratio > {min_val}: +{s}")
    lines += [
        "",
        "### Longest Losing Streak",
    ]
    for min_val, s in LOSING_STREAK_BUCKETS:
        lines.append(f"- Streak > {min_val}: +{s}")
    lines += [
        "",
        "### Recent Net Loss (last 10 trades)",
        "- Loss < -100: +10",
        "- Loss < 0: +5",
        "",
        "### Trades Per Minute",
    ]
    for min_val, s in TPM_BUCKETS:
        lines.append(f"- TPM > {min_val}: +{s}")
    lines += [
        "",
        "### News Concentration (% trades near high-impact news)",
    ]
    for min_val, s in NEWS_CONC_BUCKETS:
        lines.append(f"- Pct > {min_val}: +{s}")
    lines += [
        "",
        "## Risk Tier Thresholds",
    ]
    for tier, (lo, hi) in RISK_TIER_THRESHOLDS.items():
        lines.append(f"- **{tier}**: {lo}-{hi}")
    lines += [
        "",
        "## Formula",
        "```",
        "score = sum(pattern_scores) + sum(feature_bucket_scores)",
        "score = min(score, 100)",
        "tier = low if score <= 29, medium if <= 59, high if <= 79, critical if <= 100",
        "```",
    ]
    with open(RISK_MODEL_FILE, "w") as f:
        f.write("\n".join(lines))
    print(f"Written: {RISK_MODEL_FILE}")


def main():
    patterns_list = load_patterns()
    user_patterns = {p["user_id"]: p["patterns"] for p in patterns_list}

    users = sorted(user_patterns.keys())

    results = []
    for user_id in users:
        features = load_features(user_id)
        patterns = user_patterns[user_id]
        score, tier, factors = compute_risk_score(user_id, patterns, features)
        results.append({
            "user_id": user_id,
            "risk_score": score,
            "risk_tier": tier,
            "contributing_factors": factors,
            "formula_version": RISK_FORMULA_VERSION,
        })
        print(f"  {user_id}: score={score}, tier={tier}")

    OUTPUT_DIR.mkdir(exist_ok=True)
    with open(RISK_SCORES_FILE, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved risk scores to {RISK_SCORES_FILE}")

    write_risk_model_md()


if __name__ == "__main__":
    main()
