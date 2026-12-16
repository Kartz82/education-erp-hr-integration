"""Phase 3: erp_stg with data-quality rules and quarantine (04-test-plan.md § 2)."""
from __future__ import annotations

import json
from decimal import Decimal

import pytest

from it_helpers import query
from utilities.db import connect
from utilities.resources import RESOURCES
from validation.manifest_check import compare, flags

pytestmark = pytest.mark.integration
AMOUNT = {"BudgetLine": "BudgetAmount", "Invoice": "InvoiceAmount", "InvoiceLine": "LineAmount", "PayrollResult": "Amount"}


def test_defects_match_manifest(loaded):
    with connect(loaded["settings"]) as conn:
        r = compare(conn, loaded["out"] / "defect_manifest.json", loaded["store"])
    assert not r["missing"] and not r["extra"], (dict(list(r["missing"].items())[:5]), dict(list(r["extra"].items())[:5]))
    assert r["expected"] > 800


def test_flags(loaded):
    s, b = loaded["settings"], loaded["batch"]
    for rule, n in flags(loaded["manifest"]).items():
        assert query(s, "SELECT RowsFailed FROM erp_dq.RuleResult WHERE BatchID = ? AND RuleCode = ?", b, rule)[0][0] == n


def test_every_rule_has_a_result(loaded):
    s, b = loaded["settings"], loaded["batch"]
    missing = query(s, "SELECT RuleCode FROM erp_dq.[Rule] r WHERE NOT EXISTS "
                       "(SELECT 1 FROM erp_dq.RuleResult x WHERE x.BatchID = ? AND x.RuleCode = r.RuleCode)", b)
    assert missing == []


def test_raw_to_stg(loaded):
    """Rows: raw = accepted + rejected, per entity. Money: raw total = accepted total + quarantined total."""
    s, b = loaded["settings"], loaded["batch"]
    for r in RESOURCES.values():
        raw = query(s, f"SELECT COUNT(*) FROM erp_raw.{r.entity} WHERE BatchID = ?", b)[0][0]
        stg = query(s, f"SELECT COUNT(*) FROM erp_stg.{r.entity} WHERE BatchID = ?", b)[0][0]
        rej = query(s, "SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = ? AND Entity = ? AND Disposition = 'Rejected'",
                    b, r.entity)[0][0]
        assert raw == stg + rej, r.entity
        if r.entity in AMOUNT:
            col = AMOUNT[r.entity]
            raw_amt = query(s, f"SELECT ISNULL(SUM(TRY_CONVERT(decimal(14,2), [{col}])), 0) FROM erp_raw.{r.entity} WHERE BatchID = ?", b)[0][0]
            stg_amt = query(s, f"SELECT ISNULL(SUM([{col}]), 0) FROM erp_stg.{r.entity} WHERE BatchID = ?", b)[0][0]
            q_amt = query(s, "SELECT ISNULL(SUM(Amount), 0) FROM erp_dq.Quarantine WHERE BatchID = ? AND Entity = ? "
                             "AND Disposition = 'Rejected'", b, r.entity)[0][0]
            assert raw_amt == stg_amt + q_amt, r.entity


def test_quarantine_rows_are_traceable(loaded):
    s = loaded["settings"]
    rows = query(s, "SELECT TOP (200) Entity, SourceId, Reason, PayloadJson FROM erp_dq.Quarantine ORDER BY QuarantineID")
    for entity, sid, reason, payload in rows:
        assert reason and json.loads(payload)[next(r.id_field for r in RESOURCES.values() if r.entity == entity)] == sid


def test_rerun_stg_proc_is_idempotent(loaded):
    s, b = loaded["settings"], loaded["batch"]
    before = query(s, "SELECT COUNT(*), CHECKSUM_AGG(CHECKSUM(SourceId, RuleCode, Disposition)) FROM erp_dq.Quarantine")[0]
    stg = query(s, "SELECT COUNT(*), CHECKSUM_AGG(CHECKSUM(JeLineId, EnteredDr, EnteredCr)) FROM erp_stg.JournalLine")[0]
    with connect(s, autocommit=True) as c:  # a rerun re-evaluates the rules, then step 560 ages unknowns again (EDW DEC-32)
        c.cursor().execute("EXEC erp_stg.usp_LoadJournalLine @BatchID = ?;", b).fetchall()
        c.cursor().execute("EXEC erp_dw.usp_ResolveLateArrivingKeys @BatchID = ?;", b).fetchall()
    assert query(s, "SELECT COUNT(*), CHECKSUM_AGG(CHECKSUM(SourceId, RuleCode, Disposition)) FROM erp_dq.Quarantine")[0] == before
    assert query(s, "SELECT COUNT(*), CHECKSUM_AGG(CHECKSUM(JeLineId, EnteredDr, EnteredCr)) FROM erp_stg.JournalLine")[0] == stg


