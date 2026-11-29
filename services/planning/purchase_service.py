import logging
from calendar import monthrange
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from fastapi import HTTPException, status
from fastmcp import Client
from langchain.mcp import MCPAdapter

from agents.purchase_planning_agent import PurchasePlanningAgent
from config.settings import get_settings
from models.purchase_plan import PurchasePlanRequest, PurchasePlanResponse


LOGGER = logging.getLogger(__name__)
CENT = Decimal('0.01')


def field(obj: dict, name: str):
    return obj.get(name, obj.get(name[0].upper() + name[1:]))


def money(value: Decimal) -> float:
    return float(value.quantize(CENT, rounding=ROUND_HALF_UP))


def as_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(value[:10])


def add_months(day: date, months: int) -> date:
    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


class PurchasePlanningService:
    async def generate(self, request: PurchasePlanRequest, access_token: str) -> PurchasePlanResponse:
        today = datetime.now(timezone.utc).date()
        if request.purchase_date < today:
            raise HTTPException(status_code=422, detail='Purchase date must be today or later.')
        settings = get_settings()
        if not settings.mcp_api_base_url:
            raise HTTPException(status_code=503, detail='Purchase planning is not configured.')

        try:
            client = Client(settings.mcp_api_base_url, auth=access_token)
            async with MCPAdapter(client) as adapter:
                tools = [tool for tool in await adapter.list_tools()
                         if tool.name == 'get_purchase_planning_context']
                if not tools:
                    raise ValueError('Planning context tool is unavailable')
                assessment, context = await PurchasePlanningAgent().assess(
                    item=request.item,
                    price=request.price,
                    currency=request.currency,
                    purchase_date=request.purchase_date.isoformat(),
                    tools=tools,
                )
            response = self._calculate(request, context, today)
            reserve = money(Decimal(str(assessment.recommended_reserve)))
            response.recommended_reserve = reserve
            response.can_buy = response.estimated_balance_after_purchase >= reserve
            response.explanation = assessment.explanation
            if not response.can_buy and response.typical_monthly_surplus > 0:
                months_to_reserve = (
                    Decimal(str(reserve - response.estimated_balance_after_purchase))
                    / Decimal(str(response.typical_monthly_surplus))
                )
                response.additional_saving_months = int(
                    months_to_reserve.to_integral_value(rounding=ROUND_CEILING)
                )
                response.earliest_affordable_date = add_months(
                    request.purchase_date, response.additional_saving_months
                )
            return response
        except HTTPException:
            raise
        except Exception as error:
            LOGGER.exception('Purchase planning failed')
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY,
                                detail='Purchase planning is temporarily unavailable.') from error

    def _calculate(self, request: PurchasePlanRequest, context: dict,
                   today: date) -> PurchasePlanResponse:
        transactions = field(context, 'transactions') or []
        if not transactions:
            raise ValueError('No transaction history is available')
        balance_as_of = as_date(field(context, 'balanceAsOf'))
        history_through = as_date(field(transactions[-1], 'date'))
        count = int(field(context, 'historyMonths') or 3)
        income = sum((Decimal(str(field(t, 'amount'))) for t in transactions
                      if field(t, 'type') == 'Income'), Decimal(0))
        spending = sum((Decimal(str(field(t, 'amount'))) for t in transactions
                        if field(t, 'type') == 'Expense'), Decimal(0))
        surplus = (income - spending) / count
        balance = Decimal(str(field(context, 'balance')))
        converted_price = Decimal(str(field(context, 'convertedPrice')))
        now_balance = balance + surplus * Decimal(max(0, (today - balance_as_of).days)) / Decimal('30.4375')
        before = balance + surplus * Decimal(max(0, (request.purchase_date - balance_as_of).days)) / Decimal('30.4375')
        after = before - converted_price
        saving_months = None
        affordable = None
        if after < 0 and surplus > 0:
            saving_months = int((-after / surplus).to_integral_value(rounding=ROUND_CEILING))
            affordable = add_months(request.purchase_date, saving_months)
        age = (today - balance_as_of).days
        qualification = (f'Balance and transaction history are as of {balance_as_of.isoformat()} '
            f'({age} days old). Later activity is projected from {count} recorded months; '
            'this is an estimate, not a live bank balance.') if age > 30 else (
            f'Estimate uses {count} recorded months through {history_through.isoformat()}. '
            'The balance is a transaction-based estimate, not a live bank balance.')
        return PurchasePlanResponse(
            item=request.item.strip(), price=request.price, currency=request.currency,
            converted_price=money(converted_price), balance_currency=field(context, 'currency'),
            purchase_date=request.purchase_date, balance_as_of=balance_as_of,
            history_through=history_through, history_months=count,
            estimated_balance_now=money(now_balance),
            estimated_balance_before_purchase=money(before),
            estimated_balance_after_purchase=money(after),
            recommended_reserve=0.0,
            can_buy=False,
            typical_monthly_income=money(income / count),
            typical_monthly_spending=money(spending / count),
            typical_monthly_surplus=money(surplus),
            additional_saving_months=saving_months, earliest_affordable_date=affordable,
            qualification=qualification, explanation=qualification)

