import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from app.config import settings
from app.schemas import Category, ClassificationResult, DraftResult, QuotationFields
from app.services.classify import classify
from app.services.draft import draft
from app.services.extract import extract
from app.services.llm import MockClient, OllamaClient, OpenAICompatClient, get_client
from app.services.llm.client import LLMClient
from app.services.rules import DATA_PATH, apply_rules, find_reference

FIXTURES = Path(__file__).with_name("fixtures") / "legacy_samples.json"
SAMPLES = json.loads(FIXTURES.read_text())
EMAIL = SAMPLES[0]
LABEL = EMAIL["labels"]["classification"]


@pytest.mark.parametrize(
    "sample",
    json.loads((DATA_PATH / "sample_emails.json").read_text()),
    ids=lambda sample: sample.get("key", sample["id"]),
)
def test_repository_corpus_mock_classification(sample: dict[str, Any]) -> None:
    labels = sample["labels"].get("classification", sample["labels"])
    result = classify(sample, MockClient())
    expected = (
        None if sample["labels"].get("expected_needs_review") else labels["category"]
    )
    assert result.category == expected


class FakeClient(LLMClient):
    def __init__(self, outputs: list[str]) -> None:
        super().__init__(settings.model_copy(update={"llm_mode": "mock"}))
        self.outputs = outputs
        self.calls: list[dict[str, Any]] = []

    def _generate(
        self,
        system: str,
        user: str,
        schema: dict[str, Any],
        temperature: float,
    ) -> str:
        self.calls.append(
            {"system": system, "user": json.loads(user), "schema": schema}
        )
        return self.outputs[min(len(self.calls) - 1, len(self.outputs) - 1)]


def test_mock_ground_truth_by_id_and_subject() -> None:
    client = MockClient(samples_path=FIXTURES)
    for sample in SAMPLES:
        result = classify(sample, client)
        assert result.category == sample["labels"]["classification"]["category"]
        assert result.model == settings.llm_model
        assert result.latency_ms >= 0
        by_subject = classify({"subject": sample["subject"]}, client)
        assert by_subject.result == result.result


@pytest.mark.parametrize(
    "subject,category",
    [
        ("Please quote a freight rate", "quotation"),
        ("Invoice payment", "finance"),
        ("Urgent shipment delay", "exception"),
        ("Customs clearance", "customs"),
        ("Bill of lading", "documentation"),
        ("Track shipment", "operations"),
        ("Thank you", "information"),
    ],
)
def test_mock_keyword_fallback(subject: str, category: str) -> None:
    assert (
        classify(
            {"subject": subject, "body_text": "20GP Chennai to Singapore"},
            MockClient(samples_path=FIXTURES),
        ).category
        == category
    )


def test_mock_extraction_and_department_signature() -> None:
    result = extract(EMAIL, MockClient(samples_path=FIXTURES))
    assert isinstance(result.result, QuotationFields)
    assert result.result.origin == "Chennai"
    assert result.result.container_type == "40HC"
    result = draft(
        EMAIL,
        MockClient(samples_path=FIXTURES),
        department="OPS",
        category=Category.operations,
    )
    assert isinstance(result.result, DraftResult)
    assert result.result.body.endswith("GSS Operations Team")
    assert draft(EMAIL, MockClient(samples_path=FIXTURES)).result.body.endswith(
        "GSS Sales Team"
    )


@pytest.mark.parametrize(
    "output",
    [
        "not JSON",
        "[]",
        '{"category":"illegal"}',
        json.dumps({**LABEL, "confidence": 1.1}),
    ],
)
def test_invalid_output_retried_once_then_review(output: str) -> None:
    client = FakeClient([output])
    result = classify(EMAIL, client)
    assert result.category is None
    assert result.error == "LLMValidationError"
    assert len(client.calls) == 2


def test_invalid_then_valid_and_rule_precedence() -> None:
    client = FakeClient(["broken", json.dumps(LABEL)])
    email = {
        **EMAIL,
        "subject": "GSS-OPS-2026-00009",
        "body_text": "40HC " + "x" * 4000,
    }
    result = classify(email, client, {"<parent@gss.test>": "GSS-DOCS-2026-00001"})
    assert result.category == Category.quotation
    assert result.result.existing_reference == "GSS-OPS-2026-00009"
    assert len(client.calls) == 2
    payload = client.calls[0]["user"]
    assert len(payload["email"]["body_text"]) == 3000
    assert payload["rule_hits"]["container_types"] == ["40HC"]
    assert "labels" not in payload["email"]


def test_low_confidence_routes_to_review() -> None:
    client = FakeClient([json.dumps({**LABEL, "confidence": 0.1})])
    assert classify(EMAIL, client).category is None
    assert len(client.calls) == 1


