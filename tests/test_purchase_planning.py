from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from mcp.types import CallToolResult

from models.purchase_plan import PurchasePlanRequest
from services.purchase_planning import service as purchase_service
from services.purchase_planning.service import PurchasePlanningService


def purchase_context(today: date, spending: int = 1700) -> dict:
    return {
        "currency": "EUR",
        "balance": 1000,
        "balanceAsOf": today.isoformat(),
        "historyMonths": 1,
        "convertedPrice": 500,
        "transactions": [
            {"type": "Income", "amount": 2000, "date": today.isoformat()},
            {"type": "Expense", "amount": spending, "date": today.isoformat()},
        ],
    }


@pytest.mark.parametrize(
    ("minimum", "spending", "can_buy", "shortfall", "months", "earliest_date"),
    [
        (500, 1700, True, 0, None, None),
        (1100, 1700, False, 600, 2, date(2026, 3, 31)),
        (1100, 2100, False, 600, None, None),
    ],
)
def test_purchase_plan_uses_user_minimum_and_monthly_savings(
    minimum: int, spending: int, can_buy: bool, shortfall: int,
    months: int | None, earliest_date: date | None,
) -> None:
    today = date(2026, 1, 31)
    request = PurchasePlanRequest(
        item="Shoes", price=500, currency="EUR", purchaseDate=today, minimumBalance=minimum
    )

    plan = PurchasePlanningService()._calculate(request, purchase_context(today, spending), today)

    assert plan.minimum_balance == minimum
    assert plan.estimated_balance_after_purchase == 500
    assert plan.typical_monthly_surplus == 2000 - spending
    assert plan.can_buy is can_buy
    assert plan.additional_savings_needed == shortfall
    assert plan.additional_saving_months == months
    assert plan.earliest_affordable_date == earliest_date


def test_future_purchase_compares_minimum_to_projected_balance() -> None:
    today = date(2026, 1, 1)
    request = PurchasePlanRequest(
        item="Shoes", price=500, currency="EUR", purchaseDate=date(2026, 2, 1), minimumBalance=800
    )

    plan = PurchasePlanningService()._calculate(request, purchase_context(today), today)

    assert plan.estimated_balance_now == 1000
    assert plan.estimated_balance_after_purchase == 805.54
    assert plan.can_buy is True
    assert plan.additional_savings_needed == 0


async def test_purchase_plan_uses_request_price_and_returns_when_ai_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    today = datetime.now(timezone.utc).date()
    request = PurchasePlanRequest(
        item="Shoes", price=600, currency="USD", purchaseDate=today, minimumBalance=1100
    )
    tool = AsyncMock(return_value=CallToolResult(content=[], structuredContent=purchase_context(today)))
    client = MagicMock()
    client.__aenter__.return_value = SimpleNamespace(call_tool_mcp=tool)
    connect = Mock(return_value=client)
    explain = AsyncMock(side_effect=RuntimeError("AI unavailable"))
    monkeypatch.setattr(
        purchase_service, "get_settings",
        lambda: SimpleNamespace(mcp_api_base_url="https://example.test/mcp"),
    )
    monkeypatch.setattr(purchase_service, "Client", connect)
    monkeypatch.setattr(
        purchase_service, "PurchasePlanningAgent", lambda: SimpleNamespace(explain=explain)
    )

    plan = await PurchasePlanningService().generate(request, "user-token")

    connect.assert_called_once_with("https://example.test/mcp", auth="user-token")
    tool.assert_awaited_once_with("get_purchase_planning_context", {"price": 600, "currency": "USD"})
    explain.assert_awaited_once_with(plan)
    assert plan.converted_price == 500
    assert plan.additional_savings_needed == 600
    assert plan.additional_saving_months == 2
    assert plan.can_buy is False
    assert "1,100.00 EUR" in plan.explanation
    assert plan.model_dump(by_alias=True)["recommendedReserve"] == plan.minimum_balance
