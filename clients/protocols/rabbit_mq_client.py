from collections.abc import Awaitable, Callable
from typing import Any, Protocol


class RabbitMqClientProtocol(Protocol):
    rabbitmq_config: Any

    async def initialize(self, max_retries: int = 5, base_wait: int = 5) -> tuple[Any, Any]: ...

    async def publish_to_queue(
        self,
        queue_name: str,
        message: dict[str, Any],
        max_retries: int = 3,
        base_wait: int = 5,
        headers: dict[str, Any] | None = None,
    ) -> None: ...

    async def close(self) -> None: ...

    async def consume(
        self,
        queue_name: str,
        callback: Callable[[Any], Awaitable[None]],
    ) -> None: ...
