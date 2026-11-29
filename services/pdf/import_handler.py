import base64
import logging
from typing import Any

from aio_pika.abc import AbstractIncomingMessage
from pydantic import ValidationError

from clients.protocols.rabbit_mq_client import RabbitMqClientProtocol
from models.pdf_import_job import PdfImportJob
from models.pdf_statement import PdfStatement
from agents.pdf_repair_agent import PdfStatementRepairAgent
from services.pdf.extractor import PdfStatementExtractor
from services.pdf.helpers.formatting import statement_data
from services.pdf.helpers.validator import (
    PdfStatementValidationError,
    validate_statement_for_import,
)
from services.protocols.prompt_service import PromptServiceProtocol


PDF_RETRY_COUNT_HEADER = "x-financeapp-pdf-processing-retries"
MAX_PDF_PROCESSING_ATTEMPTS = 3


class PdfImportJobHandler:
    def __init__(
        self,
        rabbitmq_client: RabbitMqClientProtocol,
        prompt_service: PromptServiceProtocol,
        repair_agent: PdfStatementRepairAgent,
    ) -> None:
        self.rabbitmq_client = rabbitmq_client
        self.extractor = PdfStatementExtractor(prompt_service)
        self.repair_agent = repair_agent
        self.logger = logging.getLogger(__name__)

    async def handle(self, message: AbstractIncomingMessage) -> None:
        try:
            job = PdfImportJob.model_validate_json(message.body)
        except ValidationError:
            self.logger.error("Discarding invalid PDF import job")
            await message.reject(requeue=False)
            return

        async with message.process(requeue=True):
            await self._process_job(job, self._get_retry_count(message.headers))

    async def _process_job(self, job: PdfImportJob, retry_count: int) -> None:
        try:
            await self._publish_result(job, status="processing")
            self._validate_pdf(job.pdf_base64)
            statement = await self._extract_valid_statement(job)
            await self._publish_result(job, success=True, data=statement_data(statement))
            self.logger.info(
                "Extracted %s transactions for PDF import %s",
                len(statement.transactions), job.correlation_id,
            )
        except PdfStatementValidationError as error:
            self.logger.error(
                "PDF extraction remained inconsistent after repair for %s (%s issue(s))",
                job.correlation_id, len(error.issues),
            )
            await self._publish_result(
                job,
                success=False,
                error=(
                    "The statement could not be validated after re-extraction. "
                    "Please check the PDF and try again."
                ),
            )
        except Exception as error:
            await self._retry_or_fail(job, retry_count, error)

    async def _extract_valid_statement(self, job: PdfImportJob) -> PdfStatement:
        statement = await self.extractor.extract(job.pdf_base64, job.prompt)
        try:
            validate_statement_for_import(statement)
        except PdfStatementValidationError as error:
            self.logger.warning(
                "PDF extraction failed validation for %s; starting bounded agent repair",
                job.correlation_id,
            )
            statement = await self.repair_agent.repair(
                statement,
                str(error),
                lambda feedback, focus: self.extractor.extract(
                    job.pdf_base64,
                    job.prompt,
                    validation_feedback=feedback,
                    repair_focus=focus,
                ),
            )
            validate_statement_for_import(statement)
        return statement

    async def _retry_or_fail(
        self, job: PdfImportJob, retry_count: int, error: Exception,
    ) -> None:
        attempt_number = retry_count + 1
        self.logger.error(
            "PDF extraction failed for %s (attempt %s/%s, %s): %s",
            job.correlation_id, attempt_number, MAX_PDF_PROCESSING_ATTEMPTS,
            type(error).__name__, error,
        )
        if attempt_number < MAX_PDF_PROCESSING_ATTEMPTS:
            request_queue = self.rabbitmq_client.rabbitmq_config.RabbitMqSettings.PdfRequestQueue
            await self.rabbitmq_client.publish_to_queue(
                f"{request_queue}.retry",
                job.model_dump(mode="json"),
                headers={PDF_RETRY_COUNT_HEADER: retry_count + 1},
            )
            self.logger.info(
                "Scheduled PDF attempt %s/%s for %s",
                attempt_number + 1, MAX_PDF_PROCESSING_ATTEMPTS, job.correlation_id,
            )
            return

        await self._publish_result(
            job,
            success=False,
            error="Could not extract valid transactions after 3 attempts. Please check the PDF and try again.",
        )

    async def _publish_result(self, job: PdfImportJob, **fields: Any) -> None:
        result_queue = self.rabbitmq_client.rabbitmq_config.RabbitMqSettings.PdfResultQueue
        await self.rabbitmq_client.publish_to_queue(
            result_queue,
            {"correlation_id": job.correlation_id, "user_id": job.user_id, **fields},
        )

    @staticmethod
    def _validate_pdf(pdf_base64: str) -> None:
        pdf = base64.b64decode(pdf_base64, validate=True)
        if len(pdf) > 10 * 1024 * 1024 or not pdf.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF document")

    @staticmethod
    def _get_retry_count(headers: dict[str, Any] | None) -> int:
        if not headers:
            return 0
        value = headers.get(PDF_RETRY_COUNT_HEADER, 0)
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return 0
