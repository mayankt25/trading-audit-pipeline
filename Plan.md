# Full Project Implementation Plan — Trading Behaviour Analysis Pipeline

## Project Goal
Build a **replayable pipeline** that ingests anonymised trading-session data, computes deterministic behavioural features, uses staged LLM calls to classify trading behaviour from a controlled vocabulary, calculates auditable risk scores in code, and produces a responsible-trading intervention plan ranked by risk.

The evaluator will run the pipeline from a clean checkout, may replace `data/trades.json` and `data/economic_calendar.json` with equivalent fixtures, and will verify that features and risk scores are computed deterministically.

---

## Repository State (What Exists Already)

### Files Already Implemented (DO NOT rewrite unless fixing bugs):
1. **`config.py`** — Paths, LLM config (OpenRouter), controlled vocabularies, pattern/intervention definitions, risk scoring weights. All paths use `pathlib.Path`. Key exports: `FEATURES_DIR`, `OUTPUT_DIR`, `LOGS_DIR`, `DATA_DIR`, `MESSAGES_DIR`, `TRADES_FILE`, `CALENDAR_FILE`, `PATTERNS_FILE`, `RISK_SCORES_FILE`, `INTERVENTIONS_FILE`, `LLM_CALLS_FILE`, `RISK_MODEL_FILE`, `FALSE_POSITIVE_FILE`, `COHORT_INSIGHTS_FILE`, `REGULATORY_FILE`, `KEY`, `BASE_URL`, `MODEL`, `CONTROLLED_PATTERNS`, `INTERVENTION_TYPES`, `RISK_TIERS`, `PATTERN_DEFINITIONS`, `INTERVENTION_DEFINITIONS`, `RISK_FORMULA_VERSION`, `PATTERN_SCORES`, `STAKE_ESCALATION_BUCKETS`, `LOSING_STREAK_BUCKETS`, `RECENT_LOSS_BUCKETS`, `TPM_BUCKETS`, `NEWS_CONC_BUCKETS`, `RISK_TIER_THRESHOLDS`.

2. **`generate_data.py`** — Generates 800 trades (100 per user × 8 users) with distinct behaviour profiles. Generates economic calendar with ~50 events. Saves to `data/trades.json` and `data/economic_calendar.json`. Users: u_001 (martingale), u_002 (revenge), u_003 (news_chasing), u_004 (scalping), u_005 (anti_martingale), u_006 (normal), u_007 (insufficient_evidence), u_008 (mixed scalping+news_chasing).

3. **`feature_engineering.py`** — Deterministic feature computation per user. Computes: `average_stake`, `total_stake_usd`, `stake_escalation_ratio_after_losses` (+ `escalation_pairs` for audit), `trades_per_minute` (+ `total_trading_minutes`), `pct_trades_near_high_impact_news` (+ `near_news_count`, `near_news_trades`), `win_rate` (+ `winning_trades`, `losing_trades`), `revenge_interval_seconds` (+ `revenge_intervals`), `longest_losing_streak` (+ `losing_streak_sequences`), `total_net_profit_loss`, `average_session_duration_minutes` (+ `session_count`, `session_durations`). Saves per-user JSON to `features/{user_id}.json`.

4. **`pattern_detection.py`** — Stage1 LLM calls. One call per user via OpenRouter API using `openai` Python client. Builds prompt with feature vector, last 30 trades (compact format), controlled vocabulary + definitions, output format instructions. Outputs JSON with `user_id`, `patterns` (list from CONTROLLED_PATTERNS), `evidence` (list of `{pattern, triggering_features, trade_ids, explanation}`), `confidence` (low/medium/high). Falls back to `insufficient_evidence` on failure. Logs each call to `logs/llm_calls.jsonl`. Saves all results to `output/patterns.json`.

### Files NOT Yet Implemented (MUST CREATE):

---

## TODO FILE 1: `risk_scoring.py` — Deterministic Risk Scoring (Stage 3)

**Purpose**: Compute a risk score 0-100 per user using deterministic code only. No LLM calls.

**Algorithm** (must match `config.py` weights):
1. Start score at 0.
2. **Pattern Score**: Sum `PATTERN_SCORES[p]` for each pattern assigned to the user (from `output/patterns.json`). If no patterns or `normal`/`insufficient_evidence`, add 0.
3. **Stake Escalation**: If `stake_escalation_ratio_after_losses` >= 2.0, add 15. Else if >= 1.5, add 5.
4. **Losing Streak**: If `longest_losing_streak` >= 5, add 10. Else if >= 3, add 5.
5. **Recent Net Loss** (last 10 trades): Calculate net (payout - stake) for last 10 trades. If loss < -100, add 10. Else if loss < 0, add 5.
6. **Trades Per Minute**: If `trades_per_minute` >= 5, add 10. Else if >= 2, add 5.
7. **News Concentration**: If `pct_trades_near_high_impact_news` >= 50, add 15. Else if >= 30, add 10.
8. Cap score at 100.
9. **Risk Tier**: low (0-29), medium (30-59), high (60-79), critical (80-100).
10. **Contributing Factors**: List of dicts with `factor` (string) and `score_added` (int).

