from collections.abc import Awaitable, Callable
from typing import Any

from factories.agent_factory import create_agent_with_prompt_cache, create_azure_openai_model
from agents.pdf.models.repair_state import PdfRepairState
from agents.prompts import PromptService
from agents.pdf.tools.extraction_validator import create_pdf_extraction_validator_tool
from models.pdf_statement import PdfStatement
from services.pdf.helpers.formatting import statement_summary
from services.pdf.helpers.validator import PdfStatementValidationError
from services.protocols.prompt_service import PromptServiceProtocol


MAX_PDF_REPAIR_ATTEMPTS = 3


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
            tools=[create_pdf_extraction_validator_tool(state)],
            system_prompt=self.prompt_service.get_pdf_repair_system_prompt(),
        )

        await agent.ainvoke(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": self.prompt_service.get_pdf_repair_user_prompt(
                            validation_feedback,
                            statement_summary(statement),
                        ),
                    }
                ]
            },
        )

        if state.accepted_statement is not None:
            return state.accepted_statement
        raise PdfStatementValidationError(state.latest_issues)
