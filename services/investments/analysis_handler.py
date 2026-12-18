import asyncio
import hashlib
import logging
import secrets
from pathlib import Path
from typing import Any

from aio_pika.abc import AbstractIncomingMessage
from pydantic import ValidationError
from redis.asyncio import Redis

from agents.investments.analysis_graph import run_investment_analysis
from clients.protocols.rabbit_mq_client import RabbitMqClientProtocol
from config.settings import get_settings
from models.investment_analysis import InvestmentAnalysisJob

logger = logging.getLogger(__name__)
RETRY_HEADER = "x-financeapp-investment-analysis-retries"
MAX_ATTEMPTS = 3


class InvestmentAnalysisJobHandler:
    def __init__(self, rabbitmq: RabbitMqClientProtocol) -> None:
        self.rabbitmq = rabbitmq

    async def handle(self, message: AbstractIncomingMessage) -> None:
        try:
            job = InvestmentAnalysisJob.model_validate_json(message.body)
        except ValidationError:
            logger.error("Discarding invalid investment analysis request")
            await message.reject(requeue=False)
            return
        redis_url = get_settings().redis_url
        if not redis_url:
            await message.reject(requeue=True)
            raise RuntimeError("REDIS_URL is required for analysis idempotency and durable checkpoints")
        redis = Redis.from_url(redis_url, decode_responses=True)
        lock_key = f"financeapp:investment-analysis:lock:{job.correlation_id}"
        lock_token = secrets.token_urlsafe(24)
        try:
            acquired = await redis.set(lock_key, lock_token, nx=True, ex=900)
            if not acquired:
                logger.info("Acknowledging duplicate investment analysis request %s", job.correlation_id)
                await message.ack()
                return
            async with message.process(requeue=False):
                try:
                    await self._publish(job, status="Running")
                    async with asyncio.timeout(600):
                        report = await run_investment_analysis(job, redis_url)
                    settings = get_settings()
                    skills_dir = Path(__file__).resolve().parents[2] / "skills"
                    skill_versions = {
                        file.parent.name: hashlib.sha256(file.read_bytes()).hexdigest()
                        for file in sorted(skills_dir.glob("*/SKILL.md"))
                    }
                    model_configuration = {
                        "provider": "Azure OpenAI",
                        "deployment": settings.azure_openai_deployment_name,
                        "api_version": settings.azure_openai_api_version,
                    }
                    await self._publish(job, success=True, report=report.model_dump(mode="json"),
                                        model_configuration=model_configuration, skill_versions=skill_versions)
                except Exception:
                    attempt = self._retry_count(message.headers) + 1
                    logger.exception("Investment analysis %s failed on attempt %s", job.correlation_id, attempt)
                    if attempt < MAX_ATTEMPTS:
                        queue = self.rabbitmq.rabbitmq_config.RabbitMqSettings.InvestmentRequestQueue
                        await self.rabbitmq.publish_to_queue(f"{queue}.retry", job.model_dump(mode="json"),
                                                             headers={RETRY_HEADER: attempt})
                    else:
                        await self._publish(job, success=False,
                                            error="Investment analysis failed after bounded retries.")
        finally:
            await redis.eval(
                "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) else return 0 end",
                1, lock_key, lock_token,
            )
            await redis.aclose()

    async def _publish(self, job: InvestmentAnalysisJob, **result: Any) -> None:
        queue = self.rabbitmq.rabbitmq_config.RabbitMqSettings.InvestmentResultQueue
        await self.rabbitmq.publish_to_queue(queue, {
            "correlation_id": job.correlation_id,
            "analysis_id": job.analysis_id,
            "user_id": job.user_id,
            **result,
        })

    @staticmethod
    def _retry_count(headers: dict[str, Any] | None) -> int:
        try:
            return max(0, int((headers or {}).get(RETRY_HEADER, 0)))
        except (TypeError, ValueError):
            return 0
