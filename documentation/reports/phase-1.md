# Phase 1 report: generator and mock API

Built 2026-12-15 in the cloud workspace (Ubuntu 24.04, Python 3.13.18, Faker 39.1.0, EDW at commit `bb5bcf0`). Phase commit `41969a8`; the generator's job-change rule was narrowed in `a31e3e5` (ERP-DEC-20). Every figure below is from the run at commit `1916a5b`.

## How to run

```
make generate          # writes datasets/api/<resource>.csv and datasets/defect_manifest.json
make api AS_OF=2026-06-30
make test-unit
```

## Output (`make rebuild`, step 3)

```
erp.generator: Wrote costCenters 19, accountCombinations 157, suppliers 152, positions 427, workers 413,
  workerExternalIdentifiers 249, assignments 470, budgetLines 1789, journalLines 14590, invoices 3000,
  invoiceLines 7465, payrollResults 21915
erp.generator: Planted 891 defects: {'CROSSWALK_DUPLICATE': 4, 'CROSSWALK_MISSING': 3, 'CROSSWALK_UNKNOWN': 2,
  'DUPLICATE': 205, 'INVALID_CODE': 133, 'LATE_ARRIVING_DIM': 5, 'LATE_ARRIVING_FACT': 291, 'MISSING_MANDATORY': 150,
  'ORPHAN_ID': 91, 'PAYROLL_GL_MISMATCH': 2, 'UNBALANCED_JOURNAL': 5}
```

The stores hold every version of every record (409 workers are served at year end; 413 store rows include the termination versions). The manifest lists 40 SCD2 changes: `EDW_NEW_PRINCIPAL` (following EDW's school files), `SCD2_FTE_CHANGE`, `SCD2_JOB_CHANGE`, `SCD2_TERMINATION` and `SCD2_TRANSFER`.

## Tests

`tests/unit/test_generator.py` 13 passed, `tests/unit/test_mock_api.py` 18 passed (full-suite run, below). They prove: byte-identical output from the same seed; a clear failure without EDW's files; the fiscal and pay calendars; the volume cap; that every changed row is in the manifest and nothing else is; one defect per row; that defects never change a source Id; that SCD2 changes match the stores; that principal changes follow EDW; that the clean world balances, ties payroll to the GL and maps every crosswalk value to an EDW teacher; and that the API pages completely, shuffles without `orderBy`, filters by window and `as_of`, serves only the latest version, and answers 401/400 as specified.

## What to defend in an interview

1. **The generator reads EDW's own files**, so the HR system's teachers and the SIS's teachers are the same people, and the crosswalk test means something.
2. **The mock reproduces Fusion's paging trap.** Without `orderBy`, pages come back shuffled; that's why the loader always asks for an order.
3. **Versions share an Id; the API serves the latest one as of a date.** One generated year replays as any sequence of batches.
4. **Business defects, not just bad values:** an unbalanced journal and a payroll-to-GL gap are planted on purpose.
