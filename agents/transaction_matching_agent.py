import asyncio
import logging

from models.ChatMessage import ChatMessage, ChatMessages
from models.MatchTransactionResponse import MatchTransactionResponse
from agents.agent_factory import create_agent_with_prompt_cache, create_azure_openai_model


class TransactionMatchingAgent:
    """Match transaction names to existing groups and validate the model response."""

    def __init__(self) -> None:
        self.model = create_azure_openai_model()
        self.logger = logging.getLogger(__name__)

    async def match(
        self,
        prompt: str,
        correlation_id: str,
        transaction_names: list[str],
        transaction_group_names: list[str],
        user_id: str,
    ) -> MatchTransactionResponse:
        agent = create_agent_with_prompt_cache(model=self.model, tools=[], system_prompt=prompt)
        message = ChatMessages(
            messages=[
                ChatMessage(
                    role="system",
                    content=f"user_id: {user_id} correlation_id: {correlation_id}",
                ),
            ]
        )
        message_dump = message.model_dump()
        expected_transactions = set(transaction_names)
        expected_groups = set(transaction_group_names)

        for attempt in range(2):
            try:
                response = await agent.ainvoke(message_dump)
                messages = response.get("messages", [])
                if not messages:
                    raise ValueError("The LLM returned no messages")

                result = getattr(messages[-1], "content", "")
                candidate = MatchTransactionResponse.model_validate_json(result)
                if set(candidate.transactions) != expected_transactions:
                    raise ValueError("The LLM returned an incomplete or unexpected transaction set")
                if not set(candidate.transactions.values()).issubset(expected_groups):
                    raise ValueError("The LLM returned a group that was not in the request")

                return candidate
            except Exception as error:
                if attempt == 0:
                    self.logger.warning(
                        "Transaction matching attempt failed; retrying once (%s)",
                        type(error).__name__,
                    )
                    await asyncio.sleep(1)
                    continue
                raise

        raise ValueError("The LLM could not return a valid transaction match response")
