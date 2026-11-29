from agents.prompts.monthly_insights import (
    MONTHLY_INSIGHTS_SYSTEM_PROMPT,
    build_monthly_insights_user_prompt,
)
from agents.prompts.pdf_import import PDF_IMPORT_SYSTEM_PROMPT, build_pdf_import_user_prompt
from agents.prompts.pdf_repair import PDF_REPAIR_SYSTEM_PROMPT, build_pdf_repair_user_prompt
from agents.prompts.purchase_planning import (
    PURCHASE_PLANNING_SYSTEM_PROMPT,
    build_purchase_planning_user_prompt,
)
from agents.prompts.transaction_matching import build_transaction_matching_prompt
from services.protocols.prompt_service import PromptServiceProtocol


class PromptService(PromptServiceProtocol):
    """Facade for feature-specific prompt builders."""

    def get_matched_transactions_prompt(
        self,
        transaction_names: list[str],
        transaction_group_names: list[str],
        categorization_rules: list[dict[str, str]] | None = None,
    ) -> str:
        return build_transaction_matching_prompt(
            transaction_names, transaction_group_names, categorization_rules
        )

    def get_pdf_import_system_prompt(self) -> str:
        return PDF_IMPORT_SYSTEM_PROMPT

    def get_pdf_import_user_prompt(
        self,
        custom_prompt: str | None = None,
        validation_feedback: str | None = None,
        repair_focus: str | None = None,
    ) -> str:
        return build_pdf_import_user_prompt(custom_prompt, validation_feedback, repair_focus)

    def get_pdf_repair_system_prompt(self) -> str:
        return PDF_REPAIR_SYSTEM_PROMPT

    def get_pdf_repair_user_prompt(
        self, validation_feedback: str, statement_summary: str
    ) -> str:
        return build_pdf_repair_user_prompt(validation_feedback, statement_summary)

    def get_monthly_insights_system_prompt(self) -> str:
        return MONTHLY_INSIGHTS_SYSTEM_PROMPT

    def get_monthly_insights_user_prompt(
        self, year: int, month: int, lookback_months: int
    ) -> str:
        return build_monthly_insights_user_prompt(year, month, lookback_months)

    def get_purchase_planning_system_prompt(self) -> str:
        return PURCHASE_PLANNING_SYSTEM_PROMPT

    def get_purchase_planning_user_prompt(
        self, item: str, price: float, currency: str, purchase_date: str
    ) -> str:
        return build_purchase_planning_user_prompt(item, price, currency, purchase_date)
