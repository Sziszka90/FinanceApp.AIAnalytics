from typing import Protocol

from langchain_core.tools import BaseTool

from models.monthly_insights_request import MonthlyInsightsRequest
from models.monthly_insights_response import MonthlyInsightsContent


class MonthlyInsightsAgentProtocol(Protocol):
    async def generate(
        self,
        request: MonthlyInsightsRequest,
        tools: list[BaseTool],
    ) -> MonthlyInsightsContent: ...
