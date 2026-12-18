import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from agents.investments.tools.helpers.evidence import collect_tool_evidence, validate_report_evidence
from agents.investments.tools.helpers.metrics import aligned_returns, price_return, risk_metrics
from models.investment_analysis import PricePoint
from models.investment_analysis import InvestmentAnalysisJob
from agents.investments.analysis_graph import build_graph

SCENARIOS = json.loads((Path(__file__).parent / "fixtures" / "investment_scenarios.json").read_text())


def points(scenario: dict, key: str) -> list[PricePoint]:
    return [PricePoint(date=day, close=close) for day, close in zip(scenario["dates"], scenario[key])]


def test_earnings_underperformance_uses_aligned_price_returns() -> None:
    case = SCENARIOS["earnings_driven_underperformance"]
    stock, benchmark = aligned_returns(points(case, "instrument_close"), points(case, "benchmark_close"))
    assert round(stock, 2) == -10.0
    assert round(benchmark, 2) == 2.0
    assert round(stock - benchmark, 2) == -12.0


def test_split_adjusted_series_does_not_count_mechanical_split_as_loss() -> None:
    case = SCENARIOS["stock_split"]
    assert round(price_return(points(case, "instrument_close")), 2) == 2.0


def test_unknown_catalyst_forces_insufficient_evidence() -> None:
    report = {
        "sources": [], "outlook": "Bearish", "evidence_strength": "High",
        "missing_information": [], "potential_catalysts": [], "bullish_factors": [], "bearish_factors": [],
    }
    validated = validate_report_evidence(report, SCENARIOS["unknown_catalyst"]["evidence"], date(2026, 5, 6))
    assert validated["outlook"] == "InsufficientEvidence"
    assert validated["evidence_strength"] == "Low"


def test_future_source_is_excluded_from_evidence_and_report() -> None:
    future = {"source_id": "future", "published_at": "2026-06-02T09:00:00Z", "url": "https://example.test/news"}
    message = SimpleNamespace(type="tool", content=json.dumps([future]))
    evidence = collect_tool_evidence([message], date(2026, 6, 1))
    assert evidence == []
    report = {
        "sources": [{"source_id": "future"}], "outlook": "Bullish", "evidence_strength": "High",
        "missing_information": [], "potential_catalysts": [{"evidence_ids": ["future"]}],
        "bullish_factors": [], "bearish_factors": [],
    }
    validated = validate_report_evidence(report, evidence, date(2026, 6, 1))
    assert validated["sources"] == []
    assert validated["potential_catalysts"][0]["evidence_ids"] == []
    assert validated["outlook"] == "InsufficientEvidence"


def test_risk_metrics_are_deterministic() -> None:
    scenario = SCENARIOS["unknown_catalyst"]
    volatility, drawdown = risk_metrics(points(scenario, "instrument_close"))
    assert volatility is not None and volatility > 0
    assert drawdown is not None and drawdown < 0


@pytest.mark.asyncio
async def test_graph_searches_both_sources_and_reports_unavailable(monkeypatch) -> None:
    import agents.investments.analysis_graph as graph

    news = SimpleNamespace(name="get_company_news", ainvoke=AsyncMock(side_effect=RuntimeError("offline")))
    filings = SimpleNamespace(name="get_company_filings", ainvoke=AsyncMock(return_value=[]))
    monkeypatch.setattr(graph, "create_investment_tools", lambda job: [news, filings])
    monkeypatch.setattr(graph, "get_settings", lambda: SimpleNamespace(massive_api_key="configured"))
    monkeypatch.setattr(graph, "_sec_user_agent", lambda: "app contact@domain.test")
    agent = SimpleNamespace(ainvoke=AsyncMock(return_value={"messages": []}))
    monkeypatch.setattr(graph, "create_deep_agent", lambda **kwargs: agent)
    report = {
        "symbol": "TEST", "company_name": "Test", "start_date": "2026-05-01", "end_date": "2026-05-06",
        "data_freshness": "2026-05-06T00:00:00Z", "executive_summary": "Summary",
        "market_analysis": "Market", "technical_analysis": "Technical",
    }
    model = SimpleNamespace(with_structured_output=lambda _: SimpleNamespace(ainvoke=AsyncMock(return_value=report)))
    monkeypatch.setattr(graph, "create_azure_openai_model", lambda: model)
    case = SCENARIOS["earnings_driven_underperformance"]
    job = InvestmentAnalysisJob(correlation_id="1", analysis_id="2", user_id="user", symbol="TEST",
        company_name="Test", cik="123", cutoff_date=date(2026, 5, 6),
        instrument_prices=points(case, "instrument_close"), benchmark_prices=points(case, "benchmark_close"))
    result = await build_graph().ainvoke({"job": job})
    news.ainvoke.assert_awaited_once()
    filings.ainvoke.assert_awaited_once()
    assert "unavailable" in result["report"]["news_analysis"]
    assert "No relevant filings" in result["report"]["financial_analysis"]
