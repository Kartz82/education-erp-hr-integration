# 03 · ETL design

Status: **Phase 0, approved 2026-12-15. Phases 1–5 built and tested the same day** (reports in `../documentation/reports/`). Follows D5, D7, D10 and D11.

The patterns are EDW's (EDW `03-etl.md`): a step catalog, restart in the data, raw as the replay layer, rules in strict order, reconciliation as an equation. This file states only what differs or is new.

## 1. Step catalog

`erp_etl.Step` holds this list. Both runners (the Python CLI on the Mac, the SSIS master package on Windows) run the steps in this order.

| Order | Step | Type | Target |
|---|---|---|---|
| 10–120 | `ExtractCostCenters`, `…AccountCombinations`, `…Suppliers`, `…Positions`, `…Workers`, `…WorkerExternalIdentifiers`, `…Assignments`, `…BudgetLines`, `…JournalLines`, `…Invoices`, `…InvoiceLines`, `…PayrollResults` | Python (one loader, `--resource`) | `erp_raw.*`, `erp_etl.PageManifest`, `erp_etl.Watermark` |
| 210–320 | `erp_stg.usp_Load<Entity>`, same order | Proc | `erp_stg.*`, `erp_dq.*` |
| 410–450 | `erp_dw.usp_LoadDimCostCenter`, `…DimAccount`, `…DimSupplier`, `…DimPosition`, `…DimWorker` | Proc | Dimensions |
| 510–550 | `erp_dw.usp_LoadFactBudget`, `…FactGLLine`, `…FactInvoiceLine`, `…FactPayroll`, `…FactStaffing` | Proc | Facts |
| 560 | `erp_dw.usp_ResolveLateArrivingKeys` | Proc | Facts with `-1` ERP keys; `erp_dq.Quarantine` (EDW DEC-20 pattern) |
| 570 | `erp_dw.usp_ResolveSchoolKeys` | Proc | Every fact's `SchoolKey` against the current `dw.DimSchool` (ERP-DEC-07) |
| 610 | `erp_etl.usp_Reconcile` | Proc | `erp_etl.Reconciliation` (ERP-DEC-08) |
| 620 | `erp_etl.usp_RunBusinessChecks` | Proc | `erp_etl.BusinessCheck` (ERP-DEC-13) |

Run-control procs around every step: `erp_etl.usp_StartBatch`, `usp_StartStep`, `usp_EndStep`, `usp_EndBatch`.

## 2. Runner commands (Mac)

| Command | What it does |
|---|---|
| `make edw-check` | Fails unless `EDW_REPO_DIR` holds the EDW this repo is pinned to (ERP-DEC-11) and `EduDW` has a succeeded EDW batch |
| `make redeploy` | Drops and recreates **only** the five `erp_*` schemas and their logins; never touches EDW's objects |
| `make rebuild` | The one command: `edw-check`, `redeploy`, generate, serve the API in-process, full batch as of 2026-06-30, print the reconciliation, business checks and the quarantine compared with the manifest |
| `python -m orchestration.run full --as-of <date>` | First load of empty `erp_*` schemas |
| `python -m orchestration.run incremental --as-of <date>` | Loads only rows with `LastUpdateDate` after each resource's watermark |
| `python -m orchestration.run resume` | Continues the latest failed ERP batch from its failed step |
| `python -m orchestration.run rerun --batch-id <n>` | Reprocesses a finished ERP batch from its `erp_raw` rows, from step 210 on |

After any EDW `make rebuild`, run `make rebuild` here: EDW's rebuild drops the whole database (D4 evidence).

## 3. Restart and idempotency

The batch rules are EDW's (EDW `03-etl.md` § 3), applied to `erp_etl.BatchRun` only, plus the start gate:

- `erp_etl.usp_StartBatch` refuses while the latest **ERP** batch is `Failed` or `Running`, and refuses unless EDW's latest batch in `etl.BatchRun` is `Succeeded`. It records that EDW batch as `EdwBatchID` (ERP-DEC-07).
- `full` refuses if any ERP batch exists (EDW DEC-26). `incremental` needs an `AsOfDate` no earlier than the latest ERP batch's.

| Step kind | Safe to run twice because |
|---|---|
| API extract | One transaction per resource: delete this batch's raw rows and page-manifest rows for the resource, insert every page, write a page-manifest row per page, move the watermark, commit. The watermark never moves without the rows. |
| `erp_stg` procs | Delete this batch's `erp_dq.Quarantine` and `erp_dq.RuleResult` rows for the entity's rules, re-evaluate, MERGE on the natural key |
| `erp_dw` procs | MERGE on the natural key or grain. SCD2 inserts a version only when `RowHash` differs from the version before it. `FactPayroll` and `FactStaffing` are derived summaries, recomputed whole and MERGEd with deletes (ERP-DEC-21). |
| Re-keying (560, 570) | Updates only rows whose key is wrong; a second run finds none |
| Every proc | `TRY…CATCH` with `THROW`, one transaction around the writes |

