#!/usr/bin/env python3
"""Checks for fixture identity/thread preservation and the destructive reset guard."""

import argparse
import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Self

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "send_samples", ROOT / "scripts/send_samples.py"
)
assert spec and spec.loader
sender = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sender)


def test_thread_headers_and_exact_message_identity() -> None:
    message = sender.build_message(
        {
            "message_id": "<reply@gss.test>",
            "subject": "Re: shipment",
            "mailbox": "sales@gss.test",
            "from": "customer@gss.test",
            "body": "Please proceed.",
            "in_reply_to": "<parent@gss.test>",
            "references": ["<root@gss.test>", "<parent@gss.test>"],
        }
    )
    assert message["Message-ID"] == "<reply@gss.test>"
    assert message["In-Reply-To"] == "<parent@gss.test>"
    assert message["References"] == "<root@gss.test> <parent@gss.test>"
    assert message["To"] == "sales@gss.test"


def test_legacy_fixtures_and_mailbox_override() -> None:
    row = {
        "message_id": "<one@gss.test>",
        "subject": "Quote",
        "body_text": "Cargo",
        "labels": {"classification": {"category": "quotation"}},
    }
    assert sender.build_message(row)["To"] == "sales@gss.test"
    assert sender.build_message(row, "docs@gss.test")["To"] == "docs@gss.test"
    with pytest.raises(ValueError):
        sender.build_message(row, "external@example.com")


def test_filters_before_count() -> None:
    rows = [
        {
            "id": "one",
            "message_id": "<one@gss.test>",
            "labels": {"category": "finance"},
        },
        {
            "id": "two",
            "message_id": "<two@gss.test>",
            "labels": {"category": "quotation"},
        },
    ]
    args = argparse.Namespace(category="quotation", only_id=None, count=1)
    assert sender.select_samples(rows, args) == [rows[1]]
    args.only_id = "<two@gss.test>"
    assert sender.select_samples(rows, args) == [rows[1]]


@pytest.mark.parametrize("arguments", [[], ["--no"], ["--yes", "--unexpected"]])
@pytest.mark.parametrize("script", ["reset_demo.sh", "demo_test.sh"])
def test_reset_refuses_without_exact_confirmation(
    arguments: list[str], script: str
) -> None:
    result = subprocess.run(
        ["sh", str(ROOT / "scripts" / script), *arguments],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "No changes made" in result.stderr


def test_batch_limits_and_delay_between_every_email(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    samples = tmp_path / "samples.json"
    samples.write_text(
        json.dumps(
            [
                {"message_id": f"<{i}@gss.test>", "subject": "Synthetic sample"}
                for i in range(5)
            ]
        )
    )
    batches: list[list[str]] = []
    delays: list[float] = []

    class SMTP:
        def __init__(self, host: str, port: int, timeout: int) -> None:
            self.messages: list[str] = []
            batches.append(self.messages)

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def send_message(self, message: sender.EmailMessage) -> None:
            self.messages.append(str(message["Message-ID"]))

    monkeypatch.setattr(sender, "DATA", samples)
    monkeypatch.setattr(sender.smtplib, "SMTP", SMTP)
    monkeypatch.setattr(sender.time, "sleep", delays.append)
    monkeypatch.setattr(
        sender.sys, "argv", ["send_samples", "--delay", "2", "--batch-size", "2"]
    )
    assert sender.main() == 0
    assert [len(batch) for batch in batches] == [2, 2, 1]
    assert delays == [2, 2, 2, 2]
