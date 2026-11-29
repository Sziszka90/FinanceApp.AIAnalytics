from dataclasses import dataclass


@dataclass
class TransactionMatchValidationState:
    expected_transaction_names: set[str]
    allowed_group_names: set[str]
    max_retries: int = 3
    attempts: int = 0
    validated_transactions: dict[str, str] | None = None
