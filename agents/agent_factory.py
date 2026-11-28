from typing import Any

from langchain.agents import create_agent
from langchain_core.messages import SystemMessage
from langchain_core.tools import BaseTool
from langchain_openai import AzureChatOpenAI, ChatOpenAI

from config.settings import get_settings

PROMPT_CACHE_KEY = "financeapp-ai-analytics"


def validate_azure_openai_configuration() -> None:
    settings = get_settings()
    required = {
        "AZURE_OPENAI_ENDPOINT": settings.azure_openai_endpoint,
        "AZURE_OPENAI_DEPLOYMENT_NAME": settings.azure_openai_deployment_name,
        "AZURE_OPENAI_API_VERSION": settings.azure_openai_api_version,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise ValueError("Azure OpenAI configuration is required. Missing: " + ", ".join(missing))
    if not (settings.azure_openai_api_key or settings.openai_api_key):
        raise ValueError("Azure OpenAI requires AZURE_OPENAI_API_KEY or OPENAI_API_KEY")


def create_azure_openai_model() -> AzureChatOpenAI:
    settings = get_settings()
    validate_azure_openai_configuration()
    api_key = settings.azure_openai_api_key or settings.openai_api_key
    endpoint = settings.azure_openai_endpoint
    deployment_name = settings.azure_openai_deployment_name
    assert api_key is not None and endpoint is not None and deployment_name is not None

    return AzureChatOpenAI(
        azure_endpoint=endpoint.rstrip("/"),
        azure_deployment=deployment_name,
        api_version=settings.azure_openai_api_version,
        api_key=api_key,
        prompt_cache_options={"mode": "implicit", "ttl": "30m"},
    )


def create_azure_openai_responses_model(deployment_name: str | None = None) -> ChatOpenAI:
    settings = get_settings()
    validate_azure_openai_configuration()
    api_key = settings.azure_openai_api_key or settings.openai_api_key
    endpoint = settings.azure_openai_endpoint
    deployment = (
        deployment_name
        or settings.azure_openai_pdf_deployment_name
        or settings.azure_openai_deployment_name
    )
    assert api_key is not None and endpoint is not None and deployment is not None

    base_url = endpoint.rstrip("/")
    if not base_url.endswith("/openai/v1"):
        base_url += "/openai/v1"
    return ChatOpenAI(
        base_url=base_url + "/",
        model=deployment,
        api_key=api_key,
        use_responses_api=True,
        prompt_cache_options={"mode": "implicit", "ttl": "30m"},
    )


def create_agent_with_prompt_cache(
    *,
    model: Any,
    tools: list[BaseTool],
    system_prompt: str,
    response_format: Any = None,
) -> Any:
    """Create a new agent and mark its system prompt for provider prompt caching."""
    cacheable_system_prompt = SystemMessage(
        content=[
            {
                "type": "text",
                "text": system_prompt,
                "prompt_cache_breakpoint": {"mode": "explicit"},
            }
        ]
    )
    return create_agent(
        model=model.bind(prompt_cache_key=PROMPT_CACHE_KEY),
        tools=tools,
        system_prompt=cacheable_system_prompt,
        response_format=response_format,
    )
