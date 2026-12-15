"""Retain full eval output and compare genuine per-email model decisions."""

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
FOLDER = Path(__file__).resolve().parent


def load_lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def summarize(prefix: str, report_name: str, output_name: str) -> None:
    rows = json.loads((ROOT / "data/sample_emails.json").read_text())
    samples = {row["key"]: row for row in rows}
    predictions = load_lines(FOLDER / f"{prefix}-classifications.jsonl")
    fields = {row["key"]: row for row in load_lines(FOLDER / f"{prefix}-extractions.jsonl")}
    assert len(predictions) == len(samples) == 100
    assert len({prediction["key"] for prediction in predictions}) == 100
    review_cases = []
    wrong = []
    for prediction in predictions:
        key = prediction["key"]
        expected = samples[key]["labels"]["classification"]["category"]
        predicted = prediction["predicted"]
        if predicted != expected:
            wrong.append({**prediction, "expected": expected})
        if samples[key]["labels"].get("expected_needs_review"):
            extraction = fields.get(key)
            sent_to_review = predicted is None or bool(extraction and extraction["error"])
            review_cases.append({
                "key": key, "expected": expected, "predicted": predicted,
                "needs_review": sent_to_review, "confidence": prediction["confidence"],
            })
    wrong.sort(key=lambda prediction: (-(prediction["confidence"] or 0), prediction["key"]))
    summary = {
        "evaluated": len(predictions),
        "category_correct": len(predictions) - len(wrong),
        "expected_review_caught": sum(case["needs_review"] for case in review_cases),
        "expected_review_count": len(review_cases),
        "review_cases": review_cases,
        "worst_misclassifications": wrong[:10],
    }
    lines = [
        (FOLDER / report_name).read_text(encoding="utf-8-sig").rstrip(),
        "", "## Ten highest-confidence category errors", "",
        "Ties are ordered by email key. Intentional abstentions count against the unchanged category gate.",
        "", "| Key | Expected | Predicted | Model confidence |",
        "| --- | --- | --- | ---: |",
    ]
    for prediction in wrong[:10]:
        confidence = prediction.get("model_confidence")
        if confidence is None:
            confidence = prediction["confidence"]
        lines.append(
            f"| {prediction['key']} | {prediction['expected']} | "
            f"{prediction['predicted'] or 'needs_review'} | "
            f"{confidence if confidence is not None else 'N/A — no model confidence'} |"
        )
    if len(wrong) < 10:
        lines += ["", f"Only {len(wrong)} category errors/abstentions exist; no additional errors were invented."]
    lines += [
        "", "## Expected vague-email review decisions", "",
        f"Caught {summary['expected_review_caught']}/{len(review_cases)} expected review cases.",
        "", "```json", json.dumps(review_cases, indent=2), "```", "",
    ]
    (FOLDER / output_name).write_text("\n".join(lines), encoding="utf-8")
    (FOLDER / f"{prefix}-summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix")
    parser.add_argument("report")
    parser.add_argument("output")
    args = parser.parse_args()
    summarize(args.prefix, args.report, args.output)
