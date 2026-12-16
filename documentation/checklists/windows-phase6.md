# Windows checklist: ERP + HR Phase 6

**Who:** Kartz on the friend's Windows 11 laptop, with Claude live for step 8. **Time:** about 2.5 hours.
**Starts only when** EDW's Phase 9 is finished on this laptop (its `windows-phase9.md`, sessions 1–3) **and** the Mac check is approved (roadmap Track B). Nothing travels but code (A-04): no `.bak`, no Drive upload.

## Already on the laptop from EDW Phase 9

SQL Server 2022 at CU28 or newer, SSMS, Visual Studio with SQL Server Integration Services Projects 2.2+, Python 3.12, ODBC Driver 18 and Git. EDW's repo is cloned with its `.env`, `.venv` and generated files, and `EduDW` is restored, verified and loaded.

## Steps (PowerShell, in the folder that holds EDW's clone)

| # | Do this | Expected |
|---|---|---|
| 1 | `git clone https://github.com/Kartz82/education-erp-hr-integration.git; cd education-erp-hr-integration` | A clone next to EDW's |
| 2 | `python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt` | Ends without errors |
| 3 | `copy .env.example .env` and fill it in yourself: this laptop's `sa` password, two new login passwords, an API user and password. Set `EDW_REPO_DIR=..\enterprise-education-data-warehouse` and `EDW_LANDING_DIR=..\enterprise-education-data-warehouse\datasets\landing`. | |
| 4 | `$env:PYTHONPATH = "python"; python -m utilities.edw_pin` | `EDW pinned …; EduDW has succeeded EDW batch …` |
| 5 | `python -m utilities.deploy` | `Deployed 45 scripts` |
| 6 | `python -m generator.generate` | `Planted 891 defects: {…}`, the same line as the Mac's |
| 7 | In a second PowerShell (venv active, `$env:PYTHONPATH = "python"`): `python -m mock_api.serve --as-of 2026-06-30` | The API listens on `http://127.0.0.1:8100`; leave it running |
| 8 | **Built live with Claude:** in Visual Studio, a new Integration Services project `ssis\ErpSsis` with one package `ErpMaster.dtsx` (03-etl.md § 7, D7). An OLE DB connection to `EduDW`; package parameters `BatchType` (default `Full`) and `AsOfDate` (default `2026-06-30`); Execute SQL `erp_etl.usp_StartBatch` with `Orchestrator = 'SSIS'`; a Foreach loop over `SELECT StepName FROM erp_etl.Step ORDER BY StepOrder`; per step, Execute SQL `erp_etl.usp_StepSucceeded`, then an Execute Process Task `ssis\run_step.cmd <BatchID> <StepName>` when it hasn't succeeded; `erp_etl.usp_EndBatch` with `Succeeded`, or `Failed` on error; `OnPreExecute`, `OnPostExecute`, `OnError` and `OnWarning` event handlers inserting into `erp_etl.PackageEventLog` | The package builds |
| 9 | Run the package (F5) | Every task green. In SSMS: `SELECT TOP (1) BatchID, Orchestrator, Status FROM erp_etl.BatchRun ORDER BY BatchID DESC` shows `SSIS`, `Succeeded`. **Screenshot.** |
| 10 | `python -m validation.proof verify` | `The warehouse matches the proof: seed, EDW pin, and every erp_dw table's rows and checksum.` **Screenshot.** (DoD 9) |
| 11 | In SSMS → SQL Server Agent: a new job **ERP nightly**, one step of type SQL Server Integration Services Package running `ErpMaster.dtsx` with `BatchType = Incremental`, scheduled daily one hour after EDW's job. Right-click → Start Job at Step. | The job succeeds, and its history shows the run. **Screenshot.** (DoD 10) |
| 12 | `SELECT COUNT(*) FROM erp_etl.PackageEventLog` | More than 0 |
| 13 | `git add ssis documentation/reports/screenshots; git commit -m "Phase 6: ErpMaster.dtsx, Agent job, screenshots"; git push` | Pushed with your GitHub sign-in |

The mock API must be running while the package or the job runs (step 7). EDW's own job is left as EDW built it.
