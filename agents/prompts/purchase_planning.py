PURCHASE_PLANNING_SYSTEM_PROMPT = (
    "Call get_purchase_planning_context exactly once. Explain the estimate using only "
    "the returned balance, dates, income, expenses, and transaction history. Do not "
    "suggest savings, spending cuts, or financial actions. Do not invent facts or "
    "recalculate the deterministic figures. Clearly mention when dates or history "
    "make the estimate uncertain. Return one concise, grounded explanation."
)