## 4. Incremental loads: watermark per resource (ERP-DEC-06)

- **Window:** `q=LastUpdateDate > '<WatermarkValue>' and LastUpdateDate <= '<AsOfDate> 23:59:59.999'`. The first run starts from `1900-01-01`. The watermark moves to the window's end (EDW DEC-27).
- **Paging:** `limit=500`, `offset` from 0, `orderBy=LastUpdateDate:asc,<Key>:asc`, `totalResults=true` on every request (ERP-DEC-05). The loader pages until `hasMore` is false.
- **Checks, or the step fails:** the rows received equal `totalResults`; each page's `count` equals its items; the same window asked twice in one batch gets the same `totalResults`.
- **Page manifest:** one `erp_etl.PageManifest` row per page with the SHA-256 of its payload, so a page can be proven received once and traced to its raw rows.
- **Corrections:** a later `LastUpdateDate` for the same natural key is a correction (a budget revision, a re-posted line). `erp_stg` keeps the latest; facts MERGE on the grain and nothing is deleted, because the sources never delete.

## 5. Data quality

Rules are set-based inside each `erp_stg` proc and listed in `erp_dq.Rule` (EDW DEC-08); both are generated from one spec (ERP-DEC-19), 54 rules in all. Severities and dispositions are EDW's: **Reject** (quarantined, not loaded), **Flag** (loaded, counted), **UnknownMember** (loaded with `-1`, copied to quarantine, re-keyed or reported as an orphan). A row is quarantined once, under the first rule it fails, in the order of this table.

Entity codes: `CC` cost centers, `ACC` account combinations, `SUP` suppliers, `POS` positions, `WKR` workers, `XID` external identifiers, `ASG` assignments, `BUD` budget lines, `JNL` journal lines, `INV` invoices, `INL` invoice lines, `PAY` payroll results.

