#!/usr/bin/env python3
"""Probe a real model with a fixed synthetic JSON-schema prompt; no email data."""

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any, Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

ROOT = Path(__file__).resolve().parents[1]


class ProbeResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ok: Literal[True]

    @field_validator("ok", mode="before")
    @classmethod
    def exact_true(cls, value: Any) -> Any:
        if value is not True:
            raise ValueError("ok must be the JSON boolean true")
        return value


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        # Do not forward service credentials to a redirected host or login page.
        return None


def load_config(env_file: Path | None = None) -> dict[str, str]:
    config: dict[str, str] = {}
    paths = [ROOT / "infra/.env.example", env_file or ROOT / "infra/.env"]
    if env_file is not None and not env_file.is_file():
        raise ValueError("The requested env file does not exist")
    for path in paths:
        if path.is_file():
            config.update(
                {
                    key: value
                    for key, value in dotenv_values(path, interpolate=False).items()
                    if value is not None
                }
            )
    config.update(os.environ)
    return config


def request_data(mode: str, model: str) -> tuple[str, dict[str, Any]]:
    messages = [
        {
            "role": "system",
            "content": "Return only JSON matching the supplied schema. No explanation.",
        },
        {"role": "user", "content": 'Synthetic health check. Return {"ok": true}.'},
    ]
    schema = ProbeResult.model_json_schema()
    if mode == "ollama":
        return "/api/chat", {
            "model": model,
            "messages": messages,
            "format": schema,
            "stream": False,
            "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 32},
        }
    return "/chat/completions", {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "ProbeResult", "strict": True, "schema": schema},
        },
    }


def probe(
    config: dict[str, str],
    *,
    base_url: str,
    mode: str,
    local: bool = False,
    timeout: float = 60,
) -> dict[str, Any]:
    model = config.get("LLM_MODEL", "").strip()
    if not model:
        raise ValueError("Set LLM_MODEL in infra/.env or the environment")
    if mode not in {"ollama", "openai_compat"}:
        raise ValueError(
            "Use --mode ollama or --mode openai_compat; mock mode cannot verify a model"
        )
    parsed = urlsplit(base_url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(
            "Use an HTTP(S) base URL without credentials, query or fragment"
        )
    headers = {"Content-Type": "application/json"}
    client_id, secret = (
        config.get("CF_ACCESS_CLIENT_ID", ""),
        config.get("CF_ACCESS_CLIENT_SECRET", ""),
    )
    if not local and (client_id or secret):
        if not client_id or not secret:
            raise ValueError(
                "Cloudflare Access needs both CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET"
            )
        if parsed.scheme != "https":
            raise ValueError(
                "Cloudflare service-token headers require HTTPS; use --local for a loopback probe"
            )
        headers.update(
            {"CF-Access-Client-Id": client_id, "CF-Access-Client-Secret": secret}
        )
    if config.get("LLM_API_KEY"):
        headers["Authorization"] = "Bearer " + config["LLM_API_KEY"]
    base = base_url.rstrip("/")
    if mode == "openai_compat" and not base.endswith("/v1"):
        base += "/v1"
    suffix, payload = request_data(mode, model)
    endpoint = base + suffix
    result: dict[str, Any] = {
        "endpoint": endpoint,
        "mode": mode,
        "model": model,
        "latency_ms": 0,
        "attempts": 0,
        "http_status": None,
        "json_valid": False,
        "schema_valid": False,
    }
    started = time.perf_counter()
    opener = build_opener(NoRedirect())
    for attempt in range(1, 3):
        result["attempts"] = attempt
        result["json_valid"] = False
        try:
            request = Request(
                endpoint,
                data=json.dumps(payload).encode(),
                headers=headers,
                method="POST",
            )
            with opener.open(request, timeout=timeout) as response:
                result["http_status"] = response.status
                envelope = json.loads(response.read())
            content = (
                envelope["message"]["content"]
                if mode == "ollama"
                else envelope["choices"][0]["message"]["content"]
            )
            if not isinstance(content, str):
                raise TypeError("Non-text model content")
            json.loads(content)
            result["json_valid"] = True
            ProbeResult.model_validate_json(content)
            result["schema_valid"] = True
            result.pop("error", None)
            break
        except HTTPError as error:
            result["http_status"] = error.code
            result["error"] = (
                "ACCESS_REDIRECT"
                if error.code in {301, 302, 303, 307, 308}
                else "HTTP_ERROR"
            )
            break
        except (URLError, TimeoutError, OSError) as error:
            result["error"] = "CONNECTION_ERROR"
            result["error_type"] = type(error).__name__
            break
        except (
            json.JSONDecodeError,
            UnicodeDecodeError,
            KeyError,
            IndexError,
            TypeError,
            ValidationError,
        ):
            result["error"] = (
                "SCHEMA_INVALID" if result["json_valid"] else "INVALID_JSON_OR_ENVELOPE"
            )
    result["latency_ms"] = round((time.perf_counter() - started) * 1000)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--local",
        action="store_true",
        help="Probe 127.0.0.1:11434 without Access credentials",
    )
    group.add_argument("--base-url", help="Override LLM_BASE_URL")
    parser.add_argument("--mode", choices=["ollama", "openai_compat"])
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--timeout", type=float, default=60)
    args = parser.parse_args()
    try:
        if not 0 < args.timeout <= 300:
            raise ValueError("Timeout must be positive and at most 300 seconds")
        config = load_config(args.env_file)
        base = (
            "http://127.0.0.1:11434"
            if args.local
            else args.base_url or config.get("LLM_BASE_URL", "")
        )
        mode = args.mode or config.get("LLM_MODE", "ollama")
        result = probe(
            config, base_url=base, mode=mode, local=args.local, timeout=args.timeout
        )
        print(json.dumps(result, sort_keys=True))
        return 0 if result["schema_valid"] else 1
    except ValueError as error:
        print(
            json.dumps(
                {
                    "error": "CONFIGURATION_ERROR",
                    "detail": str(error),
                    "json_valid": False,
                    "schema_valid": False,
                }
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
