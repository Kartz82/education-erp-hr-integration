# 02 · Data model

Status: **Phase 0, approved 2026-12-15. Phases 1–5 built and tested the same day** (reports in `../documentation/reports/`). Follows D3, D4, D5 and D10.

Database: EDW's `EduDW` (D4). Five new schemas, named by ERP-DEC-01. Naming follows EDW: PascalCase, schema-qualified names, `pk_` / `fk_` / `ix_` / `uq_` / `ck_` prefixes, one `usp_` proc per file. EDW's own objects are referenced, never changed.

## 1. `erp_raw`: as received

One table per API resource (`01-sources.md` § 3): `erp_raw.CostCenter`, `AccountCombination`, `BudgetLine`, `JournalLine`, `Supplier`, `Invoice`, `InvoiceLine`, `Worker`, `WorkerExternalIdentifier`, `Position`, `Assignment`, `PayrollResult`.

| Column | Type | Why |
|---|---|---|
| `RawRowID` | `bigint IDENTITY` | `pk_erp_raw_<Table>`. Lets quarantine point to the exact row received. |
| `BatchID` | `int` | The `erp_etl` batch that loaded the row. |
| `SourceEndpoint` | `nvarchar(300)` | The request: resource path plus the `q` window. |
| `PageOffset` | `int` | The `offset` of the page the row came in. With `erp_etl.PageManifest` this traces a row to its page. |
| `PagePosition` | `int` | Position inside the page. |
| `LoadedAt` | `datetime2(3)` | UTC load time. |
| Source fields | `nvarchar(200)`, nullable | Exactly the fields in `01-sources.md` § 3, as text (EDW DEC-09). JSON `null` is stored as `NULL`. |

No constraints besides the primary key. Index `ix_erp_raw_<Table>_BatchID`: every `erp_stg` proc reads one batch at a time.

## 2. `erp_stg`: typed, deduplicated, standardized

| Table | Primary key | Load rule |
|---|---|---|
| `erp_stg.CostCenter`, `AccountCombination`, `Supplier`, `Position` | Natural key | Latest `LastUpdateDate` wins (Type 1 sources) |
| `erp_stg.Worker` | `PersonNumber` | Latest wins. Holds names; `erp_dw` doesn't (ERP-DEC-04). |
| `erp_stg.WorkerExternalIdentifier` | `PersonNumber, IdentifierType` | Latest wins |
| `erp_stg.Assignment` | `AssignmentNumber, EffectiveStartDate` | Keeps every date-effective row: the version chain for `DimWorker` (EDW DEC-07 pattern). Holds `SalaryAmount`. |
| `erp_stg.BudgetLine` | `CodeCombinationId, PeriodName` | Latest wins, so a revision replaces the original |
| `erp_stg.JournalLine` | `JeLineId` | One row per line |
| `erp_stg.Invoice` | `InvoiceId` | One row per invoice |
| `erp_stg.InvoiceLine` | `InvoiceId, LineNumber` | One row per line |
| `erp_stg.PayrollResult` | `ResultId` | One row per result. Holds individual pay. |

Every table also has `LastUpdateDate`, `BatchID` and `RawRowID`; the dimension-like ones (cost centers, accounts, suppliers, positions, workers, identifiers, assignments) also have `RowHash binary(32)`, SHA-256 over the tracked fields. The tables and procs are generated from one spec (ERP-DEC-19).

Types: IDs and codes `varchar(20)`; amounts `decimal(14,2)`; `FTE decimal(3,2)`; dates `date`; `LastUpdateDate datetime2(3)`.

## 3. `erp_dw`: finance and HR star

