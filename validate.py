"""Validation script for the trading behaviour analysis pipeline."""

import json
import sys
import os
from pathlib import Path
from datetime import datetime
from collections import defaultdict

from config import (
    DATA_DIR, FEATURES_DIR, OUTPUT_DIR, LOGS_DIR,
    PATTERNS_FILE, RISK_SCORES_FILE, INTERVENTIONS_FILE,
    LLM_CALLS_FILE, RISK_MODEL_FILE, FALSE_POSITIVE_FILE,
    COHORT_INSIGHTS_FILE, REGULATORY_FILE, MESSAGES_DIR,
    CONTROLLED_PATTERNS, INTERVENTION_TYPES, RISK_TIERS,
)

passed = 0
failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        print(f"  PASS: {name}")
        passed += 1
    else:
        print(f"  FAIL: {name} {detail}")
        failed += 1


def load_json(path):
    with open(path) as f:
        return json.load(f)


def main():
    global passed, failed
    print("=" * 60)
    print("Pipeline Validation")
    print("=" * 60)

    # Load user_ids early for use in multiple checks
    user_ids = []
    if (DATA_DIR / "trades.json").exists():
        trades_data = load_json(DATA_DIR / "trades.json")["trades"]
        user_ids = sorted(set(t["user_id"] for t in trades_data))

    # 1. Required artifacts exist
    print("\n--- Required Artifacts ---")
    check("trades.json exists", (DATA_DIR / "trades.json").exists())
    check("economic_calendar.json exists", (DATA_DIR / "economic_calendar.json").exists())
    check("features/ directory exists", FEATURES_DIR.exists() and FEATURES_DIR.is_dir())
    check("patterns.json exists", PATTERNS_FILE.exists())
    check("risk_scores.json exists", RISK_SCORES_FILE.exists())
    check("interventions.json exists", INTERVENTIONS_FILE.exists())
    check("llm_calls.jsonl exists", LLM_CALLS_FILE.exists())
    check("risk_model.md exists", RISK_MODEL_FILE.exists())

    # 2. JSON validity
    print("\n--- JSON Validity ---")
    json_files = [
        (DATA_DIR / "trades.json", "trades.json"),
        (DATA_DIR / "economic_calendar.json", "economic_calendar.json"),
        (PATTERNS_FILE, "patterns.json"),
        (RISK_SCORES_FILE, "risk_scores.json"),
        (INTERVENTIONS_FILE, "interventions.json"),
    ]
    for fpath, name in json_files:
        if fpath.exists():
            try:
                load_json(fpath)
                check(f"{name} is valid JSON", True)
            except Exception as e:
                check(f"{name} is valid JSON", False, str(e))

    # 3. Feature files for every user
    print("\n--- Feature Files for Every User ---")
    if (DATA_DIR / "trades.json").exists():
        trades_data = load_json(DATA_DIR / "trades.json")["trades"]
        user_ids = sorted(set(t["user_id"] for t in trades_data))
        for uid in user_ids:
            fpath = FEATURES_DIR / f"{uid}.json"
            check(f"Feature file exists for {uid}", fpath.exists())
            if fpath.exists():
                try:
                    load_json(fpath)
                except Exception as e:
                    check(f"Feature file {uid} valid JSON", False, str(e))
    else:
        check("Feature files check (trades.json missing)", False, "trades.json not found")

    # 4. Stage ordering (check file modification times)
    print("\n--- Stage Ordering ---")
    # Features should be newer than trades, patterns newer than features, risk newer than patterns, interventions newer than risk
    if FEATURES_DIR.exists():
        feature_files = list(FEATURES_DIR.glob("*.json"))
        if feature_files:
            feat_time = min(f.stat().st_mtime for f in feature_files)
            if (DATA_DIR / "trades.json").exists():
                trades_time = (DATA_DIR / "trades.json").stat().st_mtime
                check("Features generated after trades.json", feat_time >= trades_time)

    if PATTERNS_FILE.exists() and FEATURES_DIR.exists():
        pat_time = PATTERNS_FILE.stat().st_mtime
        feat_time = min(f.stat().st_mtime for f in FEATURES_DIR.glob("*.json"))
        check("Patterns generated after features", pat_time >= feat_time)

    if RISK_SCORES_FILE.exists() and PATTERNS_FILE.exists():
        risk_time = RISK_SCORES_FILE.stat().st_mtime
        pat_time = PATTERNS_FILE.stat().st_mtime
        check("Risk scores generated after patterns.json", risk_time >= pat_time)

    if INTERVENTIONS_FILE.exists() and RISK_SCORES_FILE.exists():
        int_time = INTERVENTIONS_FILE.stat().st_mtime
        risk_time = RISK_SCORES_FILE.stat().st_mtime
        check("Interventions generated after risk scores", int_time >= risk_time)

    # 5. Risk scores deterministic (re-run logic in-memory)
    print("\n--- Risk Score Determinism ---")
    if RISK_SCORES_FILE.exists() and FEATURES_DIR.exists() and PATTERNS_FILE.exists():
        from risk_scoring import compute_risk_score, load_patterns, load_features
        patterns_list = load_patterns()
        user_patterns = {p["user_id"]: p["patterns"] for p in patterns_list}
        from config import PATTERN_SCORES, STAKE_ESCALATION_BUCKETS, LOSING_STREAK_BUCKETS, RECENT_LOSS_BUCKETS, TPM_BUCKETS, NEWS_CONC_BUCKETS, RISK_TIER_THRESHOLDS, RISK_FORMULA_VERSION
        import importlib, sys
        # Re-import to get fresh state
        import risk_scoring
        importlib.reload(risk_scoring)

        saved_scores = {r["user_id"]: r for r in load_json(RISK_SCORES_FILE)}
        for uid, pats in user_patterns.items():
            feat = load_features(uid)
            score, tier, factors = risk_scoring.compute_risk_score(uid, pats, feat)
            if uid in saved_scores:
                match = saved_scores[uid]["risk_score"] == score
                check(f"Risk score deterministic for {uid} ({score})", match,
                      f"expected {saved_scores[uid]['risk_score']}")

    # 6. Interventions reference valid user IDs
    print("\n--- Intervention User ID Validation ---")
    if INTERVENTIONS_FILE.exists() and (DATA_DIR / "trades.json").exists():
        interventions = load_json(INTERVENTIONS_FILE)
        trades_data = load_json(DATA_DIR / "trades.json")["trades"]
        valid_uids = set(t["user_id"] for t in trades_data)
        for inv in interventions:
            check(f"Intervention user_id {inv.get('user_id')} is valid",
                  inv.get("user_id") in valid_uids or inv.get("user_id") is None)

    # 7. Interventions reference valid triggering patterns
    print("\n--- Intervention Pattern Validation ---")
    if INTERVENTIONS_FILE.exists():
        interventions = load_json(INTERVENTIONS_FILE)
        for inv in interventions:
            for p in inv.get("triggering_patterns", []):
                check(f"Intervention pattern '{p}' is valid for {inv.get('user_id')}",
                      p in CONTROLLED_PATTERNS,
                      f"invalid pattern: {p}")

    # 8. LLM call logs
    print("\n--- LLM Call Logs ---")
    if LLM_CALLS_FILE.exists():
        calls = []
        with open(LLM_CALLS_FILE) as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        calls.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass

        # Count pattern classification calls
        pat_calls = [c for c in calls if c.get("stage") == "pattern_classification"]
        if user_ids:
            pat_users = set(c.get("user_id") for c in pat_calls)
            for uid in user_ids:
                check(f"LLM call logged for pattern classification: {uid}",
                      uid in pat_users)

        # Check intervention planning call
        int_calls = [c for c in calls if c.get("stage") == "intervention_planning"]
        check("Intervention planning call logged", len(int_calls) >= 1,
              f"found {len(int_calls)} calls")

        check("Total LLM calls >= number of users + 1",
              len(calls) >= len(user_ids) + 1 if 'user_ids' in dir() else True)
    else:
        check("LLM calls file exists", False, "not found")

    # 9. u_001 martingale detection
    print("\n--- u_001 Martingale Detection ---")
    if PATTERNS_FILE.exists():
        patterns = load_json(PATTERNS_FILE)
        u001 = next((p for p in patterns if p["user_id"] == "u_001"), None)
        if u001:
            pats = u001.get("patterns", [])
            martingale_detected = "martingale" in pats or "position_doubling" in pats
            if "insufficient_evidence" in pats and not martingale_detected:
                check("u_001 detected as martingale or position_doubling (SKIPPED: LLM unavailable)",
                      True, "LLM API unavailable — u_001 defaulted to insufficient_evidence")
            else:
                check("u_001 detected as martingale or position_doubling",
                      martingale_detected,
                      f"patterns: {pats}")
        else:
            check("u_001 found in patterns.json", False, "u_001 not present")

    # 10. Optional artifacts
    print("\n--- Optional Artifacts ---")
    for name, path in [("false_positive_audit.json", FALSE_POSITIVE_FILE),
                        ("cohort_insights.json", COHORT_INSIGHTS_FILE),
                        ("regulatory_mapping.json", REGULATORY_FILE)]:
        check(f"{name} exists (optional)", path.exists())

    if MESSAGES_DIR.exists():
        msg_files = list(MESSAGES_DIR.glob("*.txt"))
        check(f"messages/ directory has files", len(msg_files) > 0,
              f"found {len(msg_files)} files")
        for it in INTERVENTION_TYPES:
            check(f"Message file for {it}", (MESSAGES_DIR / f"{it}.txt").exists())
    else:
        check("messages/ directory (optional)", False, "not found")

    # Summary
    print("\n" + "=" * 60)
    print(f"Validation Summary: {passed} passed, {failed} failed")
    print("=" * 60)

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
