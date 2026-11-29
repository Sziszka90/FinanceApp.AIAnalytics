import logging

from aio_pika.abc import AbstractIncomingMessage
from pydantic import ValidationError

from clients.protocols.rabbit_mq_client import RabbitMqClientProtocol
from models.match_transaction_job import MatchTransactionJob
from models.match_transaction_response import MatchTransactionResponse
from models.message import Message
from agents.transaction_matching_agent import TransactionMatchingAgent
from agents.prompts import PromptService


class TransactionJobHandler:
    def __init__(self, rabbitmq_client: RabbitMqClientProtocol) -> None:
        self.rabbitmq_client = rabbitmq_client
        self.logger = logging.getLogger(__name__)
        self.prompt_service = PromptService()
        self.agent = TransactionMatchingAgent()

    async def handle(self, message: AbstractIncomingMessage) -> None:
        try:
            job = MatchTransactionJob.model_validate_json(message.body)
        except ValidationError:
            self.logger.error("Discarding invalid transaction matching job")
            await message.reject(requeue=False)
            return

        async with message.process(requeue=True):
            await self._process_job(job)

    async def _process_job(self, job: MatchTransactionJob) -> None:
        prompt = ""
        try:
            prompt = self.prompt_service.get_matched_transactions_prompt(
                job.transaction_names,
                job.transaction_group_names,
                [rule.model_dump() for rule in job.categorization_rules],
            )
            match = await self.agent.match(
                prompt=prompt,
                correlation_id=job.correlation_id,
                transaction_names=job.transaction_names,
                transaction_group_names=job.transaction_group_names,
                user_id=job.user_id,
            )
            if match.transactions:
                self.logger.info("Matched %s transactions", len(match.transactions))
            result = Message[MatchTransactionResponse](
                correlation_id=job.correlation_id,
                success=True,
                user_id=job.user_id,
                prompt=prompt,
                data=match,
            )
            await self._publish(result)
            self.logger.info("Successfully processed LLM request %s", job.correlation_id)
        except Exception as error:
            result = Message[str](
                correlation_id=job.correlation_id,
                success=False,
                user_id=job.user_id,
                prompt=prompt or "Transaction matching request",
                error="Transaction matching failed",
            )
            await self._publish(result)
            self.logger.error(
                "Transaction matching failed (%s): %s; cause=%r",
                type(error).__name__, error, error.__cause__ or error.__context__,
            )

    async def _publish(self, result: Message) -> None:
        result_queue = self.rabbitmq_client.rabbitmq_config.RabbitMqSettings.ResultQueue
        await self.rabbitmq_client.publish_to_queue(
            result_queue, result.model_dump(mode="json", exclude_none=True)
        )
