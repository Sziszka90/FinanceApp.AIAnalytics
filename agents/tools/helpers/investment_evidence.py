import json
from datetime import date
from typing import Any

SOURCE_FIELDS = (
    "source_id",
    "source_type",
    "title",
    "url",
    "published_at",
    "filed_at",
    "event_date",
    "form",
)


def collect_tool_evidence(messages: list[Any], cutoff: date) -> list[dict[str, Any]]:
    evidence: dict[str, dict[str, Any]] = {}
    for message in messages:
        if getattr(message, "type", None) != "tool":
            continue
        content = getattr(message, "content", "")
        try:
            parsed = json.loads(content) if isinstance(content, str) else content
        except (json.JSONDecodeError, TypeError):
            continue
        candidates = parsed if isinstance(parsed, list) else [parsed]
        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue
            nested = candidate.get("sources", [])
            if isinstance(nested, list):
                candidates.extend(item for item in nested if isinstance(item, dict))
            source_id, url = candidate.get("source_id"), candidate.get("url")
            if not source_id or (not url and candidate.get("source_type") != "market_snapshot"):
                continue
            published = candidate.get("published_at") or candidate.get("filed_at") or candidate.get("event_date")
            if published and str(published)[:10] > cutoff.isoformat():
                continue
            evidence[str(source_id)] = candidate
    return list(evidence.values())


def validate_report_evidence(report: dict[str, Any], evidence: list[dict[str, Any]], cutoff: date) -> dict[str, Any]:
    allowed = {
        str(source["source_id"]): source for source in evidence
        if source.get("source_id") and (source.get("url") or source.get("source_type") == "market_snapshot")
        and not ((source.get("published_at") or source.get("filed_at") or source.get("event_date"))
                 and str(source.get("published_at") or source.get("filed_at") or source.get("event_date"))[:10] > cutoff.isoformat())
    }
    referenced = []
    for source in report.get("sources", []):
        source_id = str(source.get("source_id", source.get("id", ""))) if isinstance(source, dict) else ""
        if source_id in allowed:
            source = allowed[source_id]
            referenced.append({field: source.get(field) for field in SOURCE_FIELDS})
    report["sources"] = referenced
    for key in ("potential_catalysts", "bullish_factors", "bearish_factors"):
        for finding in report.get(key, []):
            if isinstance(finding, dict):
                finding["evidence_ids"] = [source_id for source_id in finding.get("evidence_ids", []) if source_id in allowed]
    if not any(source.get("source_type") != "market_snapshot" for source in referenced):
        report["outlook"] = "InsufficientEvidence"
        report["evidence_strength"] = "Low"
        report["missing_information"] = list(set(report.get("missing_information", []) + ["No dated company evidence could be verified."]))
    return report
