"""Evaluate synthetic freight emails without importing or opening the database layer."""

import argparse
import json
import math
import statistics
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any

from pydantic import AliasChoices, BaseModel, Field, ValidationError

from app.config import settings
from app.schemas import Category, QuotationFields, Urgency
from app.services.classify import classify
from app.services.extract import extract
from app.services.llm import LLMClient, MockClient, get_client
from app.services.rules import DATA_PATH

FIELDS = ("origin", "destination", "container_type", "quantity", "cargo")
THRESHOLD = 0.85


class Labels(BaseModel):
    category: Category
    urgency: Urgency
    existing_reference: str | None = None
    fields: QuotationFields = Field(default_factory=QuotationFields)


class Sample(BaseModel):
    id: str | int = Field(validation_alias=AliasChoices("id", "message_id"))
    mailbox: str = ""
    from_addr: str = Field(
        default="", validation_alias=AliasChoices("from", "from_addr")
    )
    subject: str
    body: str = Field(validation_alias=AliasChoices("body", "body_text"))
    in_reply_to: str | None = None
    labels: Labels

    def email(self) -> dict[str, Any]:
        return {
            "message_id": str(self.id),
            "subject": self.subject,
            "body_text": self.body,
            "in_reply_to": self.in_reply_to,
            "from_addr": self.from_addr,
            "mailbox_address": self.mailbox,
        }


@dataclass
class Prediction:
    sample: Sample
    category: Category | None
    fields: QuotationFields | None
    needs_review: bool
    latency_ms: float
    error: str | None


def load_samples(path: Path) -> list[Sample]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Dataset must be a non-empty JSON list")
    samples = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("labels"), dict):
            raise TypeError("Each email must be an object with a labels object")
        # Preserve compatibility with fixtures created before the evaluation contract.
        labels = row["labels"]
        normalized = dict(labels.get("classification", labels))
        normalized["fields"] = labels.get("fields", labels.get("quotation", {}))
        samples.append(Sample.model_validate({**row, "labels": normalized}))
    if len({str(sample.id) for sample in samples}) != len(samples):
        raise ValueError("Dataset IDs must be unique")
    return samples


def evaluate(samples: list[Sample], client: LLMClient) -> list[Prediction]:
    predictions = []
    for sample in samples:
        started = perf_counter()
        classified = classify(sample.email(), client)
        extracted = None
        needs_review = classified.category is None
        error = classified.error
        if classified.category == Category.quotation:
            result = extract(sample.email(), client)
            needs_review = needs_review or result.category is None
            error = error or result.error
            if result.category is not None and isinstance(
                result.result, QuotationFields
            ):
                extracted = result.result
        predictions.append(
            Prediction(
                sample=sample,
                category=classified.category,
                fields=extracted,
                needs_review=needs_review,
                latency_ms=(perf_counter() - started) * 1000,
                error=error,
            )
        )
    return predictions


def same_field(expected: Any, actual: Any) -> bool:
    if isinstance(expected, str) and isinstance(actual, str):
        return (
            " ".join(expected.split()).casefold() == " ".join(actual.split()).casefold()
        )
    return expected == actual


def percent(correct: int, total: int) -> str:
    return f"{correct / total:.2%}" if total else "N/A"