```mermaid
erDiagram
  DimDate ||--o{ FactGLLine : AccountingDateKey
  DimSchool ||--o{ FactGLLine : SchoolKey
  DimAccount ||--o{ FactGLLine : AccountKey
  DimCostCenter ||--o{ FactGLLine : CostCenterKey
  DimDate ||--o{ FactBudget : PeriodDateKey
  DimAccount ||--o{ FactBudget : AccountKey
  DimCostCenter ||--o{ FactBudget : CostCenterKey
  DimSchool ||--o{ FactBudget : SchoolKey
  DimSupplier ||--o{ FactInvoiceLine : SupplierKey
  DimAccount ||--o{ FactInvoiceLine : AccountKey
  DimDate ||--o{ FactInvoiceLine : InvoiceDateKey
  DimCostCenter ||--o{ FactPayroll : CostCenterKey
  DimDate ||--o{ FactPayroll : PayPeriodEndDateKey
  DimSchool ||--o{ FactPayroll : SchoolKey
  DimWorker ||--o{ FactStaffing : WorkerKey
  DimPosition ||--o{ FactStaffing : PositionKey
  DimCostCenter ||--o{ FactStaffing : CostCenterKey
  DimDate ||--o{ FactStaffing : MonthEndDateKey
  DimSchool ||--o{ FactStaffing : SchoolKey
```

`DimDate` and `DimSchool` are EDW's `dw.DimDate` and `dw.DimSchool` (ERP-DEC-02). Every other table is in `erp_dw`.

### 3.1 Dimensions

Every ERP dimension has an unknown member, key `-1`, inserted by `sql/warehouse/03_unknown_members.sql` (EDW pattern). Facts never hold a NULL foreign key. Segment names come from the reference table `erp_dw.AccountSegment` (`sql/seed/03_segments.sql`).

| Table | Type | Columns |
|---|---|---|
| `erp_dw.DimAccount` | Type 1 | AccountKey `int IDENTITY` (PK), CodeCombinationId, Fund, FundName, [Function], FunctionName, [Object], ObjectName, CostCenterCode, AccountType, RowHash, InsertedBatchID, UpdatedBatchID |
| `erp_dw.DimCostCenter` | Type 1 | CostCenterKey (PK), CostCenterCode, CostCenterName, CostCenterType (`School`, `District`), SchoolID (NULL for district), RowHash, batch columns |
| `erp_dw.DimSupplier` | Type 1 | SupplierKey (PK), SupplierNumber, SupplierName, SupplierType, RowHash, batch columns |
| `erp_dw.DimPosition` | Type 1 | PositionKey (PK), PositionCode, JobCode, JobTitle, JobFamily, CostCenterCode, BudgetedFTE, RowHash, batch columns |
| `erp_dw.DimWorker` | **SCD Type 2** | WorkerKey (PK), PersonNumber, TeacherID (from the crosswalk; NULL when missing or rejected, ERP-DEC-03), AssignmentNumber, PositionCode, JobFamily, CostCenterCode, FTE, AssignmentStatus, SalaryBand, HireDate, TerminationDate, RowHash, ValidFrom, ValidTo (`9999-12-31` when open), IsCurrent, batch columns |

`DimWorker` versions come from the date-effective assignment rows: `ValidFrom` = `EffectiveStartDate`, `ValidTo` built with `LEAD()` (EDW DEC-07). Every attribute is Type 2 (EDW DEC-14).

`SalaryBand` is the annual salary in $10,000 bands (`Under 40k`, `40–50k`, … `100k+`), computed on the way from `erp_stg` to `erp_dw`. No name and no exact salary reach `erp_dw` (ERP-DEC-04).

### 3.2 Facts

The natural ID stays in each primary key, so a row loaded with a `-1` key is still unique and can be re-keyed (EDW DEC-10).

