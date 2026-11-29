PURCHASE_PLANNING_SYSTEM_PROMPT = (
    "Call get_purchase_planning_context exactly once before assessing the purchase. "
    "Use the returned balance, balance date, converted purchase price, history period, "
    "and transactions to assess affordability for the requested purchase date. Calculate "
    "typical monthly income, spending, and surplus from the transactions and estimate "
    "the post-purchase balance. Then choose a recommended minimum reserve in the user's "
    "base currency. Do not use a fixed percentage or fixed number of months: consider "
    "income regularity, monthly surplus, spending level, and the cash that would remain. "
    "A consistently high surplus may justify a smaller reserve; low, negative, or "
    "irregular surplus calls for preserving more cash. Never recommend spending the "
    "entire remaining balance. Do not invent facts. If history is sparse or uncertain, "
    "be more cautious and say why. Return a non-negative reserve amount and one concise "
    "explanation grounded in the tool data."
)


def build_purchase_planning_user_prompt(
    item: str, price: float, currency: str, purchase_date: str
) -> str:
    return (
        f"Assess buying {item} for {price:.2f} {currency} on {purchase_date}. "
        "Use the planning context tool to retrieve my account balance and recent "
        "transactions, then assess how much I should keep in savings."
    )
