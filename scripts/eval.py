"""Check the synthetic fixture manifest before pipeline evaluation is available."""

import json
from pathlib import Path


def main() -> None:
    fixture = Path(__file__).resolve().parents[1] / "data" / "sample_emails.json"
    samples = json.loads(fixture.read_text(encoding="utf-8"))
    if not isinstance(samples, list):
        raise ValueError("Expected a list of synthetic emails")
    print(f"Synthetic fixtures: {len(samples)}. Classification evaluation awaits the pipeline.")


if __name__ == "__main__":
    main()
