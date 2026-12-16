# Mac check (Phases 1–5)

**Who:** Kartz, on the Mac. **Time:** about 45 minutes, most of it waiting for the tests. **When:** any time; nothing here needs Windows.
Phases 1–5 were built in one run, so the planned Phase 2 and Phase 5 checks are one check (A-06). Paste each command's output back to Claude; only real output goes in the reports.

## Before you start

- Docker Desktop is running and EDW's container is up: `docker start edw-sqlserver`.
- EDW's `EduDW` is loaded. You proved this on 15 Dec with EDW's `python -m utilities.backup verify`.
- This check adds the five `erp_*` schemas to that `EduDW` (D4). EDW's objects aren't touched, and the `EduDW.bak` that EDW Phase 9 uploads was made on 13 Dec, so it's unaffected.

## Steps

| # | Do this (Terminal, from `~/Desktop/Projects`) | Expected |
|---|---|---|
| 1 | `mv education-erp-hr-integration education-erp-hr-integration-phase0` then `git clone https://github.com/Kartz82/education-erp-hr-integration.git` | A clone next to `enterprise-education-data-warehouse` |
| 2 | `mkdir -p education-erp-hr-integration/documentation/private && cp education-erp-hr-integration-phase0/documentation/private/HANDOFF.md education-erp-hr-integration/documentation/private/` | The private brief is kept (git-ignored). Delete the `-phase0` folder yourself afterwards. |
| 3 | `cd education-erp-hr-integration && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt` | Ends without errors |
| 4 | `cp .env.example .env`, then fill it in yourself: `MSSQL_SA_PASSWORD` (the one in EDW's `.env`), two new passwords for `ERP_ETL_LOGIN_PASSWORD` and `ERP_REPORT_LOGIN_PASSWORD`, and any user name and password for `ERP_API_USER` / `ERP_API_PASSWORD`. Leave the EDW paths as they are. | Don't paste the passwords into chat |
| 5 | `make edw-check` | `EDW pinned (freeze 1e0dd876d907…, commit bb5bcf0); EduDW has succeeded EDW batch 1.` |
| 6 | `make rebuild` | Ends with `Defect manifest: 926 quarantine rows expected, 926 found, 0 mismatches`, `Proof (datasets/proof/erp_proof.json): matches` and `Rebuild succeeded`. Every reconciliation entity is `Pass`. |
| 7 | `cd ../enterprise-education-data-warehouse && make freeze-check && cd -` | `Schema matches the freeze.` (EDW's own check: EDW is untouched) |
| 8 | `make test` | `75 passed`. The first run builds `EduDW_IT_ERP_Base` with EDW's own rebuild, which takes several minutes under Rosetta. |
| 9 | `git status --short` | Nothing listed: `make rebuild` regenerates the same, git-ignored data, and the committed proof is unchanged |

If step 6's proof line says something differs, paste the whole line: it names the table and both checksums. The likeliest cause is a different Faker version (`requirements.txt` pins it, EDW DEC-23).
