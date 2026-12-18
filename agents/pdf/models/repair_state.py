from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from models.pdf_statement import PdfStatement


@dataclass
class PdfRepairState:
    latest_issues: list[str]
    max_attempts: int
    reextract: Callable[[str, str], Awaitable[PdfStatement]]
    attempts: int = 0
    accepted_statement: PdfStatement | None = None