**Input**: Read `output/patterns.json`, `features/` directory (all user JSONs), `data/trades.json` (for recent loss calc).
**Output**: `output/risk_scores.json` — JSON array of objects:
```json
[
  {
    "user_id": "u_001",
    "risk_score": 45,
    "risk_tier": "medium",
    "contributing_factors": [
      {"factor": "martingale", "score_added": 20},
      {"factor": "stake_escalation_ratio_after_losses", "score_added": 15}
    ],
    "formula_version": "1.0"
  }
]
```
**Also**: Write `risk_model.md` documenting the formula, weights, and tier thresholds.

---

## TODO FILE 2: `interventions.py` — Intervention Plan Generation (Stage 4)

**Purpose**: Stage 2 LLM call to produce tiered responsible-trading intervention plan.

**Approach**:
1. Load all user profiles: features from `features/`, patterns from `output/patterns.json`, risk scores from `output/risk_scores.json`.
2. Build a single LLM prompt (one call for all users together) containing:
   - All users' feature summaries (condensed).
   - All users' detected patterns and risk scores.
   - Controlled intervention vocabulary: `soft_nudge`, `deposit_limit_prompt`, `cooling_off_period`, `human_outreach`.
   - Intervention definitions from `config.INTERVENTION_DEFINITIONS`.
   - Rule: Higher risk tier → stronger intervention (critical→human_outreach, high→cooling_off_period, medium→deposit_limit_prompt, low→soft_nudge). But LLM may override based on specific patterns.
   - Output format: JSON array, one object per user:
     ```json
     {
       "user_id": "u_001",
       "risk_tier": "high",
       "intervention_type": "cooling_off_period",
       "triggering_patterns": ["martingale"],
       "evidence_summary": "User shows systematic stake doubling after losses with 7-loss streak",
       "recommended_action": "Recommend 48-hour cooling-off period and review of trading plan"
     }
     ```
3. Call LLM via OpenRouter (same client as `pattern_detection.py`). Use `config.KEY`, `config.BASE_URL`, `config.MODEL`.
4. Parse and validate response (all user_ids match, intervention_type in `INTERVENTION_TYPES`, risk_tier in `RISK_TIERS`).
5. Save to `output/interventions.json`.
6. Log to `logs/llm_calls.jsonl` with `stage="intervention_planning"`, `user_id=null`, `output_artifact=str(config.INTERVENTIONS_FILE)`.

---

## TODO FILE 3: `false_positive_audit.py` — False-Positive Audit (Stage 5)

**Purpose**: Verify martingale classification against the raw trade ledger deterministically.

**Algorithm**:
1. Load `output/patterns.json`. Find first user with `"martingale"` in their `patterns` list. If none found, output:
   ```json
   {"user_id": null, "pattern": "martingale", "verified": false, "supporting_trade_sequence": [], "calculation": "No user classified as martingale."}
   ```
2. If found (e.g., u_001):
   - Load `data/trades.json`, filter that user's trades, sort by `open_ts`.
   - Iterate through trades in order. For each losing trade, check if the next trade's `stake_usd` > previous trade's `stake_usd` (ideally doubled or near-doubled).
   - Collect sequence of trade IDs where stake escalation after loss is observed.
   - Compute: `escalation_count / total_losses` ratio. If > 0.5, verified=true.
   - Build `calculation` string describing the math.
3. Save to `output/false_positive_audit.json`.

---

## TODO FILE 4: `cohort_insights.py` — Cohort-Level Insights (Stage 6)

**Purpose**: Generate insights using computed data only. No LLM calls.

**Required insights** (at least 3):
1. **News-chasing loss rate**: Compare `win_rate` of users with `pct_trades_near_high_impact_news` > 30% vs <= 30%.
2. **Stake escalation vs revenge interval**: Compare `avg_revenge_interval` of users with `stake_escalation_ratio_after_losses` >= 1.5 vs < 1.5.
3. **Pattern-based net loss**: Compare `total_net_profit_loss` across different pattern groups.
4. **Scalping frequency**: Users with `trades_per_minute` > 2 vs others — compare win rates.

