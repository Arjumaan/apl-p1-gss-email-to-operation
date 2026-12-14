# Evaluation report

- Model `qwen2.5:3b-instruct`
- LLM mode `mock`
- Emails evaluated 10
- Category accuracy 100.00% (10/10)
- Needs Review 0.00% (0/10)
- Average latency 5.94 ms
- P95 latency 13.92 ms
- Accuracy gate PASS (minimum 85%)

Mock mode uses ground-truth fixture lookup to verify the harness.

## Per-category precision and recall

| Category | Support | Precision | Recall |
| --- | ---: | ---: | ---: |
| quotation | 2 | 100.00% | 100.00% |
| operations | 2 | 100.00% | 100.00% |
| documentation | 2 | 100.00% | 100.00% |
| finance | 1 | 100.00% | 100.00% |
| customs | 1 | 100.00% | 100.00% |
| exception | 1 | 100.00% | 100.00% |
| information | 1 | 100.00% | 100.00% |

## Confusion matrix

Rows are true categories. Columns are predicted categories. Classification abstentions use needs_review.

| True / predicted | quotation | operations | documentation | finance | customs | exception | information | needs_review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quotation | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| operations | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| documentation | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 |
| finance | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| customs | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| exception | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| information | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |

## Quotation field accuracy

| Field | Correct | Evaluated | Accuracy |
| --- | ---: | ---: | ---: |
| origin | 2 | 2 | 100.00% |
| destination | 2 | 2 | 100.00% |
| container_type | 2 | 2 | 100.00% |
| quantity | 2 | 2 | 100.00% |
| cargo | 2 | 2 | 100.00% |

## Evaluation definitions

- Category accuracy includes every evaluated email. Classification abstentions count as incorrect.
- Extraction runs for predicted quotations. Field accuracy is measured on labelled true quotations. Missing or failed extraction counts as incorrect.
- Only explicitly labelled fields are scored, including explicit nulls. Strings ignore case and repeated whitespace.
- Needs Review includes classification abstentions and failed quotation extraction.
- Latency covers classification and any extraction for each email, including retries. P95 uses the nearest-rank method.
- N/A means the metric has no supporting examples or predictions.

## Processing errors

None.
