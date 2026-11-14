import logging

from fastapi import HTTPException, status
from fastmcp import Client
from langchain.mcp import MCPAdapter
from langchain_core.tools import BaseTool

from config.settings import get_settings
from models.MonthlyInsightsRequest import MonthlyInsightsRequest
from models.MonthlyInsightsResponse import MonthlyInsightsResponse
from services.protocols.agent_service import AgentServiceProtocol


class MonthlyInsightsService:
    _MCP_TOOL_NAMES = {
        "get_monthly_transaction_context",
        "get_top_transaction_groups",
    }

    def __init__(self, agent_service: AgentServiceProtocol) -> None:
        self.agent_service = agent_service
        self.logger = logging.getLogger(__name__)

    async def generate(
        self,
        request: MonthlyInsightsRequest,
        access_token: str,
    ) -> MonthlyInsightsResponse:
        settings = get_settings()
        if not settings.mcp_api_base_url:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Monthly transaction analysis is not configured.",
            )

        try:
            client = Client(settings.mcp_api_base_url, auth=access_token)
            async with MCPAdapter(client) as adapter:
                discovered_tools = await adapter.list_tools()
                tools: list[BaseTool] = [
                    tool for tool in discovered_tools
                    if tool.name in self._MCP_TOOL_NAMES
                ]
                if not any(tool.name == "get_monthly_transaction_context" for tool in tools):
                    self.logger.error(
                        "The backend MCP server does not expose the monthly transaction tool"
                    )
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="Monthly transaction analysis is temporarily unavailable.",
                    )

                content = await self.agent_service.generate_monthly_insights(request, tools)

                return MonthlyInsightsResponse(
                    year=request.year,
                    month=request.month,
                    currency=content.currency,
                    insights=content.insights,
                )
        except HTTPException:
            raise
        except Exception as error:
            self.logger.exception(
                "Monthly insight generation failed for %04d-%02d (%s)",
                request.year,
                request.month,
                type(error).__name__,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Monthly transaction analysis is temporarily unavailable.",
            ) from error
