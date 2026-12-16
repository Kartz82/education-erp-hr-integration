# Amendments to the project brief

The brief is kept private, outside this repository. These amendments override it wherever they differ. Each line says what changed and points to the decision behind it. Approved at the Phase 0 gate, 2026-12-15.

| ID | Brief section | Change | Why |
|---|---|---|---|
| A-01 | §5 "Layers", §8 "Errors", §11 D5 | Run control and data quality live in this project's own `erp_etl` and `erp_dq` schemas, not EDW's `etl` and `dq`. | D5 |
| A-02 | §7 "Dependency", §11 D9 | The Windows work (Phase 6) is its own session on the laptop, after EDW Phase 9 session 3, not part of it. | D9 |
| A-03 | §5 "Data model", §10 item 5 | "Every **school cost-center** fact row resolves to an EDW school and date, or to `-1` with a logged reason. District cost-center rows carry `SchoolKey = -1` by design." | D10 |
| A-04 | §4 "Moving work between machines", §7 Phases 5–6, §10 items 8–9 | No `.bak` travels. Phase 5 writes a checksum proof file; Phase 6 deploys into the `EduDW` that EDW Phase 9 restored, rebuilds from the seed and must match the proof. Item 8 reads "the checksum proof file is written"; item 9 reads "on Windows the rebuild matches the proof". | D11 |
| A-05 | §6 layout | No `docker-compose.yml`: the project uses EDW's container through `EDW_REPO_DIR`. | ERP-DEC-11 |
| A-06 | §7 "Machine" column | Phases 1–5 are built and tested in the cloud workspace after every phase; the Mac is checked once, after Phase 5, instead of after every phase. (Planned as two checks; Phases 1–5 were built in one run on 2026-12-15, so the Phase 2 check merged into the Phase 5 one.) | D9, EDW DEC-21 pattern |
