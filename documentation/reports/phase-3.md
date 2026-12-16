# Phase 3 report: erp_stg with data quality and quarantine

Built 2026-12-15. Phase commit `a31e3e5`; figures from commit `1916a5b`.

## How to run

The staging procs are generated (ERP-DEC-19): edit `tools/generate_staging_sql.py`, then `python tools/generate_staging_sql.py` and `make deploy`. `python -m validation.manifest_check` compares the quarantine with the manifest.

## Output (staging steps of `make rebuild`)

```
erp_stg.usp_LoadCostCenter           ok  in=19 out=16 rejected=3
erp_stg.usp_LoadAccountCombination   ok  in=157 out=154 rejected=3
erp_stg.usp_LoadSupplier             ok  in=152 out=150 rejected=2
erp_stg.usp_LoadPosition             ok  in=427 out=424 rejected=3
erp_stg.usp_LoadWorker               ok  in=409 out=406 rejected=3
erp_stg.usp_LoadWorkerExternalIdentifier ok  in=249 out=241 rejected=8
erp_stg.usp_LoadAssignment           ok  in=440 out=436 rejected=4
erp_stg.usp_LoadBudgetLine           ok  in=1740 out=1729 rejected=11
erp_stg.usp_LoadJournalLine          ok  in=14590 out=14261 rejected=329
erp_stg.usp_LoadInvoice              ok  in=3000 out=2984 rejected=16
erp_stg.usp_LoadInvoiceLine          ok  in=7465 out=7250 rejected=215
erp_stg.usp_LoadPayrollResult        ok  in=21915 out=21676 rejected=239
erp.rebuild:   Defect manifest: 926 quarantine rows expected, 926 found, 0 mismatches
```

926 expected rows: every Reject defect under its rule, every line of the 5 unbalanced journals, the follow-on lines of rejected journals and invoices (ERP-DEC-14), and the unknown references.

## Tests

`tests/integration/test_phase3_quality.py` 13 passed: quarantine = manifest, row for row (DoD 4); both flags counted exactly (3 missing crosswalks, 291 late adjustments); a rule result for all 54 rules; raw = accepted + rejected for rows and money; every quarantine row traceable by its payload; rerunning a staging proc changes nothing; one crafted row each for the 7 rules the generator never plants.

## What to defend in an interview

1. **The manifest is the answer key**, including follow-on rows: the test predicts every held-back sibling of a bad journal line.
2. **A journal is loaded whole or not at all.** Half a journal is unbalanced by definition.
3. **Generated, not hand-copied, T-SQL.** Twelve procs with one shape, from one spec; the output is plain set-based SQL that runs in SSMS.
4. **Money is checked at every layer**, not only row counts.
