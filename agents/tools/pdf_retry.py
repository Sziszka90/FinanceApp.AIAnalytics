from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from langchain.tools import tool
from langchain_core.tools import BaseTool

from models.PdfStatement import PdfStatement
from services.pdf.formatting import statement_summary
from services.pdf.validator import PdfStatementValidationError, validate_statement_for_import


@dataclass
class PdfRepairState:
    latest_issues: list[str]
    max_attempts: int
    reextract: Callable[[str, str], Awaitable[PdfStatement]]
    attempts: int = 0
    accepted_statement: PdfStatement | None = None


def create_pdf_retry_tool(state: PdfRepairState) -> BaseTool:
    @tool
    async def retry_pdf_extraction(repair_focus: str) -> str:
        """Re-read the original PDF, apply validation feedback, and validate the result."""
        if state.accepted_statement is not None:
            return (
                "The latest extraction already passed validation. Do not call this tool again. "
                + statement_summary(state.accepted_statement)
            )

        if state.attempts >= state.max_attempts:
            return (
                "Repair attempt limit reached. No further extraction was performed. "
                "The latest validation issues are: " + " ".join(state.latest_issues)
            )

        state.attempts += 1
        candidate = await state.reextract(" ".join(state.latest_issues), repair_focus)
        try:
            validate_statement_for_import(candidate)
        except PdfStatementValidationError as error:
            state.latest_issues = list(error.issues)
            return (
                f"Attempt {state.attempts} of {state.max_attempts} failed validation. "
                "Review these new issues and decide whether another focused extraction is "
                "worth trying. Issues: " + " ".join(state.latest_issues)
                + " Candidate summary: " + statement_summary(candidate)
            )
        except ValueError as error:
            state.latest_issues = [str(error)]
            return (
                f"Attempt {state.attempts} of {state.max_attempts} failed validation. "
                "Review this validation issue and decide whether another focused attempt "
                "is useful: " + state.latest_issues[0]
                + " Candidate summary: " + statement_summary(candidate)
            )

        state.accepted_statement = candidate
        state.latest_issues = []
        return (
            f"Attempt {state.attempts} passed deterministic validation. Stop repairing. "
            "The application will use this extraction. Candidate summary: "
            + statement_summary(candidate)
        )

    return retry_pdf_extraction
