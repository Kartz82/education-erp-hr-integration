# 04 · Test plan

Status: **Phase 0, approved 2026-12-15. Phases 1–5 built and tested the same day** (reports in `../documentation/reports/`). The Definition-of-done wording in § 3 includes amendments A-03 and A-04.

## 1. How tests are built

The method is EDW's (EDW `04-test-plan.md` § 1): pytest for everything; SQL assertion scripts in `tests/sql/` that return zero rows when they pass; fault injection with `ERP_FAIL_AT_STEP=<StepName>`; warehouse checksums per `erp_dw` table over natural IDs, never surrogate numbers; and a report per phase with real output only (brief §3 rule 6).

What's specific to this project:

- **An EDW underneath every integration test.** Each scenario creates its own database `EduDW_IT_ERP_<name>`, deploys EDW's schema from the pinned `EDW_REPO_DIR` (ERP-DEC-11), loads EDW with EDW's small 120-student configuration, then deploys and loads ERP. EDW's files are generated once per test session and shared.
- **A mock that can misbehave on purpose.** The mock API takes test-only switches (drop one row from a page, change a total between two calls, return 500 on one page) so the loader's checks are proven, not assumed.
- **EDW is checked too.** Every Phase 5 scenario ends by running EDW's own schema-freeze check and warehouse checksums, to prove ERP changed nothing of EDW's.

## 2. Tests by phase

| Phase | Test | Passes when |
|---|---|---|
| 1 | `test_seed_determinism` | Two runs with the same seed and EDW files give byte-identical API stores and the same manifest (minus `generated_at`, EDW DEC-23) |
| 1 | `test_needs_edw_files` | The generator stops with a clear message when `EDW_LANDING_DIR` is empty (D12) |
| 1 | `test_fiscal_calendar` | 12 periods `Jul-25` … `Jun-26`; 26 pay periods; every pay date inside FY2025-26 |
| 1 | `test_volume_cap` | No resource exceeds 100,000 rows |
| 1 | `test_manifest_complete` | Every row the generator changed is in the manifest, and nothing else is |
| 1 | `test_scd2_changes_complete` | Every attribute change between consecutive assignment rows is in `scd2_changes`, and nothing else is; principal changes fall on EDW's dates |
| 1 | `test_source_ties` | Journals balance, payroll ties to the GL, and every crosswalk value is an EDW teacher, except exactly the planted defects |
| 1 | `test_paging_complete` | With `orderBy`, all pages together return `totalResults`, each row once, for every resource |
| 1 | `test_unordered_without_orderby` | Without `orderBy`, page order differs between two calls |
| 1 | `test_q_window`, `test_as_of` | The `LastUpdateDate` window and the `as_of` cutoff return exactly the matching rows |
| 1 | `test_auth_and_errors` | No or wrong credentials get 401; bad parameters get 400 |
| 2 | `test_watermark_window` | For each resource, the second incremental call asks for exactly the window after the first |
| 2 | `test_loader_sends_order_and_total` | Every request carries `orderBy` and `totalResults=true` |
| 2 | `test_page_manifest` | One row per page with the payload hash; pages cover offsets 0 to `totalResults` without gaps |
| 2 | `test_count_mismatch_fails` | A page missing one row, or a total that changes mid-extract, fails the step and leaves no raw rows and no watermark move |
| 2 | `test_extract_rerun_same_batch` | Extracting twice in one batch leaves one copy in `erp_raw` (DoD 3) |
| 2 | `test_source_to_raw` | `totalResults` = raw rows, per resource |
| 3 | `test_unplanted_rules` | A crafted raw row for each rule the generator never plants is quarantined under exactly that rule; every planted rule is covered by `test_defects_match_manifest` |
| 3 | `test_defects_match_manifest` | Quarantined keys equal the manifest's keys for `MISSING_MANDATORY`, `INVALID_CODE`, `DUPLICATE`, `UNBALANCED_JOURNAL`, `CROSSWALK_UNKNOWN`, `CROSSWALK_DUPLICATE` and `ORPHAN_ID` (as orphans after the grace period); the only other quarantined rows are `*_HEADER_REJECTED` siblings of those (ERP-DEC-14); `CROSSWALK_MISSING` and `LATE_ARRIVING_FACT` are counted as flags (DoD 4) |
| 3 | `test_raw_to_stg` | Rows and amounts: raw = accepted + quarantined, per entity |
| 4 | `test_scd2_worker_history` | Each `scd2_changes` entry has a `DimWorker` version starting on its date; the previous one ends that date; one current version per worker; no overlaps |
| 4 | `test_unknown_members`, `test_fact_grain_unique` | Every ERP dimension has `-1`; no duplicate grain keys in any fact |
| 4 | `test_school_keys` | Every school cost-center fact row has the `dw.DimSchool` version valid on its date, or `-1` with a quarantine entry; every district row has `-1` and a `District` cost center (D10, DoD 5) |
| 4 | `test_resolve_school_keys` | After EDW loads a new principal version, step 570 moves exactly the rows dated after it to the new key (ERP-DEC-07) |
| 4 | `test_late_supplier` | Invoices of a late supplier load with `-1`, then carry the right key once the supplier arrives; their quarantine copies become `Resolved` |
| 4 | `test_reconciliation` | Every `erp_etl.Reconciliation` row for the batch is `Pass`, rows and amounts (DoD 6) |
| 4 | `test_business_checks` | `JOURNAL_BALANCE` passes; `PAYROLL_GL_TIE` fails for exactly the manifest's `PAYROLL_GL_MISMATCH` pairs, with their planted differences, and the batch still succeeds (ERP-DEC-13) |
| 4 | `test_no_pii_in_dw` | No `erp_dw` table or view has a name or exact-salary column; `erp_report` gets "permission denied" on `erp_stg` and `erp_raw` (ERP-DEC-04, ERP-DEC-10) |
| 5 | `test_full_equals_incremental` | Full as of 2025-10-31, then incremental as of 2026-06-30, gives the same `erp_dw` checksums as one full load as of 2026-06-30 |
| 5 | `test_rerun_no_change` | `rerun` of a finished batch leaves every checksum unchanged |
| 5 | `test_resume_after_failure` | For failures injected in an extract, an `erp_stg` and an `erp_dw` step: `resume` finishes, earlier steps are `Skipped`, checksums equal a clean run's (DoD 7) |
| 5 | `test_failed_batch_blocks_new` | A new ERP batch refuses while the latest ERP batch is `Failed` |
| 5 | `test_edw_gate` | An ERP batch refuses while EDW's latest batch is `Failed` or `Running`, and records `EdwBatchID` when it starts |
| 5 | `test_edw_untouched` | After ERP deploys, loads, fails and resumes: EDW's `test_schema_frozen` passes, EDW's warehouse checksums are unchanged, and EDW's runner still runs an incremental batch |
| 5 | `test_schema_frozen` | This repo's own freeze file matches a fresh deploy (EDW DEC-33 pattern) (DoD 8) |
| 5 | `test_proof_file` | `erp_proof.json` holds the seed, the EDW pin, each `erp_dw` table's row count and checksum, and the reconciliation totals (D11, DoD 8) |
| 6 | Windows checklist | The rebuild matches the proof; `ErpMaster.dtsx` runs end to end with the same counts; the Agent job runs on schedule; `erp_etl.PackageEventLog` has rows. Proof: screenshots |

