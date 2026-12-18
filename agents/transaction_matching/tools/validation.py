from langchain.tools import tool
from langchain_core.tools import BaseTool

from agents.transaction_matching.models.validation_state import TransactionMatchValidationState


def create_transaction_match_validation_tool(
    state: TransactionMatchValidationState,
) -> BaseTool:
    @tool
    def validate_transaction_matches(transactions: dict[str, str]) -> str:
        """Check every proposed transaction mapping against the request's names and groups."""
        max_attempts = state.max_retries + 1
        if state.validated_transactions is not None:
            return "A valid mapping has already been accepted. Return that exact mapping."

        if state.attempts >= max_attempts:
            return (
                f"Validation limit reached after {state.max_retries} retries. "
                "Do not submit another mapping."
            )

        state.attempts += 1
        transaction_names = set(transactions)
        missing = state.expected_transaction_names - transaction_names
        unexpected = transaction_names - state.expected_transaction_names
        invalid_groups = set(transactions.values()) - state.allowed_group_names

        issues = []
        if missing:
            issues.append("Missing transaction names: " + ", ".join(sorted(missing)))
        if unexpected:
            issues.append("Unexpected transaction names: " + ", ".join(sorted(unexpected)))
        if invalid_groups:
            issues.append("Groups not in the allowed list: " + ", ".join(sorted(invalid_groups)))

        if issues:
            retries_remaining = max_attempts - state.attempts
            if retries_remaining == 0:
                return (
                    f"Final validation attempt {state.attempts} of {max_attempts} failed; "
                    "no retries remain. Do not submit another mapping. Issues: "
                    + " ".join(issues)
                )
            return (
                f"Validation attempt {state.attempts} of {max_attempts} failed. "
                f"You have {retries_remaining} correction retries remaining. "
                "Correct these issues and submit a revised mapping: " + " ".join(issues)
            )

        state.validated_transactions = dict(transactions)
        return "Validation passed. Return this exact transaction mapping."

    return validate_transaction_matches
