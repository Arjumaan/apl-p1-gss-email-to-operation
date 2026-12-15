# Evaluation report

- Model `qwen2.5:3b-instruct`
- LLM mode `ollama`
- Emails evaluated 100
- Category accuracy 80.00% (80/100)
- Needs Review 0.00% (0/100)
- Average latency 21030.75 ms
- P95 latency 35766.09 ms
- Accuracy gate FAIL (minimum 85%)

## Per-category precision and recall

| Category | Support | Precision | Recall |
| --- | ---: | ---: | ---: |
| quotation | 30 | 100.00% | 93.33% |
| operations | 20 | 71.43% | 100.00% |
| documentation | 20 | 100.00% | 80.00% |
| finance | 10 | 100.00% | 50.00% |
| customs | 8 | 46.67% | 87.50% |
| exception | 7 | N/A | 0.00% |
| information | 5 | 50.00% | 80.00% |

## Confusion matrix

Rows are true categories. Columns are predicted categories. Classification abstentions use needs_review.

| True / predicted | quotation | operations | documentation | finance | customs | exception | information | needs_review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quotation | 28 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| operations | 0 | 20 | 0 | 0 | 0 | 0 | 0 | 0 |
| documentation | 0 | 1 | 16 | 0 | 3 | 0 | 0 | 0 |
| finance | 0 | 0 | 0 | 5 | 1 | 0 | 4 | 0 |
| customs | 0 | 1 | 0 | 0 | 7 | 0 | 0 | 0 |
| exception | 0 | 3 | 0 | 0 | 4 | 0 | 0 | 0 |
| information | 0 | 1 | 0 | 0 | 0 | 0 | 4 | 0 |

## Quotation field accuracy

| Field | Correct | Evaluated | Accuracy |
| --- | ---: | ---: | ---: |
| origin | 21 | 30 | 70.00% |
| destination | 24 | 30 | 80.00% |
| container_type | 24 | 30 | 80.00% |
| quantity | 24 | 30 | 80.00% |
| cargo | 23 | 30 | 76.67% |

## Evaluation definitions

- Category accuracy includes every evaluated email. Classification abstentions count as incorrect.
- Extraction runs for predicted quotations. Field accuracy is measured on labelled true quotations. Missing or failed extraction counts as incorrect.
- Only explicitly labelled fields are scored, including explicit nulls. Strings ignore case and repeated whitespace.
- Needs Review includes classification abstentions and failed quotation extraction.
- Latency covers classification and any extraction for each email, including retries. P95 uses the nearest-rank method.
- N/A means the metric has no supporting examples or predictions.

## Processing errors

None.

## Ten highest-confidence category errors

Ties are ordered by email key. Intentional abstentions count against the unchanged category gate.

| Key | Expected | Predicted | Model confidence |
| --- | --- | --- | ---: |
| S027 | finance | information | 0.98 |
| S003 | finance | customs | 0.95 |
| S004 | exception | operations | 0.95 |
| S008 | documentation | customs | 0.95 |
| S014 | documentation | customs | 0.95 |
| S017 | finance | information | 0.95 |
| S026 | exception | operations | 0.95 |
| S029 | documentation | customs | 0.95 |
| S034 | exception | customs | 0.95 |
| S036 | finance | information | 0.95 |

## Expected vague-email review decisions

Caught 0/4 expected review cases.

```json
[
  {
    "key": "S025",
    "expected": "quotation",
    "predicted": "quotation",
    "needs_review": false,
    "confidence": 0.95
  },
  {
    "key": "S040",
    "expected": "quotation",
    "predicted": "quotation",
    "needs_review": false,
    "confidence": 0.95
  },
  {
    "key": "S046",
    "expected": "operations",
    "predicted": "operations",
    "needs_review": false,
    "confidence": 0.95
  },
  {
    "key": "S066",
    "expected": "operations",
    "predicted": "operations",
    "needs_review": false,
    "confidence": 0.95
  }
]
```
