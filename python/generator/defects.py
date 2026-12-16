"""Plant the defects of 01-sources.md § 4 and describe each one in the manifest.

Rules (ERP-DEC-17, ERP-DEC-18):
- At most one defect per row, and defects never change a row's source Id or LastUpdateDate.
- Dimension-like resources get an extra corrupted copy right after the real row (EDW DEC-25); fact-like
  resources are changed in place.
- Line defects go only into Payables and Manual journals: Payroll journals come from the payroll interface,
  and only PAYROLL_GL_MISMATCH touches them. Payroll-result defects never change Amount, PaymentDate or
  CodeCombinationId, so the payroll-to-GL tie-out can attribute every quarantined amount.
"""
from __future__ import annotations

import random
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from utilities.resources import RESOURCES

COPY = {"costCenters", "accountCombinations", "suppliers", "positions", "workers", "workerExternalIdentifiers",
        "assignments"}
MISSING_FIELDS = {
    "costCenters": ["CostCenterName", "CostCenterType"], "accountCombinations": ["Fund", "Object"],
    "suppliers": ["SupplierName"], "positions": ["JobFamily", "JobTitle"], "workers": ["LastName", "HireDate"],
    "workerExternalIdentifiers": ["IdentifierValue"], "assignments": ["PositionCode", "FTE"],
    "budgetLines": ["BudgetAmount", "PeriodName"], "journalLines": ["CodeCombinationId", "AccountingDate"],
    "invoices": ["InvoiceDate", "SupplierNumber"], "invoiceLines": ["CodeCombinationId", "LineAmount"],
    "payrollResults": ["PersonNumber", "EarningType"],
}
INVALID = {  # resource: [(field, value or callable)]
    "costCenters": [("CostCenterType", "Region")], "accountCombinations": [("Fund", "999")],
    "suppliers": [("SupplierType", "Other")], "positions": [("BudgetedFTE", "1.50")],
    "workers": [("HireDate", "2025-13-40")], "workerExternalIdentifiers": [("IdentifierType", "BADGE")],
    "assignments": [("FTE", "1.40"), ("AssignmentStatus", "X")], "budgetLines": [("BudgetAmount", "TBD")],
    "journalLines": [("EnteredDr", "n/a")], "invoices": [("InvoiceAmount", "negative")],
    "invoiceLines": [("LineAmount", "abc")], "payrollResults": [("EarningType", "Bonus99")],
}
ORPHAN = {"budgetLines": "CodeCombinationId", "journalLines": "CodeCombinationId", "invoices": "SupplierNumber",
          "invoiceLines": "CodeCombinationId", "payrollResults": "PersonNumber", "assignments": "CostCenterCode"}
DUPLICATE = ["journalLines", "invoiceLines", "payrollResults"]


