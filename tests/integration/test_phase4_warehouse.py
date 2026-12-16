"""Phase 4: erp_dw dimensions and facts linked to EDW's dimensions; reconciliation (04-test-plan.md § 2)."""
from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from it_helpers import YEAR_END, fresh_db, query, run_batch
from utilities.db import connect

pytestmark = pytest.mark.integration
FACTS = {"FactBudget": "PeriodDateKey", "FactGLLine": "AccountingDateKey", "FactInvoiceLine": "InvoiceDateKey",
         "FactPayroll": "PayPeriodEndDateKey", "FactStaffing": "MonthEndDateKey"}


def test_reconciliation(loaded):
    s, b = loaded["settings"], loaded["batch"]
    rows = query(s, "SELECT Entity, Status FROM erp_etl.Reconciliation WHERE BatchID = ?", b)
    assert len(rows) == 12 and all(r.Status == "Pass" for r in rows), rows
    money = query(s, "SELECT COUNT(*) FROM erp_etl.Reconciliation WHERE BatchID = ? AND RawAmount IS NOT NULL", b)[0][0]
    assert money == 5


def test_unknown_members(loaded):
    s = loaded["settings"]
    for dim, key in (("DimCostCenter", "CostCenterKey"), ("DimAccount", "AccountKey"), ("DimSupplier", "SupplierKey"),
                     ("DimPosition", "PositionKey"), ("DimWorker", "WorkerKey")):
        assert query(s, f"SELECT COUNT(*) FROM erp_dw.{dim} WHERE {key} = -1")[0][0] == 1


def test_fact_grain_and_keys(loaded):
    """Primary keys enforce the grains; every fact row's foreign keys resolve (EDW's dimensions included)."""
    s = loaded["settings"]
    for fact in FACTS:
        n = query(s, f"SELECT COUNT(*) FROM erp_dw.{fact}")[0][0]
        assert n > 0
    untrusted = query(s, "SELECT name FROM sys.foreign_keys WHERE SCHEMA_NAME(schema_id) = 'erp_dw' AND (is_not_trusted = 1 OR is_disabled = 1)")
    assert untrusted == []
    refs = {r[0] for r in query(s, "SELECT DISTINCT OBJECT_SCHEMA_NAME(referenced_object_id) + '.' + OBJECT_NAME(referenced_object_id) "
                                   "FROM sys.foreign_keys WHERE SCHEMA_NAME(schema_id) = 'erp_dw'")}
    assert {"dw.DimDate", "dw.DimSchool"} <= refs


def test_school_keys(loaded):
    """Every school cost-center fact row carries the EDW school version for its date, or the first version for a
    date before EDW's history starts (ERP-DEC-15); every district row carries -1 by design (D10, DoD 5)."""
    s = loaded["settings"]
    for fact, key in FACTS.items():
        wrong = query(s, f"""
            SELECT COUNT(*) FROM erp_dw.{fact} f
            JOIN erp_dw.DimCostCenter c ON c.CostCenterKey = f.CostCenterKey
            CROSS APPLY erp_dw.fnSchoolKey(c.SchoolID, DATEFROMPARTS(f.{key} / 10000, f.{key} / 100 % 100, f.{key} % 100)) sk
            WHERE (c.CostCenterType = 'School' AND (f.SchoolKey <> sk.SchoolKey OR f.SchoolKey = -1))
               OR (c.CostCenterType = 'District' AND f.SchoolKey <> -1)""")[0][0]
        assert wrong == 0, fact
        district = query(s, f"SELECT COUNT(*) FROM erp_dw.{fact} f JOIN erp_dw.DimCostCenter c ON c.CostCenterKey = f.CostCenterKey "
                            f"WHERE c.CostCenterType = 'District'")[0][0]
        assert district > 0, fact
    early = query(s, """SELECT COUNT(*) FROM erp_dw.FactGLLine f JOIN dw.DimSchool d ON d.SchoolKey = f.SchoolKey
                        WHERE f.AccountingDateKey < 20250825""")[0][0]
    assert early > 0  # July and August rows found a school through its first version


