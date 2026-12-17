from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PricePoint(BaseModel):
    date: date
    close: float = Field(gt=0)
    volume: int = Field(default=0, ge=0)


class InvestmentAnalysisJob(BaseModel):
    correlation_id: str
    analysis_id: str
    user_id: str
    symbol: str
    company_name: str
    benchmark_symbol: str = "SPY"
    period: str = "30D"
    cutoff_date: date
    instrument_prices: list[PricePoint]
    benchmark_prices: list[PricePoint]
    sector_symbol: str | None = None
    sector_prices: list[PricePoint] = Field(default_factory=list)
    cik: str | None = None
    data_source: str = "SyntheticDemo"
    data_freshness: datetime | None = None


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    evidence_ids: list[str] = Field(default_factory=list)


class EvidenceSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_type: str | None = None
    title: str | None = None
    url: str | None = None
    published_at: str | None = None
    filed_at: str | None = None
    event_date: str | None = None
    form: str | None = None


class InvestmentAnalysisReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: str
    company_name: str
    start_date: date
    end_date: date
    data_freshness: datetime
    instrument_return_pct: float | None = None
    benchmark_return_pct: float | None = None
    excess_return_percentage_points: float | None = None
    sector_return_pct: float | None = None
    annualized_volatility_pct: float | None = None
    maximum_drawdown_pct: float | None = None
    aligned_trading_days: int = Field(default=0, ge=0)
    executive_summary: str
    market_analysis: str
    news_analysis: str = "No verified news evidence available."
    financial_analysis: str = "No verified filing evidence available."
    technical_analysis: str
    potential_catalysts: list[Finding] = Field(default_factory=list)
    bullish_factors: list[Finding] = Field(default_factory=list)
    bearish_factors: list[Finding] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    outlook: Literal["Bullish", "Neutral", "Bearish", "InsufficientEvidence"] = "InsufficientEvidence"
    evidence_strength: Literal["Low", "Medium", "High"] = "Low"
    missing_information: list[str] = Field(default_factory=list)
    sources: list[EvidenceSource] = Field(default_factory=list)


class InvestmentAnalysisResult(BaseModel):
    correlation_id: str
    analysis_id: str
    user_id: str
    success: bool
    report: InvestmentAnalysisReport | None = None
    error: str | None = None
