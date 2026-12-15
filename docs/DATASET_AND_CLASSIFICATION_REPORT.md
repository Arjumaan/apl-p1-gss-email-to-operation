# Dataset, classification and board verification — 15 December 2026

The supplied 100-email corpus was copied unchanged. The six requested tasks
were completed in order, each followed by `make test` and
`make eval LLM_MODE=mock`. Classification tuning began only after the complete
untuned Ollama baseline was saved. No API contract, table or enum changed.

## Verification by task

| Task | Changes and observed output | Evidence |
| --- | --- | --- |
| 1. Dataset | Exact supplied repository-format file; README corpus description; 100-case parameterized mock coverage; demo assertions derive counts/approval candidates from selected data. `198 passed, 1 skipped`; script tests `31 passed`; build passed; Playwright `3 passed`; mock `96/100`, review `4/100`. | [Test output](verification/2026-12-15/task1-test.txt), [mock output](verification/2026-12-15/task1-mock.txt), [Playwright](verification/2026-12-15/task1-playwright.txt), [SHA-256](verification/2026-12-15/dataset-integrity.txt) |
| 2. Containers | Shared canonical normalizer for email rules and model output; override only one unambiguous rule value. All requested variants, alternatives and six specified corpus rows are tested. `222 passed, 1 skipped`; scripts `31 passed`; build passed; mock `96/100`. | [Tests](verification/2026-12-15/task2-test.txt), [mock](verification/2026-12-15/task2-mock.txt) |
| 3. Untuned real evaluation | All 100 emails evaluated before classifier tuning. **Gate failed at 80%**; vague cases caught `0/4`; mean `21030.75 ms`, p95 `35766.09 ms`. Post-task tests `222 passed, 1 skipped`; scripts `31 passed`; mock `96/100`. | [Full baseline, worst ten and vague cases](verification/2026-12-15/task3-full-report.md), [raw command output](verification/2026-12-15/task3-ollama.txt), [tests](verification/2026-12-15/task3-test.txt), [mock](verification/2026-12-15/task3-mock.txt) |
| 4. Eval honesty | Expected-review precision/recall and confusion counts; separate reply header/classification metrics; explicit database-free limitation; up to ten keyed errors with confidence. Mock labelled harness-only. Eight corpus reply integration cases assert actual job/reference reuse. `230 passed, 1 skipped`; scripts `33 passed`; build passed; mock `96/100`, review precision/recall `100%/100%`, reply headers `8/8`. | [Tests](verification/2026-12-15/task4-test.txt), [mock](verification/2026-12-15/task4-mock.txt) |
| 5. Board | Replaced refresh tile with Overdue and Needs Review; joined existing email API metadata onto cards; readable references/category/confidence; absolute dates fixed to Asia/Kolkata; branch references/titles enlarged to 28–30 px. Backend unchanged. `230 passed, 1 skipped`; scripts `33 passed`; build/lint passed; Playwright `4 passed`; mock `96/100`. | [Tests/build](verification/2026-12-15/task5-test.txt), [lint](verification/2026-12-15/task5-lint.txt), [Playwright](verification/2026-12-15/task5-playwright.txt), [mock](verification/2026-12-15/task5-mock.txt) |
| 6. Hygiene | README “Synthetic data only”; all 373 local Git blobs scanned (including unreachable objects), 10,455,689 bytes, against two local private credential values and common provider-token/private-key formats: no findings. No private env tracked; `infra/.env` ignored and absent from reachable history. `230 passed, 1 skipped`; scripts `33 passed`; build passed; mock `96/100`. | [Scan scope/results](verification/2026-12-15/task6-history-scan.json), [tests](verification/2026-12-15/task6-test.txt), [mock](verification/2026-12-15/task6-mock.txt) |

## Classification and Needs Review fix

`classify.md` now defines the seven department boundaries, including finance
notifications, customs filings versus BL amendments, quote validity, service
complaints and carrier notices. Five short synthetic examples replace the
previous four. No example or runtime rule looks up a corpus ID or label.

An intermediate candidate regressed new quotations to operations. Its run was
stopped after 71 emails and 17 errors/abstentions, making 85% mathematically
unreachable (best possible 83%). It caught all four vague cases and also retained
one initial 60-second read timeout. This was a partial development attempt,
not a completed benchmark. [Its records and stop reason](verification/2026-12-15/candidate1-summary.json)
and [raw output](verification/2026-12-15/candidate1-ollama.txt) are retained.
The final prompt restores a concrete new-quotation/equipment-comparison example
and clarifies that operations covers booking instructions and existing shipments.

`classification_review_reason()` runs before the model for rate/tracking requests
without a lane, equipment, shipment identifier, reference or reply-header anchor.
Specific billing/document issues and informational advisories are excluded.
Abstention returns no invented model confidence and records its reason in rule hits.
Existing Pydantic validation, invalid-JSON retry, timeout and confidence threshold
remain in force. The targeted probe is retained as development evidence and is
not an independent benchmark.

