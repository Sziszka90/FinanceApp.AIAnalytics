from models.chat_message import ChatMessage, ChatMessages
from models.match_transaction_response import MatchTransactionResponse
from factories.agent_factory import create_agent_with_prompt_cache, create_azure_openai_model
from agents.transaction_matching.models.validation_state import TransactionMatchValidationState
from agents.transaction_matching.tools.validation import create_transaction_match_validation_tool


class TransactionMatchingAgent:
    """Match transaction names to existing groups and validate the model response."""

    def __init__(self) -> None:
        self.model = create_azure_openai_model()

    async def match(
        self,
        prompt: str,
        correlation_id: str,
        transaction_names: list[str],
        transaction_group_names: list[str],
        user_id: str,
    ) -> MatchTransactionResponse:
        message = ChatMessages(
            messages=[
                ChatMessage(
                    role="system",
                    content=f"user_id: {user_id} correlation_id: {correlation_id}",
                ),
            ]
        )
        message_dump = message.model_dump()
        validation_state = TransactionMatchValidationState(
            expected_transaction_names=set(transaction_names),
            allowed_group_names=set(transaction_group_names),
        )
        agent = create_agent_with_prompt_cache(
            model=self.model,
            tools=[create_transaction_match_validation_tool(validation_state)],
            system_prompt=prompt,
        )
        response = await agent.ainvoke(message_dump)
        messages = response.get("messages", [])
        if not messages:
            raise ValueError("The LLM returned no messages")

        validation_tool_calls = [
            message for message in messages
            if getattr(message, "type", None) == "tool"
            and getattr(message, "name", None) == "validate_transaction_matches"
        ]
        if not validation_tool_calls or validation_state.validated_transactions is None:
            raise ValueError("The transaction mapping did not pass local validation")

        result = getattr(messages[-1], "content", "")
        candidate = MatchTransactionResponse.model_validate_json(result)
        if candidate.transactions != validation_state.validated_transactions:
            raise ValueError("The final mapping differs from the locally validated mapping")

        return candidate
