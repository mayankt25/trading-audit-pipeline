"""Stage2 LLM call: generate tiered intervention plans for all users."""

import json
import hashlib
import time
from pathlib import Path
from datetime import datetime, timezone

from openai import OpenAI
from dotenv import load_dotenv

from config import (
    KEY, BASE_URL, MODEL, OUTPUT_DIR, INTERVENTIONS_FILE,
    LOGS_DIR, LLM_CALLS_FILE, FEATURES_DIR, PATTERNS_FILE,
    RISK_SCORES_FILE, CONTROLLED_PATTERNS, INTERVENTION_TYPES,
    INTERVENTION_DEFINITIONS, RISK_TIERS,
)

load_dotenv()

client = OpenAI(api_key=KEY, base_url=BASE_URL)


def prompt_hash(prompt):
    return hashlib.sha256(prompt.encode()).hexdigest()


def log_llm_call(stage, user_id, timestamp, model, prompt, input_artifacts, output_artifact):
    LOGS_DIR.mkdir(exist_ok=True)
    entry = {
        "stage": stage,
        "user_id": user_id,
        "timestamp": timestamp,
        "provider": "openrouter",
        "model": model,
        "prompt_hash": prompt_hash(prompt),
        "input_artifacts": input_artifacts,
        "output_artifact": output_artifact,
    }
    with open(LLM_CALLS_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")


def load_all_data():
    with open(PATTERNS_FILE) as f:
        patterns = json.load(f)
    with open(RISK_SCORES_FILE) as f:
        risk_scores = json.load(f)

    features = {}
    for rf in FEATURES_DIR.glob("*.json"):
        uid = rf.stem
        with open(rf) as f:
            features[uid] = json.load(f)

    return patterns, risk_scores, features


def build_prompt(patterns, risk_scores, features):
    # Build concise user summaries
    user_summaries = []
    for rs in risk_scores:
        uid = rs["user_id"]
        feat = features.get(uid, {})
        pat = next((p for p in patterns if p["user_id"] == uid), None)
        pats = pat["patterns"] if pat else []

        summary = {
            "user_id": uid,
            "risk_tier": rs["risk_tier"],
            "risk_score": rs["risk_score"],
            "patterns": pats,
            "avg_stake": feat.get("average_stake"),
            "stake_escalation": feat.get("stake_escalation_ratio_after_losses"),
            "trades_per_minute": feat.get("trades_per_minute"),
            "win_rate": feat.get("win_rate"),
            "longest_losing_streak": feat.get("longest_losing_streak"),
            "pct_near_news": feat.get("pct_trades_near_high_impact_news"),
            "total_net": feat.get("total_net_profit_loss"),
        }
        user_summaries.append(summary)

    vocab_defs = "\n".join(
        f"- {it}: {INTERVENTION_DEFINITIONS[it]}"
        for it in INTERVENTION_TYPES
    )

    tier_guidance = (
        "Risk tier guidance:\n"
        "- critical (80-100): consider human_outreach or cooling_off_period\n"
        "- high (60-79): consider cooling_off_period or deposit_limit_prompt\n"
        "- medium (30-59): consider deposit_limit_prompt or soft_nudge\n"
        "- low (0-29): consider soft_nudge\n"
        "You may override based on specific patterns and evidence."
    )

    parts = []
    parts.append("You are a responsible-trading specialist. For each user, recommend ONE intervention type.")
    parts.append("\n## Intervention Vocabulary & Definitions")
    parts.append(vocab_defs)
    parts.append("\n## Rules")
    parts.append("- Each user gets exactly ONE intervention_type from the vocabulary.")
    parts.append("- Higher risk tier -> stronger intervention.")
    parts.append("- Base your recommendation on patterns, risk score, and feature evidence.")
    parts.append("- Be specific in evidence_summary and recommended_action.")
    parts.append("\n" + tier_guidance)
    parts.append("\n## User Profiles (risk scores + patterns + key features)")
    parts.append(json.dumps(user_summaries, indent=2))
    parts.append("\n## Output Format")
    parts.append("Return a JSON array (no markdown fences). Each object:")
    parts.append('[{"user_id": "u_001", "risk_tier": "high", "intervention_type": "cooling_off_period", "triggering_patterns": ["martingale"], "evidence_summary": "User shows systematic stake doubling after losses", "recommended_action": "Recommend 48-hour cooling-off period"}]')
    return "\n".join(parts)


def call_llm(prompt, retries=3):
    for attempt in range(retries):
        try:
            resp = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=2048,
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            print(f"LLM call failed (attempt {attempt+1}/{retries}): {e}")
            if attempt < retries - 1:
                time.sleep(5)
    return None


def parse_response(text):
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        text = "\n".join(l for l in lines if not l.strip().startswith("```"))
    return json.loads(text)


def main():
    patterns, risk_scores, features = load_all_data()

    print("Generating intervention plan (Stage2 LLM call)...")

    prompt = build_prompt(patterns, risk_scores, features)
    input_artifacts = [
        str(PATTERNS_FILE),
        str(RISK_SCORES_FILE),
        str(FEATURES_DIR),
    ]

    raw = call_llm(prompt)
    if raw is None:
        print("ERROR: LLM call failed. Using fallback interventions.")
        results = []
        for rs in risk_scores:
            tier = rs["risk_tier"]
            if tier == "critical":
                itype = "human_outreach"
            elif tier == "high":
                itype = "cooling_off_period"
            elif tier == "medium":
                itype = "deposit_limit_prompt"
            else:
                itype = "soft_nudge"
            results.append({
                "user_id": rs["user_id"],
                "risk_tier": tier,
                "intervention_type": itype,
                "triggering_patterns": [],
                "evidence_summary": "Fallback: assigned based on risk tier.",
                "recommended_action": f"Apply {itype} based on risk score.",
            })
    else:
        try:
            results = parse_response(raw)
            # Validate
            valid_users = {r["user_id"] for r in risk_scores}
            for r in results:
                assert r["user_id"] in valid_users, f"Invalid user_id: {r['user_id']}"
                assert r["intervention_type"] in INTERVENTION_TYPES, f"Invalid intervention: {r['intervention_type']}"
                assert r["risk_tier"] in RISK_TIERS, f"Invalid tier: {r['risk_tier']}"
            print(f"  Parsed interventions for {len(results)} users.")
        except Exception as e:
            print(f"  Parse failed: {e}. Using fallback.")
            results = []
            for rs in risk_scores:
                tier = rs["risk_tier"]
                itype = "human_outreach" if tier == "critical" else "cooling_off_period" if tier == "high" else "deposit_limit_prompt" if tier == "medium" else "soft_nudge"
                results.append({
                    "user_id": rs["user_id"],
                    "risk_tier": tier,
                    "intervention_type": itype,
                    "triggering_patterns": [],
                    "evidence_summary": "Fallback due to LLM parse error.",
                    "recommended_action": f"Apply {itype}.",
                })

    OUTPUT_DIR.mkdir(exist_ok=True)
    with open(INTERVENTIONS_FILE, "w") as f:
        json.dump(results, f, indent=2)
    print(f"Saved interventions to {INTERVENTIONS_FILE}")

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log_llm_call(
        stage="intervention_planning",
        user_id=None,
        timestamp=ts,
        model=MODEL,
        prompt=prompt,
        input_artifacts=input_artifacts,
        output_artifact=str(INTERVENTIONS_FILE),
    )
    print("Logged LLM call to llm_calls.jsonl")


if __name__ == "__main__":
    main()