class Planter:
    def __init__(self, world, cfg: dict):
        self.w, self.cfg = world, cfg
        self.rng = random.Random(cfg["seed"] + 1)
        self.s = world.stores
        self.entries: list[dict] = []
        self.used: set[tuple[str, str]] = set()        # (resource, Id) already carrying a defect
        self.dirty_journals: set[str] = set()
        self.dirty_pairs: set[tuple[str, str]] = set()  # (PaymentDate, cost center) with a payroll defect
        self.late_journals: set[str] = set()
        self.unbalanced: set[str] = set()
        self.copies: list[tuple[str, dict, dict]] = []  # (resource, original, copy): inserted after the original

    # ------------------------------------------------------------------ helpers

    def latest(self, resource: str) -> list[dict]:
        """The version of each record served at the end of the year (its last version)."""
        best: dict[str, dict] = {}
        idf = RESOURCES[resource].id_field
        for r in self.s[resource]:
            if r[idf] not in best or r["LastUpdateDate"] >= best[r[idf]]["LastUpdateDate"]:
                best[r[idf]] = r
        return [best[k] for k in sorted(best)]

    def single_version(self, resource: str) -> list[dict]:
        idf = RESOURCES[resource].id_field
        count = defaultdict(int)
        for r in self.s[resource]:
            count[r[idf]] += 1
        return [r for r in self.latest(resource) if count[r[idf]] == 1]

    def candidates(self, resource: str) -> list[dict]:
        idf = RESOURCES[resource].id_field
        rows = self.single_version(resource) if resource in ("assignments", "budgetLines") else self.latest(resource)
        rows = [r for r in rows if (resource, r[idf]) not in self.used]
        if resource == "journalLines":
            rows = [r for r in rows if r["JournalSource"] != "Payroll" and r["JeHeaderId"] not in self.unbalanced
                    and r["JeHeaderId"] not in self.late_journals]
        if resource in ("invoices", "invoiceLines"):
            late = self.late_invoice_ids
            rows = [r for r in rows if r["InvoiceId"] not in late]
        if resource == "workerExternalIdentifiers":
            rows = [r for r in rows if r["PersonNumber"] not in self.crosswalk_people]
        if resource == "assignments":
            rows = [r for r in rows if r["PersonNumber"] not in set(self.w.meta["changed_workers"])]
        return rows

    def count(self, rate: float, n: int) -> int:
        return min(n, max(1, round(rate * n)))

    def note(self, code: str, resource: str, row: dict, original: dict, fld: str | None, value, **extra) -> None:
        idf = RESOURCES[resource].id_field
        key = {idf: original[idf]}
        entry = {"defect_code": code, "source": resource, "record_key": key,
                 "file_or_endpoint": RESOURCES[resource].path, "_row": row,
                 "detail": ({"field": fld, "value": value} if fld else {}) | extra}
        self.entries.append(entry)
        self.used.add((resource, original[idf]))
        if resource == "journalLines":
            self.dirty_journals.add(original["JeHeaderId"])
        if resource == "payrollResults":
            self.dirty_pairs.add((original["PaymentDate"], self.w.meta["combo_cc"][original["CodeCombinationId"]]))

    def apply(self, code: str, resource: str, row: dict, fld: str, value) -> None:
        if resource in COPY and code != "ORPHAN_ID":
            copy = dict(row)
            copy[fld] = value
            self.copies.append((resource, row, copy))
            self.note(code, resource, copy, row, fld, value)
        else:
            original = dict(row)
            row[fld] = value
            self.note(code, resource, row, original, fld, value)

    # ------------------------------------------------------------------ defect kinds

    def unbalanced_journals(self) -> None:
        journals = defaultdict(list)
        for r in self.s["journalLines"]:
            if r["JournalSource"] != "Payroll":
                journals[r["JeHeaderId"]].append(r)
        for header in self.rng.sample(sorted(journals), self.cfg["defects"]["UNBALANCED_JOURNAL"]):
            line = journals[header][0]
            fld = "EnteredDr" if line["EnteredDr"] else "EnteredCr"
            original = dict(line)
            line[fld] = f"{Decimal(line[fld]) + Decimal('100.00'):.2f}"
            self.note("UNBALANCED_JOURNAL", "journalLines", line, original, fld, line[fld], JeHeaderId=header)
            self.unbalanced.add(header)

    def late_facts(self) -> None:
        total = len(self.s["journalLines"])
        target = round(self.cfg["defects"]["LATE_ARRIVING_FACT"] * total)
        manual = defaultdict(list)
        for r in self.s["journalLines"]:
            if r["JournalSource"] == "Manual" and r["JeHeaderId"] not in self.unbalanced \
                    and r["AccountingDate"] <= "2026-05-31":
                manual[r["JeHeaderId"]].append(r)
        planted = 0
        for header in self.rng.sample(sorted(manual), len(manual)):
            if planted >= target:
                break
            days = self.rng.randint(5, 30)
            for line in manual[header]:
                original = dict(line)
                d = date.fromisoformat(line["AccountingDate"]) + timedelta(days=days)
                line["LastUpdateDate"] = datetime(d.year, d.month, d.day, 10).isoformat(timespec="milliseconds")
                self.note("LATE_ARRIVING_FACT", "journalLines", line, original, "LastUpdateDate",
                          line["LastUpdateDate"], days_late=days)
                planted += 1
            self.late_journals.add(header)
        # late rows stay eligible for nothing else
        for line in self.s["journalLines"]:
            if line["JeHeaderId"] in self.late_journals:
                self.used.add(("journalLines", line["JeLineId"]))

    def crosswalk(self) -> None:
        d = self.cfg["defects"]
        changed = set(self.w.meta["changed_workers"])
        xids = [r for r in self.s["workerExternalIdentifiers"] if r["PersonNumber"] not in changed]
        picks = self.rng.sample(xids, d["CROSSWALK_MISSING"] + d["CROSSWALK_UNKNOWN"] + 2 * d["CROSSWALK_DUPLICATE"])
        self.crosswalk_people = {r["PersonNumber"] for r in picks}
        i = 0
        for r in picks[i:i + d["CROSSWALK_MISSING"]]:
            self.s["workerExternalIdentifiers"].remove(r)
            self.entries.append({"defect_code": "CROSSWALK_MISSING", "source": "workerExternalIdentifiers",
                                 "record_key": {"PersonNumber": r["PersonNumber"]}, "file_or_endpoint":
                                 RESOURCES["workerExternalIdentifiers"].path, "_row": None,
                                 "detail": {"removed_value": r["IdentifierValue"]}})
        i += d["CROSSWALK_MISSING"]
        # Crosswalk defects are the record itself, so they change it in place (no copy).
        for n, r in enumerate(picks[i:i + d["CROSSWALK_UNKNOWN"]]):
            original = dict(r)
            r["IdentifierValue"] = f"T9{n + 1:03d}"
            self.note("CROSSWALK_UNKNOWN", "workerExternalIdentifiers", r, original, "IdentifierValue",
                      r["IdentifierValue"])
        i += d["CROSSWALK_UNKNOWN"]
        pairs = picks[i:i + 2 * d["CROSSWALK_DUPLICATE"]]
        for a, b in zip(pairs[0::2], pairs[1::2]):
            original = dict(b)
            b["IdentifierValue"] = a["IdentifierValue"]
            self.note("CROSSWALK_DUPLICATE", "workerExternalIdentifiers", b, original, "IdentifierValue",
                      a["IdentifierValue"], shared_with=a["PersonNumber"])
            self.note("CROSSWALK_DUPLICATE", "workerExternalIdentifiers", a, dict(a), "IdentifierValue",
                      a["IdentifierValue"], shared_with=b["PersonNumber"])

    def row_defects(self) -> None:
        rates = self.cfg["defects"]
        for resource in RESOURCES:
            for fld in MISSING_FIELDS[resource]:
                pool = self.candidates(resource)
                n = self.count(rates["MISSING_MANDATORY"] / len(MISSING_FIELDS[resource]), len(pool))
                for r in self.rng.sample(pool, n):
                    self.apply("MISSING_MANDATORY", resource, r, fld, "")
            for fld, value in INVALID[resource]:
                pool = self.candidates(resource)
                if resource == "journalLines":
                    pool = [r for r in pool if r["EnteredDr"]]
                if resource == "invoices":
                    pool = [r for r in pool if r["InvoiceType"] == "Standard"]
                n = self.count(rates["INVALID_CODE"] / len(INVALID[resource]), len(pool))
                for r in self.rng.sample(pool, n):
                    v = f"-{r['InvoiceAmount']}" if value == "negative" else value
                    self.apply("INVALID_CODE", resource, r, fld, v)
            if resource in ORPHAN:
                pool = self.candidates(resource)
                fld = ORPHAN[resource]
                for k, r in enumerate(self.rng.sample(pool, self.count(rates["ORPHAN_ID"], len(pool)))):
                    value = {"CodeCombinationId": f"39{k + 1:04d}", "SupplierNumber": f"SUP9{k + 1:03d}",
                             "PersonNumber": f"E9{k + 1:04d}", "CostCenterCode": f"CC-X{k + 1:02d}"}[fld]
                    self.apply("ORPHAN_ID", resource, r, fld, value)
            if resource in DUPLICATE:
                pool = self.candidates(resource)
                for r in self.rng.sample(pool, self.count(rates["DUPLICATE"], len(pool))):
                    copy = dict(r)
                    self.copies.append((resource, r, copy))
                    self.note("DUPLICATE", resource, copy, r, None, None)

    def payroll_mismatch(self) -> None:
        meta = self.w.meta
        lines = defaultdict(list)
        for r in self.s["journalLines"]:
            if r["JournalSource"] == "Payroll":
                lines[r["JeHeaderId"]].append(r)
        pairs = []
        for pay, header in sorted(meta["payroll_journal"].items()):
            for r in lines[header]:
                cc = meta["combo_cc"][r["CodeCombinationId"]]
                if r["EnteredDr"] and meta["combo_type"][r["CodeCombinationId"]] == "Expense" \
                        and (pay, cc) not in self.dirty_pairs:
                    pairs.append((pay, cc, header, r))
        seen = set()
        pairs = [p for p in pairs if not ((p[0], p[1]) in seen or seen.add((p[0], p[1])))]
        for pay, cc, header, debit in self.rng.sample(pairs, self.cfg["defects"]["PAYROLL_GL_MISMATCH"]):
            delta = Decimal(self.rng.choice(["250.00", "1200.00", "87.50"]))
            fund_credit = next(r for r in lines[header] if r["EnteredCr"] and
                               meta["combo_type"][r["CodeCombinationId"]] == "Liability" and
                               self.fund_of[r["CodeCombinationId"]] == self.fund_of[debit["CodeCombinationId"]])
            original = dict(debit)
            debit["EnteredDr"] = f"{Decimal(debit['EnteredDr']) + delta:.2f}"
            fund_credit["EnteredCr"] = f"{Decimal(fund_credit['EnteredCr']) + delta:.2f}"
            self.note("PAYROLL_GL_MISMATCH", "journalLines", debit, original, "EnteredDr", debit["EnteredDr"],
                      PaymentDate=pay, CostCenterCode=cc, difference=f"{delta:.2f}",
                      JeHeaderId=header, credit_JeLineId=fund_credit["JeLineId"])

    def late_dims(self) -> None:
        for r in self.s["suppliers"]:
            if r["SupplierNumber"] in self.w.meta["late_suppliers"]:
                self.entries.append({"defect_code": "LATE_ARRIVING_DIM", "source": "suppliers",
                                     "record_key": {"SupplierId": r["SupplierId"]}, "file_or_endpoint":
                                     RESOURCES["suppliers"].path, "_row": r,
                                     "detail": {"SupplierNumber": r["SupplierNumber"],
                                                "arrives": r["LastUpdateDate"]}})

    # ------------------------------------------------------------------ all

    def plant(self) -> list[dict]:
        self.fund_of = {r["CodeCombinationId"]: r["Fund"] for r in self.s["accountCombinations"]}
        self.late_invoice_ids = {i["InvoiceId"] for i in self.s["invoices"]
                                 if i["SupplierNumber"] in self.w.meta["late_suppliers"]}
        self.crosswalk_people: set[str] = set()
        self.unbalanced_journals()
        self.late_facts()
        self.crosswalk()
        self.row_defects()
        self.payroll_mismatch()
        self.late_dims()
        for resource, original, copy in self.copies:
            rows = self.s[resource]
            pos = next(i for i, r in enumerate(rows) if r is original)
            rows.insert(pos + 1, copy)
        return self.entries
