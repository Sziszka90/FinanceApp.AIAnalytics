from datetime import datetime
from decimal import Decimal

from models.pdf_statement import PdfStatement


DOTNET_DECIMAL_MAX = Decimal("79228162514264337593543950335")
MAX_TRANSACTION_AMOUNT = Decimal("99999999999999.9999")
SUPPORTED_CURRENCIES = {"USD", "EUR", "GBP", "HUF"}


class PdfStatementValidationError(ValueError):
    """Validation failure with actionable issues for a correction attempt."""

    def __init__(self, issues: list[str]) -> None:
        self.issues = tuple(issues)
        super().__init__(" ".join(issues))


def validate_statement_for_import(statement: PdfStatement) -> None:
    for value in (
        statement.openingBalance,
        statement.closingBalance,
        statement.totalDebits,
        statement.totalCredits,
    ):
        if value is not None and (
            abs(value) > DOTNET_DECIMAL_MAX or value.as_tuple().exponent < -28
        ):
            raise ValueError("The statement contains an invalid balance or total.")

    if statement.statementCurrency not in SUPPORTED_CURRENCIES:
        raise ValueError("The statement currency is missing or unsupported.")

    debits = Decimal("0")
    credits = Decimal("0")
    for index, transaction in enumerate(statement.transactions, start=1):
        if not transaction.description.strip() or len(transaction.description) > 500:
            raise ValueError(f"Transaction {index} has a missing or invalid description.")

        try:
            parsed_date = datetime.strptime(transaction.date, "%Y-%m-%d")
        except ValueError as error:
            raise ValueError(f"Transaction {index} has an invalid date.") from error
        if parsed_date.date().isoformat() != transaction.date:
            raise ValueError(f"Transaction {index} has an invalid date.")

        if transaction.currency != statement.statementCurrency:
            raise ValueError(f"Transaction {index} has a missing or unsupported currency.")

        amount = transaction.signedAmount
        if (
            amount == 0
            or abs(amount) > MAX_TRANSACTION_AMOUNT
            or amount != amount.quantize(Decimal("0.0001"))
        ):
            raise ValueError(f"Transaction {index} has an invalid amount.")

        if transaction.pageNumber < 1:
            raise ValueError(f"Transaction {index} has an invalid page number.")

        if amount < 0:
            debits += abs(amount)
        else:
            credits += amount

    issues: list[str] = []
    if statement.totalDebits is not None and statement.totalDebits != debits:
        issues.append(
            f"The statement reports totalDebits={statement.totalDebits}, "
            f"but the extracted transactions sum to {debits}."
        )
    if statement.totalCredits is not None and statement.totalCredits != credits:
        issues.append(
            f"The statement reports totalCredits={statement.totalCredits}, "
            f"but the extracted transactions sum to {credits}."
        )
    if statement.openingBalance is not None and statement.closingBalance is not None:
        expected_closing_balance = statement.openingBalance + credits - debits
        if expected_closing_balance != statement.closingBalance:
            issues.append(
                f"Opening balance {statement.openingBalance} plus credits {credits} "
                f"minus debits {debits} gives {expected_closing_balance}, but the "
                f"extracted closing balance is {statement.closingBalance}."
            )
    if issues:
        raise PdfStatementValidationError(issues)
