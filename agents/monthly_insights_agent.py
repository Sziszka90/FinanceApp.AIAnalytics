from typing import Any

from langchain_core.tools import BaseTool

from models.MonthlyInsightsRequest import MonthlyInsightsRequest
from models.MonthlyInsightsResponse import MonthlyInsightsContent
from agents.agent_factory import create_agent_with_prompt_cache, create_azure_openai_model
from agents.prompts import PromptService
from services.protocols.prompt_service import PromptServiceProtocol


class MonthlyInsightsAgent:
    """Ask the model for insight cards after it reads monthly transaction context."""

    def __init__(self, prompt_service: PromptServiceProtocol | None = None) -> None:
        self.prompt_service = prompt_service or PromptService()
        self.model = create_azure_openai_model()

    async def generate(
        self,
        request: MonthlyInsightsRequest,
        tools: list[BaseTool],
    ) -> MonthlyInsightsContent:
        agent = create_agent_with_prompt_cache(
            model=self.model,
            tools=tools,
            system_prompt=self.prompt_service.get_monthly_insights_system_prompt(),
            response_format=MonthlyInsightsContent,
        )
        result = await agent.ainvoke(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": (
                            f"Analyze transactions for {request.year}-{request.month:02d}. "
                            f"Retrieve the selected month and {request.lookback_months} "
                            "preceding complete months using the monthly transaction context tool. "
                            "Return evidence-based insight cards in the required schema."
                        ),
                    }
                ]
            },
            config={"recursion_limit": 12},
        )

        context_tool_messages = [
            message for message in result.get("messages", [])
            if getattr(message, "type", None) == "tool"
            and getattr(message, "name", None) == "get_monthly_transaction_context"
        ]
        if not context_tool_messages:
            raise ValueError("The monthly transaction context tool was not called")
        if any(getattr(message, "status", None) == "error" for message in context_tool_messages):
            raise ValueError("The monthly transaction context tool returned an error")

        content: Any = result.get("structured_response")
        if isinstance(content, MonthlyInsightsContent):
            return content
        return MonthlyInsightsContent.model_validate(content)
