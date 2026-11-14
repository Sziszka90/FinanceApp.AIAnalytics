from typing import Protocol


class TokenServiceProtocol(Protocol):
    def validate_token(self, authorization: str) -> bool: ...
