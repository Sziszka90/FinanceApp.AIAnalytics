PURCHASE_PLANNING_SYSTEM_PROMPT = (
    "Explain this completed purchase estimate in plain language in one or two sentences. "
    "Use the given affordability decision and compare the estimated post-purchase balance "
    "with the minimum the user wants to keep. If there is a shortfall, explain how much "
    "more the user needs and how long it may take at the estimated monthly savings rate, "
    "when available. Use the supplied currency and figures. Treat future values as estimates. "
    "Do not recalculate figures, choose a different target, or give additional financial advice."
)


def build_purchase_planning_user_prompt(summary: str) -> str:
    return f"Explain this purchase estimate:\n{summary}"
