# ERP + HR integration

Finance and HR data from an Oracle-Fusion-style REST API, integrated into a K-12 district's SQL Server warehouse. This is a sub-project of the [Education Enterprise Data Warehouse](https://github.com/Kartz82/enterprise-education-data-warehouse) (EDW): it shares EDW's school and date dimensions without changing EDW. All data is synthetic, describing a generic K-12 district.

**Status:** Phases 0–5 built and tested (2026-12-15). Next are the Mac check, then the SSIS package and SQL Server Agent job on Windows (Phase 6), then this README in full (Phase 7). See `documentation/roadmap.md`.

## What it does

- **Sources:** a mock of Fusion Financials and HCM: limit/offset paging, `orderBy`, `totalResults`, HTTP Basic auth. Accounts, budgets, journals, suppliers and invoices; workers, positions, date-effective assignments and pay results. It's generated from EDW's own schools and teachers, with defects planted at known rates and listed in a manifest.
- **Layers:** `erp_raw` → `erp_stg` (54 data-quality rules, quarantine) → `erp_dw` (a finance and HR star, foreign keys into EDW's `dw.DimDate` and `dw.DimSchool`), with run control in `erp_etl` and data quality in `erp_dq`, all inside EDW's `EduDW`.
- **Proof:** reconciliation of rows *and money* at every layer, a payroll-to-GL tie-out, journals loaded whole, salary kept out of the warehouse, restart and rerun proven on checksums, and tests that run EDW's own checks to show EDW is untouched.

## Run it

Needs EDW's SQL Server container running with `EduDW` loaded (EDW: `make rebuild`), and EDW's repo next to this one.

```
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
cp .env.example .env        # fill in the passwords
make edw-check              # EDW pinned, EduDW loaded
make rebuild                # deploy erp_*, generate, full batch, print the checks
make test
```

Design: `architecture/`. Decisions: `documentation/decisions.md`. Phase reports with real output: `documentation/reports/`.
