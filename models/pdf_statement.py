from decimal import Decimal

from pydantic import BaseModel, Field


class PdfTransaction(BaseModel):
    description: str = Field(
        min_length=1,
        description="Meaningful transaction or merchant description from the statement.",
    )
    details: str | None = Field(
        description="Additional transaction details or payment message, or null if unavailable.",
    )
    date: str = Field(description="Booking or posting date in YYYY-MM-DD format.")
    signedAmount: Decimal = Field(
        description=(
            "Exact transaction amount as a decimal string; negative for money leaving "
            "the account and positive for money entering."
        ),
    )
    currency: str = Field(description="ISO 4217 currency code for this transaction.")
    reference: str | None = Field(
        description="Statement reference or transaction identifier, or null if unavailable.",
    )
    pageNumber: int = Field(
        ge=1,
        description="One-based page number where the transaction appears.",
    )


class PdfStatement(BaseModel):
    statementCurrency: str = Field(
        description="ISO 4217 currency code used by the statement account.",
    )
    openingBalance: Decimal | None = Field(
        description="Opening account balance as a decimal string, or null if not stated.",
    )
    closingBalance: Decimal | None = Field(
        description="Closing account balance as a decimal string, or null if not stated.",
    )
    totalDebits: Decimal | None = Field(
        description="Statement debit total as a positive decimal string, or null if not stated.",
    )
    totalCredits: Decimal | None = Field(
        description="Statement credit total as a positive decimal string, or null if not stated.",
    )
    transactions: list[PdfTransaction] = Field(
        min_length=1,
        max_length=500,
        description="All posted transactions in their order on the statement.",
    )


# Azure OpenAI strict structured outputs require every field to be listed as
# required; nullable values are represented with an anyOf schema.
NULLABLE_DECIMAL = {"anyOf": [{"type": "string"}, {"type": "null"}]}
NULLABLE_STRING = {"anyOf": [{"type": "string"}, {"type": "null"}]}

STATEMENT_SCHEMA = {
    "type": "object",
    "description": "Structured extraction of a bank statement and its posted transactions.",
    "properties": {
        "statementCurrency": {
            "type": "string",
            "description": "ISO 4217 currency code used by the statement account.",
        },
        "openingBalance": {
            **NULLABLE_DECIMAL,
            "description": "Opening account balance as a decimal string, or null if not stated.",
        },
        "closingBalance": {
            **NULLABLE_DECIMAL,
            "description": "Closing account balance as a decimal string, or null if not stated.",
        },
        "totalDebits": {
            **NULLABLE_DECIMAL,
            "description": "Statement debit total as a positive decimal string, or null if not stated.",
        },
        "totalCredits": {
            **NULLABLE_DECIMAL,
            "description": "Statement credit total as a positive decimal string, or null if not stated.",
        },
        "transactions": {
            "type": "array",
            "description": "All posted transactions in their order on the statement.",
            "items": {
                "type": "object",
                "properties": {
                    "description": {
                        "type": "string",
                        "description": "Meaningful transaction or merchant description from the statement.",
                    },
                    "details": {
                        **NULLABLE_STRING,
                        "description": "Additional transaction details or payment message, or null if unavailable.",
                    },
                    "date": {
                        "type": "string",
                        "description": "Booking or posting date in YYYY-MM-DD format.",
                    },
                    "signedAmount": {
                        "type": "string",
                        "description": (
                            "Exact transaction amount as a decimal string; negative for money "
                            "leaving the account and positive for money entering."
                        ),
                    },
                    "currency": {
                        "type": "string",
                        "description": "ISO 4217 currency code for this transaction.",
                    },
                    "reference": {
                        **NULLABLE_STRING,
                        "description": "Statement reference or transaction identifier, or null if unavailable.",
                    },
                    "pageNumber": {
                        "type": "integer",
                        "description": "One-based page number where the transaction appears.",
                    },
                },
                "required": [
                    "description",
                    "details",
                    "date",
                    "signedAmount",
                    "currency",
                    "reference",
                    "pageNumber",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": [
        "statementCurrency",
        "openingBalance",
        "closingBalance",
        "totalDebits",
        "totalCredits",
        "transactions",
    ],
    "additionalProperties": False,
}
