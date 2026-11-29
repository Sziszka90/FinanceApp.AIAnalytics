import json
from typing import Any

from langchain_core.tools import BaseTool

from factories.agent_factory import create_agent_with_prompt_cache, create_azure_openai_model
from agents.prompts import PromptService
from models.purchase_plan import PurchasePlanAssessment
from services.protocols.prompt_service import PromptServiceProtocol


class PurchasePlanningAgent:
    """Assesses a purchase reserve using read-only financial context."""

    def __init__(self, prompt_service: PromptServiceProtocol | None = None) -> None:
        self.prompt_service = prompt_service or PromptService()
        self.model = create_azure_openai_model()

    async def assess(
        self,
        *,
        item: str,
        price: float,
        currency: str,
        purchase_date: str,
        tools: list[BaseTool],
    ) -> tuple[PurchasePlanAssessment, dict[str, Any]]:
        agent = create_agent_with_prompt_cache(
            model=self.model,
            tools=tools,
            system_prompt=self.prompt_service.get_purchase_planning_system_prompt(),
            response_format=PurchasePlanAssessment,
        )
        result = await agent.ainvoke(
            {
                'messages': [{
                    'role': 'user',
                    'content': self.prompt_service.get_purchase_planning_user_prompt(
                        item,
                        price,
                        currency,
                        purchase_date,
                    ),
                }]
            },
        )
        context_tool_calls = [
            message for message in result.get('messages', [])
            if getattr(message, 'name', None) == 'get_purchase_planning_context'
            and getattr(message, 'type', None) == 'tool'
        ]
        if len(context_tool_calls) != 1:
            raise ValueError('Planning context tool must be called exactly once')
        tool_message = context_tool_calls[0]
        if getattr(tool_message, 'status', None) == 'error':
            raise ValueError('Planning context tool returned an error')
        context = self._extract_context(tool_message)
        content = result.get('structured_response')
        assessment = (
            content if isinstance(content, PurchasePlanAssessment)
            else PurchasePlanAssessment.model_validate(content)
        )
        return assessment, context

    @staticmethod
    def _extract_context(message: Any) -> dict[str, Any]:
        artifact = getattr(message, 'artifact', None)
        context = artifact.get('structured_content') if isinstance(artifact, dict) else None
        if context is None:
            content = getattr(message, 'content', None)
            if isinstance(content, str):
                context = json.loads(content)
            elif isinstance(content, list):
                text = '\n'.join(
                    block['text'] for block in content
                    if isinstance(block, dict) and block.get('type') == 'text'
                )
                context = json.loads(text) if text else None
        if hasattr(context, 'model_dump'):
            context = context.model_dump(mode='json', by_alias=True)
        if isinstance(context, dict) and 'result' in context:
            context = context['result']
        if not isinstance(context, dict):
            raise ValueError('Planning context tool returned no structured data')
        return context