def test_school_version_changes_follow_edw(loaded):
    """Facts at SCH07 after its new principal (an EDW SCD2 change) carry the new version's key."""
    s = loaded["settings"]
    rows = query(s, """SELECT d.ValidFrom, COUNT(*) FROM erp_dw.FactGLLine f JOIN dw.DimSchool d ON d.SchoolKey = f.SchoolKey
                       WHERE d.SchoolID = 'SCH07' GROUP BY d.ValidFrom ORDER BY d.ValidFrom""")
    assert len(rows) == 2


def test_scd2_worker_history(loaded):
    s, m = loaded["settings"], loaded["manifest"]
    for c in m["scd2_changes"]:
        person = "E" + c["id"][1:]
        eff = date.fromisoformat(c["effective_date"])
        new = query(s, "SELECT COUNT(*) FROM erp_dw.DimWorker WHERE PersonNumber = ? AND ValidFrom = ?", person, eff)[0][0]
        old = query(s, "SELECT COUNT(*) FROM erp_dw.DimWorker WHERE PersonNumber = ? AND ValidTo = ?", person, eff)[0][0]
        assert new == 1 and old == 1, c
    assert query(s, "SELECT COUNT(*) FROM (SELECT PersonNumber FROM erp_dw.DimWorker WHERE IsCurrent = 1 AND WorkerKey > 0 "
                    "GROUP BY PersonNumber HAVING COUNT(*) > 1) x")[0][0] == 0
    overlaps = query(s, """SELECT COUNT(*) FROM erp_dw.DimWorker a JOIN erp_dw.DimWorker b ON a.PersonNumber = b.PersonNumber
                           AND a.WorkerKey < b.WorkerKey AND a.ValidFrom < b.ValidTo AND b.ValidFrom < a.ValidTo""")[0][0]
    assert overlaps == 0


def test_business_checks(loaded):
    s, b, m = loaded["settings"], loaded["batch"], loaded["manifest"]
    assert [r[0] for r in query(s, "SELECT Status FROM erp_etl.BusinessCheck WHERE BatchID = ? AND CheckCode = 'JOURNAL_BALANCE'", b)] == ["Pass"]
    fails = {(r.ScopeKey, r.Difference) for r in query(s, "SELECT ScopeKey, Difference FROM erp_etl.BusinessCheck "
                                                          "WHERE BatchID = ? AND CheckCode = 'PAYROLL_GL_TIE' AND Status = 'Fail'", b)}
    planted = {(f"{e['detail']['PaymentDate']}|{e['detail']['CostCenterCode']}", Decimal(e["detail"]["difference"]))
               for e in m["defects"] if e["defect_code"] == "PAYROLL_GL_MISMATCH"}
    assert fails == planted
    explained = query(s, "SELECT COUNT(*) FROM erp_etl.BusinessCheck WHERE BatchID = ? AND Status = 'Explained'", b)[0][0]
    assert explained > 0
    assert query(s, "SELECT Status FROM erp_etl.BatchRun WHERE BatchID = ?", b)[0][0] == "Succeeded"


def test_no_pii_in_dw(loaded):
    s = loaded["settings"]
    cols = {r[0] for r in query(s, "SELECT c.name FROM sys.columns c JOIN sys.objects o ON o.object_id = c.object_id "
                                   "WHERE SCHEMA_NAME(o.schema_id) = 'erp_dw'")}
    assert not cols & {"FirstName", "LastName", "SalaryAmount", "PersonId"}
    assert query(s, "SELECT COUNT(*) FROM erp_dw.FactPayroll", role="report")[0][0] > 0
    for table in ("erp_stg.Worker", "erp_raw.PayrollResult", "erp_stg.Assignment"):
        with pytest.raises(Exception, match="(?i)permission was denied"):
            query(s, f"SELECT TOP (1) * FROM {table}", role="report")


def test_views(loaded):
    s = loaded["settings"]
    budget, actual = query(s, "SELECT SUM(BudgetAmount), SUM(ActualAmount) FROM erp_dw.vBudgetVsActual")[0]
    assert budget == query(s, "SELECT SUM(BudgetAmount) FROM erp_dw.FactBudget")[0][0]
    assert actual == query(s, "SELECT SUM(f.NetAmount) FROM erp_dw.FactGLLine f JOIN erp_dw.DimAccount a ON a.AccountKey = f.AccountKey "
                              "WHERE a.AccountType = 'Expense'")[0][0]
    cost = query(s, "SELECT SUM(PayrollCost) FROM erp_dw.vStaffingCost")[0][0]
    assert cost == query(s, "SELECT SUM(Amount) FROM erp_dw.FactPayroll")[0][0]