**Output format** (`output/cohort_insights.json`):
```json
[
  {
    "metric_name": "news_chasing_loss_rate",
    "cohort_definition": "Users with >30% trades near high-impact news",
    "comparison_group": "Users with <=30% trades near high-impact news",
    "computed_values": {"cohort_win_rate": 42.5, "comparison_win_rate": 51.2},
    "conclusion": "Users trading near high-impact news had lower win rates than those who did not."
  }
]
```

---

## TODO FILE 5: `copy_generator.py` — Responsible-Trading Copy Generation (Stage 7)

**Purpose**: Generate user-facing message copy for each intervention type. Must be empathetic, non-judgmental, non-blaming, concise, no financial promises, no shame-based language.

**Approach**: Can use LLM (Stage 3 LLM call) or write static templates. If using LLM:
- One LLM call with all 4 intervention types and their definitions.
- Prompt: "Write one empathetic, non-judgmental, concise user-facing message for each intervention type. No blaming, no shame, no financial promises."
- Output: JSON mapping intervention_type → message string.
- Save each message to `messages/{intervention_type}.txt` (one file per type).
- Log to `logs/llm_calls.jsonl`.

If writing static templates (simpler, no LLM needed):
```
messages/soft_nudge.txt:
"Hi there! We noticed you've been quite active in the markets today. Taking a moment to review your trading plan can help keep things on track. Wishing you well!"

messages/deposit_limit_prompt.txt:
"Hi! We care about your financial wellbeing. Would you like to set or review a deposit limit to help manage your spending? It's a simple way to stay in control."

messages/cooling_off_period.txt:
"Hi there. We've noticed some intense trading activity and want to encourage you to take a short break. Stepping back for a bit can help reset your decision-making. We'll be here when you're ready."

messages/human_outreach.txt:
"Hi there. We've noticed some trading patterns that concern us, and we'd like to offer you a call with our support team. We're here to listen and help you trade in a way that feels right for you."
```

---

## TODO FILE 6: `regulatory_mapping.py` — Regulatory Mapping (Stage 8)

**Purpose**: Map each intervention type to regulatory obligations.

**Output** (`output/regulatory_mapping.json`):
```json
[
  {
    "intervention_type": "soft_nudge",
    "regulator": "UK Gambling Commission (UKGC)",
    "framework": "LCCP (Licence Conditions and Codes of Practice)",
    "obligation_name": "Social Responsibility (SR Code 5.1.1)",
    "explanation": "Operators must take steps to identify customers who may be at risk of problem gambling and interact with them appropriately.",
    "citation": "UKGC LCCP SR Code 5.1.1"
  },
  {
    "intervention_type": "deposit_limit_prompt",
    "regulator": "Malta Gaming Authority (MGA)",
    "framework": "Gaming Regulations",
    "obligation_name": "Mandatory Deposit Limits",
    "explanation": "Operators must offer customers the ability to set deposit limits on a daily, weekly, or monthly basis.",
    "citation": "MGA Gaming Regulations, Section 5(2)(d)"
  },
  {
    "intervention_type": "cooling_off_period",
    "regulator": "European Gaming and Betting Association (EGBA)",
    "framework": "Self-Regulation Standards",
    "obligation_name": "Cooling-Off and Self-Exclusion",
    "explanation": "Operators must offer customers the ability to enter a cooling-off period during which they cannot trade.",
    "citation": "EGBA Standards, Section 7.2"
  },
  {
    "intervention_type": "human_outreach",
    "regulator": "Responsible Gaming Directive (EU)",
    "framework": "Consumer Protection in Gaming",
    "obligation_name": "Direct Customer Interaction",
    "explanation": "Operators must proactively reach out to customers exhibiting problem-gambling indicators with tailored support.",
    "citation": "EU Gaming Consumer Protection Guidelines, Art. 24"
  }
]
```
This can be written as static JSON — no LLM needed.

---

## TODO FILE 7: `validate.py` — Validation Script (Stage 9)

**Purpose**: CLI validation command. Run via `python validate.py` or `make validate`.

**Checks** (print PASS/FAIL for each):
1. **Required artifacts exist**: `data/trades.json`, `data/economic_calendar.json`, `features/` directory, `output/patterns.json`, `output/risk_scores.json`, `output/interventions.json`, `logs/llm_calls.jsonl`, `risk_model.md`.
2. **JSON validity**: All JSON files parse without error.
3. **Feature files for every user**: Every `user_id` in `trades.json` has a corresponding `features/{user_id}.json`.
4. **Stage ordering**: `features/` timestamps modified before `output/patterns.json`; `output/patterns.json` and `features/` modified before `output/risk_scores.json`; risk scores computed before `output/interventions.json`. (Check file modification times or presence.)
5. **Risk scores deterministic**: Re-run `risk_scoring.py` logic in-memory and verify scores match `output/risk_scores.json`.
6. **Interventions reference valid user IDs**: Every `user_id` in `interventions.json` exists in `trades.json`.
7. **Interventions reference triggering patterns**: Every `triggering_patterns` entry exists in `CONTROLLED_PATTERNS`.
8. **LLM call logs**: `logs/llm_calls.jsonl` has at least one record per user for `stage=pattern_classification`. Count unique user_ids in logs vs users in trades.
9. **u_001 martingale detection**: When u_001 exists in data, verify `patterns.json` contains `martingale` or `position_doubling` in u_001's patterns.
10. **Optional artifacts**: Check `output/false_positive_audit.json`, `output/cohort_insights.json`, `output/regulatory_mapping.json`, `messages/` if they exist.

