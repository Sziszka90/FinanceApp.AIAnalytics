import asyncio
import json
import logging
from calendar import monthrange
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from fastapi import HTTPException, status
from fastmcp import Client
from mcp.types import CallToolResult, TextContent

from agents.purchase_planning.agent import PurchasePlanningAgent
from config.settings import get_settings
from models.purchase_plan import PurchasePlanRequest, PurchasePlanResponse


LOGGER = logging.getLogger(__name__)
CENT = Decimal('0.01')
DAYS_PER_MONTH = Decimal('30.4375')


def field(obj: dict, name: str):
    return obj.get(name, obj.get(name[0].upper() + name[1:]))


def round_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def as_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(value[:10])


def add_months(day: date, months: int) -> date | None:
    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    if year > date.max.year:
        return None
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def planning_context(result: CallToolResult) -> dict:
    if result.is_error:
        raise ValueError('Planning context tool returned an error')
    context = result.structured_content
    if context is None:
        text = '\n'.join(block.text for block in result.content if isinstance(block, TextContent))
        context = json.loads(text) if text else None
    if isinstance(context, dict) and 'result' in context:
        context = context['result']
    if not isinstance(context, dict):
        raise ValueError('Planning context tool returned no structured data')
    return context


class PurchasePlanningService:
    async def generate(self, request: PurchasePlanRequest, access_token: str) -> PurchasePlanResponse:
        today = datetime.now(timezone.utc).date()
        if request.purchase_date < today:
            raise HTTPException(status_code=422, detail='Purchase date must be today or later.')
        settings = get_settings()
        if not settings.mcp_api_base_url:
            raise HTTPException(status_code=503, detail='Purchase planning is not configured.')

        try:
            async with Client(settings.mcp_api_base_url, auth=access_token) as client:
                result = await client.call_tool_mcp(
                    'get_purchase_planning_context',
                    {'price': request.price, 'currency': request.currency},
                )
            response = self._calculate(request, planning_context(result), today)
        except HTTPException:
            raise
        except Exception as error:
            LOGGER.exception('Purchase planning failed')
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY,
                                detail='Purchase planning is temporarily unavailable.') from error

        try:
            async with asyncio.timeout(10):
                response.explanation = await PurchasePlanningAgent().explain(response)
        except Exception as error:
            LOGGER.warning('Purchase plan explanation unavailable (%s)', type(error).__name__)
        return response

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
        monthly_savings = round_money(surplus)
        balance = Decimal(str(field(context, 'balance')))
        converted_price = Decimal(str(field(context, 'convertedPrice')))
        now_balance = balance + surplus * max(0, (today - balance_as_of).days) / DAYS_PER_MONTH
        days_to_purchase = max(0, (request.purchase_date - balance_as_of).days)
        before = balance + surplus * days_to_purchase / DAYS_PER_MONTH
        after = round_money(before - converted_price)
        minimum_balance = request.minimum_balance
        shortfall = max(Decimal('0'), minimum_balance - after)
        can_buy = shortfall == 0
        saving_months = None
        affordable = None
        if shortfall > 0 and monthly_savings > 0:
            saving_months = int((shortfall / monthly_savings).to_integral_value(rounding=ROUND_CEILING))
            affordable = add_months(request.purchase_date, saving_months)
        currency = field(context, 'currency')
        explanation = (
            f'The purchase would leave an estimated {after:,.2f} {currency}. '
            f'Your minimum balance is {minimum_balance:,.2f} {currency}.'
        )
        age = (today - balance_as_of).days
        qualification = (f'Balance and transaction history are as of {balance_as_of.isoformat()} '
            f'({age} days old). Later activity is projected from {count} recorded months; '
            'this is an estimate, not a live bank balance.') if age > 30 else (
            f'Estimate uses {count} recorded months through {history_through.isoformat()}. '
            'The balance is a transaction-based estimate, not a live bank balance.')
        return PurchasePlanResponse(
            item=request.item.strip(), price=request.price, currency=request.currency,
            converted_price=float(round_money(converted_price)), balance_currency=currency,
            purchase_date=request.purchase_date, balance_as_of=balance_as_of,
            history_through=history_through, history_months=count,
            estimated_balance_now=float(round_money(now_balance)),
            estimated_balance_before_purchase=float(round_money(before)),
            estimated_balance_after_purchase=float(after),
            minimum_balance=float(minimum_balance),
            can_buy=can_buy,
            typical_monthly_income=float(round_money(income / count)),
            typical_monthly_spending=float(round_money(spending / count)),
            typical_monthly_surplus=float(monthly_savings),
            additional_savings_needed=float(shortfall),
            additional_saving_months=saving_months, earliest_affordable_date=affordable,
            qualification=qualification, explanation=explanation)