| Table | Grain | Primary key (clustered) | Other columns |
|---|---|---|---|
| `erp_dw.FactBudget` | One row per account combination per fiscal month | `CodeCombinationId, PeriodDateKey` (last day of the month) | AccountKey, CostCenterKey, SchoolKey, BudgetAmount |
| `erp_dw.FactGLLine` | One row per journal line | `JeLineId` | AccountingDateKey, AccountKey, CostCenterKey, SchoolKey, JeHeaderId, JournalSource, DebitAmount, CreditAmount, NetAmount (debit − credit), IsLateAdjustment |
| `erp_dw.FactInvoiceLine` | One row per invoice line | `InvoiceId, LineNumber` | InvoiceDateKey, SupplierKey, AccountKey, CostCenterKey, SchoolKey, InvoiceNumber, InvoiceType, LineAmount |
| `erp_dw.FactPayroll` | One row per pay period, cost center, job family and earning type: **summed, no worker** (ERP-DEC-04) | `PayPeriodEndDateKey, CostCenterCode, JobFamily, EarningType` | PaymentDateKey, CostCenterKey, SchoolKey, Amount, WorkerCount |
| `erp_dw.FactStaffing` | One row per assignment per fiscal month end it was active in | `AssignmentNumber, MonthEndDateKey` | WorkerKey (version valid on the month end), PositionKey, CostCenterKey, SchoolKey, FTE, IsActive, IsOnLeave |

All facts also carry `InsertedBatchID` and `UpdatedBatchID`.

How the keys are found:

- **`SchoolKey`:** through the row's cost center, by `erp_dw.fnSchoolKey`. For a `School` cost center, the `dw.DimSchool` version whose `ValidFrom ≤ fact date < ValidTo`; for a date before the school's first version, that first version (ERP-DEC-15); `-1` only if the school has no version (`CC_UNKNOWN_SCHOOL`). For a `District` cost center, `-1` by design (D10); `DimCostCenter.CostCenterType` tells the two apart.
- **`CostCenterKey`:** the account combination's cost center for finance facts, the assignment's for HR facts.
- **`AccountKey`, `SupplierKey`, `PositionKey`:** current Type 1 rows.
- **`WorkerKey`:** the `DimWorker` version valid on the fact date.
- **Dates:** `dw.DimDate` by `yyyymmdd`. Every ERP date falls in FY2025-26, which `DimDate` covers (ERP-DEC-12); a date outside it is quarantined.

### 3.3 Sensitive data

| Data | `erp_raw` / `erp_stg` | `erp_dw` |
|---|---|---|
| Worker names | Yes | No |
| Exact annual salary (`SalaryAmount`) | Yes | No: `SalaryBand` only |
| Individual pay results | Yes | No: summed in `FactPayroll` |
| National ID, birth date | Never generated (D3) | — |
| Who can read it | `erp_etl` only | `erp_etl` and `erp_report` (ERP-DEC-10) |

### 3.4 Views

| View | Answers |
|---|---|
| `erp_dw.vBudgetVsActual` | Budget and actual spending per school (or district cost center), fiscal month, fund and function. Actual = `NetAmount` on expense accounts. |
| `erp_dw.vStaffingCost` | FTE and payroll cost per school, month and job family, joining `FactStaffing` and `FactPayroll`. |

### 3.5 Constraints and indexes

Every fact column ending in `Key` has an enforced foreign key, including the ones into `dw.DimDate` and `dw.DimSchool`. EDW's redeploy never deletes from those tables, so the keys don't block it (D4 evidence). An EDW rebuild drops them together with these schemas (ERP-DEC-07).