## 3. Definition of done → proof

| # | Definition of done (brief §10, with amendments A-03, A-04) | Proved in | By |
|---|---|---|---|
| 1 | Design documents and settled decisions are approved | Phase 0 | Kartz's approval at the gate |
| 2 | Generator and mock APIs give the same output from the same seed; manifest written | Phase 1 | `test_seed_determinism`, `test_manifest_complete` |
| 3 | Loaders page through every endpoint, resume from the watermark, and a rerun adds zero rows | Phase 2 | `test_paging_complete`, `test_watermark_window`, `test_extract_rerun_same_batch` |
| 4 | Every planted defect lands in quarantine, and nothing else does | Phase 3 | `test_defects_match_manifest` |
| 5 | Every **school cost-center** fact row resolves to an EDW school and date, or to `-1` with a logged reason; district rows carry `-1` by design (D10) | Phase 4 | `test_school_keys` |
| 6 | Reconciliation counts and totals match from source to dw | Phase 4 | `test_reconciliation` |
| 7 | A full run and an interrupted-then-resumed run produce the same warehouse | Phase 5 | `test_resume_after_failure`, `test_full_equals_incremental` |
| 8 | The schema freeze is test-enforced, and the **checksum proof file** is written (D11) | Phase 5 | `test_schema_frozen`, `test_proof_file` |
| 9 | On Windows **the rebuild matches the proof** (D11), and the SSIS package runs the same steps with matching counts | Phase 6 | Windows checklist, screenshots |
| 10 | The Agent job runs on schedule and its run history is visible; screenshots taken | Phase 6 | Windows checklist, screenshots |
| 11 | Every README number comes from reports, with SHAs | Phase 7 | Review |

## 4. What to defend in an interview

1. **The manifest is still the answer key**, now including business defects: an unbalanced journal and a payroll gap are planted on purpose, so the tests prove they're found.
2. **The tests prove the parent project is untouched.** A sub-project that quietly breaks EDW would be worse than no sub-project; `test_edw_untouched` runs EDW's own checks.
3. **Paging failures are injected.** A missing row, a moving total and a failed page each fail the step, so the count checks are tested, not trusted.
4. **Privacy is tested.** The reporting login is denied staging, and no name or salary column can appear in the warehouse without a test failing.
