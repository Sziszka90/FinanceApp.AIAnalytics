from langchain_core.tools import BaseTool

from agents.agent_factory import create_agent_with_prompt_cache, create_azure_openai_model
from agents.prompts import PromptService
from models.PurchasePlan import PurchasePlanExplanation
from services.protocols.prompt_service import PromptServiceProtocol


class PurchasePlanningAgent:
    """Explains a deterministic purchase estimate using read-only financial context."""

    def __init__(self, prompt_service: PromptServiceProtocol | None = None) -> None:
        self.prompt_service = prompt_service or PromptService()
        self.model = create_azure_openai_model()

    async def explain(self, item: str, price: float, currency: str, purchase_date: str,
                      tools: list[BaseTool]) -> PurchasePlanExplanation:
        agent = create_agent_with_prompt_cache(
            model=self.model,
            tools=tools,
            system_prompt=self.prompt_service.get_purchase_planning_system_prompt(),
            response_format=PurchasePlanExplanation,
        )
        result = await agent.ainvoke(
            {'messages': [{'role': 'user', 'content':
                f'Explain the estimate for {item}, price {price} {currency}, planned for {purchase_date}.'}]},
            config={'recursion_limit': 8},
        )
        if not any(getattr(message, 'name', None) == 'get_purchase_planning_context'
                   and getattr(message, 'type', None) == 'tool'
                   for message in result.get('messages', [])):
            raise ValueError('Planning context tool was not called')
        content = result.get('structured_response')
        return content if isinstance(content, PurchasePlanExplanation) else PurchasePlanExplanation.model_validate(content)
