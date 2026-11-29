from langchain_core.messages import HumanMessage, SystemMessage

from factories.agent_factory import PROMPT_CACHE_KEY, create_azure_openai_responses_model
from config.settings import get_settings
from models.pdf_statement import PdfStatement, STATEMENT_SCHEMA
from services.protocols.prompt_service import PromptServiceProtocol


class PdfStatementExtractor:
    def __init__(self, prompt_service: PromptServiceProtocol) -> None:
        self.prompt_service = prompt_service

    async def extract(
        self,
        pdf_base64: str,
        bank_prompt: str | None,
        validation_feedback: str | None = None,
        repair_focus: str | None = None,
    ) -> PdfStatement:
        settings = get_settings()
        deployment = settings.azure_openai_pdf_deployment_name or settings.azure_openai_deployment_name
        if not deployment:
            raise ValueError("Azure OpenAI deployment configuration is incomplete")
        model = create_azure_openai_responses_model(deployment_name=deployment)

        user_prompt = self.prompt_service.get_pdf_import_user_prompt(
            bank_prompt, validation_feedback, repair_focus
        )

        response = await model.ainvoke(
            [
                SystemMessage(content=self.prompt_service.get_pdf_import_system_prompt()),
                HumanMessage(
                    content=[
                        {
                            "type": "file",
                            "base64": pdf_base64,
                            "mime_type": "application/pdf",
                            "filename": "statement.pdf",
                        },
                        {"type": "text", "text": user_prompt},
                    ]
                ),
            ],
            text={
                "format": {
                    "type": "json_schema",
                    "name": "bank_statement",
                    "strict": True,
                    "schema": STATEMENT_SCHEMA,
                }
            },
            max_output_tokens=20000,
            store=False,
            prompt_cache_key=PROMPT_CACHE_KEY,
        )
        output_text = response.text
        if not output_text:
            raise ValueError("Model returned no statement data")
        return PdfStatement.model_validate_json(output_text)
