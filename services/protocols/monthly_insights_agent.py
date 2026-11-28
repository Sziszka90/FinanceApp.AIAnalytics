from typing import Protocol

from langchain_core.tools import BaseTool

from models.MonthlyInsightsRequest import MonthlyInsightsRequest
from models.MonthlyInsightsResponse import MonthlyInsightsContent


class MonthlyInsightsAgentProtocol(Protocol):
    async def generate(
        self,
        request: MonthlyInsightsRequest,
        tools: list[BaseTool],
    ) -> MonthlyInsightsContent: ...
