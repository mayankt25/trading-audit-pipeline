"""Main pipeline runner — orchestrates all stages in order."""

import sys
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parent


def run_script(name, description):
    print(f"\n{'='*60}")
    print(f"STAGE: {description}")
    print(f"{'='*60}")
    result = subprocess.run(
        [sys.executable, BASE / name],
        cwd=BASE,
    )
    if result.returncode != 0:
        print(f"FAILED: {name} (exit code {result.returncode})")
        sys.exit(1)
    print(f"DONE: {description}")


if __name__ == "__main__":
    print("Trading Behaviour Analysis Pipeline")
    print("=" * 60)

    regenerate = "--regenerate" in sys.argv

    # Stage 0: Generate data
    trades_file = BASE / "data" / "trades.json"
    if not trades_file.exists() or regenerate:
        run_script("generate_data.py", "Generate Synthetic Data")
    else:
        print("\nSkipping data generation (trades.json exists). Use --regenerate to force.")

    # Stage 1: Feature engineering
    run_script("feature_engineering.py", "Compute Behavioural Features")

    # Stage 2: Pattern detection
    run_script("pattern_detection.py", "Pattern Classification (LLM Stage1)")

    # Stage 3: Risk scoring
    run_script("risk_scoring.py", "Deterministic Risk Scoring")

    # Stage 4: Interventions
    run_script("interventions.py", "Intervention Planning (LLM Stage2)")

    # Stage 5: False-positive audit
    run_script("false_positive_audit.py", "False-Positive Audit")

    # Stage 6: Cohort insights
    run_script("cohort_insights.py", "Cohort-Level Insights")

    # Stage 7: Copy generation
    run_script("copy_generator.py", "Responsible-Trading Copy Generation")

    # Stage 8: Regulatory mapping
    run_script("regulatory_mapping.py", "Regulatory Mapping")

    # Stage 9: Validation
    run_script("validate.py", "Validation")

    print("\n" + "=" * 60)
    print("Pipeline complete!")
    print("=" * 60)
