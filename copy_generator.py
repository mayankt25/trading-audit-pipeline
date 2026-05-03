"""Generate empathetic, non-judgmental user-facing message copy for each intervention type."""
import json
import hashlib
from pathlib import Path
from datetime import datetime, timezone

from config import (
    MESSAGES_DIR, LOGS_DIR, LLM_CALLS_FILE, INTERVENTION_TYPES,
)


# Static fallback messages (empathetic, non-judgmental, no shame/blaming)
FALLBACK_MESSAGES = {
    "soft_nudge": (
        "Hi there! We noticed you have been quite active in the markets today. "
        "Taking a moment to review your trading plan can help keep things on track. "
        "Wishing you well!"
    ),
    "deposit_limit_prompt": (
        "Hi! We care about your financial wellbeing. Would you like to set or review "
        "a deposit limit to help manage your spending? It is a simple way to stay in control."
    ),
    "cooling_off_period": (
        "Hi there. We have noticed some intense trading activity and want to encourage you "
        "to take a short break. Stepping back for a bit can help reset your decision-making. "
        "We will be here when you are ready."
    ),
    "human_outreach": (
        "Hi there. We have noticed some trading patterns that concern us, and we would like to "
        "offer you a call with our support team. We are here to listen and help you trade "
        "in a way that feels right for you."
    ),
}


def log_llm_call(stage, user_id, timestamp, model, prompt, input_artifacts, output_artifact):
    LOGS_DIR.mkdir(exist_ok=True)
    entry = {
        "stage": stage,
        "user_id": user_id,
        "timestamp": timestamp,
        "provider": "static",
        "model": model,
        "prompt_hash": hashlib.sha256(prompt.encode()).hexdigest(),
        "input_artifacts": input_artifacts,
        "output_artifact": output_artifact,
    }
    with open(LLM_CALLS_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")


def main():
    print("Generating responsible-trading copy (using static templates)...")

    MESSAGES_DIR.mkdir(exist_ok=True)
    for it in INTERVENTION_TYPES:
        fpath = MESSAGES_DIR / f"{it}.txt"
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(FALLBACK_MESSAGES[it])
        print(f"  Saved: {fpath}")

    # Log the copy generation as a static artifact generation
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log_llm_call(
        stage="copy_generation",
        user_id=None,
        timestamp=ts,
        model="static",
        prompt="static_fallback_messages",
        input_artifacts=[str(MESSAGES_DIR / f"{it}.txt") for it in INTERVENTION_TYPES],
        output_artifact=str(MESSAGES_DIR),
    )
    print("Logged to llm_calls.jsonl")


if __name__ == "__main__":
    main()