| Index | On | Reason |
|---|---|---|
| `uq_DimWorker_PersonNumber_ValidFrom`, `ix_DimWorker_Current` (filtered `IsCurrent = 1`, unique) | `DimWorker` | One version per start date; the SCD2 load compares with the current version only. Same pattern as EDW's SCD2 dimensions. |
| `uq_DimAccount_CodeCombinationId`, `uq_DimCostCenter_CostCenterCode`, `uq_DimSupplier_SupplierNumber`, `uq_DimPosition_PositionCode` | Natural keys | Type 1 MERGE matches on them. |
| `ix_FactGLLine_SchoolKey_AccountingDateKey` INCLUDE (AccountKey, NetAmount) | `FactGLLine` | Budget-vs-actual by school and month, the main finance query. |
| `ix_FactGLLine_JeHeaderId` INCLUDE (DebitAmount, CreditAmount) | `FactGLLine` | The journal-balance check reads one header at a time. |
| `ix_FactPayroll_SchoolKey_PayPeriodEndDateKey` INCLUDE (Amount) | `FactPayroll` | Payroll cost by school, and the payroll-to-GL tie-out. |
| `ix_FactStaffing_SchoolKey_MonthEndDateKey` INCLUDE (FTE, IsActive) | `FactStaffing` | FTE and headcount by school and month. |
| `ix_Fact<Name>_Unresolved` (filtered on the fact's `-1` member keys) | Each fact | Late-key resolution touches only unresolved rows (EDW pattern). |

Rowstore only, as EDW DEC-12: the largest fact is under 20,000 rows by design estimate.

## 4. `erp_etl`: run control (D5)

The same design as EDW's `etl` (EDW `02-data-model.md` § 4), in its own schema, with these differences:

| Table | Same as EDW, plus |
|---|---|
| `erp_etl.Step` | — |
| `erp_etl.BatchRun` | `EdwBatchID int`: the EDW batch this batch ran against (ERP-DEC-07) |
| `erp_etl.StepRun` | — |
| `erp_etl.Watermark` | One row per resource; `PreviousValue` as EDW DEC-27 |
| `erp_etl.PageManifest` | **Replaces EDW's `FileManifest`.** `PageID IDENTITY`; BatchID, Resource, WindowFrom, WindowTo, Offset, Limit, ItemCount, HasMore, TotalResults, PayloadSHA256, ReceivedAt; unique `(BatchID, Resource, WindowTo, Offset)`. Proves every page was received once. |
| `erp_etl.Reconciliation` | EDW's row counts plus `RawAmount`, `StgAmount`, `QuarantinedAmount`, `DwAmount`, `ExpectedDwAmount` (`decimal(16,2)`, NULL for entities without amounts) (ERP-DEC-08) |
| `erp_etl.BusinessCheck` | **New.** `CheckID IDENTITY`; BatchID, CheckCode (`JOURNAL_BALANCE`, `PAYROLL_GL_TIE`), ScopeKey (journal header, or period + cost center), ExpectedAmount, ActualAmount, Difference, Status (`Pass`, `Fail`), CheckedAt |
| `erp_etl.PackageEventLog` | — (designed now so the Phase 5 freeze holds, EDW A-05 pattern) |

## 5. `erp_dq`: data quality (D5)

`erp_dq.Rule`, `erp_dq.RuleResult` and `erp_dq.Quarantine`, with EDW's columns, including `Precedence`, `RecordDate` and the four dispositions (`Rejected`, `LoadedAsUnknown`, `Resolved`, `Orphan`). Two additions: `erp_dq.Quarantine.Amount decimal(14,2)`, the money a quarantined row held, so the amount reconciliation and the tie-out can add it back; and `SourceId`, the row's source Id (ERP-DEC-16). The rule list is in `03-etl.md` § 5.

Power BI's data-quality page reads EDW's `dq` and this `erp_dq` as one union; both have the same columns apart from `Amount`.

## 6. What to defend in an interview

1. **Two shared dimensions, five owned ones.** Date and school are the district's common language, so they come from EDW. Accounts, cost centers and workers belong to finance and HR, so they live here.
2. **Why `FactPayroll` has no worker.** The question finance and the board ask is "what does staffing cost per school"; nobody's individual pay is needed to answer it.
3. **Why district spending has `SchoolKey = -1`, and why that isn't hidden.** The cost-center dimension says it's district-level on purpose, so an unknown school and a district office are never confused.
4. **Assignments become SCD2 without change detection.** The HR system already says when each version starts; the warehouse uses its dates instead of guessing from hashes.
