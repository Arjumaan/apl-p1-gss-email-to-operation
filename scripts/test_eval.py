"""Regression checks for scoring, fixture compatibility, and the CLI accuracy gate."""

import json
from pathlib import Path
from typing import Any

import pytest
from scripts import eval as evaluator

from app.config import Settings, settings
from app.schemas import Category, QuotationFields
from app.services.llm import MockClient


def sample(identifier: int = 1) -> dict[str, Any]:
    return {
        "id": identifier,
        "mailbox": "sales@gss.test",
        "from": "customer@example.test",
        "subject": f"Freight enquiry {identifier}",
        "body": "One 40HC Chennai to Singapore",
        "labels": {
            "category": "quotation",
            "urgency": "normal",
            "existing_reference": None,
            "fields": {
                "origin": "Chennai",
                "destination": "Singapore",
                "container_type": "40HC",
                "quantity": 1,
                "cargo": None,
            },
        },
    }


def test_mock_flat_labels_and_legacy_input(tmp_path: Path) -> None:
    path = tmp_path / "sample_emails.json"
    row = sample()
    path.write_text(json.dumps([row]))
    samples = evaluator.load_samples(path)
    predictions = evaluator.evaluate(samples, MockClient(samples_path=path))
    text, accuracy = evaluator.report(predictions, "mock", settings.llm_model)
    assert accuracy == 1
    assert "| origin | 1 | 1 | 100.00% |" in text
    assert "| cargo | 1 | 1 | 100.00% |" in text
    assert "labels" not in samples[0].email()
    legacy = {
        "message_id": "<legacy@gss.test>",
        "subject": "Legacy quote",
        "body_text": "40HC",
        "labels": {
            "classification": {"category": "quotation", "urgency": "normal"},
            "quotation": {"container_type": "40HC"},
        },
    }
    path.write_text(json.dumps([legacy]))
    assert evaluator.load_samples(path)[0].id == "<legacy@gss.test>"


def test_mock_uses_id_before_repeated_subject_and_respects_review(
    tmp_path: Path,
) -> None:
    first = {**sample(1), "message_id": "<one@gss.test>", "subject": "Same subject"}
    second = {**sample(2), "message_id": "<two@gss.test>", "subject": "Same subject"}
    second["labels"]["fields"]["origin"] = "Mundra"
    review = {**sample(3), "message_id": "<three@gss.test>", "subject": "Unclear"}
    review["labels"]["expected_needs_review"] = True
    path = tmp_path / "sample_emails.json"
    path.write_text(json.dumps([first, second, review]))
    predictions = evaluator.evaluate(
        evaluator.load_samples(path), MockClient(samples_path=path)
    )
    assert predictions[1].fields.origin == "Mundra"
    assert predictions[2].needs_review and predictions[2].category is None


def test_metrics_count_abstention_and_missed_extraction() -> None:
    gold = evaluator.Sample.model_validate(sample())
    predictions = [
        evaluator.Prediction(
            gold,
            Category.quotation,
            QuotationFields(
                origin=" chennai ",
                destination="Singapore",
                container_type="40HC",
                quantity=1,
            ),
            False,
            10,
            None,
        ),
        evaluator.Prediction(gold, Category.finance, None, False, 20, None),
        evaluator.Prediction(gold, None, None, True, 30, "LLMValidationError"),
    ]
    text, accuracy = evaluator.report(predictions, "mock", "test-model")
    assert accuracy == 1 / 3
    assert "Category accuracy 33.33% (1/3)" in text
    assert "Needs Review 33.33% (1/3)" in text
    assert "Average latency 20.00 ms" in text
    assert "P95 latency 30.00 ms" in text
    assert "| quotation | 3 | 100.00% | 33.33% |" in text
    assert "| finance | 0 | 0.00% | N/A |" in text
    assert "| origin | 1 | 3 | 33.33% |" in text
    assert "- LLMValidationError 1" in text
    assert "| quotation | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1 |" in text