| Order | Rule code pattern | Type | Severity | Catches planted defect |
|---|---|---|---|---|
| 1 | `<ENT>_MISSING_MANDATORY` | Completeness | Reject | `MISSING_MANDATORY` |
| 2 | `<ENT>_TYPE_CAST` (an amount, date or FTE that doesn't convert) | Validity | Reject | Part of `INVALID_CODE` |
| 3 | `ACC_INVALID_SEGMENT`, `ASG_INVALID_FTE`, `ASG_INVALID_STATUS`, `PAY_INVALID_EARNING_TYPE`, `INV_NEGATIVE_STANDARD`, `<ENT>_DATE_OUTSIDE_FY` | Validity | Reject | `INVALID_CODE` |
| 4 | `<ENT>_DUPLICATE` (same key and same payload in a batch; lowest `RawRowID` kept) | Uniqueness | Reject | `DUPLICATE` |
| 5 | `JNL_HEADER_REJECTED`, `INL_HEADER_REJECTED` (another line of the journal or invoice, or the invoice header, was rejected by rules 1–3) | Validity | Reject | Follow-on rows of rejected lines and headers (ERP-DEC-14) |
| 6 | `JNL_UNBALANCED` (a journal whose remaining lines don't net to zero; every line of it) | Validity | Reject | `UNBALANCED_JOURNAL` |
| 7 | `XID_UNKNOWN_TEACHER` (`SIS_STAFF_ID` not in `dw.DimTeacher`), `XID_DUPLICATE_TEACHER` (two workers, one `TeacherID`: both rejected) | Referential / Uniqueness | Reject (the worker loads with `TeacherID` NULL) | `CROSSWALK_UNKNOWN`, `CROSSWALK_DUPLICATE` |
| 8 | `BUD_UNKNOWN_ACCOUNT`, `JNL_UNKNOWN_ACCOUNT`, `INL_UNKNOWN_ACCOUNT`, `INV_UNKNOWN_SUPPLIER`, `PAY_UNKNOWN_WORKER`, `ASG_UNKNOWN_COST_CENTER`, `<ENT>_UNKNOWN_SCHOOL` (school cost center, no `DimSchool` version on the date) | Referential | UnknownMember | `ORPHAN_ID`, `LATE_ARRIVING_DIM` |
| 9 | `WKR_MISSING_CROSSWALK` (a `Teacher` job-family worker for whom no `SIS_STAFF_ID` was ever received, ERP-DEC-20) | Completeness | Flag | `CROSSWALK_MISSING` |
| 10 | `JNL_LATE_ADJUSTMENT` (`LastUpdateDate` more than 3 days after `AccountingDate`; sets `IsLateAdjustment`) | Timeliness | Flag | `LATE_ARRIVING_FACT` |

- **Orphans:** an `UnknownMember` row still at `-1` after **10 weekdays** (from `dw.DimDate.IsWeekend`) is reported as `Orphan`. EDW counts school days (EDW DEC-29); finance runs through the summer, so weekdays fit better.
- **District rows** (`SchoolKey = -1` on a `District` cost center) aren't unresolved and never reach quarantine (D10).
- **Not row rules:** `PAYROLL_GL_MISMATCH` is caught by the business checks in § 6. `SCD2_*` entries are changes, checked by the history test.

## 6. Reconciliation and business checks (ERP-DEC-08, ERP-DEC-13)

`erp_etl.usp_Reconcile` writes one row per entity per batch. **The batch fails if any check fails** (EDW DEC-17).

| Check | Rule |
|---|---|
| Source → raw | `SourceRows` (sum of `totalResults` over the resource's windows) = `RawRows` |
| Raw → stg, rows | `RawRows` = `StgRows` (accepted) + `QuarantinedRows` (`Rejected`). `-1` rows count as accepted. |
| Raw → stg, amounts | `RawAmount` (amounts in raw that convert) = `StgAmount` + `QuarantinedAmount` |
| Stg → dw | `DwRows` = `ExpectedDwRows` and `DwAmount` = `ExpectedDwAmount`, both derived from the batch's accepted stg rows (EDW DEC-30: content, not "rows written"). For `FactPayroll`, the expected amount is the accepted pay results summed to its grain. |

Journal amounts are reconciled as gross (debits + credits), since a balanced journal nets to zero.

`erp_etl.usp_RunBusinessChecks` writes to `erp_etl.BusinessCheck`:

| Check | Rule | On failure |
|---|---|---|
| `JOURNAL_BALANCE` | Every journal in `FactGLLine` has debits = credits | **Fails the batch**: unbalanced journals were rejected in § 5, so this is a bug |
| `PAYROLL_GL_TIE` | For each payment date and cost center: accepted pay results = expense lines of the `Payroll` journal. `Pass` when equal; `Explained` when the gap is exactly the pay results held in quarantine (duplicates excluded) | `Fail` rows are reported with the difference; the batch still succeeds |

## 7. Windows (D7, D11)

- **One SSIS master package,** `ErpMaster.dtsx`: calls `erp_etl.usp_StartBatch`, then each catalog step through an Execute Process Task running `python -m orchestration.step` (EDW DEC-35), then `erp_etl.usp_EndBatch`. Before each step, an Execute SQL Task asks whether it already succeeded in this batch, and a precedence constraint skips it. `OnPreExecute`, `OnPostExecute`, `OnError` and `OnWarning` handlers write to `erp_etl.PackageEventLog`.
- **Getting there (D11):** on the Windows laptop, after EDW Phase 9 has restored and loaded `EduDW`: run the EDW pin check (`python -m utilities.edw_pin`, what `make edw-check` calls; Windows has no `make`), deploy the `erp_*` schemas, generate from the seed using the laptop's EDW files, run a full batch through the package, then `python -m validation.checksum --proof erp_proof.json`. Every `erp_dw` table must match the proof written on the Mac in Phase 5.
- **Schedule:** its own SQL Server Agent job, an hour after EDW's nightly job. If EDW's batch hasn't succeeded, the start gate fails the job with a clear message, and it runs again the next night. EDW's job isn't changed.
- The step-by-step checklist is written in Phase 5 (`documentation/checklists/windows-phase6.md`).

## 8. Accounts and configuration

- `sa` is used only by `sql/00_setup`. The pipeline uses `erp_etl`; reporting uses `erp_report` (ERP-DEC-10).
- Secrets come only from `.env` (git-ignored). Kartz types the passwords. `.env.example` is committed with these names:

```
MSSQL_SA_PASSWORD=
ERP_ETL_LOGIN_PASSWORD=
ERP_REPORT_LOGIN_PASSWORD=
EDW_DB_HOST=localhost
EDW_DB_PORT=1433
EDW_DB_NAME=EduDW
EDW_REPO_DIR=
EDW_LANDING_DIR=
ERP_API_URL=http://localhost:8100
ERP_API_USER=
ERP_API_PASSWORD=
```

## 9. What to defend in an interview

1. **Two pipelines, one database, no shared failure.** Each has its own batches; the only link is a read-only gate and the re-keying step.
2. **Reconciling money, not just rows.** The right number of journal lines with the wrong total still fails the batch.
3. **Which failures stop the pipeline.** Lost or doubled rows are the pipeline's fault and stop it. Payroll and GL disagreeing is the business's to fix: it's reported, not allowed to block every load.
4. **Loading a journal whole.** A ledger never shows half a journal, so one bad line holds back its siblings, and the quarantine says why.
5. **Trusting `totalResults`, not `hasMore` alone.** Paging can end cleanly and still miss rows; a count check proves it didn't.
