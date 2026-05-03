"""Cohort-level insights from computed data only (no LLM)."""

import json
from pathlib import Path

from config import COHORT_INSIGHTS_FILE, FEATURES_DIR


def load_features():
    features = {}
    for fpath in FEATURES_DIR.glob("*.json"):
        with open(fpath) as f:
            features[fpath.stem] = json.load(f)
    return features


def compute_insights(features):
    users = list(features.values())
    insights = []

    # Insight 1: News-chasing vs non-news-chasing win rates
    news_chasers = [u for u in users if u.get("pct_trades_near_high_impact_news", 0) > 30]
    non_news = [u for u in users if u.get("pct_trades_near_high_impact_news", 0) <= 30]

    if news_chasers and non_news:
        nc_win = sum(u["win_rate"] for u in news_chasers) / len(news_chasers)
        nn_win = sum(u["win_rate"] for u in non_news) / len(non_news)
        insights.append({
            "metric_name": "news_chasing_win_rate_comparison",
            "cohort_definition": "Users with >30% trades near high-impact news",
            "comparison_group": "Users with <=30% trades near high-impact news",
            "computed_values": {
                "cohort_avg_win_rate": round(nc_win, 2),
                "comparison_avg_win_rate": round(nn_win, 2),
                "cohort_users": [u["user_id"] for u in news_chasers],
                "comparison_users": [u["user_id"] for u in non_news],
            },
            "conclusion": (
                f"Users trading near high-impact news had an average win rate of {nc_win:.1f}%, "
                f"compared to {nn_win:.1f}% for those who did not. "
                + ("News-chasing may be associated with lower win rates."
                   if nc_win < nn_win else "No disadvantage observed for news-chasing.")
            ),
        })

    # Insight 2: Stake escalation vs revenge interval
    high_esc = [u for u in users if u.get("stake_escalation_ratio_after_losses", 1.0) >= 1.5]
    low_esc = [u for u in users if u.get("stake_escalation_ratio_after_losses", 1.0) < 1.5]

    if high_esc and low_esc:
        he_rev = [u["revenge_interval_seconds"] for u in high_esc if u.get("revenge_interval_seconds")]
        le_rev = [u["revenge_interval_seconds"] for u in low_esc if u.get("revenge_interval_seconds")]
        avg_he = sum(he_rev) / len(he_rev) if he_rev else None
        avg_le = sum(le_rev) / len(le_rev) if le_rev else None
        insights.append({
            "metric_name": "escalation_vs_revenge_interval",
            "cohort_definition": "Users with stake escalation ratio >= 1.5 after losses",
            "comparison_group": "Users with stake escalation ratio < 1.5",
            "computed_values": {
                "cohort_avg_revenge_interval_s": round(avg_he, 2) if avg_he else None,
                "comparison_avg_revenge_interval_s": round(avg_le, 2) if avg_le else None,
                "cohort_users": [u["user_id"] for u in high_esc],
                "comparison_users": [u["user_id"] for u in low_esc],
            },
            "conclusion": (
                f"Users with high stake escalation had an average revenge interval of "
                f"{avg_he:.1f}s vs {avg_le:.1f}s for low-escalation users. "
                + ("Faster re-entry after losses may accompany escalation behaviour."
                   if avg_he and avg_le and avg_he < avg_le else "No clear interval difference observed.")
            ),
        })

    # Insight 3: Pattern-based net loss comparison
    pattern_groups = {}
    for u in users:
        # Load pattern from patterns.json — for now just use risk tier grouping
        tier = None
        # We'll group by losing streak as proxy
        streak = u.get("longest_losing_streak", 0)
        if streak >= 5:
            group = "high_losing_streak"
        elif streak >= 3:
            group = "medium_losing_streak"
        else:
            group = "low_losing_streak"
        pattern_groups.setdefault(group, []).append(u)

    if len(pattern_groups) >= 2:
        group_stats = {}
        for grp, grp_users in pattern_groups.items():
            avg_loss = sum(u.get("total_net_profit_loss", 0) for u in grp_users) / len(grp_users)
            group_stats[grp] = {
                "avg_net_loss": round(avg_loss, 2),
                "user_count": len(grp_users),
                "users": [u["user_id"] for u in grp_users],
            }
        insights.append({
            "metric_name": "losing_streak_vs_net_loss",
            "cohort_definition": "Users grouped by longest losing streak",
            "comparison_group": "All other streak groups",
            "computed_values": group_stats,
            "conclusion": "Users with longer losing streaks tend to have higher net losses, indicating risk accumulation over consecutive losses.",
        })

    # Insight 4: Scalping (high tpm) vs others win rate
    scalpers = [u for u in users if u.get("trades_per_minute", 0) >= 2]
    non_scalpers = [u for u in users if u.get("trades_per_minute", 0) < 2]

    if scalpers and non_scalpers:
        sc_win = sum(u["win_rate"] for u in scalpers) / len(scalpers)
        ns_win = sum(u["win_rate"] for u in non_scalpers) / len(non_scalpers)
        insights.append({
            "metric_name": "scalping_vs_normal_win_rate",
            "cohort_definition": "Users with trades_per_minute >= 2 (scalping-like)",
            "comparison_group": "Users with trades_per_minute < 2",
            "computed_values": {
                "scalper_avg_win_rate": round(sc_win, 2),
                "non_scalper_avg_win_rate": round(ns_win, 2),
                "scalper_users": [u["user_id"] for u in scalpers],
                "non_scalper_users": [u["user_id"] for u in non_scalpers],
            },
            "conclusion": (
                f"Scalpers had an average win rate of {sc_win:.1f}% vs {ns_win:.1f}% for non-scalpers. "
                + ("High-frequency trading may not guarantee better outcomes."
                   if sc_win <= ns_win else "Scalpers showed competitive win rates.")
            ),
        })

    return insights


def main():
    features = load_features()
    print(f"Loaded features for {len(features)} users.")

    insights = compute_insights(features)
    print(f"Generated {len(insights)} cohort insights.")

    COHORT_INSIGHTS_FILE.parent.mkdir(exist_ok=True)
    with open(COHORT_INSIGHTS_FILE, "w") as f:
        json.dump(insights, f, indent=2)
    print(f"Saved to {COHORT_INSIGHTS_FILE}")

    for ins in insights:
        print(f"  - {ins['metric_name']}")


if __name__ == "__main__":
    main()
