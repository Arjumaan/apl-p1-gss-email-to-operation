import pytest

from app.services.classify import classify
from app.services.rules import apply_rules, classification_review_reason
from app.tests.test_ai import FakeClient


@pytest.mark.parametrize(
    "subject,body",
    [
        ("Freight rate please", "Please share your offer; I have no shipment details."),
        ("Tracking", "Can someone check this for me?"),
        ("Checking in", "Where is our shipment?"),
        ("Status needed", "Please update us today."),
    ],
)
def test_unanchored_requests_abstain_before_model(subject: str, body: str) -> None:
    client = FakeClient(["invalid JSON should not be called"])
    result = classify({"subject": subject, "body_text": body}, client)
    assert result.category is None and result.result is None
    assert "Insufficient" in result.error
    assert result.rule_hits["needs_review_reason"] == result.error
    assert not client.calls


@pytest.mark.parametrize(
    "extra",
    [
        {"body_text": "Please quote 20FT equipment."},
        {"body_text": "Please quote from Busan to Vancouver."},
        {"body_text": "Status of booking # BK-1234?"},
        {"body_text": "Status of ABCD1234567?"},
        {"body_text": "Please quote GSS-SALES-2026-00123."},
        {"in_reply_to": "<parent@example.test>"},
        {"body_text": "Please quote from UnknownPort to OtherPort."},
        {"subject": "Rate notice", "body_text": "GRI surcharge notice for next month."},
        {
            "subject": "Shipping advisory: rate increase",
            "body_text": "General rate increase effective next month.",
        },
        {"subject": "Thanks", "body_text": "Thank you for your assistance."},
        {"subject": "Payment status", "body_text": "Please confirm invoice payment."},
    ],
)
def test_identifiable_requests_and_other_categories_are_not_preempted(
    extra: dict[str, str],
) -> None:
    email = {"subject": "Rate / status", "body_text": "Please update.", **extra}
    assert classification_review_reason(email, apply_rules(email)) is None
