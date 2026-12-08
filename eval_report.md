# Evaluation report

- Model `qwen2.5:3b-instruct`
- LLM mode `ollama`
- Emails evaluated 3
- Category accuracy 0.00% (0/3)
- Needs Review 100.00% (3/3)
- Average latency 22.81 ms
- P95 latency 47.62 ms
- Accuracy gate FAIL (minimum 85%)

## Per-category precision and recall

| Category | Support | Precision | Recall |
| --- | ---: | ---: | ---: |
| quotation | 1 | N/A | 0.00% |
| operations | 0 | N/A | N/A |
| documentation | 1 | N/A | 0.00% |
| finance | 1 | N/A | 0.00% |
| customs | 0 | N/A | N/A |
| exception | 0 | N/A | N/A |
| information | 0 | N/A | N/A |

## Confusion matrix

Rows are true categories. Columns are predicted categories. Classification abstentions use needs_review.

| True / predicted | quotation | operations | documentation | finance | customs | exception | information | needs_review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quotation | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| operations | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| documentation | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| finance | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| customs | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| exception | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| information | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Quotation field accuracy

| Field | Correct | Evaluated | Accuracy |
| --- | ---: | ---: | ---: |
| origin | 0 | 1 | 0.00% |
| destination | 0 | 1 | 0.00% |
| container_type | 0 | 1 | 0.00% |
| quantity | 0 | 1 | 0.00% |
| cargo | 0 | 1 | 0.00% |

## Evaluation definitions

- Category accuracy includes every evaluated email. Classification abstentions count as incorrect.
- Extraction runs for predicted quotations. Field accuracy is measured on labelled true quotations. Missing or failed extraction counts as incorrect.
- Only explicitly labelled fields are scored, including explicit nulls. Strings ignore case and repeated whitespace.
- Needs Review includes classification abstentions and failed quotation extraction.
- Latency covers classification and any extraction for each email, including retries. P95 uses the nearest-rank method.
- N/A means the metric has no supporting examples or predictions.

## Processing errors

- ConnectError 3
