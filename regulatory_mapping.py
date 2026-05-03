"""Map intervention types to regulatory obligations. Static JSON — no LLM needed."""

import json
from pathlib import Path

from config import REGULATORY_FILE, INTERVENTION_TYPES


def build_mapping():
    return [
        {
            "intervention_type": "soft_nudge",
            "regulator": "UK Gambling Commission (UKGC)",
            "framework": "LCCP (Licence Conditions and Codes of Practice)",
            "obligation_name": "Social Responsibility (SR Code 5.1.1)",
            "explanation": (
                "Operators must take steps to identify customers who may be at risk of "
                "problem gambling and interact with them appropriately. Soft nudges are "
                "a form of early interaction for lower-risk users."
            ),
            "citation": "UKGC LCCP SR Code 5.1.1",
        },
        {
            "intervention_type": "deposit_limit_prompt",
            "regulator": "Malta Gaming Authority (MGA)",
            "framework": "Gaming Regulations (S.L. 400.01)",
            "obligation_name": "Mandatory Deposit Limits",
            "explanation": (
                "Operators must offer customers the ability to set deposit limits on a "
                "daily, weekly or monthly basis. Prompting users to set or review "
                "limits is a proactive compliance measure."
            ),
            "citation": "MGA Gaming Regulations, Section 5(2)(d)",
        },
        {
            "intervention_type": "cooling_off_period",
            "regulator": "European Gaming and Betting Association (EGBA)",
            "framework": "EGBA Self-Regulation Standards",
            "obligation_name": "Cooling-Off and Self-Exclusion",
            "explanation": (
                "Operators must offer customers the ability to enter a cooling-off period "
                "during which they cannot trade. This helps users reset their "
                "decision-making during periods of intense activity."
            ),
            "citation": "EGBA Standards, Section 7.2",
        },
        {
            "intervention_type": "human_outreach",
            "regulator": "Responsible Gaming Directive (EU)",
            "framework": "Consumer Protection in Gaming Services",
            "obligation_name": "Direct Customer Interaction for Vulnerable Users",
            "explanation": (
                "Operators must proactively reach out to customers exhibiting "
                "problem-gambling indicators. Human outreach provides tailored "
                "support and wellness checks for high-risk users."
            ),
            "citation": "EU Gaming Consumer Protection Guidelines, Art. 24",
        },
        {
            "intervention_type": "soft_nudge",
            "regulator": "National Council on Problem Gambling (US)",
            "framework": "Responsible Gaming Best Practices",
            "obligation_name": "Early Risk Identification and Nudge",
            "explanation": (
                "Platforms should implement early-identification systems and gentle "
                "nudges to encourage users to review their activity before harm occurs."
            ),
            "citation": "NCPG Responsible Gaming Guidelines, Section 4.3",
        },
        {
            "intervention_type": "deposit_limit_prompt",
            "regulator": "Australian Communications and Media Authority (ACMA)",
            "framework": "Interactive Gambling Act 2001",
            "obligation_name": "Deposit Limits for Online Trading",
            "explanation": (
                "Licensees must provide a mechanism for customers to set limits on "
                "the amount they may deposit. Proactive prompts help ensure users "
                "are aware of and use this feature."
            ),
            "citation": "Interactive Gambling Act 2001, Section 56",
        },
    ]


def main():
    mapping = build_mapping()
    print(f"Built {len(mapping)} regulatory mappings.")

    REGULATORY_FILE.parent.mkdir(exist_ok=True)
    with open(REGULATORY_FILE, "w") as f:
        json.dump(mapping, f, indent=2)
    print(f"Saved to {REGULATORY_FILE}")


if __name__ == "__main__":
    main()
