# Phase 5 report: runner, restart, EDW untouched, freeze, proof

Built 2026-12-15. Phase commit `1916a5b`. The Windows checklist is `../checklists/windows-phase6.md`; the Mac check is `../checklists/mac-check.md`.

## How to run

```
make rebuild                 # the one command
make freeze-check            # erp_* schemas vs sql/schema_freeze.json
make proof && git diff datasets/proof/erp_proof.json   # nothing to diff when the warehouse is unchanged
python -m validation.proof verify
```

## Output

```
erp.rebuild:   Proof (datasets/proof/erp_proof.json): matches
erp.rebuild: Rebuild succeeded in 13 s (batch 1)
$ python -m validation.proof verify
The warehouse matches the proof: seed, EDW pin, and every erp_dw table's rows and checksum.
$ (EDW repo) python -m utilities.schema        # EDW's own freeze, with the erp_* schemas deployed in EduDW
Schema matches the freeze.
```

## Tests

`tests/integration/test_phase5_restart.py` 10 passed:
- A full load as of 2025-10-31 plus an incremental to 2026-06-30 gives the same `erp_dw` checksums as one full load.
- A rerun changes nothing.
- For failures injected in an extract, a staging step and a warehouse step, `resume` skips exactly the earlier steps and builds the same warehouse (DoD 7).
- A batch run step by step through `orchestration.step` (what SSIS calls) builds the same warehouse.
- The EDW gate refuses while EDW's latest batch is `Failed` and records `EdwBatchID`.
- After ERP deploys, fails, resumes and loads, **EDW's own freeze check passes, EDW's checksums equal the base's, and EDW's runner still runs a batch**.
- A fresh deploy matches the freeze (DoD 8), and the loaded warehouse matches the committed proof (DoD 8).

## Full suite

```
$ python -m pytest
tests/integration/test_phase2_ingestion.py ..........
tests/integration/test_phase3_quality.py .............
tests/integration/test_phase4_warehouse.py ...........
tests/integration/test_phase5_restart.py ..........
tests/unit/test_generator.py .............
tests/unit/test_mock_api.py ..................
================== 75 passed, 1 warning in 238.55s (0:03:58) ===================
```

The warning is a Starlette deprecation notice from FastAPI's test client.

## What to defend in an interview

1. **Restart lives in the data.** `erp_etl.StepRun` records what succeeded; either runner resumes the other's batch.
2. **The parent project is tested too.** A sub-project that quietly broke EDW would be worse than none, so EDW's own checks run against the shared database.
3. **Full = full + incremental**, proven on checksums that ignore surrogate numbers.
4. **A proof file instead of a `.bak`.** Windows rebuilds from the seed and must match it table by table.
