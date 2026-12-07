from app.config import Settings, settings
from app.services.llm.client import LLMClient, OllamaClient, OpenAICompatClient
from app.services.llm.mock import MockClient


def get_client(config: Settings = settings) -> LLMClient:
    clients = {
        "ollama": OllamaClient,
        "openai_compat": OpenAICompatClient,
        "mock": MockClient,
    }
    return clients[config.llm_mode](config)


__all__ = [
    "LLMClient",
    "MockClient",
    "OllamaClient",
    "OpenAICompatClient",
    "get_client",
]
