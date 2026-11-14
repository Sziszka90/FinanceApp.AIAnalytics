from typing import Protocol

from langchain_core.tools import BaseTool

from models.MonthlyInsightsRequest import MonthlyInsightsRequest
from models.MonthlyInsightsResponse import MonthlyInsightsContent


class AgentServiceProtocol(Protocol):
    async def match_transactions(
        self,
        correlation_id: str,
        transaction_names: list[str],
        transaction_group_names: list[str],
        user_id: str,
        categorization_rules: list[dict[str, str]] | None = None,
    ) -> None: ...

    async def generate_monthly_insights(
        self,
        request: MonthlyInsightsRequest,
        tools: list[BaseTool],
    ) -> MonthlyInsightsContent: ...
