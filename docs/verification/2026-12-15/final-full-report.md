# Evaluation report

- Model `qwen2.5:3b-instruct`
- LLM mode `ollama`
- Emails evaluated 100
- Category accuracy 93.00% (93/100)
- Needs Review 4.00% (4/100)
- Average latency 17403.90 ms
- P95 latency 28167.35 ms
- Accuracy gate PASS (minimum 85%)

## Needs Review decision

- Expected review cases caught 4/4
- Precision 100.00%
- Recall 100.00%
- True positives 4; false positives 0; false negatives 0; true negatives 96

## Thread replies (database-free)

- Replies 8; parent Message-ID found in evaluated subset 8/8
- Parent key matches labelled thread_group 8/8
- Reply category accuracy 87.50%
- Reply Needs Review 0/8
- This checks headers and classification only. Actual job/reference reuse requires the database integration tests; it is not inferred from category accuracy.

## Per-category precision and recall

| Category | Support | Precision | Recall |
| --- | ---: | ---: | ---: |
| quotation | 30 | 100.00% | 93.33% |
| operations | 20 | 90.00% | 90.00% |
| documentation | 20 | 100.00% | 100.00% |
| finance | 10 | 100.00% | 90.00% |
| customs | 8 | 100.00% | 87.50% |
| exception | 7 | 100.00% | 85.71% |
| information | 5 | 83.33% | 100.00% |

## Confusion matrix

Rows are true categories. Columns are predicted categories. Classification abstentions use needs_review.

| True / predicted | quotation | operations | documentation | finance | customs | exception | information | needs_review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quotation | 28 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| operations | 0 | 18 | 0 | 0 | 0 | 0 | 0 | 2 |
| documentation | 0 | 0 | 20 | 0 | 0 | 0 | 0 | 0 |
| finance | 0 | 0 | 0 | 9 | 0 | 0 | 1 | 0 |
| customs | 0 | 1 | 0 | 0 | 7 | 0 | 0 | 0 |
| exception | 0 | 1 | 0 | 0 | 0 | 6 | 0 | 0 |
| information | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 0 |

## Quotation field accuracy

| Field | Correct | Evaluated | Accuracy |
| --- | ---: | ---: | ---: |
| origin | 18 | 30 | 60.00% |
| destination | 21 | 30 | 70.00% |
| container_type | 24 | 30 | 80.00% |
| quantity | 23 | 30 | 76.67% |
| cargo | 23 | 30 | 76.67% |

## Highest-confidence category errors (up to ten)

| Key | Expected | Predicted | Model confidence |
| --- | --- | --- | ---: |
| S070 | exception | operations | 0.99 |
| S100 | customs | operations | 0.99 |
| S085 | finance | information | 0.95 |
| S025 | quotation | needs_review | N/A |
| S040 | quotation | needs_review | N/A |
| S046 | operations | needs_review | N/A |
| S066 | operations | needs_review | N/A |

## Evaluation definitions

- Category accuracy includes every evaluated email. Classification abstentions count as incorrect.
- Extraction runs for predicted quotations. Field accuracy is measured on labelled true quotations. Missing or failed extraction counts as incorrect.
- Only explicitly labelled fields are scored, including explicit nulls. Strings ignore case and repeated whitespace.
- Needs Review includes classification abstentions and failed quotation extraction.
- Latency covers classification and any extraction for each email, including retries. P95 uses the nearest-rank method.
- N/A means the metric has no supporting examples or predictions.

## Processing errors

- Insufficient shipment or lane context for rate/status request 4

## Ten highest-confidence category errors

Ties are ordered by email key. Intentional abstentions count against the unchanged category gate.

| Key | Expected | Predicted | Model confidence |
| --- | --- | --- | ---: |
| S070 | exception | operations | 0.99 |
| S100 | customs | operations | 0.99 |
| S085 | finance | information | 0.95 |
| S025 | quotation | needs_review | N/A — no model confidence |
| S040 | quotation | needs_review | N/A — no model confidence |
| S046 | operations | needs_review | N/A — no model confidence |
| S066 | operations | needs_review | N/A — no model confidence |

Only 7 category errors/abstentions exist; no additional errors were invented.

## Expected vague-email review decisions

Caught 4/4 expected review cases.

```json
[
  {
    "key": "S025",
    "expected": "quotation",
    "predicted": null,
    "needs_review": true,
    "confidence": null
  },
  {
    "key": "S040",
    "expected": "quotation",
    "predicted": null,
    "needs_review": true,
    "confidence": null
  },
  {
    "key": "S046",
    "expected": "operations",
    "predicted": null,
    "needs_review": true,
    "confidence": null
  },
  {
    "key": "S066",
    "expected": "operations",
    "predicted": null,
    "needs_review": true,
    "confidence": null
  }
]
```
