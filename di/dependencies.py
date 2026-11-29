from clients.protocols.rabbit_mq_client import RabbitMqClientProtocol
from clients.rabbit_mq_client import RabbitMqClient
from services.logger_service import LoggerService


_rabbitmq_client: RabbitMqClientProtocol | None = None


def get_rabbitmq_client() -> RabbitMqClientProtocol:
    """Return the shared RabbitMQ client."""
    global _rabbitmq_client
    if _rabbitmq_client is None:
        _rabbitmq_client = RabbitMqClient(logger=LoggerService())
    return _rabbitmq_client