def test_mock_ambiguous_request_needs_review() -> None:
    result = classify(
        {
            "subject": "Please help: unclear request",
            "body_text": "I am not sure which team should handle this.",
        },
        MockClient(samples_path=FIXTURES),
    )
    assert result.category is None
    assert result.result.confidence == 0.35


@pytest.mark.parametrize("service", [extract, draft])
def test_extract_and_draft_validation_failure(service: Any) -> None:
    client = FakeClient(["broken"])
    assert service(EMAIL, client).category is None
    assert len(client.calls) == 2


def test_generic_reefer_rule_preserves_specific_validated_code() -> None:
    result = extract(
        {"subject": "Reefer quote", "body_text": "3 x 40 reefer"},
        FakeClient(['{"container_type":"40RH"}']),
    )
    assert result.result.container_type == "40RH"


def test_rules_and_header_thread_linkage(monkeypatch: pytest.MonkeyPatch) -> None:
    email = {
        "subject": "Re: gss-sales-2026-00481",
        "body_text": "20GP 40 GP 40HC 45HC reefer via JNPT, Singapore and Rotterdam",
        "in_reply_to": "<parent@gss.test>",
        "references_header": "<root@gss.test> <parent@gss.test>",
    }
    hits = apply_rules(email, {"<parent@gss.test>": "GSS-DOCS-2026-00002"})
    assert hits["existing_reference"] == "GSS-DOCS-2026-00002"
    assert hits["thread_message_ids"] == ["<parent@gss.test>", "<root@gss.test>"]
    assert hits["container_types"] == ["20GP", "40GP", "40HC", "45HC", "reefer"]
    assert hits["ports"] == ["Nhava Sheva", "Singapore", "Rotterdam"]
    monkeypatch.setattr(settings, "reference_prefix", "DEMO")
    assert find_reference("DEMO-OPS-2026-00001") == "DEMO-OPS-2026-00001"


@pytest.mark.parametrize("kind", ["ollama", "openai_compat"])
def test_http_clients_payload_headers_and_timeout(kind: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.headers["CF-Access-Client-Id"] == "synthetic-client"
        assert request.headers["CF-Access-Client-Secret"] == "synthetic-secret"
        assert request.headers["Authorization"] == "Bearer synthetic-key"
        assert 59 <= request.extensions["timeout"]["read"] <= 60
        assert body["model"] == settings.llm_model
        if kind == "ollama":
            assert request.url.path == "/api/chat"
            assert body["stream"] is False
            assert body["options"] == {"temperature": 0, "num_ctx": 4096}
            assert body["format"] == ClassificationResult.model_json_schema()
            response = {"message": {"content": json.dumps(LABEL)}}
        else:
            assert request.url.path == "/v1/chat/completions"
            schema = body["response_format"]["json_schema"]["schema"]
            assert body["response_format"]["type"] == "json_schema"
            assert set(schema["required"]) == set(schema["properties"])
            assert schema["additionalProperties"] is False
            response = {"choices": [{"message": {"content": json.dumps(LABEL)}}]}
        return httpx.Response(200, json=response)

    config = settings.model_copy(
        update={
            "llm_mode": kind,
            "llm_base_url": "http://fake",
            "cf_access_client_id": "synthetic-client",
            "cf_access_client_secret": "synthetic-secret",
            "llm_api_key": "synthetic-key",
        }
    )
    cls = OllamaClient if kind == "ollama" else OpenAICompatClient
    client = cls(config, transport=httpx.MockTransport(handler))
    assert client.generate_json("system", "user", ClassificationResult) == LABEL


def test_transport_error_returns_review() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Synthetic timeout", request=request)

    client = OllamaClient(transport=httpx.MockTransport(handler))
    assert classify(EMAIL, client).category is None


@pytest.mark.parametrize(
    "mode,kind",
    [
        ("mock", MockClient),
        ("ollama", OllamaClient),
        ("openai_compat", OpenAICompatClient),
    ],
)
def test_client_selection(mode: str, kind: type[LLMClient]) -> None:
    assert isinstance(get_client(settings.model_copy(update={"llm_mode": mode})), kind)


def test_schemas_and_few_shot_examples() -> None:
    prompts = Path(__file__).resolve().parents[1] / "prompts"
    for name, schema in [
        ("classify", ClassificationResult),
        ("extract_quotation", QuotationFields),
        ("draft_reply", DraftResult),
    ]:
        rows = json.loads((prompts / f"{name}.json").read_text())
        assert 3 <= len(rows) <= 5
        for row in rows:
            schema.model_validate(row["output"])
    assert QuotationFields().model_dump()["quantity"] is None
    with pytest.raises(ValidationError):
        ClassificationResult.model_validate({**LABEL, "urgency": "critical"})


@pytest.mark.real_llm
def test_real_llm() -> None:
    assert settings.llm_mode != "mock"
    result = classify(EMAIL)
    assert result.category is not None, result.error
    assert result.latency_ms > 0
