from collections.abc import Awaitable, Callable
from typing import Any

from models.PdfStatement import PdfStatement
from agents.agent_factory import create_agent_with_prompt_cache, create_azure_openai_model
from agents.tools.pdf_retry import PdfRepairState, create_pdf_retry_tool
from agents.prompts import PromptService
from services.pdf.formatting import statement_summary
from services.pdf.validator import PdfStatementValidationError
from services.protocols.prompt_service import PromptServiceProtocol


MAX_PDF_REPAIR_ATTEMPTS = 2


class PdfStatementRepairAgent:
    """Runs a bounded LangChain tool loop to repair and validate PDF extraction."""

    def __init__(
        self,
        model: Any | None = None,
        prompt_service: PromptServiceProtocol | None = None,
        max_repair_attempts: int = MAX_PDF_REPAIR_ATTEMPTS,
    ) -> None:
        if max_repair_attempts < 1:
            raise ValueError("max_repair_attempts must be at least one")
        self.model = model or create_azure_openai_model()
        self.prompt_service = prompt_service or PromptService()
        self.max_repair_attempts = max_repair_attempts

    async def repair(
        self,
        statement: PdfStatement,
        validation_feedback: str,
        reextract: Callable[[str, str], Awaitable[PdfStatement]],
    ) -> PdfStatement:
        state = PdfRepairState(
            latest_issues=[validation_feedback],
            max_attempts=self.max_repair_attempts,
            reextract=reextract,
        )
        agent = create_agent_with_prompt_cache(
            model=self.model,
            tools=[create_pdf_retry_tool(state)],
            system_prompt=self.prompt_service.get_pdf_repair_system_prompt(),
        )

        await agent.ainvoke(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": (
                            "The extracted statement failed deterministic validation.\n"
                            f"Validation issues: {validation_feedback}\n"
                            "Current extracted statement: "
                            f"{statement_summary(statement)}\n"
                            "Inspect the discrepancies and make a targeted repair attempt if "
                            "appropriate. The tool will return the result of validating each "
                            "new extraction."
                        ),
                    }
                ]
            },
            config={"recursion_limit": 8},
        )

        if state.accepted_statement is not None:
            return state.accepted_statement
        raise PdfStatementValidationError(state.latest_issues)
