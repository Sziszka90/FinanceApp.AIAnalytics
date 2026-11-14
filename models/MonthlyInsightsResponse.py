from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


InsightCategory = Literal[
    "unusual_transaction",
    "additional_income",
    "spending_exceeds_income",
    "spending_change",
    "recurring_payment",
    "positive_pattern",
]

InsightSeverity = Literal["info", "notice", "attention"]


class MonthlyInsightCard(BaseModel):
    category: InsightCategory
    severity: InsightSeverity = "info"
    title: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=320)
    transaction_ids: list[UUID] = Field(default_factory=list, alias="transactionIds", max_length=20)
    amount: float | None = None
    currency: str | None = Field(default=None, max_length=3)

    model_config = ConfigDict(populate_by_name=True)


class MonthlyInsightsContent(BaseModel):
    currency: str | None = Field(default=None, max_length=3)
    insights: list[MonthlyInsightCard] = Field(default_factory=list, max_length=3)


class MonthlyInsightsResponse(BaseModel):
    year: int
    month: int
    currency: str | None = Field(default=None, max_length=3)
    insights: list[MonthlyInsightCard] = Field(default_factory=list, max_length=3)
    is_ai_generated: Literal[True] = Field(default=True, alias="isAiGenerated")

    model_config = ConfigDict(populate_by_name=True)
