"""Write sql/staging/01_tables.sql and the twelve erp_stg.usp_Load<Entity> procs from one spec per entity.

    python tools/generate_staging_sql.py

The output is static, reviewable T-SQL that is committed and deployed like every other script (ERP-DEC-19):
set-based, no dynamic SQL (EDW DEC-08). Generating it keeps the twelve procs identical in shape, so a rule
order or a quarantine column can't drift between entities. Every proc:
  1. deletes this batch's quarantine and rule results for its entity (safe to run twice),
  2. reads the batch's raw rows into #r with typed columns,
  3. applies the Reject rules in precedence order (a row fails once, under its first rule),
  4. copies rejected rows to erp_dq.Quarantine (Disposition Rejected) and unknown references as LoadedAsUnknown,
  5. writes one erp_dq.RuleResult row per rule, and MERGEs accepted rows on the natural key (latest wins).
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
from utilities.resources import BY_ENTITY  # noqa: E402

FUNCTIONS = ["0000", "1000", "2100", "2200", "2300", "2400", "2500", "2600", "2700", "3100"]
OBJECTS = ["100", "200", "300", "400", "500", "600", "700", "B101", "B421", "B461"]


def D(f): return f"TRY_CONVERT(date, {f}, 23)"
def M(f): return f"TRY_CONVERT(decimal(14,2), {f})"
def blank(f): return f"NULLIF(TRIM([{f}]), N'') IS NULL"
def in_list(col, values): return f"{col} NOT IN ({', '.join(chr(39) + v + chr(39) for v in values)})"
IN_FY = "EXISTS (SELECT 1 FROM dw.DimDate dd WHERE dd.DateKey > 0 AND dd.[Date] = {})"


@dataclass
class Col:
    name: str           # target column in erp_stg
    sqltype: str
    expr: str           # value from #r
    nullable: bool = False


@dataclass
class Spec:
    entity: str
    key: list[str]
    cols: list[Col]                 # non-key columns (key columns are Col too, listed first)
    mandatory: list[str]
    typed: dict[str, str] = field(default_factory=dict)          # #r column -> expression over raw columns
    casts: list[tuple[str, str]] = field(default_factory=list)   # (raw field, typed column) that must convert
    validity: list[tuple[str, str, str]] = field(default_factory=list)   # (rule, condition, reason)
    dup: bool = False
    special: str = ""
    unknown: list[tuple[str, str, str]] = field(default_factory=list)    # (rule, condition, reason)
    flags: list[tuple[str, str]] = field(default_factory=list)           # (rule, count over accepted #r)
    after: str = ""
    amount: str = "NULL"
    record_key: str = ""
    record_date: str = "CAST(tLUD AS date)"
    hashed: list[str] = field(default_factory=list)


def C(name, sqltype, expr=None, nullable=False):
    return Col(name, sqltype, expr or f"[{name}]", nullable)


SPECS = [
    Spec("CostCenter", ["CostCenterCode"],
         [C("CostCenterCode", "varchar(10)"), C("CostCenterId", "varchar(20)"), C("CostCenterName", "nvarchar(100)"),
          C("CostCenterType", "varchar(10)"), C("SchoolID", "varchar(10)", "NULLIF(TRIM(SchoolID), N'')", True),
          C("EnabledFlag", "char(1)")],
         ["CostCenterId", "CostCenterCode", "CostCenterName", "CostCenterType", "EnabledFlag"],
         validity=[("CC_INVALID_TYPE", "CostCenterType NOT IN (N'School', N'District') OR (CostCenterType = N'School' AND NULLIF(TRIM(SchoolID), N'') IS NULL)",
                    "CONCAT(N'CostCenterType ''', CostCenterType, N''' is not School (with a SchoolID) or District')")],
         unknown=[("CC_UNKNOWN_SCHOOL", "r.CostCenterType = N'School' AND NOT EXISTS (SELECT 1 FROM dw.DimSchool d WHERE d.SchoolKey > 0 AND d.SchoolID = r.SchoolID)",
                   "CONCAT(N'SchoolID ', r.SchoolID, N' is not an EDW school')")],
         record_key="CostCenterCode", hashed=["CostCenterName", "CostCenterType", "SchoolID", "EnabledFlag"]),
    Spec("AccountCombination", ["CodeCombinationId"],
         [C("CodeCombinationId", "varchar(20)"), C("Fund", "varchar(4)"), C("Function", "varchar(4)"), C("Object", "varchar(4)"),
          C("CostCenterCode", "varchar(10)"), C("AccountType", "varchar(10)"), C("EnabledFlag", "char(1)")],
         ["CodeCombinationId", "Fund", "Function", "Object", "CostCenterCode", "AccountType", "EnabledFlag"],
         validity=[("ACC_INVALID_SEGMENT", " OR ".join([in_list("Fund", ["100", "200", "300"]), in_list("[Function]", FUNCTIONS),
                                                        in_list("[Object]", OBJECTS), in_list("AccountType", ["Expense", "Revenue", "Asset", "Liability"])]),
                    "CONCAT(N'Segment value not in the chart of accounts: ', Fund, N'-', [Function], N'-', [Object], N' ', AccountType)")],
         record_key="CodeCombinationId", hashed=["Fund", "Function", "Object", "CostCenterCode", "AccountType", "EnabledFlag"]),
    Spec("Supplier", ["SupplierNumber"],
         [C("SupplierNumber", "varchar(10)"), C("SupplierId", "varchar(20)"), C("SupplierName", "nvarchar(150)"),
          C("SupplierType", "varchar(12)"), C("EnabledFlag", "char(1)")],
         ["SupplierId", "SupplierNumber", "SupplierName", "SupplierType", "EnabledFlag"],
         validity=[("SUP_INVALID_TYPE", in_list("SupplierType", ["Goods", "Services", "Utilities", "Contractor"]),
                    "CONCAT(N'SupplierType ''', SupplierType, N''' is not a valid code')")],
         record_key="SupplierNumber", hashed=["SupplierName", "SupplierType", "EnabledFlag"]),
    Spec("Position", ["PositionCode"],
         [C("PositionCode", "varchar(10)"), C("PositionId", "varchar(20)"), C("JobCode", "varchar(5)"), C("JobTitle", "nvarchar(60)"),
          C("JobFamily", "varchar(30)"), C("CostCenterCode", "varchar(10)"), C("BudgetedFTE", "decimal(3,2)", "tFTE")],
         ["PositionId", "PositionCode", "JobCode", "JobTitle", "JobFamily", "CostCenterCode", "BudgetedFTE"],
         typed={"tFTE": "TRY_CONVERT(decimal(3,2), BudgetedFTE)"},
         validity=[("POS_INVALID_FTE", "tFTE IS NULL OR tFTE NOT BETWEEN 0.10 AND 1.00", "CONCAT(N'BudgetedFTE ''', BudgetedFTE, N''' is not between 0.10 and 1.00')")],
         record_key="PositionCode", hashed=["JobCode", "JobTitle", "JobFamily", "CostCenterCode", "BudgetedFTE"]),
    Spec("Worker", ["PersonNumber"],
         [C("PersonNumber", "varchar(10)"), C("PersonId", "varchar(20)"), C("FirstName", "nvarchar(60)"), C("LastName", "nvarchar(60)"),
          C("HireDate", "date", "tHire"), C("TerminationDate", "date", "tTerm", True)],
         ["PersonId", "PersonNumber", "FirstName", "LastName", "HireDate"],
         typed={"tHire": D("HireDate"), "tTerm": D("TerminationDate")},
         casts=[("HireDate", "tHire"), ("TerminationDate", "tTerm")],
         record_key="PersonNumber", hashed=["FirstName", "LastName", "HireDate", "TerminationDate"]),
    Spec("WorkerExternalIdentifier", ["PersonNumber", "IdentifierType"],
         [C("PersonNumber", "varchar(10)"), C("IdentifierType", "varchar(20)"), C("ExternalIdentifierId", "varchar(20)"),
          C("IdentifierValue", "varchar(20)")],
         ["ExternalIdentifierId", "PersonNumber", "IdentifierType", "IdentifierValue"],
         validity=[("XID_INVALID_TYPE", "IdentifierType <> N'SIS_STAFF_ID'", "CONCAT(N'IdentifierType ''', IdentifierType, N''' is not SIS_STAFF_ID')")],
         special="""
        -- 7. The crosswalk to EDW (D6): the value must be an EDW teacher, and only one worker may hold it.
        UPDATE r SET FailRule = 'XID_UNKNOWN_TEACHER', Reason = CONCAT(N'SIS_STAFF_ID ', r.IdentifierValue, N' is not an EDW teacher')
        FROM #r AS r
        WHERE r.FailRule IS NULL AND NOT EXISTS (SELECT 1 FROM dw.DimTeacher t WHERE t.TeacherKey > 0 AND t.TeacherID = r.IdentifierValue);

        WITH holders AS (
            SELECT PersonNumber, IdentifierValue FROM #r WHERE FailRule IS NULL
            UNION
            SELECT s.PersonNumber, s.IdentifierValue FROM erp_stg.WorkerExternalIdentifier AS s
            WHERE NOT EXISTS (SELECT 1 FROM #r AS x WHERE x.FailRule IS NULL AND x.PersonNumber = s.PersonNumber)
        ), shared AS (
            SELECT IdentifierValue FROM holders GROUP BY IdentifierValue HAVING COUNT(DISTINCT PersonNumber) > 1
        )
        UPDATE r SET FailRule = 'XID_DUPLICATE_TEACHER', Reason = CONCAT(N'SIS_STAFF_ID ', r.IdentifierValue, N' is held by more than one worker')
        FROM #r AS r JOIN shared AS s ON s.IdentifierValue = r.IdentifierValue
        WHERE r.FailRule IS NULL;
""",
         record_key="CONCAT(PersonNumber, N'|', IdentifierType)", hashed=["IdentifierValue"]),
    Spec("Assignment", ["AssignmentNumber", "EffectiveStartDate"],
         [C("AssignmentNumber", "varchar(10)"), C("EffectiveStartDate", "date", "tStart"), C("AssignmentRecordId", "varchar(20)"),
          C("PersonNumber", "varchar(10)"), C("PositionCode", "varchar(10)"), C("CostCenterCode", "varchar(10)"),
          C("FTE", "decimal(3,2)", "tFTE"), C("AssignmentStatus", "varchar(12)"), C("SalaryAmount", "decimal(12,2)", "tSalary"),
          C("EffectiveEndDate", "date", "tEnd")],
         ["AssignmentRecordId", "AssignmentNumber", "PersonNumber", "PositionCode", "CostCenterCode", "FTE", "AssignmentStatus",
          "SalaryAmount", "EffectiveStartDate", "EffectiveEndDate"],
         typed={"tFTE": "TRY_CONVERT(decimal(3,2), FTE)", "tSalary": "TRY_CONVERT(decimal(12,2), SalaryAmount)",
                "tStart": D("EffectiveStartDate"), "tEnd": D("EffectiveEndDate")},
         casts=[("FTE", "tFTE"), ("SalaryAmount", "tSalary"), ("EffectiveStartDate", "tStart"), ("EffectiveEndDate", "tEnd")],
         validity=[("ASG_INVALID_FTE", "tFTE NOT BETWEEN 0.10 AND 1.00", "CONCAT(N'FTE ', FTE, N' is not between 0.10 and 1.00')"),
                   ("ASG_INVALID_STATUS", in_list("AssignmentStatus", ["Active", "Leave", "Terminated"]),
                    "CONCAT(N'AssignmentStatus ''', AssignmentStatus, N''' is not a valid code')")],
         unknown=[("ASG_UNKNOWN_COST_CENTER", "NOT EXISTS (SELECT 1 FROM erp_stg.CostCenter c WHERE c.CostCenterCode = r.CostCenterCode)",
                   "CONCAT(N'CostCenterCode ', r.CostCenterCode, N' has not arrived')")],
         after="""
        -- WKR_MISSING_CROSSWALK (Flag): a worker whose current job family is Teacher but for whom no SIS_STAFF_ID
        -- was ever received (accepted or quarantined). Counted here, once assignments and positions are both in stg.
        DELETE erp_dq.RuleResult WHERE BatchID = @BatchID AND RuleCode = 'WKR_MISSING_CROSSWALK';
        WITH cur AS (
            SELECT a.PersonNumber, a.PositionCode,
                   ROW_NUMBER() OVER (PARTITION BY a.AssignmentNumber ORDER BY a.EffectiveStartDate DESC) AS rn
            FROM erp_stg.Assignment AS a
        )
        INSERT erp_dq.RuleResult (BatchID, RuleCode, RowsChecked, RowsFailed)
        SELECT @BatchID, 'WKR_MISSING_CROSSWALK', (SELECT COUNT(*) FROM erp_stg.Worker),
               COUNT(DISTINCT c.PersonNumber)
        FROM cur AS c JOIN erp_stg.Position AS p ON p.PositionCode = c.PositionCode
        WHERE c.rn = 1 AND p.JobFamily = 'Teacher'
          AND NOT EXISTS (SELECT 1 FROM erp_stg.WorkerExternalIdentifier x WHERE x.PersonNumber = c.PersonNumber)
          AND NOT EXISTS (SELECT 1 FROM erp_dq.Quarantine q WHERE q.Entity = 'WorkerExternalIdentifier'
                          AND JSON_VALUE(q.PayloadJson, '$.PersonNumber') = c.PersonNumber);
""",
         record_key="CONCAT(AssignmentNumber, N'|', EffectiveStartDate)", record_date="tStart",
         hashed=["PersonNumber", "PositionCode", "CostCenterCode", "FTE", "AssignmentStatus", "SalaryAmount", "EffectiveEndDate"]),
    Spec("BudgetLine", ["CodeCombinationId", "PeriodName"],
         [C("CodeCombinationId", "varchar(20)"), C("PeriodName", "varchar(6)"), C("BudgetLineId", "varchar(20)"),
          C("FiscalYear", "varchar(10)"), C("PeriodEndDate", "date", "tPeriodEnd"), C("BudgetAmount", "decimal(14,2)", "tAmount")],
         ["BudgetLineId", "FiscalYear", "PeriodName", "CodeCombinationId", "BudgetAmount"],
         typed={"tAmount": M("BudgetAmount"), "tPeriodEnd": "(SELECT p.PeriodEnd FROM #periods AS p WHERE p.PeriodName = r.PeriodName)"},
         casts=[("BudgetAmount", "tAmount")],
         validity=[("BUD_DATE_OUTSIDE_FY", "tPeriodEnd IS NULL", "CONCAT(N'PeriodName ', PeriodName, N' is not a period of the fiscal year')")],
         unknown=[("BUD_UNKNOWN_ACCOUNT", "NOT EXISTS (SELECT 1 FROM erp_stg.AccountCombination a WHERE a.CodeCombinationId = r.CodeCombinationId)",
                   "CONCAT(N'CodeCombinationId ', r.CodeCombinationId, N' has not arrived')")],
         amount="tAmount", record_key="CONCAT(CodeCombinationId, N'|', PeriodName)", record_date="tPeriodEnd"),
    Spec("JournalLine", ["JeLineId"],
         [C("JeLineId", "varchar(20)"), C("JeHeaderId", "varchar(10)"), C("JournalSource", "varchar(10)"),
          C("AccountingDate", "date", "tDate"), C("PeriodName", "varchar(6)"), C("CodeCombinationId", "varchar(20)"),
          C("EnteredDr", "decimal(14,2)", "tDr", True), C("EnteredCr", "decimal(14,2)", "tCr", True),
          C("LineDescription", "nvarchar(200)", None, True)],
         ["JeLineId", "JeHeaderId", "JournalSource", "AccountingDate", "PeriodName", "CodeCombinationId"],
         typed={"tDate": D("AccountingDate"), "tDr": M("EnteredDr"), "tCr": M("EnteredCr")},
         casts=[("AccountingDate", "tDate"), ("EnteredDr", "tDr"), ("EnteredCr", "tCr")],
         validity=[("JNL_DATE_OUTSIDE_FY", "NOT " + IN_FY.format("tDate"), "CONCAT(N'AccountingDate ', AccountingDate, N' is outside the fiscal year')")],
         dup=True,
         special="""
        -- 5. A journal is loaded whole or not at all (ERP-DEC-14): siblings of a rejected line are rejected too.
        UPDATE r SET FailRule = 'JNL_HEADER_REJECTED',
                     Reason = CONCAT(N'Line ', x.FirstLine, N' of journal ', r.JeHeaderId, N' was rejected')
        FROM #r AS r
        JOIN (SELECT JeHeaderId, MIN(JeLineId) AS FirstLine FROM #r
              WHERE FailRule IS NOT NULL AND FailRule <> 'JNL_DUPLICATE' GROUP BY JeHeaderId) AS x ON x.JeHeaderId = r.JeHeaderId
        WHERE r.FailRule IS NULL;

        -- 6. Every line of a journal whose remaining lines don't balance.
        UPDATE r SET FailRule = 'JNL_UNBALANCED',
                     Reason = CONCAT(N'Journal ', r.JeHeaderId, N': debits ', b.Dr, N' <> credits ', b.Cr)
        FROM #r AS r
        JOIN (SELECT JeHeaderId, SUM(ISNULL(tDr, 0)) AS Dr, SUM(ISNULL(tCr, 0)) AS Cr FROM #r WHERE FailRule IS NULL
              GROUP BY JeHeaderId HAVING SUM(ISNULL(tDr, 0)) <> SUM(ISNULL(tCr, 0))) AS b ON b.JeHeaderId = r.JeHeaderId
        WHERE r.FailRule IS NULL;
""",
         unknown=[("JNL_UNKNOWN_ACCOUNT", "NOT EXISTS (SELECT 1 FROM erp_stg.AccountCombination a WHERE a.CodeCombinationId = r.CodeCombinationId)",
                   "CONCAT(N'CodeCombinationId ', r.CodeCombinationId, N' has not arrived')")],
         flags=[("JNL_LATE_ADJUSTMENT", "SELECT COUNT(*) FROM #r WHERE FailRule IS NULL AND DATEDIFF(day, tDate, tLUD) > 3")],
         amount="ISNULL(tDr, 0) + ISNULL(tCr, 0)", record_key="JeLineId", record_date="tDate"),
    Spec("Invoice", ["InvoiceId"],
         [C("InvoiceId", "varchar(20)"), C("InvoiceNumber", "varchar(12)"), C("SupplierNumber", "varchar(10)"),
          C("InvoiceDate", "date", "tDate"), C("InvoiceAmount", "decimal(14,2)", "tAmount"), C("InvoiceType", "varchar(12)")],
         ["InvoiceId", "InvoiceNumber", "SupplierNumber", "InvoiceDate", "InvoiceAmount", "InvoiceType"],
         typed={"tDate": D("InvoiceDate"), "tAmount": M("InvoiceAmount")},
         casts=[("InvoiceDate", "tDate"), ("InvoiceAmount", "tAmount")],
         validity=[("INV_NEGATIVE_STANDARD", "InvoiceType = N'Standard' AND tAmount < 0", "CONCAT(N'Standard invoice with a negative amount ', InvoiceAmount)"),
                   ("INV_DATE_OUTSIDE_FY", "NOT " + IN_FY.format("tDate"), "CONCAT(N'InvoiceDate ', InvoiceDate, N' is outside the fiscal year')")],
         unknown=[("INV_UNKNOWN_SUPPLIER", "NOT EXISTS (SELECT 1 FROM erp_stg.Supplier s WHERE s.SupplierNumber = r.SupplierNumber)",
                   "CONCAT(N'SupplierNumber ', r.SupplierNumber, N' has not arrived')")],
         amount="tAmount", record_key="InvoiceId", record_date="tDate"),
    Spec("InvoiceLine", ["InvoiceId", "LineNumber"],
         [C("InvoiceId", "varchar(20)"), C("LineNumber", "int", "tLine"), C("InvoiceLineId", "varchar(20)"),
          C("CodeCombinationId", "varchar(20)"), C("LineAmount", "decimal(14,2)", "tAmount")],
         ["InvoiceLineId", "InvoiceId", "LineNumber", "CodeCombinationId", "LineAmount"],
         typed={"tLine": "TRY_CONVERT(int, LineNumber)", "tAmount": M("LineAmount")},
         casts=[("LineNumber", "tLine"), ("LineAmount", "tAmount")],
         dup=True,
         special="""
        -- 5. An invoice is loaded whole or not at all (ERP-DEC-14): lines of an invoice that isn't in erp_stg
        --    (its header was rejected) or that has another rejected line are rejected too.
        UPDATE r SET FailRule = 'INL_HEADER_REJECTED', Reason = CONCAT(N'Invoice ', r.InvoiceId, N' header was rejected or not received')
        FROM #r AS r
        WHERE r.FailRule IS NULL AND NOT EXISTS (SELECT 1 FROM erp_stg.Invoice i WHERE i.InvoiceId = r.InvoiceId);
        UPDATE r SET FailRule = 'INL_HEADER_REJECTED',
                     Reason = CONCAT(N'Line ', x.FirstLine, N' of invoice ', r.InvoiceId, N' was rejected')
        FROM #r AS r
        JOIN (SELECT InvoiceId, MIN(InvoiceLineId) AS FirstLine FROM #r
              WHERE FailRule IS NOT NULL AND FailRule NOT IN ('INL_DUPLICATE', 'INL_HEADER_REJECTED') GROUP BY InvoiceId) AS x
          ON x.InvoiceId = r.InvoiceId
        WHERE r.FailRule IS NULL;
""",
         unknown=[("INL_UNKNOWN_ACCOUNT", "NOT EXISTS (SELECT 1 FROM erp_stg.AccountCombination a WHERE a.CodeCombinationId = r.CodeCombinationId)",
                   "CONCAT(N'CodeCombinationId ', r.CodeCombinationId, N' has not arrived')")],
         amount="tAmount", record_key="CONCAT(InvoiceId, N'|', LineNumber)", record_date="CAST(tLUD AS date)"),
    Spec("PayrollResult", ["ResultId"],
         [C("ResultId", "varchar(20)"), C("PersonNumber", "varchar(10)"), C("AssignmentNumber", "varchar(10)"),
          C("PayPeriodEndDate", "date", "tEnd"), C("PaymentDate", "date", "tPay"), C("EarningType", "varchar(10)"),
          C("Amount", "decimal(14,2)", "tAmount"), C("CodeCombinationId", "varchar(20)")],
         ["ResultId", "PersonNumber", "AssignmentNumber", "PayPeriodEndDate", "PaymentDate", "EarningType", "Amount", "CodeCombinationId"],
         typed={"tEnd": D("PayPeriodEndDate"), "tPay": D("PaymentDate"), "tAmount": M("Amount")},
         casts=[("PayPeriodEndDate", "tEnd"), ("PaymentDate", "tPay"), ("Amount", "tAmount")],
         validity=[("PAY_INVALID_EARNING_TYPE", in_list("EarningType", ["Regular", "Overtime", "Stipend", "Benefits"]),
                    "CONCAT(N'EarningType ''', EarningType, N''' is not a valid code')"),
                   ("PAY_DATE_OUTSIDE_FY", f"NOT {IN_FY.format('tEnd')} OR NOT {IN_FY.format('tPay')}",
                    "CONCAT(N'Pay period ', PayPeriodEndDate, N' / payment ', PaymentDate, N' is outside the fiscal year')")],
         dup=True,
         unknown=[("PAY_UNKNOWN_WORKER", "NOT EXISTS (SELECT 1 FROM erp_stg.Worker w WHERE w.PersonNumber = r.PersonNumber)",
                   "CONCAT(N'PersonNumber ', r.PersonNumber, N' has not arrived')")],
         amount="tAmount", record_key="ResultId", record_date="tPay"),
]


def length_checks(spec: Spec) -> list[str]:
    out = []
    for c in spec.cols:
        m = re.match(r"n?(var)?char\((\d+)\)", c.sqltype)
        if m and c.expr.startswith("["):
            out.append(f"LEN({c.expr}) > {m.group(2)}")
    return out


def table_sql(spec: Spec) -> str:
    lines = [f"        [{c.name}] {c.sqltype} {'NULL' if c.nullable else 'NOT NULL'}," for c in spec.cols]
    if spec.hashed:
        lines.append("        RowHash binary(32) NOT NULL,")
    lines += ["        LastUpdateDate datetime2(3) NOT NULL,", "        BatchID int NOT NULL,", "        RawRowID bigint NOT NULL,",
              f"        CONSTRAINT pk_erp_stg_{spec.entity} PRIMARY KEY ({', '.join(f'[{k}]' for k in spec.key)})"]
    body = "\n".join(lines)
    return (f"IF OBJECT_ID(N'erp_stg.{spec.entity}', N'U') IS NULL\nBEGIN\n    CREATE TABLE erp_stg.{spec.entity} (\n{body}\n    );\n"
            f"    CREATE INDEX ix_erp_stg_{spec.entity}_BatchID ON erp_stg.{spec.entity} (BatchID);\nEND;\nGO\n")


def proc_sql(spec: Spec) -> str:
    res = BY_ENTITY[spec.entity]
    code, idf = res.code, res.id_field
    fields = ", ".join(f"r.[{f}]" for f in res.fields)
    typed = "".join(f"               {expr} AS {name},\n" for name, expr in spec.typed.items())
    payload = ", ".join(f"r.[{f}]" for f in res.fields)
    mand = " OR ".join(blank(f) for f in spec.mandatory)
    reason = "CONCAT_WS(N', ', " + ", ".join(f"IIF({blank(f)}, N'{f}', NULL)" for f in spec.mandatory) + ") + N' is blank'"
    cast_cond = [f"(NULLIF(TRIM([{f}]), N'') IS NOT NULL AND {t} IS NULL)" for f, t in spec.casts] + ["tLUD IS NULL"] + length_checks(spec)
    rules = []
    rules.append(f"""        -- 1. Completeness
        UPDATE #r SET FailRule = '{code}_MISSING_MANDATORY', Reason = {reason}
        WHERE {mand}{" OR (" + blank("EnteredDr") + " AND " + blank("EnteredCr") + ")" if spec.entity == "JournalLine" else ""};
""")
    rules.append(f"""        -- 2. Types and lengths
        UPDATE #r SET FailRule = '{code}_TYPE_CAST', Reason = N'A date, amount or code does not convert to its type'
        WHERE FailRule IS NULL AND ({" OR ".join(cast_cond)});
""")
    for rule, cond, why in spec.validity:
        rules.append(f"""        -- 3. Validity
        UPDATE #r SET FailRule = '{rule}', Reason = {why}
        WHERE FailRule IS NULL AND ({cond});
""")
    if spec.dup:
        rules.append(f"""        -- 4. Uniqueness: an exact copy of an earlier row in the batch (the lowest RawRowID is kept)
        WITH d AS (
            SELECT FailRule, Reason, ROW_NUMBER() OVER (PARTITION BY {", ".join(f"[{f}]" for f in res.fields)} ORDER BY RawRowID) AS rn
            FROM #r WHERE FailRule IS NULL
        )
        UPDATE d SET FailRule = '{code}_DUPLICATE', Reason = N'Exact copy of an earlier row in the batch' WHERE rn > 1;
""")
    rules.append(spec.special)
    unknown_sql = "".join(f"""
        INSERT erp_dq.Quarantine (BatchID, Entity, RawRowID, SourceId, RecordKey, RecordDate, RuleCode, Reason, Disposition, Amount, PayloadJson)
        SELECT @BatchID, '{spec.entity}', r.RawRowID, r.[{idf}], {qualify(spec.record_key)}, {qualify(spec.record_date)}, '{rule}', {why}, 'LoadedAsUnknown',
               {qualify(spec.amount)}, (SELECT {payload} FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES)
        FROM #r AS r
        WHERE r.FailRule IS NULL AND {cond};
""" for rule, cond, why in spec.unknown)
    flag_cases = "".join(f"                   WHEN '{rule}' THEN ({cnt})\n" for rule, cnt in spec.flags)
    unknown_cases = "".join(f"                   WHEN '{rule}' THEN (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND RuleCode = '{rule}')\n"
                            for rule, _, _ in spec.unknown)
    if unknown_cases or flag_cases:
        count_expr = (f"               CASE ru.RuleCode\n{unknown_cases}{flag_cases}"
                      "                   ELSE (SELECT COUNT(*) FROM #r WHERE FailRule = ru.RuleCode)\n               END")
    else:
        count_expr = "               (SELECT COUNT(*) FROM #r WHERE FailRule = ru.RuleCode)"
    order = ", ".join(f"[{k}]" for k in spec.key)
    src_cols = ",\n                   ".join(f"CAST({c.expr} AS {c.sqltype}) AS [{c.name}]" for c in spec.cols)
    hash_expr = ""
    if spec.hashed:
        parts = ", ".join(f"CONVERT(nvarchar(200), {next(c.expr for c in spec.cols if c.name == h)})" for h in spec.hashed)
        hash_expr = f",\n                   HASHBYTES('SHA2_256', CONCAT_WS(N'|', {parts}, N'#')) AS RowHash"
    nonkey = [c for c in spec.cols if c.name not in spec.key]
    sets = ", ".join(f"t.[{c.name}] = s.[{c.name}]" for c in nonkey) + (", t.RowHash = s.RowHash" if spec.hashed else "")
    all_cols = [c.name for c in spec.cols] + (["RowHash"] if spec.hashed else [])
    ins_cols = ", ".join(f"[{c}]" for c in all_cols) + ", LastUpdateDate, BatchID, RawRowID"
    ins_vals = ", ".join(f"s.[{c}]" for c in all_cols) + ", s.LastUpdateDate, @BatchID, s.RawRowID"
    on = " AND ".join(f"t.[{k}] = s.[{k}]" for k in spec.key)
    periods = """
        SELECT DISTINCT CONCAT(LEFT(DATENAME(month, [Date]), 3), N'-', RIGHT(CONVERT(char(4), YEAR([Date])), 2)) AS PeriodName,
               EOMONTH([Date]) AS PeriodEnd
        INTO #periods FROM dw.DimDate WHERE DateKey > 0;
""" if spec.entity == "BudgetLine" else ""
    rule_list = ", ".join(f"'{r}'" for r in all_rules(spec))
    return f"""/*
    erp_raw.{spec.entity} → erp_stg.{spec.entity} for one batch, with its data-quality rules (03-etl.md § 5).
    Generated by tools/generate_staging_sql.py (ERP-DEC-19); edit the spec there, not this file.
    Rules, in precedence order: {rule_list}.
    Safe to run twice for the same batch. Returns RowsIn, RowsOut (accepted), RowsRejected.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_stg.usp_Load{spec.entity}
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DELETE erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = '{spec.entity}';
        DELETE erp_dq.RuleResult WHERE BatchID = @BatchID AND RuleCode LIKE '{code}[_]%';
{periods}
        SELECT r.RawRowID, {fields},
{typed}               TRY_CONVERT(datetime2(3), r.LastUpdateDate, 126) AS tLUD,
               CAST(NULL AS varchar(40)) AS FailRule, CAST(NULL AS nvarchar(400)) AS Reason
        INTO #r
        FROM erp_raw.{spec.entity} AS r
        WHERE r.BatchID = @BatchID;

{"".join(rules)}
        INSERT erp_dq.Quarantine (BatchID, Entity, RawRowID, SourceId, RecordKey, RecordDate, RuleCode, Reason, Disposition, Amount, PayloadJson)
        SELECT @BatchID, '{spec.entity}', r.RawRowID, r.[{idf}], {qualify(spec.record_key)}, {qualify(spec.record_date)}, r.FailRule, r.Reason, 'Rejected',
               {qualify(spec.amount)}, (SELECT {payload} FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES)
        FROM #r AS r
        WHERE r.FailRule IS NOT NULL;
{unknown_sql}
        DECLARE @in int = (SELECT COUNT(*) FROM #r), @rejected int = (SELECT COUNT(*) FROM #r WHERE FailRule IS NOT NULL);

        INSERT erp_dq.RuleResult (BatchID, RuleCode, RowsChecked, RowsFailed)
        SELECT @BatchID, ru.RuleCode, @in,
{count_expr}
        FROM erp_dq.[Rule] AS ru
        WHERE ru.Entity = '{spec.entity}' AND ru.IsActive = 1;

        WITH s AS (
            SELECT {src_cols}{hash_expr},
                   tLUD AS LastUpdateDate, RawRowID,
                   ROW_NUMBER() OVER (PARTITION BY {order} ORDER BY tLUD DESC, RawRowID DESC) AS rn
            FROM #r WHERE FailRule IS NULL
        )
        MERGE erp_stg.{spec.entity} AS t
        USING (SELECT * FROM s WHERE rn = 1) AS s
        ON {on}
        WHEN MATCHED AND s.LastUpdateDate >= t.LastUpdateDate THEN UPDATE SET
            {sets}, t.LastUpdateDate = s.LastUpdateDate, t.BatchID = @BatchID, t.RawRowID = s.RawRowID
        WHEN NOT MATCHED THEN INSERT ({ins_cols})
            VALUES ({ins_vals});
{spec.after}
        COMMIT;
        SELECT @in AS RowsIn, @in - @rejected AS RowsOut, @rejected AS RowsRejected;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK;
        THROW;
    END CATCH;
END;
GO
"""


def qualify(expr: str) -> str:
    """Prefix #r column names with r. inside the quarantine SELECTs."""
    if expr in ("NULL",):
        return expr
    names = {f for f in BY_ENTITY_FIELDS} | {"tLUD", "tDate", "tDr", "tCr", "tAmount", "tStart", "tPay", "tPeriodEnd", "tEnd"}
    return re.sub(r"(?<![\w.\[])(" + "|".join(sorted(names, key=len, reverse=True)) + r")(?![\w\]])", r"r.\1", expr)


BY_ENTITY_FIELDS = sorted({f for r in BY_ENTITY.values() for f in r.fields})


def all_rules(spec: Spec) -> list[str]:
    code = BY_ENTITY[spec.entity].code
    rules = [f"{code}_MISSING_MANDATORY", f"{code}_TYPE_CAST"] + [r for r, _, _ in spec.validity]
    if spec.dup:
        rules.append(f"{code}_DUPLICATE")
    rules += re.findall(r"FailRule = '(\w+)'", spec.special)
    rules += [r for r, _, _ in spec.unknown] + [r for r, _ in spec.flags]
    return list(dict.fromkeys(rules))


RULE_META = {"MISSING_MANDATORY": ("Completeness", "Reject", 1, "A mandatory field is blank"),
             "TYPE_CAST": ("Validity", "Reject", 2, "A date, amount or code does not convert to its type or length"),
             "DUPLICATE": ("Uniqueness", "Reject", 4, "Exact copy of an earlier row in the batch"),
             "HEADER_REJECTED": ("Validity", "Reject", 5, "Another line of the same journal or invoice was rejected (ERP-DEC-14)"),
             "UNBALANCED": ("Validity", "Reject", 6, "The journal's debits don't equal its credits"),
             "UNKNOWN_TEACHER": ("Referential", "Reject", 7, "SIS_STAFF_ID is not an EDW teacher"),
             "DUPLICATE_TEACHER": ("Uniqueness", "Reject", 7, "SIS_STAFF_ID is held by more than one worker"),
             "MISSING_CROSSWALK": ("Completeness", "Flag", 9, "A Teacher-family worker with no SIS_STAFF_ID received"),
             "LATE_ADJUSTMENT": ("Timeliness", "Flag", 10, "LastUpdateDate more than 3 days after AccountingDate")}


def rules_seed() -> str:
    rows = []
    for s in SPECS:
        validity = {r for r, _, _ in s.validity}
        unknown = {r: why for r, _, why in s.unknown}
        rules = all_rules(s) + (["WKR_MISSING_CROSSWALK"] if s.entity == "Worker" else [])
        for rule in rules:
            suffix = rule.split("_", 1)[1]
            if rule in validity:
                meta = ("Validity", "Reject", 3, "A value outside its code list or range")
            elif rule in unknown:
                meta = ("Referential", "UnknownMember", 8, "A referenced record has not arrived: loaded with key -1")
            else:
                meta = RULE_META[suffix]
            rows.append(f"    ('{rule}', '{s.entity}', '{meta[0]}', '{meta[1]}', {meta[2]}, N'{meta[3].replace(chr(39), chr(39) * 2)}')")
    return """/*
    The data-quality rules (03-etl.md § 5), generated with the staging procs (tools/generate_staging_sql.py).
    Precedence is the order a row is judged in: it is quarantined once, under the first rule it fails.
    Matched on RuleCode, so safe to run more than once.
*/
USE [$(EDW_DB_NAME)];
GO
MERGE erp_dq.[Rule] AS t
USING (VALUES
""" + ",\n".join(rows) + """
) AS s (RuleCode, Entity, RuleType, Severity, Precedence, Description)
ON t.RuleCode = s.RuleCode
WHEN MATCHED THEN UPDATE SET t.Entity = s.Entity, t.RuleType = s.RuleType, t.Severity = s.Severity,
    t.Precedence = s.Precedence, t.Description = s.Description
WHEN NOT MATCHED THEN INSERT (RuleCode, Entity, RuleType, Severity, Precedence, Description)
    VALUES (s.RuleCode, s.Entity, s.RuleType, s.Severity, s.Precedence, s.Description);
GO
"""


def main() -> None:
    header = """/*
    erp_stg: typed, deduplicated, standardized (02-data-model.md § 2). Generated by tools/generate_staging_sql.py
    (ERP-DEC-19). Natural keys as primary keys; dimension-like tables carry RowHash for change detection.
    Safe to run more than once.
*/
USE [$(EDW_DB_NAME)];
GO
"""
    (ROOT / "sql" / "staging" / "01_tables.sql").write_text(header + "\n".join(table_sql(s) for s in SPECS))
    for s in SPECS:
        (ROOT / "sql" / "procedures" / f"erp_stg.usp_Load{s.entity}.sql").write_text(proc_sql(s))
    (ROOT / "sql" / "seed" / "02_rules.sql").write_text(rules_seed())
    print(f"Wrote {len(SPECS)} staging tables and procs, and the rule seed.")


if __name__ == "__main__":
    main()
