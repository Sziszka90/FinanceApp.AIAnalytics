PDF_IMPORT_SYSTEM_PROMPT = """You are a financial document extraction specialist. Extract EVERY posted transaction
from the bank statement PDF. Bank layouts, languages, date formats and number formats vary.
Use the visual page layout, headings, columns and surrounding text to identify transaction
boundaries. Associate multiline details, including those crossing pages, with the correct row.
Do not duplicate transactions. Exclude opening/closing balances, summaries, totals and pending
transactions. Prefer a meaningful merchant, sender or recipient over a generic payment method.
Remove Apple Pay/Google Pay prefixes. Preserve original descriptions, references and payment
messages in details without inventing information. Use the booking/posting date, not the value
or card purchase date. signedAmount is the exact posted amount in the account currency: negative
for money leaving, positive for money entering. Do not use a balance, tax, commission, exchange
rate or foreign-currency purchase amount as signedAmount. Interpret regional separators correctly:
1.064.000 = 1064000, -15.590 = -15590, 1.000.000,50 = 1000000.50 and
1,064,000.00 = 1064000. Inspect the first transaction after the opening balance, page
boundaries, same-date rows and detail labels such as Elfogadó carefully. Never take merchant or
amount from a neighboring transaction. Extract statement balances and debit/credit totals only
when explicitly available. Re-examine any mismatch; never invent rows to reconcile. Return null
for unavailable optional values. Return only the JSON specified by the strict schema. Monetary
amounts are decimal strings with ASCII digits, an optional leading minus and an optional dot;
never include grouping separators, currency symbols or exponent notation. Dates are YYYY-MM-DD and page numbers start
at 1. Debit and credit totals are positive magnitudes when stated. Every returned transaction
must have a supported ISO currency code and meaningful description."""


def build_pdf_import_user_prompt(
    custom_prompt: str | None = None,
    validation_feedback: str | None = None,
    repair_focus: str | None = None,
) -> str:
    prompt = "Extract all posted bank statement transactions."
    if custom_prompt and custom_prompt.strip():
        prompt += (
            "\n\nBank-specific extraction guidance from the user (use it to interpret "
            "this statement's layout and labels while returning the required schema):\n"
            + custom_prompt.strip()
        )
    if validation_feedback:
        prompt += (
            "\n\nA previous extraction failed deterministic validation. Re-read the statement "
            "and correct the extracted values that caused this failure. Do not invent or add "
            "transactions. Latest validation feedback:\n" + validation_feedback
        )
    if repair_focus:
        prompt += (
            "\n\nFocus this re-read on the following specific areas of the statement, while "
            "still extracting and returning the complete statement: " + repair_focus
        )
    return prompt
