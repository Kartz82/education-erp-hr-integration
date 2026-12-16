"""Compare what the pipeline quarantined with the defect manifest, row by row (04-test-plan.md, Phase 3).

    python -m validation.manifest_check [--store datasets/api] [--manifest datasets/defect_manifest.json]

Rows are matched on (Entity, source Id, RuleCode) as a multiset: defects never change a row's source Id
(ERP-DEC-16), and a planted duplicate or corrupted copy shares its original's Id, so each copy counts once.

Expected rows:
- each Reject defect under its rule (RULE below);
- every line of a planted UNBALANCED_JOURNAL under JNL_UNBALANCED;
- the other lines of a journal or invoice that lost a line or its header to a Reject rule, under
  JNL_HEADER_REJECTED / INL_HEADER_REJECTED (ERP-DEC-14), unless a line has a Reject defect of its own;
- each ORPHAN_ID under its UnknownMember rule (any of LoadedAsUnknown, Resolved, Orphan), unless the line
  was already held back with its journal or invoice.
LATE_ARRIVING_FACT and CROSSWALK_MISSING are flags (counted, not quarantined); LATE_ARRIVING_DIM resolves
within a load; SCD2_* are changes; PAYROLL_GL_MISMATCH is a business check (§ 6).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pyodbc

from utilities.resources import RESOURCES

INVALID_RULE = {("costCenters", "CostCenterType"): "CC_INVALID_TYPE", ("accountCombinations", "Fund"): "ACC_INVALID_SEGMENT",
                ("suppliers", "SupplierType"): "SUP_INVALID_TYPE", ("positions", "BudgetedFTE"): "POS_INVALID_FTE",
                ("workers", "HireDate"): "WKR_TYPE_CAST", ("workerExternalIdentifiers", "IdentifierType"): "XID_INVALID_TYPE",
                ("assignments", "FTE"): "ASG_INVALID_FTE", ("assignments", "AssignmentStatus"): "ASG_INVALID_STATUS",
                ("budgetLines", "BudgetAmount"): "BUD_TYPE_CAST", ("journalLines", "EnteredDr"): "JNL_TYPE_CAST",
                ("invoices", "InvoiceAmount"): "INV_NEGATIVE_STANDARD", ("invoiceLines", "LineAmount"): "INL_TYPE_CAST",
                ("payrollResults", "EarningType"): "PAY_INVALID_EARNING_TYPE"}
ORPHAN_RULE = {"budgetLines": "BUD_UNKNOWN_ACCOUNT", "journalLines": "JNL_UNKNOWN_ACCOUNT", "invoices": "INV_UNKNOWN_SUPPLIER",
               "invoiceLines": "INL_UNKNOWN_ACCOUNT", "payrollResults": "PAY_UNKNOWN_WORKER",
               "assignments": "ASG_UNKNOWN_COST_CENTER"}
REJECT = "Rejected"
UNKNOWN = "Unknown"


def rule_for(e: dict) -> str | None:
    code, src = e["defect_code"], e["source"]
    prefix = RESOURCES[src].code
    if code == "MISSING_MANDATORY":
        return f"{prefix}_MISSING_MANDATORY"
    if code == "INVALID_CODE":
        return INVALID_RULE[(src, e["detail"]["field"])]
    if code == "DUPLICATE":
        return f"{prefix}_DUPLICATE"
    if code == "CROSSWALK_UNKNOWN":
        return "XID_UNKNOWN_TEACHER"
    if code == "CROSSWALK_DUPLICATE":
        return "XID_DUPLICATE_TEACHER"
    if code == "ORPHAN_ID":
        return ORPHAN_RULE[src]
    return None


def served(store: Path, name: str, as_of: str = "9999") -> list[dict]:
    """The rows the API serves at as_of: per Id, every row at its latest LastUpdateDate."""
    with (store / f"{name}.csv").open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = [r for r in reader if r["LastUpdateDate"] <= as_of]
    idf = RESOURCES[name].id_field
    latest: dict[str, str] = {}
    for r in rows:
        latest[r[idf]] = max(latest.get(r[idf], ""), r["LastUpdateDate"])
    return [r for r in rows if r["LastUpdateDate"] == latest[r[idf]]]


def expected(manifest: dict, store: Path) -> Counter:
    exp: Counter = Counter()
    own_reject: dict[str, set[str]] = defaultdict(set)   # resource -> Ids with a Reject defect of their own
    jnl_bad, inv_bad, inl_bad_invoice = set(), set(), set()
    orphans = []
    jl = {r["JeLineId"]: r for r in served(store, "journalLines")}
    il = {r["InvoiceLineId"]: r for r in served(store, "invoiceLines")}
    for e in manifest["defects"]:
        src = e["source"]
        rid = e["record_key"].get(RESOURCES[src].id_field)
        if e["defect_code"] == "UNBALANCED_JOURNAL":
            for line in jl.values():
                if line["JeHeaderId"] == e["detail"]["JeHeaderId"]:
                    exp[("JournalLine", line["JeLineId"], "JNL_UNBALANCED", REJECT)] += 1
                    own_reject["journalLines"].add(line["JeLineId"])
            continue
        rule = rule_for(e)
        if rule is None:
            continue
        if e["defect_code"] == "ORPHAN_ID":
            orphans.append((src, rid, rule))
            continue
        exp[(RESOURCES[src].entity, rid, rule, REJECT)] += 1
        if e["defect_code"] != "DUPLICATE":
            own_reject[src].add(rid)
            if src == "journalLines":
                jnl_bad.add(jl[rid]["JeHeaderId"])
            if src == "invoices":
                inv_bad.add(rid)
            if src == "invoiceLines":
                inl_bad_invoice.add(il[rid]["InvoiceId"])
    cascaded: set[tuple[str, str]] = set()
    for line in jl.values():
        if line["JeHeaderId"] in jnl_bad and line["JeLineId"] not in own_reject["journalLines"]:
            exp[("JournalLine", line["JeLineId"], "JNL_HEADER_REJECTED", REJECT)] += 1
            cascaded.add(("journalLines", line["JeLineId"]))
    for line in il.values():
        if (line["InvoiceId"] in inv_bad or line["InvoiceId"] in inl_bad_invoice) \
                and line["InvoiceLineId"] not in own_reject["invoiceLines"]:
            exp[("InvoiceLine", line["InvoiceLineId"], "INL_HEADER_REJECTED", REJECT)] += 1
            cascaded.add(("invoiceLines", line["InvoiceLineId"]))
    for src, rid, rule in orphans:
        if (src, rid) not in cascaded:
            exp[(RESOURCES[src].entity, rid, rule, UNKNOWN)] += 1
    return exp


def found(conn: pyodbc.Connection) -> Counter:
    got: Counter = Counter()
    for entity, sid, rule, disp in conn.cursor().execute(
            "SELECT Entity, SourceId, RuleCode, Disposition FROM erp_dq.Quarantine").fetchall():
        got[(entity, sid, rule, REJECT if disp == "Rejected" else UNKNOWN)] += 1
    return got


def flags(manifest: dict) -> dict[str, int]:
    s = manifest["summary"]
    return {"WKR_MISSING_CROSSWALK": s.get("CROSSWALK_MISSING", 0), "JNL_LATE_ADJUSTMENT": s.get("LATE_ARRIVING_FACT", 0)}


def compare(conn: pyodbc.Connection, manifest_path: Path, store: Path) -> dict:
    manifest = json.loads(manifest_path.read_text())
    exp, got = expected(manifest, store), found(conn)
    return {"missing": exp - got, "extra": got - exp, "expected": sum(exp.values()), "found": sum(got.values())}


def main() -> int:
    from utilities.config import REPO_ROOT, load_settings
    from utilities.db import connect
    p = argparse.ArgumentParser(description="Compare erp_dq.Quarantine with the defect manifest.")
    p.add_argument("--store", type=Path, default=REPO_ROOT / "datasets" / "api")
    p.add_argument("--manifest", type=Path, default=REPO_ROOT / "datasets" / "defect_manifest.json")
    args = p.parse_args()
    with connect(load_settings()) as conn:
        r = compare(conn, args.manifest, args.store)
    print(f"Defect manifest: {r['expected']} quarantine rows expected, {r['found']} found, "
          f"{sum(r['missing'].values())} missing, {sum(r['extra'].values())} extra")
    for k, n in list(r["missing"].items())[:10]:
        print("  missing", k, n)
    for k, n in list(r["extra"].items())[:10]:
        print("  extra  ", k, n)
    return 0 if not r["missing"] and not r["extra"] else 1


if __name__ == "__main__":
    sys.exit(main())
