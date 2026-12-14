# Evaluation report

- Model `qwen2.5:3b-instruct`
- LLM mode `ollama`
- Emails evaluated 100
- Category accuracy 82.00% (82/100)
- Needs Review 0.00% (0/100)
- Average latency 22809.31 ms
- P95 latency 33518.38 ms
- Accuracy gate FAIL (minimum 85%)

## Per-category precision and recall

| Category | Support | Precision | Recall |
| --- | ---: | ---: | ---: |
| quotation | 30 | 100.00% | 93.33% |
| operations | 20 | 62.50% | 100.00% |
| documentation | 20 | 100.00% | 85.00% |
| finance | 10 | 100.00% | 70.00% |
| customs | 8 | 63.64% | 87.50% |
| exception | 7 | N/A | 0.00% |
| information | 5 | 60.00% | 60.00% |

## Confusion matrix

Rows are true categories. Columns are predicted categories. Classification abstentions use needs_review.

| True / predicted | quotation | operations | documentation | finance | customs | exception | information | needs_review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quotation | 28 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| operations | 0 | 20 | 0 | 0 | 0 | 0 | 0 | 0 |
| documentation | 0 | 1 | 17 | 0 | 2 | 0 | 0 | 0 |
| finance | 0 | 0 | 0 | 7 | 1 | 0 | 2 | 0 |
| customs | 0 | 1 | 0 | 0 | 7 | 0 | 0 | 0 |
| exception | 0 | 6 | 0 | 0 | 1 | 0 | 0 | 0 |
| information | 0 | 2 | 0 | 0 | 0 | 0 | 3 | 0 |

## Quotation field accuracy

| Field | Correct | Evaluated | Accuracy |
| --- | ---: | ---: | ---: |
| origin | 21 | 30 | 70.00% |
| destination | 24 | 30 | 80.00% |
| container_type | 14 | 30 | 46.67% |
| quantity | 24 | 30 | 80.00% |
| cargo | 24 | 30 | 80.00% |

## Evaluation definitions

- Category accuracy includes every evaluated email. Classification abstentions count as incorrect.
- Extraction runs for predicted quotations. Field accuracy is measured on labelled true quotations. Missing or failed extraction counts as incorrect.
- Only explicitly labelled fields are scored, including explicit nulls. Strings ignore case and repeated whitespace.
- Needs Review includes classification abstentions and failed quotation extraction.
- Latency covers classification and any extraction for each email, including retries. P95 uses the nearest-rank method.
- N/A means the metric has no supporting examples or predictions.

## Processing errors

None.
