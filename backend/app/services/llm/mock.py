import json
from pathlib import Path
from typing import Any

from app.config import Settings, settings
from app.services.llm.client import LLMClient
from app.services.rules import DATA_PATH


class MockClient(LLMClient):
    def __init__(
        self, config: Settings = settings, samples_path: Path | None = None
    ) -> None:
        super().__init__(config)
        self.samples_path = samples_path or DATA_PATH / "sample_emails.json"

    def _generate(
        self,
        system: str,
        user: str,
        schema: dict[str, Any],
        temperature: float,
    ) -> str:
        email = json.loads(user)["email"]
        samples = json.loads(self.samples_path.read_text(encoding="utf-8"))
        match = next(
            (
                row
                for row in samples
                if email.get("message_id")
                and str(email["message_id"])
                in {str(row.get("message_id")), str(row.get("id"))}
            ),
            None,
        )
        if match is None:
            match = next(
                (
                    row
                    for row in samples
                    if email.get("subject") and row.get("subject") == email["subject"]
                ),
                None,
            )
        labels = (match or {}).get("labels", {})
        title = schema["title"]
        if title == "ClassificationResult":
            result = self._classify(email)
            result.update(
                labels.get(
                    "classification",
                    {key: value for key, value in labels.items() if key in result},
                )
            )
            if labels.get("expected_needs_review"):
                result["confidence"] = 0.35
        elif title == "QuotationFields":
            result = labels.get("fields", labels.get("quotation", {}))
        else:
            signature = json.loads(user)["signature"]
            result = labels.get(
                "draft",
                {
                    "subject": "Re: " + str(email.get("subject") or "Your enquiry"),
                    "body": f"Thank you for your email. We are reviewing your request and will share an update.\n\n{signature}",
                },
            )
        return json.dumps(result)

    @staticmethod
    def _classify(email: dict[str, Any]) -> dict[str, Any]:
        text = (
            str(email.get("subject") or "") + " " + str(email.get("body_text") or "")
        ).lower()
        category = "information"
        keywords = [
            ("exception", ("delay", "damaged", "complaint")),
            ("finance", ("invoice", "payment", "refund")),
            ("customs", ("customs", "clearance", "duty")),
            ("documentation", ("bill of lading", "document", "certificate")),
            ("quotation", ("quote", "quotation", "rate", "freight cost")),
            ("operations", ("tracking", "shipment", "container", "booking")),
        ]
        for name, words in keywords:
            if any(word in text for word in words):
                category = name
                break
        return {
            "category": category,
            "urgency": "high" if "urgent" in text else "normal",
            "intent": "request",
            "customer_name": None,
            "existing_reference": None,
            "summary": str(email.get("subject") or "Email enquiry")[:160],
            "confidence": 0.35
            if category == "information"
            and any(phrase in text for phrase in ("please help", "not sure", "unclear"))
            else 0.8,
        }
