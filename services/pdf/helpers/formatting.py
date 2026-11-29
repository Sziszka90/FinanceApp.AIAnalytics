from models.pdf_statement import PdfStatement


def statement_summary(statement: PdfStatement) -> str:
    return (
        f"currency={statement.statementCurrency}, "
        f"transactions={len(statement.transactions)}, "
        f"openingBalance={statement.openingBalance}, "
        f"closingBalance={statement.closingBalance}, "
        f"totalDebits={statement.totalDebits}, "
        f"totalCredits={statement.totalCredits}"
    )


def statement_data(statement: PdfStatement) -> dict:
    data = statement.model_dump(mode="json")
    for output_transaction, transaction in zip(data["transactions"], statement.transactions):
        output_transaction["signedAmount"] = format(transaction.signedAmount, "f")
    for field_name in ("openingBalance", "closingBalance", "totalDebits", "totalCredits"):
        value = getattr(statement, field_name)
        if value is not None:
            data[field_name] = format(value, "f")
    return data
