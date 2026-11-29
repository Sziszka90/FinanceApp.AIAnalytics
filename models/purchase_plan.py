from datetime import date

from pydantic import BaseModel, ConfigDict, Field


def camel(name: str) -> str:
    parts = name.split('_')
    return parts[0] + ''.join(part.title() for part in parts[1:])


class PurchasePlanRequest(BaseModel):
    item: str = Field(min_length=1, max_length=120)
    price: float = Field(gt=0, le=999_999_999_999.99)
    currency: str = Field(pattern='^(EUR|USD|GBP|HUF)$')
    purchase_date: date
    model_config = ConfigDict(alias_generator=camel, populate_by_name=True)


class PurchasePlanAssessment(BaseModel):
    recommended_reserve: float = Field(ge=0)
    explanation: str = Field(min_length=1, max_length=500)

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
    recommended_reserve: float
    can_buy: bool
    typical_monthly_income: float
    typical_monthly_spending: float
    typical_monthly_surplus: float
    additional_saving_months: int | None
    earliest_affordable_date: date | None
    qualification: str
    explanation: str
    model_config = ConfigDict(alias_generator=camel, populate_by_name=True)