def test_late_supplier(dirty):
    """Invoices of a supplier that arrives in a later batch load with -1, then carry the right key, and their
    quarantine copies become Resolved."""
    late = dirty.manifest["meta"]["late_suppliers"]
    with (dirty.out / "api" / "suppliers.csv").open() as f:
        arrives = {r["SupplierNumber"]: r["LastUpdateDate"] for r in csv.DictReader(f) if r["SupplierNumber"] in late}
    first = min(arrives, key=arrives.get)
    cut = datetime.fromisoformat(arrives[first]).date() - timedelta(days=1)
    s = fresh_db("LateSupplier")
    b1 = run_batch(s, dirty.out / "api", "full", cut)
    unknown = query(s, "SELECT COUNT(*) FROM erp_dw.FactInvoiceLine WHERE SupplierNumber = ? AND SupplierKey = -1", first)[0][0]
    held = query(s, "SELECT COUNT(*) FROM erp_dq.Quarantine WHERE RuleCode = 'INV_UNKNOWN_SUPPLIER' "
                    "AND JSON_VALUE(PayloadJson, '$.SupplierNumber') = ? AND Disposition = 'LoadedAsUnknown'", first)[0][0]
    assert unknown > 0 and held > 0
    run_batch(s, dirty.out / "api", "incremental", YEAR_END)
    assert query(s, "SELECT COUNT(*) FROM erp_dw.FactInvoiceLine WHERE SupplierNumber = ? AND SupplierKey = -1", first)[0][0] == 0
    assert query(s, "SELECT COUNT(*) FROM erp_dq.Quarantine WHERE RuleCode = 'INV_UNKNOWN_SUPPLIER' AND JSON_VALUE(PayloadJson, "
                    "'$.SupplierNumber') = ? AND Disposition = 'Resolved'", first)[0][0] == held
    assert b1 == 1


def test_resolve_school_keys(dirty):
    """When EDW splits a school into a new version, step 570 moves exactly the rows dated after it (ERP-DEC-07).
    Simulated in this scenario's own copy of EDW: an extra SCH01 version from 2026-03-02."""
    s = fresh_db("SchoolSplit")
    run_batch(s, dirty.out / "api", "full", YEAR_END)
    split = date(2026, 3, 2)
    after = query(s, """SELECT COUNT(*) FROM erp_dw.FactGLLine f JOIN erp_dw.DimCostCenter c ON c.CostCenterKey = f.CostCenterKey
                        WHERE c.SchoolID = 'SCH01' AND f.AccountingDateKey >= 20260302""")[0][0]
    with connect(s, role="sa", autocommit=True) as c:
        cur = c.cursor()
        cur.execute("UPDATE dw.DimSchool SET ValidTo = ?, IsCurrent = 0 WHERE SchoolID = 'SCH01' AND IsCurrent = 1", split)
        cur.execute("""INSERT dw.DimSchool (SchoolID, SchoolName, SchoolLevel, Region, PrincipalName, RowHash, ValidFrom, ValidTo, IsCurrent)
                       SELECT SchoolID, SchoolName, SchoolLevel, Region, N'New Principal', RowHash, ?, '9999-12-31', 1
                       FROM dw.DimSchool WHERE SchoolID = 'SCH01' AND ValidTo = ?""", split, split)
        new_key = cur.execute("SELECT SchoolKey FROM dw.DimSchool WHERE SchoolID = 'SCH01' AND IsCurrent = 1").fetchone()[0]
        moved = cur.execute("EXEC erp_dw.usp_ResolveSchoolKeys @BatchID = 1;").fetchone()[1]
    assert after > 0
    assert query(s, "SELECT COUNT(*) FROM erp_dw.FactGLLine WHERE SchoolKey = ?", new_key)[0][0] == after
    assert moved > after  # GL lines plus the other facts dated after the split
    with connect(s, role="sa", autocommit=True) as c:
        assert c.cursor().execute("EXEC erp_dw.usp_ResolveSchoolKeys @BatchID = 1;").fetchone()[1] == 0
