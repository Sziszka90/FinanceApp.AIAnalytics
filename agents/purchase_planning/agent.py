from langchain_core.messages import HumanMessage, SystemMessage

from agents.prompts import PromptService
from factories.agent_factory import create_azure_openai_model
from models.purchase_plan import PurchasePlanExplanation, PurchasePlanResponse
from services.protocols.prompt_service import PromptServiceProtocol


class PurchasePlanningAgent:
    """Explain a completed estimate using the calculated figures."""

    def __init__(self, prompt_service: PromptServiceProtocol | None = None) -> None:
        self.prompt_service = prompt_service or PromptService()
        self.model = create_azure_openai_model()

    async def explain(self, plan: PurchasePlanResponse) -> str:
        summary = plan.model_dump_json(
            by_alias=True,
            include={
                "purchase_date", "balance_currency", "estimated_balance_after_purchase",
                "minimum_balance", "can_buy", "typical_monthly_surplus",
                "additional_savings_needed", "additional_saving_months", "earliest_affordable_date",
            },
        )
        result = await self.model.with_structured_output(
            PurchasePlanExplanation, method="function_calling"
        ).ainvoke([
            SystemMessage(content=self.prompt_service.get_purchase_planning_system_prompt()),
            HumanMessage(content=self.prompt_service.get_purchase_planning_user_prompt(summary)),
        ])
        return PurchasePlanExplanation.model_validate(result).explanation
