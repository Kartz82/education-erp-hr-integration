# Phase 2 report: API loaders into erp_raw

Built 2026-12-15 in the cloud workspace against `EduDW` loaded by EDW's own `make rebuild` (EDW batch 1, Succeeded, as of 2026-06-01). Phase commit `5b174cf`; figures from commit `1916a5b`.

## How to run

```
make edw-check
make deploy
make api AS_OF=2026-06-30      # second terminal
make full AS_OF=2026-06-30
```

## Output (extract steps of `make rebuild`)

```
ExtractCostCenters                   ok  in=19 out=19 rejected=0
ExtractAccountCombinations           ok  in=157 out=157 rejected=0
ExtractSuppliers                     ok  in=152 out=152 rejected=0
ExtractPositions                     ok  in=427 out=427 rejected=0
ExtractWorkers                       ok  in=409 out=409 rejected=0
ExtractWorkerExternalIdentifiers     ok  in=249 out=249 rejected=0
ExtractAssignments                   ok  in=440 out=440 rejected=0
ExtractBudgetLines                   ok  in=1740 out=1740 rejected=0
ExtractJournalLines                  ok  in=14590 out=14590 rejected=0
ExtractInvoices                      ok  in=3000 out=3000 rejected=0
ExtractInvoiceLines                  ok  in=7465 out=7465 rejected=0
ExtractPayrollResults                ok  in=21915 out=21915 rejected=0
```

`in` is the API's `totalResults`; `out` is rows written to `erp_raw`.

## Tests

`tests/integration/test_phase2_ingestion.py` 10 passed: source = raw per resource; page manifest offsets, `hasMore` and hashes; every raw row traced to a page; the second window starts where the first ended; two windows receive what one receives; every request carries `orderBy` and `totalResults=true`; a missing row, a changing total and an HTTP 500 each fail the step with no raw rows, no page rows and no watermark move; a retried extract in the same batch leaves one copy (DoD 3); a new batch is refused while one is failed.

## What to defend in an interview

1. **`totalResults`, not `hasMore` alone.** Paging can end cleanly and still miss rows; the count check proves it didn't.
2. **The watermark moves in the same transaction as the rows.** A crash can't leave a watermark past data that was never committed.
3. **The page manifest** ties every raw row to the page it arrived on, with the payload's hash.
4. **The start gate reads EDW's batch table, read-only.** ERP never runs on top of a failed EDW load.