def report(predictions: list[Prediction], mode: str, model: str) -> tuple[str, float]:
    total = len(predictions)
    correct = sum(item.category == item.sample.labels.category for item in predictions)
    accuracy = correct / total
    review = sum(item.needs_review for item in predictions)
    latencies = sorted(item.latency_ms for item in predictions)
    p95 = latencies[math.ceil(0.95 * total) - 1]
    lines = [
        "# Evaluation report",
        "",
        f"- Model `{model}`",
        f"- LLM mode `{mode}`",
        f"- Emails evaluated {total}",
        f"- Category accuracy {percent(correct, total)} ({correct}/{total})",
        f"- Needs Review {percent(review, total)} ({review}/{total})",
        f"- Average latency {statistics.mean(latencies):.2f} ms",
        f"- P95 latency {p95:.2f} ms",
        f"- Accuracy gate {'PASS' if accuracy >= THRESHOLD else 'FAIL'} (minimum {THRESHOLD:.0%})",
        "",
    ]
    if mode == "mock":
        lines += [
            "Mock mode uses ground-truth fixture lookup to verify the harness.",
            "",
        ]
    lines += [
        "## Per-category precision and recall",
        "",
        "| Category | Support | Precision | Recall |",
        "| --- | ---: | ---: | ---: |",
    ]
    categories = list(Category)
    matrix = Counter(
        (
            item.sample.labels.category.value,
            item.category.value if item.category is not None else "needs_review",
        )
        for item in predictions
    )
    for category in categories:
        support = sum(item.sample.labels.category == category for item in predictions)
        predicted = sum(item.category == category for item in predictions)
        true_positive = matrix[(category.value, category.value)]
        lines.append(
            f"| {category.value} | {support} | {percent(true_positive, predicted)} | {percent(true_positive, support)} |"
        )
    columns = [category.value for category in categories] + ["needs_review"]
    lines += [
        "",
        "## Confusion matrix",
        "",
        "Rows are true categories. Columns are predicted categories. Classification abstentions use needs_review.",
        "",
        "| True / predicted | " + " | ".join(columns) + " |",
        "| --- | " + " | ".join("---:" for _ in columns) + " |",
    ]
    for category in categories:
        lines.append(
            "| "
            + category.value
            + " | "
            + " | ".join(str(matrix[(category.value, column)]) for column in columns)
            + " |"
        )
    lines += [
        "",
        "## Quotation field accuracy",
        "",
        "| Field | Correct | Evaluated | Accuracy |",
        "| --- | ---: | ---: | ---: |",
    ]
    for field in FIELDS:
        relevant = [
            item
            for item in predictions
            if item.sample.labels.category == Category.quotation
            and field in item.sample.labels.fields.model_fields_set
        ]
        matched = sum(
            item.fields is not None
            and same_field(
                getattr(item.sample.labels.fields, field),
                getattr(item.fields, field),
            )
            for item in relevant
        )
        lines.append(
            f"| {field} | {matched} | {len(relevant)} | {percent(matched, len(relevant))} |"
        )
    errors = Counter(item.error for item in predictions if item.error)
    lines += [
        "",
        "## Evaluation definitions",
        "",
        "- Category accuracy includes every evaluated email. Classification abstentions count as incorrect.",
        "- Extraction runs for predicted quotations. Field accuracy is measured on labelled true quotations. Missing or failed extraction counts as incorrect.",
        "- Only explicitly labelled fields are scored, including explicit nulls. Strings ignore case and repeated whitespace.",
        "- Needs Review includes classification abstentions and failed quotation extraction.",
        "- Latency covers classification and any extraction for each email, including retries. P95 uses the nearest-rank method.",
        "- N/A means the metric has no supporting examples or predictions.",
        "",
        "## Processing errors",
        "",
    ]
    if errors:
        lines += [f"- {name} {count}" for name, count in sorted(errors.items())]
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n", accuracy


def positive_limit(value: str) -> int:
    result = int(value)
    if result < 1:
        raise argparse.ArgumentTypeError("--limit must be positive")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", help="Override LLM_MODEL for this evaluation")
    parser.add_argument(
        "--limit", type=positive_limit, help="Evaluate the first N emails"
    )
    args = parser.parse_args(argv)
    if args.model is not None and not args.model.strip():
        parser.error("--model must be non-empty")
    try:
        path = DATA_PATH / "sample_emails.json"
        samples = load_samples(path)
        if args.limit is not None:
            samples = samples[: args.limit]
        config = (
            settings.model_copy(update={"llm_model": args.model})
            if args.model
            else settings
        )
        client = get_client(config)
        if isinstance(client, MockClient):
            client.samples_path = path
        predictions = evaluate(samples, client)
        markdown, accuracy = report(predictions, config.llm_mode, client.model)
        Path("eval_report.md").write_text(markdown, encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, ValidationError) as error:
        print(f"Evaluation failed: {error}", file=sys.stderr)
        return 2
    print(markdown, end="")
    return 0 if accuracy >= THRESHOLD else 1


if __name__ == "__main__":
    raise SystemExit(main())
