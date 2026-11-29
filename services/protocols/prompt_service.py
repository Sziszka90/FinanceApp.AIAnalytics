from typing import Protocol


class PromptServiceProtocol(Protocol):
    def get_matched_transactions_prompt(
        self,
        transaction_names: list[str],
        transaction_group_names: list[str],
        categorization_rules: list[dict[str, str]] | None = None,
    ) -> str: ...

    def get_pdf_import_system_prompt(self) -> str: ...

    def get_pdf_import_user_prompt(
        self,
        custom_prompt: str | None = None,
        validation_feedback: str | None = None,
        repair_focus: str | None = None,
    ) -> str: ...

    def get_pdf_repair_system_prompt(self) -> str: ...

    def get_pdf_repair_user_prompt(
        self, validation_feedback: str, statement_summary: str
    ) -> str: ...

    def get_monthly_insights_system_prompt(self) -> str: ...

    def get_monthly_insights_user_prompt(
        self, year: int, month: int, lookback_months: int
    ) -> str: ...

    def get_purchase_planning_system_prompt(self) -> str: ...

    def get_purchase_planning_user_prompt(
        self, item: str, price: float, currency: str, purchase_date: str
    ) -> str: ...
