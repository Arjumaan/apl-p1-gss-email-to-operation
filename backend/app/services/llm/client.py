import json
from abc import ABC, abstractmethod
from contextvars import ContextVar
from time import monotonic, sleep
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings, settings

_deadline: ContextVar[float | None] = ContextVar("llm_deadline", default=None)


class LLMValidationError(ValueError):
    """Both attempts failed JSON or schema validation."""


class LLMClient(ABC):
    def __init__(self, config: Settings = settings) -> None:
        self.config = config
        self.model = config.llm_model

    def generate_json(
        self,
        system: str,
        user: str,
        schema: type[BaseModel],
        temperature: float = 0,
    ) -> dict[str, Any]:
        token = _deadline.set(monotonic() + 60)
        try:
            return self._validated(system, user, schema, temperature)
        finally:
            _deadline.reset(token)

    def _validated(
        self, system: str, user: str, schema: type[BaseModel], temperature: float
    ) -> dict[str, Any]:
        for attempt in range(2):
            try:
                content = self._generate(
                    system, user, schema.model_json_schema(), temperature
                )
                return schema.model_validate_json(content).model_dump(mode="json")
            except (
                ValidationError,
                json.JSONDecodeError,
                KeyError,
                IndexError,
                TypeError,
            ) as error:
                if attempt == 1:
                    raise LLMValidationError(
                        "Model output failed validation twice"
                    ) from error
                sleep(0.25)
        raise AssertionError("Unreachable")

    @abstractmethod
    def _generate(
        self,
        system: str,
        user: str,
        schema: dict[str, Any],
        temperature: float,
    ) -> str:
        raise NotImplementedError


class HTTPClient(LLMClient):
    def __init__(
        self, config: Settings = settings, transport: httpx.BaseTransport | None = None
    ) -> None:
        super().__init__(config)
        self.transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {}
        if self.config.cf_access_client_id:
            headers["CF-Access-Client-Id"] = self.config.cf_access_client_id
            headers["CF-Access-Client-Secret"] = self.config.cf_access_client_secret
        if self.config.llm_api_key:
            headers["Authorization"] = f"Bearer {self.config.llm_api_key}"
        return headers

    def _post(self, url: str, payload: dict[str, Any]) -> Any:
        deadline = _deadline.get() or monotonic() + 60
        for attempt in range(3):
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise httpx.ReadTimeout("Model request exceeded its 60 second budget")
            try:
                with httpx.Client(
                    timeout=remaining, transport=self.transport
                ) as client:
                    response = client.post(url, json=payload, headers=self._headers())
                    response.raise_for_status()
                    return response.json()
            except httpx.HTTPStatusError as error:
                if error.response.status_code not in {429, 502, 503, 504}:
                    raise
                if attempt == 2:
                    raise
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if attempt == 2:
                    raise
            # Read/model timeouts deliberately escape immediately to Needs Review.
            delay = 0.25 * 2**attempt
            if monotonic() + delay >= deadline:
                raise httpx.ReadTimeout("Model retry budget exhausted")
            sleep(delay)
        raise AssertionError("Unreachable")


class OllamaClient(HTTPClient):
    def _generate(
        self,
        system: str,
        user: str,
        schema: dict[str, Any],
        temperature: float,
    ) -> str:
        response = self._post(
            self.config.llm_base_url.rstrip("/") + "/api/chat",
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "format": schema,
                "stream": False,
                "options": {"temperature": temperature, "num_ctx": 4096},
            },
        )
        return response["message"]["content"]


def strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    result = {}
    for key, value in schema.items():
        if key == "default":
            continue
        if isinstance(value, dict):
            value = strict_schema(value)
        elif isinstance(value, list):
            value = [
                strict_schema(item) if isinstance(item, dict) else item
                for item in value
            ]
        result[key] = value
    if "properties" in result:
        result["required"] = list(result["properties"])
        result["additionalProperties"] = False
    return result


class OpenAICompatClient(HTTPClient):
    def _generate(
        self,
        system: str,
        user: str,
        schema: dict[str, Any],
        temperature: float,
    ) -> str:
        base = self.config.llm_base_url.rstrip("/")
        if not base.endswith("/v1"):
            base += "/v1"
        response = self._post(
            base + "/chat/completions",
            {
                "model": self.model,
                "temperature": temperature,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema["title"],
                        "strict": True,
                        "schema": strict_schema(schema),
                    },
                },
            },
        )
        return response["choices"][0]["message"]["content"]