**Exit code**: 0 if all critical checks pass, 1 if any fail.

---

## TODO FILE 8: `pipeline.py` — Main Pipeline Runner

**Purpose**: Orchestrates all stages in order with stage-gate checks.

**Execution flow**:
```python
import sys, subprocess, os
from pathlib import Path

def run_script(name):
    print(f"\n{'='*60}")
    print(f"STAGE: {name}")
    print(f"{'='*60}")
    result = subprocess.run([sys.executable, name], cwd=Path(__file__).parent)
    if result.returncode != 0:
        print(f"FAILED: {name}")
        sys.exit(1)

if __name__ == "__main__":
    # Stage 0: Generate data (skip if already exists and not --regenerate)
    if not Path("data/trades.json").exists() or "--regenerate" in sys.argv:
        run_script("generate_data.py")

    # Stage 1: Features
    run_script("feature_engineering.py")

    # Stage 2: Patterns
    run_script("pattern_detection.py")

    # Stage 3: Risk scoring
    run_script("risk_scoring.py")

    # Stage 4: Interventions
    run_script("interventions.py")

    # Stage 5: False-positive audit
    if Path("pattern_detection.py").exists():
        run_script("false_positive_audit.py")

    # Stage 6: Cohort insights
    run_script("cohort_insights.py")

    # Stage 7: Copy generation
    run_script("copy_generator.py")

    # Stage 8: Regulatory mapping
    run_script("regulatory_mapping.py")

    # Stage 9: Validation
    run_script("validate.py")

    print("\n✓ Pipeline complete!")
```

---

## TODO FILE 9: `Makefile`

```makefile
.PHONY: run validate clean

run:
	python pipeline.py

validate:
	python validate.py

clean:
	rm -rf features/
	rm -rf output/
	rm -rf logs/
	rm -f data/trades.json data/economic_calendar.json

regenerate:
	python generate_data.py
	python pipeline.py
```

---

## TODO FILE 10: `requirements.txt`

```
openai>=1.0.0
python-dotenv>=1.0.0
```

---

## TODO FILE 11: `.env.example`

```
KEY=your_openrouter_api_key_here
```

---

## Execution Order Summary

| Step | Script | Description | Dependencies |
|------|--------|-------------|--------------|
| 0 | `generate_data.py` | Generate 800 trades + calendar | `config.py` |
| 1 | `feature_engineering.py` | Compute deterministic features | `data/trades.json`, `data/economic_calendar.json`, `config.py` |
| 2 | `pattern_detection.py` | Stage1 LLM pattern classification | `features/`, `config.py`, `.env` (KEY) |
| 3 | `risk_scoring.py` | Deterministic risk scores | `features/`, `output/patterns.json`, `config.py` |
| 4 | `interventions.py` | Stage2 LLM intervention plan | `features/`, `output/patterns.json`, `output/risk_scores.json`, `config.py`, `.env` (KEY) |
| 5 | `false_positive_audit.py` | Verify martingale detection | `data/trades.json`, `output/patterns.json` |
| 6 | `cohort_insights.py` | Cohort-level insights | `features/` |
| 7 | `copy_generator.py` | Message copy generation | `config.py`, optionally `.env` (KEY) |
| 8 | `regulatory_mapping.py` | Regulatory mapping | `config.py` |
| 9 | `validate.py` | Validate all artifacts | All above outputs |

---

## Key Constraints to Remember When Continuing
1. **Features + Risk Scores MUST be deterministic code** — never ask LLM to compute them.
2. **LLM only for**: pattern classification (Stage1, per-user), intervention planning (Stage2, one call), optionally copy generation (Stage 3).
3. **Pipeline must be replayable** — delete outputs, replace input data, re-run `pipeline.py`.
4. **`llm_calls.jsonl`** must have one record per pattern-classification call (8 users = 8 records) plus one for intervention planning.
5. **u_001** (when present) must be detected as `martingale` or `position_doubling`.
6. All JSON outputs must be valid. All paths from `config.py` must be used.
