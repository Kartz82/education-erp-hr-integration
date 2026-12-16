"""One SHA-256 per erp_dw table (04-test-plan.md § 1; EDW's method).

    python -m validation.checksum --db EduDW [--other EduDW_IT_ERP_Full]    compare two warehouses on this server

Each table is read ordered by its natural key. Surrogate key values and batch columns are left out; each key
is replaced by the natural IDs behind it (for SCD2 keys, the ID and the version's ValidFrom), because two
correct loads can number rows differently. EDW's school key becomes SchoolID + ValidFrom.
"""
from __future__ import annotations

import hashlib

import pyodbc

SCHOOL = "LEFT JOIN dw.DimSchool sc ON sc.SchoolKey = f.SchoolKey"
QUERIES = {
    "DimCostCenter": "SELECT CostCenterCode, CostCenterName, CostCenterType, SchoolID FROM erp_dw.DimCostCenter ORDER BY CostCenterCode",
    "DimAccount": """SELECT CodeCombinationId, Fund, FundName, [Function], FunctionName, [Object], ObjectName, CostCenterCode, AccountType
                     FROM erp_dw.DimAccount ORDER BY CodeCombinationId""",
    "DimSupplier": "SELECT SupplierNumber, SupplierName, SupplierType FROM erp_dw.DimSupplier ORDER BY SupplierNumber",
    "DimPosition": """SELECT PositionCode, JobCode, JobTitle, JobFamily, CostCenterCode, BudgetedFTE
                      FROM erp_dw.DimPosition ORDER BY PositionCode""",
    "DimWorker": """SELECT PersonNumber, ValidFrom, ValidTo, IsCurrent, AssignmentNumber, TeacherID, PositionCode, JobFamily,
                           CostCenterCode, FTE, AssignmentStatus, SalaryBand, HireDate, TerminationDate
                    FROM erp_dw.DimWorker ORDER BY PersonNumber, ValidFrom""",
    "FactBudget": f"""SELECT f.CodeCombinationId, f.PeriodDateKey, a.CodeCombinationId, c.CostCenterCode, sc.SchoolID, sc.ValidFrom, f.BudgetAmount
                      FROM erp_dw.FactBudget f JOIN erp_dw.DimAccount a ON a.AccountKey = f.AccountKey
                      JOIN erp_dw.DimCostCenter c ON c.CostCenterKey = f.CostCenterKey {SCHOOL}
                      ORDER BY f.CodeCombinationId, f.PeriodDateKey""",
    "FactGLLine": f"""SELECT f.JeLineId, f.AccountingDateKey, a.CodeCombinationId, c.CostCenterCode, sc.SchoolID, sc.ValidFrom, f.JeHeaderId,
                             f.JournalSource, f.DebitAmount, f.CreditAmount, f.NetAmount, f.IsLateAdjustment
                      FROM erp_dw.FactGLLine f JOIN erp_dw.DimAccount a ON a.AccountKey = f.AccountKey
                      JOIN erp_dw.DimCostCenter c ON c.CostCenterKey = f.CostCenterKey {SCHOOL}
                      ORDER BY f.JeLineId""",
    "FactInvoiceLine": f"""SELECT f.InvoiceId, f.LineNumber, f.InvoiceDateKey, s.SupplierNumber, a.CodeCombinationId, c.CostCenterCode,
                                  sc.SchoolID, sc.ValidFrom, f.InvoiceNumber, f.InvoiceType, f.LineAmount
                           FROM erp_dw.FactInvoiceLine f JOIN erp_dw.DimSupplier s ON s.SupplierKey = f.SupplierKey
                           JOIN erp_dw.DimAccount a ON a.AccountKey = f.AccountKey
                           JOIN erp_dw.DimCostCenter c ON c.CostCenterKey = f.CostCenterKey {SCHOOL}
                           ORDER BY f.InvoiceId, f.LineNumber""",
    "FactPayroll": f"""SELECT f.PayPeriodEndDateKey, f.CostCenterCode, f.JobFamily, f.EarningType, f.PaymentDateKey, c.CostCenterCode,
                              sc.SchoolID, sc.ValidFrom, f.Amount, f.WorkerCount
                       FROM erp_dw.FactPayroll f JOIN erp_dw.DimCostCenter c ON c.CostCenterKey = f.CostCenterKey {SCHOOL}
                       ORDER BY f.PayPeriodEndDateKey, f.CostCenterCode, f.JobFamily, f.EarningType""",
    "FactStaffing": f"""SELECT f.AssignmentNumber, f.MonthEndDateKey, w.PersonNumber, w.ValidFrom, p.PositionCode, c.CostCenterCode,
                               sc.SchoolID, sc.ValidFrom, f.FTE, f.IsActive, f.IsOnLeave
                        FROM erp_dw.FactStaffing f JOIN erp_dw.DimWorker w ON w.WorkerKey = f.WorkerKey
                        JOIN erp_dw.DimPosition p ON p.PositionKey = f.PositionKey
                        JOIN erp_dw.DimCostCenter c ON c.CostCenterKey = f.CostCenterKey {SCHOOL}
                        ORDER BY f.AssignmentNumber, f.MonthEndDateKey""",
}


def table_checksums(conn: pyodbc.Connection) -> dict[str, tuple[str, int]]:
    out: dict[str, tuple[str, int]] = {}
    cur = conn.cursor()
    for table, sql in QUERIES.items():
        h, n = hashlib.sha256(), 0
        cur.execute(sql)
        while rows := cur.fetchmany(5000):
            for r in rows:
                h.update(("\x1f".join("" if v is None else str(v) for v in r) + "\x1e").encode())
                n += 1
        out[table] = (h.hexdigest(), n)
    return out


def main() -> int:
    import argparse
    from dataclasses import replace

    from utilities.config import load_settings
    from utilities.db import connect

    parser = argparse.ArgumentParser(prog="validation.checksum")
    parser.add_argument("--db", default=None, help="default: EDW_DB_NAME")
    parser.add_argument("--other", default=None)
    args = parser.parse_args()
    base = load_settings()
    sums = {}
    for name in filter(None, [args.db or base.db_name, args.other]):
        with connect(replace(base, db_name=name)) as c:
            sums[name] = table_checksums(c)
    for table in QUERIES:
        cells = [f"{sums[n][table][0][:16]}… {sums[n][table][1]:>7,} rows" for n in sums]
        same = "" if len(sums) == 1 else ("  same" if len({sums[n][table] for n in sums}) == 1 else "  DIFFERENT")
        print(f"{table:<16} " + "   ".join(cells) + same)
    return 0 if len(sums) == 1 or len({str(v) for v in sums.values()}) == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
