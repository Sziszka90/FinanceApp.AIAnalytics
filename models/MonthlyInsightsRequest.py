from pydantic import BaseModel, ConfigDict, Field


class MonthlyInsightsRequest(BaseModel):
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    lookback_months: int = Field(default=6, ge=1, le=12, alias="lookbackMonths")

    model_config = ConfigDict(populate_by_name=True)
