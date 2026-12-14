#!/usr/bin/env python3
"""Health-probe protocol, validation, and credential-handling regression tests."""

import importlib.util
import io
import json
import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.request import Request

import pytest

spec = importlib.util.spec_from_file_location(
    "llm_health", Path(__file__).with_name("llm_health.py")
)
assert spec and spec.loader
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)
CONFIG = {"LLM_MODEL": "synthetic-probe-model"}


@pytest.fixture
def endpoint() -> Generator[
    Callable[..., tuple[str, list[dict[str, Any]]]], None, None
]:
    servers: list[ThreadingHTTPServer] = []

    def start(
        contents: list[str], status: int = 200
    ) -> tuple[str, list[dict[str, Any]]]:
        calls: list[dict[str, Any]] = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                calls.append(
                    json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                )
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "/unexpected-redirect")
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                content = contents[min(len(calls) - 1, len(contents) - 1)]
                self.wfile.write(json.dumps({"message": {"content": content}}).encode())

            def log_message(self, *args: Any) -> None:
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{server.server_port}", calls

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def test_real_http_schema_request_and_valid_reply(endpoint: Callable[..., Any]) -> None:
    url, calls = endpoint(['{"ok":true}'])
    result = health.probe(CONFIG, base_url=url, mode="ollama")
    assert result["schema_valid"] and result["json_valid"]
    assert result["attempts"] == 1
    assert result["latency_ms"] >= 0
    assert calls[0]["model"] == CONFIG["LLM_MODEL"]
    assert calls[0]["stream"] is False
    assert calls[0]["format"]["additionalProperties"] is False
    assert calls[0]["options"]["temperature"] == 0
    assert calls[0]["options"]["num_ctx"] == 4096


@pytest.mark.parametrize(
    "content", ["not JSON", '{"ok":"true"}', '{"ok":1}', '{"ok":true,"extra":1}']
)
def test_invalid_output_retries_once(
    endpoint: Callable[..., Any], content: str
) -> None:
    url, calls = endpoint([content])
    result = health.probe(CONFIG, base_url=url, mode="ollama")
    assert not result["schema_valid"]
    assert result["attempts"] == len(calls) == 2


def test_second_attempt_can_recover(endpoint: Callable[..., Any]) -> None:
    url, _ = endpoint(['{"ok":false}', '{"ok":true}'])
    result = health.probe(CONFIG, base_url=url, mode="ollama")
    assert result["schema_valid"] and result["attempts"] == 2
    assert "error" not in result


@pytest.mark.parametrize("status", [302, 403])
def test_access_failures_are_not_retried_or_redirected(
    endpoint: Callable[..., Any], status: int
) -> None:
    url, calls = endpoint(['{"ok":true}'], status=status)
    result = health.probe(CONFIG, base_url=url, mode="ollama")
    assert not result["schema_valid"]
    assert result["http_status"] == status
    assert result["attempts"] == len(calls) == 1


def test_access_credentials_require_https_and_a_pair() -> None:
    with pytest.raises(ValueError, match="both"):
        health.probe(
            {**CONFIG, "CF_ACCESS_CLIENT_ID": "test-id"},
            base_url="https://example.invalid",
            mode="ollama",
        )
    with pytest.raises(ValueError, match="HTTPS"):
        health.probe(
            {
                **CONFIG,
                "CF_ACCESS_CLIENT_ID": "test-id",
                "CF_ACCESS_CLIENT_SECRET": "test-secret",
            },
            base_url="http://example.invalid",
            mode="ollama",
        )


def test_openai_protocol_headers_and_no_secret_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[Request] = []

    class Opener:
        @contextmanager
        def open(self, request: Request, timeout: float) -> Generator[Any, None, None]:
            captured.append(request)
            response = io.BytesIO(
                json.dumps(
                    {"choices": [{"message": {"content": '{"ok":true}'}}]}
                ).encode()
            )
            response.status = 200
            yield response

    monkeypatch.setattr(health, "build_opener", lambda *_: Opener())
    config = {
        **CONFIG,
        "CF_ACCESS_CLIENT_ID": "test-id",
        "CF_ACCESS_CLIENT_SECRET": "test-secret",
    }
    result = health.probe(
        config, base_url="https://example.invalid/v1", mode="openai_compat"
    )
    assert result["schema_valid"]
    assert captured[0].full_url == "https://example.invalid/v1/chat/completions"
    headers = {key.lower(): value for key, value in captured[0].header_items()}
    assert headers["cf-access-client-id"] == "test-id"
    assert headers["cf-access-client-secret"] == "test-secret"
    assert "test-secret" not in json.dumps(result)
    payload = json.loads(captured[0].data)
    assert payload["response_format"]["json_schema"]["strict"] is True
