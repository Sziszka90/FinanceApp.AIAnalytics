import asyncio
import html
import re

import httpx
from langchain_core.tools import tool

from config.settings import get_settings
from models.investment_analysis import InvestmentAnalysisJob
from services.investments.provider_rate_limit import wait_for_massive_slot


async def _massive_get(path: str, params: dict) -> dict:
    key = get_settings().massive_api_key
    if not key:
        return {}
    params["apiKey"] = key
    async with httpx.AsyncClient(timeout=15) as client:
        for attempt in range(3):
            await wait_for_massive_slot()
            response = await client.get(f"https://api.massive.com{path}", params=params)
            if response.status_code == 429 or response.status_code >= 500:
                if attempt < 2:
                    delay = response.headers.get("Retry-After")
                    await asyncio.sleep(float(delay) if delay and delay.isdigit() else 2 ** (attempt + 1))
                    continue
            response.raise_for_status()
            return response.json()
    return {}


def _sec_user_agent() -> str | None:
    user_agent = get_settings().sec_user_agent
    if not user_agent or "@" not in user_agent or any(domain in user_agent.lower() for domain in ("example.com", "example.org", "example.net")):
        return None
    return user_agent


def create_investment_tools(job: InvestmentAnalysisJob):
    """Build read-only research tools bound to the immutable request dates, symbol and CIK."""
    start_date, cutoff = job.instrument_prices[0].date, job.cutoff_date
    symbol, cik = job.symbol, job.cik

    @tool
    async def get_company_news() -> list[dict]:
        """Retrieve company news only for the analyzed symbol and snapshot date range."""
        payload = await _massive_get("/v2/reference/news", {
            "ticker": symbol, "published_utc.gte": start_date.isoformat(),
            "published_utc.lte": cutoff.isoformat(), "limit": 20,
        })
        return [{
            "source_id": str(item.get("id", item.get("article_url", ""))),
            "title": item.get("title"), "published_at": item.get("published_utc"),
            "url": item.get("article_url"), "description": item.get("description", "")[:1500],
        } for item in payload.get("results", []) if item.get("article_url")]

    @tool
    async def get_company_filings() -> list[dict]:
        """Retrieve official SEC filing metadata for this company before the analysis cutoff."""
        user_agent = _sec_user_agent()
        if not user_agent or not cik:
            return []
        padded = cik.strip().zfill(10)
        async with httpx.AsyncClient(timeout=15, headers={"User-Agent": user_agent}) as client:
            response = await client.get(f"https://data.sec.gov/submissions/CIK{padded}.json")
            response.raise_for_status()
            recent = response.json().get("filings", {}).get("recent", {})
            forms, filed_dates, accessions, documents = (
                recent.get(key, []) for key in ("form", "filingDate", "accessionNumber", "primaryDocument")
            )
            filings = []
            for form, filed, accession, document in zip(forms, filed_dates, accessions, documents):
                if form not in {"10-K", "10-Q", "8-K"} or not start_date.isoformat() <= filed <= cutoff.isoformat():
                    continue
                filings.append({
                    "source_id": accession, "accession_number": accession, "form": form,
                    "filed_at": filed, "url": _filing_url(padded, accession, document),
                })
            return filings[:20]

    @tool
    async def get_earnings_report(accession_number: str) -> dict:
        """Read a bounded original SEC document only after verifying its filing date against this cutoff."""
        user_agent = _sec_user_agent()
        if not user_agent or not cik:
            return {"available": False, "reason": "A valid SEC contact User-Agent and company CIK are required."}
        padded = cik.strip().zfill(10)
        async with httpx.AsyncClient(timeout=20, headers={"User-Agent": user_agent}) as client:
            response = await client.get(f"https://data.sec.gov/submissions/CIK{padded}.json")
            response.raise_for_status()
            recent = response.json().get("filings", {}).get("recent", {})
            accessions, filed_dates, forms, documents = (
                recent.get(key, []) for key in ("accessionNumber", "filingDate", "form", "primaryDocument")
            )
            match = next(((filed, form, document) for accession, filed, form, document
                          in zip(accessions, filed_dates, forms, documents)
                          if accession == accession_number), None)
            if not match:
                return {"available": False, "reason": "The accession number was not found for this company."}
            filed, form, document = match
            if filed > cutoff.isoformat() or filed < start_date.isoformat() or form not in {"10-K", "10-Q", "8-K"}:
                return {"available": False, "reason": "The filing is outside the permitted analysis window."}
            filing_url = _filing_url(padded, accession_number, document)
            chunks, size = [], 0
            async with client.stream("GET", filing_url) as filing:
                filing.raise_for_status()
                async for chunk in filing.aiter_bytes():
                    remaining = 500_000 - size
                    if remaining <= 0:
                        break
                    chunks.append(chunk[:remaining])
                    size += min(len(chunk), remaining)
        body = b"".join(chunks).decode("utf-8", errors="replace")
        text = html.unescape(re.sub(r"<[^>]+>", " ", body))
        text = re.sub(r"\s+", " ", text)[:30_000]
        return {"available": True, "source_id": accession_number, "form": form, "filed_at": filed,
                "url": filing_url, "content_excerpt": text}

    @tool
    async def get_company_financials() -> dict:
        """Retrieve recent SEC company facts filed no later than the immutable analysis cutoff."""
        user_agent = _sec_user_agent()
        if not user_agent or not cik:
            return {"available": False, "reason": "A valid SEC contact User-Agent and company CIK are required."}
        padded = cik.strip().zfill(10)
        async with httpx.AsyncClient(timeout=20, headers={"User-Agent": user_agent}) as client:
            response = await client.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{padded}.json")
            response.raise_for_status()
            facts = response.json().get("facts", {}).get("us-gaap", {})
            selected: dict[str, list[dict]] = {}
            for key in ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "NetIncomeLoss", "EarningsPerShareDiluted"):
                fact = facts.get(key)
                if not fact:
                    continue
                observations = next(iter(fact.get("units", {}).values()), [])
                selected[key] = sorted(
                    [{"end": item.get("end"), "filed": item.get("filed"), "form": item.get("form"), "value": item.get("val")}
                     for item in observations if item.get("form") in {"10-K", "10-Q"}
                     and item.get("filed", "") <= cutoff.isoformat()],
                    key=lambda item: item.get("filed", ""), reverse=True,
                )[:8]
            return {"available": True, "source_id": f"sec-companyfacts-{padded}",
                    "filed_at": cutoff.isoformat(),
                    "url": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{padded}.json", "facts": selected}

    @tool
    async def get_corporate_actions() -> dict:
        """Check split and dividend events for the analyzed symbol within the snapshot period."""
        base = {"ticker": symbol}
        split_data, dividend_data = await asyncio.gather(
            _massive_get("/stocks/v1/splits", {**base, "execution_date.gte": start_date.isoformat(), "execution_date.lte": cutoff.isoformat()}),
            _massive_get("/stocks/v1/dividends", {**base, "ex_dividend_date.gte": start_date.isoformat(), "ex_dividend_date.lte": cutoff.isoformat()}),
        )
        if not get_settings().massive_api_key:
            return {"available": False, "reason": "Massive provider is not configured."}
        sources = []
        for kind, payload in (("split", split_data), ("dividend", dividend_data)):
            for item in payload.get("results", []):
                event_date = item.get("execution_date") or item.get("ex_dividend_date")
                if event_date and start_date.isoformat() <= event_date <= cutoff.isoformat():
                    endpoint = "splits" if kind == "split" else "dividends"
                    sources.append({
                        "source_id": f"{symbol}-{kind}-{event_date}", "event_type": kind,
                        "event_date": event_date,
                        "url": f"https://api.massive.com/stocks/v1/{endpoint}?ticker={symbol}",
                    })
        return {"available": True, "sources": sources}

    return [get_company_news, get_company_filings, get_earnings_report, get_company_financials, get_corporate_actions]


def _filing_url(cik: str, accession_number: str, document: str) -> str:
    accession_path = accession_number.replace("-", "")
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession_path}/{document}"\n