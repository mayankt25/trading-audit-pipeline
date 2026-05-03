# Risk Model Documentation

## Formula Version
1.0

## Overview
Risk scores are computed deterministically in code (never by LLM).
Each user starts at 0. Points are added based on patterns and feature severity.
Final score is capped at 100 and mapped to a risk tier.

## Pattern Scores
- **martingale**: +20
- **position_doubling**: +15
- **revenge_trading**: +12
- **news_chasing**: +10
- **scalping**: +5
- **anti_martingale**: +2
- **normal**: +0
- **insufficient_evidence**: +0

## Feature Buckets

### Stake Escalation Ratio After Losses
- Ratio > 2.0: +15
- Ratio > 1.5: +5

### Longest Losing Streak
- Streak > 5: +10
- Streak > 3: +5

### Recent Net Loss (last 10 trades)
- Loss < -100: +10
- Loss < 0: +5

### Trades Per Minute
- TPM > 5: +10
- TPM > 2: +5

### News Concentration (% trades near high-impact news)
- Pct > 50: +15
- Pct > 30: +10

## Risk Tier Thresholds
- **low**: 0-29
- **medium**: 30-59
- **high**: 60-79
- **critical**: 80-100

## Formula
```
score = sum(pattern_scores) + sum(feature_bucket_scores)
score = min(score, 100)
tier = low if score <= 29, medium if <= 59, high if <= 79, critical if <= 100
```