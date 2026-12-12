from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, computed_field


def camel(name: str) -> str:
    parts = name.split('_')
    return parts[0] + ''.join(part.title() for part in parts[1:])


class PurchasePlanRequest(BaseModel):
    item: str = Field(min_length=1, max_length=120)
    price: float = Field(gt=0, le=999_999_999_999.99)
    currency: str = Field(pattern='^(EUR|USD|GBP|HUF)$')
    purchase_date: date
    minimum_balance: Decimal = Field(
        default=Decimal("0"), ge=0, le=Decimal("999999999999.99"), decimal_places=2
    )
    model_config = ConfigDict(alias_generator=camel, populate_by_name=True)


class PurchasePlanExplanation(BaseModel):
    explanation: str = Field(min_length=1, max_length=500)
    model_config = ConfigDict(str_strip_whitespace=True)


class PurchasePlanResponse(BaseModel):
    item: str
    price: float
    currency: str
    converted_price: float
    balance_currency: str
    purchase_date: date
    balance_as_of: date
    history_through: date
    history_months: int
    estimated_balance_now: float
    estimated_balance_before_purchase: float
    estimated_balance_after_purchase: float
    minimum_balance: float
    can_buy: bool
    typical_monthly_income: float
    typical_monthly_spending: float
    typical_monthly_surplus: float
    additional_savings_needed: float
    additional_saving_months: int | None
    earliest_affordable_date: date | None
    qualification: str
    explanation: str
    model_config = ConfigDict(alias_generator=camel, populate_by_name=True)

    @computed_field(alias="recommendedReserve")  # type: ignore[prop-decorator]
    @property
    def recommended_reserve(self) -> float:
        """Keep older clients compatible with the purchase plan response."""
        return self.minimum_balance