# Rules the generator never plants get one crafted raw row each, in a batch of their own.
CRAFTED = [
    ("JournalLine", {"JeLineId": "1999001", "JeHeaderId": "J999001", "JournalSource": "Manual", "AccountingDate": "2027-01-15",
                     "PeriodName": "Jan-27", "CodeCombinationId": "300001", "EnteredDr": "10.00", "EnteredCr": None,
                     "LineDescription": "x", "LastUpdateDate": "2026-06-01T10:00:00.000"}, "JNL_DATE_OUTSIDE_FY"),
    ("Invoice", {"InvoiceId": "299001", "InvoiceNumber": "INV-999001", "SupplierNumber": "SUP0001", "InvoiceDate": "2024-01-02",
                 "InvoiceAmount": "10.00", "InvoiceType": "Standard", "LastUpdateDate": "2026-06-01T10:00:00.000"}, "INV_DATE_OUTSIDE_FY"),
    ("PayrollResult", {"ResultId": "3999001", "PersonNumber": "E10001", "AssignmentNumber": "A10001", "PayPeriodEndDate": "2026-07-03",
                       "PaymentDate": "2026-07-10", "EarningType": "Regular", "Amount": "10.00", "CodeCombinationId": "300001",
                       "LastUpdateDate": "2026-06-01T10:00:00.000"}, "PAY_DATE_OUTSIDE_FY"),
    ("PayrollResult", {"ResultId": "3999002", "PersonNumber": "E10001", "AssignmentNumber": "A10001", "PayPeriodEndDate": "2026-01-02",
                       "PaymentDate": "2026-01-09", "EarningType": "Regular", "Amount": "ten", "CodeCombinationId": "300001",
                       "LastUpdateDate": "2026-06-01T10:00:00.000"}, "PAY_TYPE_CAST"),
    ("BudgetLine", {"BudgetLineId": "999001", "FiscalYear": "FY2025-26", "PeriodName": "Jul-26", "CodeCombinationId": "300001",
                    "BudgetAmount": "100.00", "LastUpdateDate": "2026-06-01T10:00:00.000"}, "BUD_DATE_OUTSIDE_FY"),
    ("CostCenter", {"CostCenterId": "1999", "CostCenterCode": "CC-SCH99", "CostCenterName": "Closed school", "CostCenterType": "School",
                    "SchoolID": "SCH99", "EnabledFlag": "Y", "LastUpdateDate": "2026-06-01T10:00:00.000"}, "CC_UNKNOWN_SCHOOL"),
    ("Assignment", {"AssignmentRecordId": "89999", "AssignmentNumber": "A19999", "PersonNumber": "E10001", "PositionCode": "POS50001",
                    "CostCenterCode": "CC-SCH01", "FTE": "1.00", "AssignmentStatus": "Active", "SalaryAmount": "50000.00",
                    "EffectiveStartDate": "2026-02-30", "EffectiveEndDate": "4712-12-31", "LastUpdateDate": "2026-06-01T10:00:00.000"},
     "ASG_TYPE_CAST"),
]


@pytest.mark.parametrize("entity,row,rule", CRAFTED, ids=[c[2] for c in CRAFTED])
def test_unplanted_rules(loaded, entity, row, rule):
    s = loaded["settings"]
    batch = 900 + CRAFTED.index((entity, row, rule))
    res = next(r for r in RESOURCES.values() if r.entity == entity)
    cols = ", ".join(f"[{f}]" for f in res.fields)
    with connect(s, role="sa", autocommit=True) as c:
        cur = c.cursor()
        cur.execute(f"INSERT erp_raw.{entity} (BatchID, SourceEndpoint, PageOffset, PagePosition, {cols}) "
                    f"VALUES (?, 'crafted', 0, 1, {', '.join('?' * len(res.fields))});", batch, *[row[f] for f in res.fields])
        cur.execute(f"EXEC erp_stg.usp_Load{entity} @BatchID = ?;", batch).fetchall()
        got = cur.execute("SELECT RuleCode FROM erp_dq.Quarantine WHERE BatchID = ?", batch).fetchall()
        # leave no trace in the shared database
        for t in ("erp_dq.Quarantine", "erp_dq.RuleResult", f"erp_stg.{entity}", f"erp_raw.{entity}"):
            cur.execute(f"DELETE {t} WHERE BatchID = ?", batch)
    assert [g[0] for g in got] == [rule]
