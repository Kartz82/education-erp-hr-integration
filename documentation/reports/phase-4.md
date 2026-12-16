# Phase 4 report: erp_dw linked to EDW, reconciliation, business checks

Built 2026-12-15. Phase commit `24edb39`; figures from commit `1916a5b`.

## Output (`make rebuild`, step 5)

```
erp_dw.DimCostCenter           17 rows
erp_dw.DimAccount             155 rows
erp_dw.DimSupplier            151 rows
erp_dw.DimPosition            425 rows
erp_dw.DimWorker              437 rows
erp_dw.FactBudget           1,729 rows
erp_dw.FactGLLine          14,261 rows
erp_dw.FactInvoiceLine      7,250 rows
erp_dw.FactPayroll          2,432 rows
erp_dw.FactStaffing         4,836 rows
Reconciliation: AccountCombination Pass, Assignment Pass, BudgetLine Pass, CostCenter Pass, Invoice Pass, InvoiceLine Pass,
  JournalLine Pass, PayrollResult Pass, Position Pass, Supplier Pass, Worker Pass, WorkerExternalIdentifier Pass
Business checks: JOURNAL_BALANCE Pass 1, PAYROLL_GL_TIE Explained 112, PAYROLL_GL_TIE Fail 2, PAYROLL_GL_TIE Pass 302
```

Dimension counts include each `-1` unknown member. The 2 `PAYROLL_GL_TIE` failures are exactly the 2 planted `PAYROLL_GL_MISMATCH` pairs (2026-02-06 CC-TEC and 2026-04-03 CC-SCH03, 87.50 each); the 112 `Explained` pairs have pay results held in quarantine. Step 560 reported 85 of 90 unknown references as orphans; the other 5 are within the 10-weekday grace period.

## Tests

`tests/integration/test_phase4_warehouse.py` 11 passed: reconciliation `Pass` for all 12 entities, 5 of them with money (DoD 6); unknown members; trusted foreign keys, including into `dw.DimDate` and `dw.DimSchool`; every school cost-center row carries the EDW version for its date, July and August rows through the first version (ERP-DEC-15), and district rows `-1` (DoD 5); SCH07's facts split across its two EDW versions; every SCD2 change has its `DimWorker` version; business checks as planted; no name or salary column in `erp_dw`, and `erp_report` denied `erp_stg` and `erp_raw`; the views add up to the facts; a late supplier loads with `-1` and is re-keyed and resolved in the next batch; a simulated EDW school split moves exactly the rows after it, and a second run moves none.

## What to defend in an interview

1. **Two shared dimensions, five owned ones**, with real foreign keys into EDW's tables.
2. **Re-keying every batch** keeps ERP right when EDW splits a school version or renumbers keys.
3. **`Explained` vs `Fail`.** A gap the quarantine accounts for isn't news; the two that aren't are exactly the planted ones.
4. **No salary in the warehouse:** bands and sums only, and a reporting login that can't see staging.
