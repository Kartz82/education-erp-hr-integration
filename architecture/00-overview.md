# 00 · Architecture overview

Status: **Phase 0, approved 2026-12-15. Phases 1–5 built and tested the same day** (reports in `../documentation/reports/`).

ERP + HR integration is a sub-project of EDW (the Education Enterprise Data Warehouse, `Kartz82/enterprise-education-data-warehouse`). It takes finance and HR data from a simulated Oracle-Fusion-style API into the same SQL Server database as EDW, joined on EDW's school and date dimensions, without changing EDW.

This folder holds the Phase 0 design. Each fact lives in one file, and the other files point to it:

| File | Home of |
|---|---|
| `00-overview.md` (this file) | Architecture, how it attaches to EDW, stack, Mac/Windows split, repository layout |
| `01-sources.md` | API contract, source specs, scale, fiscal calendar, planted-defect plan |
| `02-data-model.md` | Every table in the five `erp_*` schemas, star schema, keys, indexes, sensitive data |
| `03-etl.md` | Step order, runner, incremental loads, restart, data quality, reconciliation, Windows |
| `04-test-plan.md` | Tests, and the phase that proves each Definition-of-done item |
| `../documentation/decisions.md` | Gate decisions D1–D12 and every design decision (ERP-DEC-##) |
| `../documentation/amendments.md` | Changes to the brief. **They override it.** |
| `../documentation/roadmap.md` | Phases and dates, with the Mac and Windows tracks kept apart |

The gate decisions (D1–D12) are listed once, at the top of `decisions.md`.

## 1. Architecture

```mermaid
flowchart LR
  subgraph SRC["Simulated sources (Python generator, fixed seed)"]
    EDWF["EDW master files<br/>schools, teachers (D12)"]
    GEN["ERP + HR generator"]
    FIN["Fusion Financials-style API<br/>accounts, cost centers, budgets,<br/>journals, suppliers, invoices"]
    HCM["Fusion HCM-style API<br/>workers, external IDs,<br/>assignments, positions, pay results"]
  end
  EDWF --> GEN --> FIN & HCM

  subgraph DB["SQL Server 2022 · database EduDW (D4)"]
    subgraph EDW["EDW: frozen, read-only here"]
      EDIM["dw.DimDate · dw.DimSchool<br/>dw.DimTeacher"]
      EBATCH["etl.BatchRun"]
    end
    RAW["erp_raw<br/>as received, all text"]
    STG["erp_stg<br/>typed, deduplicated"]
    DW["erp_dw<br/>finance + HR star"]
    CTL["erp_etl<br/>batches, steps, watermarks,<br/>page manifest, reconciliation"]
    DQ["erp_dq<br/>rules, results, quarantine"]
  end

  FIN & HCM -->|"Python loaders<br/>(limit/offset paging, watermarks)"| RAW
  RAW -->|"T-SQL procs"| STG
  RAW -. "failed rules" .-> DQ
  STG -->|"T-SQL procs"| DW
  DW -->|"foreign keys"| EDIM
  RUN["Runner<br/>Mac: Python CLI<br/>Windows: SSIS master package"] --> CTL
  RUN -. "reads: EDW loaded first?" .-> EBATCH
  DW & DQ --> PBI["Power BI<br/>(Project 3)"]
```

How it attaches to EDW, and what it never does:

| ERP + HR | EDW object | Access |
|---|---|---|
| Fact foreign keys | `dw.DimDate`, `dw.DimSchool` | Read (`SELECT` + `REFERENCES`) |
| Crosswalk checks | `dw.DimTeacher` | Read |
| "Run after EDW" gate | `etl.BatchRun` | Read |
| Everything else | — | None. No table, column, row, proc or freeze file of EDW is changed (brief §3 rule 5). |

EDW's freeze and backup proof only cover its own five schemas, and its redeploy never deletes from `dw`, so the new schemas and foreign keys don't disturb it (evidence in `decisions.md` D4). An EDW `make rebuild` does drop the whole database; ERP-DEC-07 covers what happens then.

## 2. Stack

The same stack as EDW, so nothing new is installed on either machine.

| Layer | Tool | Version |
|---|---|---|
| Database | SQL Server, Developer edition | 2022, the container image EDW pins: `mcr.microsoft.com/mssql/server:2022-CU28-GDR1-ubuntu-22.04` (EDW DEC-02) |
| Database engine host (Mac) | Docker Desktop with Rosetta (EDW's container; this repo starts none of its own) | As EDW |
| Generator, mock API, loaders, runner, tests | Python | 3.11+ with pandas, Faker (pinned exactly, as EDW DEC-23), pyodbc, FastAPI, uvicorn, requests, httpx, PyYAML, python-dotenv, pytest |
| Python ↔ SQL Server | Microsoft ODBC Driver 18 | 18.x |
| Orchestration (Windows) | SSIS in Visual Studio 2022 or 2026 Community + SQL Server Integration Services Projects 2.2+ | As EDW Phase 9 installs |
| Scheduling (Windows) | SQL Server Agent | Comes with Developer edition |
| Thin command wrapper | `make` | — |

Every tool is free (brief §3 rule 1).

## 3. Who does what, and where

| Step | Tool | Runs on |
|---|---|---|
| Generate synthetic ERP and HR data and the defect manifest | Python generator (reads EDW's master files, D12) | Cloud, checked on the Mac (A-06); Windows for Phase 6 |
| Serve the mock Financials and HCM APIs | FastAPI (one app, two path prefixes) | Same |
| Extract API pages into `erp_raw` | Python loaders | Both (on Windows, SSIS calls the same scripts) |
| `erp_raw` → `erp_stg`, DQ rules, quarantine | T-SQL procs | Both |
| `erp_stg` → `erp_dw`, SCD2, key lookups, reconciliation | T-SQL procs | Both |
| Order and restart | Python runner (Mac); one SSIS master package (Windows, D7) | Both, same `erp_etl` tables |
| Nightly schedule | Its own SQL Server Agent job, an hour after EDW's; the start gate fails it cleanly if EDW hasn't succeeded (ERP-DEC-07). EDW's job is left as EDW built it. | Windows |

- **Where builds run and who pushes:** D8. Until then nothing is pushed.
- **Split:** about 90% Mac/cloud, 10% Windows (brief §4). Code moves through GitHub only.
- **Reaching Windows:** D11. Nothing travels but code: Phase 6 deploys into the `EduDW` that EDW Phase 9 restored, rebuilds from the seed and compares with a proof file.
- **When:** D9.

## 4. Repository layout

The brief's layout (§6), unchanged:

```
education-erp-hr-integration/
├── architecture/      Phase 0 design (this folder) + Mermaid sources; rendered images in Phase 7
├── datasets/          generator_config.yaml, defect manifest (generated data is git-ignored)
├── python/
│   ├── generator/     ERP + HR synthetic sources
│   ├── mock_api/      Fusion-style Financials and HCM FastAPI app
│   ├── ingestion/     API loaders to erp_raw (paging, watermarks, page manifest)
│   ├── orchestration/ runner: batches, steps, resume
│   ├── validation/    erp_dq results vs the defect manifest; checksum proof
│   └── utilities/     db connection, config from .env, deploy, EDW pin check
├── sql/               00_setup, raw, staging, warehouse, etl, dq, procedures (one usp_ per file)
├── ssis/              the Windows master package + project file (Phase 6)
├── tests/             pytest unit + integration, SQL assertion scripts
├── documentation/     decisions, amendments, data dictionary, runbook, reports/, checklists/, private/ (git-ignored)
├── Makefile
├── .env.example
└── README.md
```

No `docker-compose.yml`: the brief's layout lists one, but this project uses EDW's running container, so a second one would start a second SQL Server. `make up` here calls EDW's `docker compose up` through `EDW_REPO_DIR` (ERP-DEC-11, amendment A-05).

## 5. What to defend in an interview

1. **Why it shares EDW's database but not EDW's schemas.** Shared dimensions need real foreign keys, which only work inside one database. Separate schemas keep EDW's freeze and its tests exactly as they were.
2. **Why it has its own run-control tables.** I read EDW's runner before deciding: its step catalog and batch table have no "which pipeline" column, so sharing them would let one pipeline's failure block the other. Two sets of control tables, two Agent jobs, and a gate that orders them.
3. **Why ERP checks that EDW ran first.** Its facts hold EDW's surrogate keys. If EDW hasn't loaded a new school version yet, ERP would point at the old one, so the gate and the re-keying step make the dependency explicit.
4. **Why there is no salary in the warehouse.** The reporting layer has bands and totals; individual pay stays in staging behind a different login.
