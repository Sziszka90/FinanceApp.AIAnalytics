from models.chat_message import ChatMessage


def test_chat_message_accepts_aliases_and_trims_whitespace() -> None:
    message = ChatMessage.model_validate({"Role": " user ", "Content": " hello "})

    assert message.role == "user"
    assert message.content == "hello"