Final frozen-code checks: `245 passed, 1 skipped`, script tests `33 passed`,
frontend build passed, mock harness `96/100`, review precision/recall `100%/100%`.
See [test output](verification/2026-12-15/final-test.txt) and
[mock output](verification/2026-12-15/final-mock.txt).
The final runtime also passed all four Playwright checks in 20.8 seconds,
including live approval and SMTP delivery, the retry UI, public branch screen
and Kolkata date boundaries. Frontend lint and backend Ruff passed.
See [final Playwright output](verification/2026-12-15/final-playwright.txt),
[frontend lint](verification/2026-12-15/final-lint.txt) and the
[publication history scan](verification/2026-12-15/final-history-scan.json).
The publication scan covered 422 Git blobs (10,712,685 bytes), including newly
staged files and unreachable objects: no findings, no private env files tracked,
and `infra/.env` still ignored. The original task 6 scan is retained separately.

## Full Ollama before/after

Both complete runs used the configured `qwen2.5:3b-instruct` model on the same
local CPU host, temperature 0 and context 4096. The corpus and 85% gate are
unchanged. All 100 emails were evaluated; the four desired abstentions still
count as category errors. The final command returned `MAKE_OLLAMA_EXIT=0`.

| Metric | Untuned baseline | Final |
| --- | ---: | ---: |
| Category accuracy | 80/100 (80%) — FAIL | 93/100 (93%) — PASS |
| Expected vague emails caught | 0/4 | 4/4 |
| Needs Review rate | 0% | 4% |
| Needs Review precision / recall | N/A / 0% | 100% / 100% |
| Average latency | 21030.75 ms | 17403.90 ms |
| P95 latency | 35766.09 ms | 28167.35 ms |
| Reply category accuracy | 6/8 (75%) | 7/8 (87.5%) |
| Transport/JSON-validation failures | 0 | 0 |

| Category | Baseline recall | Final recall |
| --- | ---: | ---: |
| quotation | 93.33% | 93.33% |
| operations | 100% | 90% |
| documentation | 80% | 100% |
| finance | 50% | 90% |
| customs | 87.50% | 87.50% |
| exception | 0% | 85.71% |
| information | 80% | 100% |

The operations recall reduction includes the two deliberately abstained vague
status emails. Four desired abstentions plus three wrong category decisions
account for the seven final category errors.

| Quotation field (30 labelled quotations) | Baseline | Final |
| --- | ---: | ---: |
| origin | 21/30 (70%) | 18/30 (60%) |
| destination | 24/30 (80%) | 21/30 (70%) |
| container_type | 24/30 (80%) | 24/30 (80%) |
| quantity | 24/30 (80%) | 23/30 (76.67%) |
| cargo | 23/30 (76.67%) | 23/30 (76.67%) |

Extraction remains a limitation: origin/destination and quantity scores fell.
No extraction prompt tuning was included in the classification fix. All six
specifically requested reefer/LCL cases nevertheless produced their expected
canonical equipment values in the final real run: see
[per-case equipment results](verification/2026-12-15/special-equipment-results.json).
The strict field metric includes missing extraction for the two vague quotations
as incorrect, including their explicitly labelled null fields.

| Remaining wrong category | Expected | Predicted | Model confidence |
| --- | --- | --- | ---: |
| S070 | exception | operations | 0.99 |
| S100 | customs | operations | 0.99 |
| S085 | finance | information | 0.95 |

The other four category errors are the correct Needs Review decisions for S025,
S040, S046 and S066, with no model confidence because the rule ran first. There
are only seven final errors/abstentions; no extra errors were invented to fill ten
rows. The baseline report contains the requested ten highest-confidence errors.

Full evidence: [baseline report](verification/2026-12-15/task3-full-report.md),
[final report with per-case review decisions](verification/2026-12-15/final-full-report.md),
[raw final command output](verification/2026-12-15/final-ollama.txt),
[source/data hashes and method](verification/2026-12-15/evaluation-manifest.json),
and [root eval_report.md](../eval_report.md).

The final model remained warm from the targeted probe. An optional `sh` warm-up
invocation failed because it was absent from PowerShell's PATH; this did not
produce a benchmark failure, and the first full-run call succeeded in 19216 ms.
The corrected explicit Git Bash command was checked after the benchmark:
HTTP 200, JSON/schema valid, 2976 ms, one attempt. Its
[actual output](verification/2026-12-15/final-health-check.txt) is retained and
the PowerShell invocation is documented in README.

## Practical limits

- Model evaluation is database-free and uses synthetic data. Database-backed
  mock tests separately verify all eight job/reference thread links.
- These prompts were tuned against this corpus. Results are not an independent
  holdout estimate or a guarantee for real client mail.
- Model confidence is self-reported; high-confidence errors are retained in the
  reports. An early rule abstention has no invented model confidence.
- Playwright verified browser behavior, dates and computed text size. Physical
  readability at three metres requires checking the actual display onsite.
- The public branch endpoint still groups “Completed today” using UTC, matching
  its existing behavior; the screen states this. Displayed timestamps use
  Kolkata. No backend contract was changed for date presentation.
- Board metadata/counts use the existing endpoint's 1,000-email maximum, which
  covers this 100-email demo. Older cards outside that window show unavailable
  metadata rather than fabricated values.
- The history scan cannot prove absence of every unknown credential format,
  image-embedded secret or object that exists only on a remote deleted ref.
- The live stack remains configured for mock mode; explicit evaluation commands
  select Ollama. Existing stored classifications are not silently rewritten.