def test_cli_model_limit_and_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "sample_emails.json").write_text(json.dumps([sample(1), sample(2)]))
    monkeypatch.setattr(evaluator, "DATA_PATH", tmp_path)
    monkeypatch.chdir(tmp_path)
    configs: list[Settings] = []

    def client(config: Settings) -> MockClient:
        configs.append(config)
        return MockClient(config)

    monkeypatch.setattr(evaluator, "get_client", client)
    original_model = settings.llm_model
    assert evaluator.main(["--model", "comparison-model", "--limit", "1"]) == 0
    report = (tmp_path / "eval_report.md").read_text()
    assert "Emails evaluated 1" in report
    assert "Model `comparison-model`" in report
    assert configs[0].llm_model == "comparison-model"
    assert settings.llm_model == original_model


@pytest.mark.parametrize("correct,code", [(16, 1), (17, 0)])
def test_gate_threshold_and_failure_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    correct: int,
    code: int,
) -> None:
    row = sample()
    (tmp_path / "sample_emails.json").write_text(json.dumps([row]))
    gold = evaluator.Sample.model_validate(row)
    predictions = [
        evaluator.Prediction(
            gold,
            Category.quotation if index < correct else None,
            None,
            index >= correct,
            1,
            None,
        )
        for index in range(20)
    ]
    monkeypatch.setattr(evaluator, "DATA_PATH", tmp_path)
    monkeypatch.setattr(evaluator, "evaluate", lambda samples, client: predictions)
    monkeypatch.chdir(tmp_path)
    assert evaluator.main([]) == code
    assert (tmp_path / "eval_report.md").exists()


@pytest.mark.parametrize(
    "rows", [[], [{"labels": {"category": "unknown"}}], [{"labels": []}]]
)
def test_invalid_dataset_fails(tmp_path: Path, rows: list[Any]) -> None:
    path = tmp_path / "sample_emails.json"
    path.write_text(json.dumps(rows))
    with pytest.raises((ValueError, KeyError, TypeError)):
        evaluator.load_samples(path)


@pytest.mark.parametrize("limit", ["0", "-1"])
def test_invalid_limit(limit: str) -> None:
    with pytest.raises(SystemExit) as error:
        evaluator.main(["--limit", limit])
    assert error.value.code == 2


def test_review_metrics_and_thread_reporting(tmp_path: Path) -> None:
    parent = {**sample(1), "key": "parent", "message_id": "<parent@test>"}
    reply = {**sample(2), "key": "reply", "in_reply_to": "<parent@test>"}
    reply["labels"]["expected_needs_review"] = True
    reply["labels"]["thread_group"] = "parent"
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps([parent, reply]))
    first, second = evaluator.load_samples(path)
    assert second.labels.expected_needs_review
    predictions = [
        evaluator.Prediction(first, None, None, True, 1, None),
        evaluator.Prediction(second, None, None, True, 1, None),
    ]
    text, accuracy = evaluator.report(predictions, "mock", "test-model")
    assert accuracy == 0
    assert "Precision 50.00%" in text
    assert "Recall 100.00%" in text
    assert "false positives 1; false negatives 0; true negatives 0" in text
    assert "parent Message-ID found in evaluated subset 1/1" in text
    assert "thread_group 1/1" in text
    assert "Harness check only" in text
    assert "requires the database integration tests" in text
    limited, _ = evaluator.report(predictions[1:], "ollama", "test-model")
    assert "parent Message-ID found in evaluated subset 0/1" in limited


def test_nested_review_labels_survive_loading(tmp_path: Path) -> None:
    row = sample()
    row["labels"] = {
        "classification": row["labels"],
        "fields": row["labels"]["fields"],
        "expected_needs_review": True,
    }
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps([row]))
    assert evaluator.load_samples(path)[0].labels.expected_needs_review
