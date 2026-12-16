"""Build the clean ERP + HR world (01-sources.md § 1–3). Defects are planted afterwards (defects.py).

Every row is a dict of text values (blank = ""). Versions of one record share its source Id and differ in
LastUpdateDate; the mock API serves, per Id, the latest version on or before its as_of (ERP-DEC-16).
All randomness comes from one seeded generator, consumed in a fixed order, so output is byte-identical.
"""
from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from faker import Faker

from generator.edw_files import EdwWorld

END_OF_TIME = "4712-12-31"   # Oracle's open end date for date-effective rows
JOB = {"Teacher": ("TCH", "Teacher"), "Principal": ("PRN", "Principal"),
       "Assistant Principal": ("APR", "Assistant Principal"), "School Support": ("SSP", "Instructional Aide"),
       "District Administration": ("DAD", "District Administrator"),
       "District Operations": ("DOP", "Operations Specialist")}
COACH_TITLE = "Instructional Coach"
SUPPLIER_TYPES = ["Goods", "Services", "Utilities", "Contractor"]


def ts(d: date, hour: int, minute: int = 0, second: int = 0) -> str:
    return datetime.combine(d, time(hour, minute, second)).isoformat(timespec="milliseconds")


def money(x: float | Decimal) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def period_name(d: date) -> str:
    return d.strftime("%b-%y")


def month_end(d: date) -> date:
    nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return nxt - timedelta(days=1)


@dataclass
class Segment:
    start: date
    position: str
    cc: str
    family: str
    fte: Decimal
    status: str
    salary: int
    lud: str
    end_lud: str | None = None      # when this segment was end-dated (its second version)


@dataclass
class Worker:
    number: str
    first: str
    last: str
    hire: date
    teacher_id: str | None
    segments: list[Segment] = field(default_factory=list)
    termination: date | None = None
    hire_lud: str = ""

    def at(self, d: date) -> Segment | None:
        current = None
        for s in self.segments:
            if s.start <= d:
                current = s
        return current


@dataclass
class World:
    stores: dict[str, list[dict]]
    scd2_changes: list[dict]
    pay_dates: list[date]
    meta: dict


class Builder:
    def __init__(self, cfg: dict, edw: EdwWorld):
        self.cfg, self.edw = cfg, edw
        self.rng = random.Random(cfg["seed"])
        self.fake = Faker("en_US")
        self.fake.seed_instance(cfg["seed"])
        fy = cfg["fiscal_year"]
        self.fy_first, self.fy_last = fy["first_day"], fy["last_day"]
        self.initial_lud = ts(self.fy_first, 6)
        self.stores: dict[str, list[dict]] = defaultdict(list)
        self.ids = defaultdict(int)
        self.scd2: list[dict] = []

    def next_id(self, kind: str, start: int) -> str:
        self.ids[kind] += 1
        return str(start + self.ids[kind])

    # ------------------------------------------------------------------ finance master data

    def cost_centers(self) -> None:
        self.cc_type, self.cc_school = {}, {}
        rows = []
        for s in self.edw.schools:
            code = f"CC-{s.school_id}"
            self.cc_type[code], self.cc_school[code] = "School", s.school_id
            rows.append((code, s.name, "School", s.school_id))
        for code, (name, _, _) in sorted(self.cfg["cost_centers"]["district"].items()):
            self.cc_type[code] = "District"
            rows.append((code, name, "District", ""))
        for code, name, kind, school in rows:
            self.stores["costCenters"].append({
                "CostCenterId": self.next_id("cc", 1000), "CostCenterCode": code, "CostCenterName": name,
                "CostCenterType": kind, "SchoolID": school, "EnabledFlag": "Y", "LastUpdateDate": ts(self.fy_first, 5)})

    @staticmethod
    def fund_for(cc: str) -> str:
        return {"CC-SPS": "200", "CC-FSV": "300"}.get(cc, "100")

    @staticmethod
    def labor_function(family: str, cc: str) -> str:
        if family == "Teacher":
            return "1000"
        if family in ("Principal", "Assistant Principal"):
            return "2400"
        if family == "School Support":
            return "2100"
        return {"CC-ADM": "2300", "CC-TEC": "2500", "CC-SPS": "2100", "CC-TRN": "2700",
                "CC-FAC": "2600", "CC-FSV": "3100"}[cc]

    def accounts(self) -> None:
        combos: set[tuple[str, str, str, str]] = set()
        school_families = ["Teacher", "Principal", "Assistant Principal", "School Support"]
        district = self.cfg["cost_centers"]["district"]
        for cc, kind in self.cc_type.items():
            families = school_families if kind == "School" else [district[cc][1]]
            for fam in families:
                for obj in ("100", "200"):
                    combos.add((self.fund_for(cc), self.labor_function(fam, cc), obj, cc))
        level = {f"CC-{s.school_id}": s.level for s in self.edw.schools}
        self.purchase: dict[str, list[tuple]] = defaultdict(list)
        school_buy = [("100", "1000", "600"), ("100", "1000", "700"), ("100", "2600", "400"),
                      ("100", "2600", "500"), ("100", "2200", "300")]
        district_buy = {"CC-ADM": [("100", "2300", o) for o in ("300", "500", "600")],
                        "CC-TRN": [("100", "2700", o) for o in ("400", "600", "700")],
                        "CC-FAC": [("100", "2600", o) for o in ("400", "500", "600", "700")],
                        "CC-TEC": [("100", "2500", o) for o in ("300", "600", "700")],
                        "CC-FSV": [("300", "3100", o) for o in ("500", "600")],
                        "CC-SPS": [("200", "2100", o) for o in ("300", "600")]}
        for cc, kind in self.cc_type.items():
            buys = list(school_buy) if kind == "School" else district_buy[cc]
            if kind == "School" and level[cc] == "Elementary":
                buys.append(("200", "1000", "600"))  # Title I supplies
            for f, fn, o in buys:
                combos.add((f, fn, o, cc))
                self.purchase[cc].append((f, fn, o, cc))
        for f in ("100", "200", "300"):
            for o in ("B101", "B421", "B461"):
                combos.add((f, "0000", o, "CC-ADM"))
        self.combo_id: dict[tuple, str] = {}
        self.combo_type: dict[str, str] = {}
        for c in sorted(combos):
            cid = self.next_id("acc", 300000)
            self.combo_id[c] = cid
            kind = {"B101": "Asset", "B421": "Liability", "B461": "Liability"}.get(c[2], "Expense")
            self.combo_type[cid] = kind
            self.stores["accountCombinations"].append({
                "CodeCombinationId": cid, "Fund": c[0], "Function": c[1], "Object": c[2], "CostCenterCode": c[3],
                "AccountType": kind, "EnabledFlag": "Y", "LastUpdateDate": ts(self.fy_first, 5)})
        for cc in self.purchase:
            self.purchase[cc].sort()

    def labor_combo(self, family: str, cc: str, obj: str) -> str:
        return self.combo_id[(self.fund_for(cc), self.labor_function(family, cc), obj, cc)]

    def balance_combo(self, fund: str, obj: str) -> str:
        return self.combo_id[(fund, "0000", obj, "CC-ADM")]

    # ------------------------------------------------------------------ HR

    def salary(self, family: str) -> int:
        lo, hi = self.cfg["staffing"]["salary_ranges"][family]
        return int(round(self.rng.randint(lo, hi), -2))

    def hire_date(self) -> date:
        start, span = date(2005, 8, 1), (date(2025, 6, 15) - date(2005, 8, 1)).days
        return start + timedelta(days=self.rng.randrange(span))

    def new_worker(self, first: str, last: str, family: str, cc: str, teacher_id: str | None = None,
                   hire: date | None = None) -> Worker:
        number = f"E{10000 + len(self.workers) + 1}"
        hire = hire or self.hire_date()
        start = max(hire, self.fy_first)
        w = Worker(number, first, last, hire, teacher_id)
        w.hire_lud = self.initial_lud if hire <= self.fy_first else ts(hire, 8)
        pos = self.new_position(family, cc, JOB[family][1], w.hire_lud)
        w.segments.append(Segment(start, pos, cc, family, Decimal("1.00"), "Active", self.salary(family), w.hire_lud))
        self.workers.append(w)
        return w

    def new_position(self, family: str, cc: str, title: str, lud: str) -> str:
        code = f"POS{50000 + len(self.positions) + 1}"
        self.positions.append({"PositionId": self.next_id("pos", 40000), "PositionCode": code,
                               "JobCode": JOB[family][0], "JobTitle": title, "JobFamily": family,
                               "CostCenterCode": cc, "BudgetedFTE": "1.00", "LastUpdateDate": lud})
        return code

    def change_date(self) -> date:
        lo, hi = self.cfg["staffing"]["change_window"]
        while True:
            d = lo + timedelta(days=self.rng.randrange((hi - lo).days + 1))
            if d.weekday() < 5:
                return d

    def change(self, w: Worker, d: date, code: str, **new) -> None:
        cur = w.segments[-1]
        seg = Segment(d, new.get("position", cur.position), new.get("cc", cur.cc), new.get("family", cur.family),
                      new.get("fte", cur.fte), new.get("status", cur.status), cur.salary, ts(d, 9))
        cur.end_lud = ts(d, 9)
        for attr, col in (("position", "PositionCode"), ("cc", "CostCenterCode"), ("fte", "FTE"),
                          ("status", "AssignmentStatus")):
            if getattr(seg, attr) != getattr(cur, attr):
                old, newv = getattr(cur, attr), getattr(seg, attr)
                self.scd2.append({"entity": "assignment", "id": "A" + w.number[1:], "attribute": col,
                                  "old": str(old), "new": str(newv), "effective_date": d.isoformat(), "change": code})
        w.segments.append(seg)

    def staff(self) -> None:
        self.workers: list[Worker] = []
        self.positions: list[dict] = []
        for t in self.edw.teachers:
            self.new_worker(t.first, t.last, "Teacher", f"CC-{t.school_id}", teacher_id=t.teacher_id)
        principals = {}
        for s in self.edw.schools:
            first, _, last = s.principal.partition(" ")
            principals[s.school_id] = self.new_worker(first, last or first, "Principal", f"CC-{s.school_id}")
        st = self.cfg["staffing"]
        for s in self.edw.schools:
            if s.level in st["assistant_principal_levels"]:
                self.new_worker(self.fake.first_name(), self.fake.last_name(), "Assistant Principal", f"CC-{s.school_id}")
        for s in self.edw.schools:
            for _ in range(st["school_support_per_school"]):
                self.new_worker(self.fake.first_name(), self.fake.last_name(), "School Support", f"CC-{s.school_id}")
        for cc, (_, family, n) in sorted(self.cfg["cost_centers"]["district"].items()):
            for _ in range(n):
                self.new_worker(self.fake.first_name(), self.fake.last_name(), family, cc)
        fixed = set()
        # Principal changes follow EDW's school files: the old principal moves to the district office.
        for school_id, d, _, new_name in self.edw.principal_changes:
            old = principals[school_id]
            pos = self.new_position("District Administration", "CC-ADM", JOB["District Administration"][1], ts(d, 8))
            self.change(old, d, "EDW_NEW_PRINCIPAL", position=pos, cc="CC-ADM", family="District Administration")
            first, _, last = new_name.partition(" ")
            new = self.new_worker(first, last or first, "Principal", f"CC-{school_id}", hire=d)
            fixed.update({old.number, new.number})
        # Planted mid-year changes (SCD2_*), one per worker at most.
        eligible = [w for w in self.workers if w.number not in fixed and w.segments[0].start == self.fy_first]
        school_fam = ("Teacher", "School Support")
        schools = [f"CC-{s.school_id}" for s in self.edw.schools]
        taken: set[str] = set()
        for code, rate in sorted(st["scd2_rates"].items()):
            pool = [w for w in eligible if w.number not in taken
                    and (code != "SCD2_TRANSFER" or w.segments[-1].family in school_fam)
                    and (code != "SCD2_JOB_CHANGE" or w.segments[-1].family == "Teacher")]
            for w in self.rng.sample(pool, max(1, round(rate * len(eligible)))):
                taken.add(w.number)
                d, cur = self.change_date(), w.segments[-1]
                if code == "SCD2_JOB_CHANGE":  # a teacher becomes an instructional coach and keeps the SIS ID
                    pos = self.new_position("School Support", cur.cc, COACH_TITLE, ts(d, 8))
                    self.change(w, d, code, position=pos, family="School Support")
                elif code == "SCD2_TRANSFER":
                    cc = self.rng.choice([c for c in schools if c != cur.cc])
                    self.change(w, d, code, position=self.new_position(cur.family, cc, JOB[cur.family][1], ts(d, 8)), cc=cc)
                elif code == "SCD2_FTE_CHANGE":
                    self.change(w, d, code, fte=self.rng.choice([Decimal("0.50"), Decimal("0.80")]))
                else:
                    self.change(w, d, code, status="Terminated")
                    w.termination = d
        self.changed = taken
        self._hr_rows()

    def _hr_rows(self) -> None:
        self.stores["positions"] = sorted(self.positions, key=lambda r: (r["LastUpdateDate"], r["PositionId"]))
        for w in self.workers:
            base = {"PersonId": self.next_id("person", 60000), "PersonNumber": w.number, "FirstName": w.first,
                    "LastName": w.last, "HireDate": w.hire.isoformat(), "TerminationDate": "",
                    "LastUpdateDate": w.hire_lud}
            self.stores["workers"].append(base)
            if w.termination:
                self.stores["workers"].append({**base, "TerminationDate": w.termination.isoformat(),
                                               "LastUpdateDate": ts(w.termination, 17)})
            if w.teacher_id:
                self.stores["workerExternalIdentifiers"].append({
                    "ExternalIdentifierId": self.next_id("xid", 70000), "PersonNumber": w.number,
                    "IdentifierType": "SIS_STAFF_ID", "IdentifierValue": w.teacher_id,
                    "LastUpdateDate": ts(self.fy_first, 6, 30)})
            for i, s in enumerate(w.segments):
                end = (w.segments[i + 1].start - timedelta(days=1)).isoformat() if i + 1 < len(w.segments) else END_OF_TIME
                row = {"AssignmentRecordId": self.next_id("asg", 80000), "AssignmentNumber": "A" + w.number[1:],
                       "PersonNumber": w.number, "PositionCode": s.position, "CostCenterCode": s.cc,
                       "FTE": str(s.fte), "AssignmentStatus": s.status, "SalaryAmount": f"{s.salary}.00",
                       "EffectiveStartDate": s.start.isoformat(), "EffectiveEndDate": END_OF_TIME,
                       "LastUpdateDate": s.lud}
                self.stores["assignments"].append(row)
                if s.end_lud:  # the second version of this row, end-dated when the next one started
                    self.stores["assignments"].append({**row, "EffectiveEndDate": end, "LastUpdateDate": s.end_lud})

    # ------------------------------------------------------------------ money

    def pay_calendar(self) -> list[tuple[date, date]]:
        fy = self.cfg["fiscal_year"]
        out = []
        for k in range(fy["pay_periods"]):
            end = fy["first_pay_period_end"] + timedelta(days=14 * k)
            pay = end + timedelta(days=fy["pay_lag_days"])
            if pay > self.fy_last:
                raise ValueError(f"Pay date {pay} falls after the fiscal year.")
            out.append((end, pay))
        return out

    def journal(self, source: str, acct_date: date, lud: str, lines: list[tuple[str, Decimal, Decimal, str]]) -> str:
        header = f"J{100000 + self.ids['jnl_header'] + 1}"
        self.ids["jnl_header"] += 1
        for combo, dr, cr, desc in lines:
            self.stores["journalLines"].append({
                "JeLineId": self.next_id("jnl", 1000000), "JeHeaderId": header, "JournalSource": source,
                "AccountingDate": acct_date.isoformat(), "PeriodName": period_name(acct_date),
                "CodeCombinationId": combo, "EnteredDr": f"{dr:.2f}" if dr else "", "EnteredCr": f"{cr:.2f}" if cr else "",
                "LineDescription": desc, "LastUpdateDate": lud})
        return header

    def payroll(self) -> None:
        st = self.cfg["staffing"]
        self.pay = self.pay_calendar()
        for end, pay in self.pay:
            lud = ts(pay, 18)
            by_combo: dict[str, Decimal] = defaultdict(Decimal)
            for w in self.workers:
                seg = w.at(end)
                if seg is None or seg.status != "Active" or w.hire > end:
                    continue
                regular = money(Decimal(seg.salary) * seg.fte / 26)
                earnings = [("Regular", regular, "100"), ("Benefits", money(regular * Decimal(str(st["benefits_rate"]))), "200")]
                if seg.family == "Teacher" and self.rng.random() < st["stipend_share"]:
                    earnings.append(("Stipend", money(self.rng.randint(*st["stipend_range"])), "100"))
                if seg.family == "District Operations" and self.rng.random() < st["overtime_share"]:
                    earnings.append(("Overtime", money(self.rng.randint(*st["overtime_range"])), "100"))
                for kind, amount, obj in earnings:
                    combo = self.labor_combo(seg.family, seg.cc, obj)
                    by_combo[combo] += amount
                    self.stores["payrollResults"].append({
                        "ResultId": self.next_id("pay", 3000000), "PersonNumber": w.number,
                        "AssignmentNumber": "A" + w.number[1:], "PayPeriodEndDate": end.isoformat(),
                        "PaymentDate": pay.isoformat(), "EarningType": kind, "Amount": f"{amount:.2f}",
                        "CodeCombinationId": combo, "LastUpdateDate": lud})
            lines, by_fund = [], defaultdict(Decimal)
            for combo in sorted(by_combo):
                lines.append((combo, by_combo[combo], Decimal(0), f"Payroll {pay.isoformat()}"))
                by_fund[self.combo_fund[combo]] += by_combo[combo]
            for fund in sorted(by_fund):
                lines.append((self.balance_combo(fund, "B461"), Decimal(0), by_fund[fund], f"Payroll {pay.isoformat()} accrual"))
            self.payroll_journal[pay] = self.journal("Payroll", pay, ts(pay, 20), lines)

    def suppliers(self) -> None:
        self.supplier_numbers = []
        for i in range(self.cfg["payables"]["suppliers"]):
            number = f"SUP{i + 1:04d}"
            self.supplier_numbers.append(number)
            self.stores["suppliers"].append({
                "SupplierId": self.next_id("sup", 40000 + 100000), "SupplierNumber": number,
                "SupplierName": self.fake.company(), "SupplierType": self.rng.choice(SUPPLIER_TYPES),
                "EnabledFlag": "Y", "LastUpdateDate": ts(self.fy_first, 7)})

    def payables(self) -> None:
        p = self.cfg["payables"]
        span = (self.fy_last - timedelta(days=3) - self.fy_first).days
        ccs = sorted(self.purchase)
        for i in range(p["invoices"]):
            inv_date = self.fy_first + timedelta(days=self.rng.randrange(span + 1))
            supplier = self.rng.choice(self.supplier_numbers)
            credit = self.rng.random() < p["credit_memo_share"]
            cc = self.rng.choice(ccs)
            n = self.rng.randint(*p["lines_per_invoice"])
            lud = ts(min(inv_date + timedelta(days=self.rng.randint(0, 3)), self.fy_last), 11)
            inv_id = self.next_id("inv", 200000)
            lines, total = [], Decimal(0)
            for ln in range(1, n + 1):
                combo = self.combo_id[self.rng.choice(self.purchase[cc])]
                amount = money(self.rng.uniform(*p["line_amount"])) * (-1 if credit else 1)
                total += amount
                lines.append((combo, amount))
                self.stores["invoiceLines"].append({
                    "InvoiceLineId": self.next_id("inl", 2100000), "InvoiceId": inv_id, "LineNumber": str(ln),
                    "CodeCombinationId": combo, "LineAmount": f"{amount:.2f}", "LastUpdateDate": lud})
            self.stores["invoices"].append({
                "InvoiceId": inv_id, "InvoiceNumber": f"INV-{i + 1:06d}", "SupplierNumber": supplier,
                "InvoiceDate": inv_date.isoformat(), "InvoiceAmount": f"{total:.2f}",
                "InvoiceType": "Credit memo" if credit else "Standard", "LastUpdateDate": lud})
            jl, ap = [], defaultdict(Decimal)
            for combo, amount in lines:
                jl.append((combo, amount if amount > 0 else Decimal(0), -amount if amount < 0 else Decimal(0),
                           f"INV-{i + 1:06d}"))
                ap[self.combo_fund[combo]] += amount
            for fund in sorted(ap):
                amt = ap[fund]
                jl.append((self.balance_combo(fund, "B421"), -amt if amt < 0 else Decimal(0), amt if amt > 0 else Decimal(0),
                           f"INV-{i + 1:06d} payable"))
            self.journal("Payables", inv_date, lud, jl)
        # LATE_ARRIVING_DIM: these suppliers' records arrive 10 days after their first invoice.
        first_lud: dict[str, str] = {}
        for inv in self.stores["invoices"]:
            s = inv["SupplierNumber"]
            first_lud[s] = min(first_lud.get(s, inv["LastUpdateDate"]), inv["LastUpdateDate"])
        candidates = sorted(s for s in first_lud if first_lud[s] < ts(date(2026, 5, 1), 0))
        self.late_suppliers = sorted(self.rng.sample(candidates, p["late_suppliers"]))
        for row in self.stores["suppliers"]:
            if row["SupplierNumber"] in self.late_suppliers:
                d = datetime.fromisoformat(first_lud[row["SupplierNumber"]]).date() + timedelta(days=10)
                row["LastUpdateDate"] = ts(d, 7)

    def manual_journals(self) -> None:
        m = self.cfg["manual_journals"]
        expense = defaultdict(list)
        for c, cid in self.combo_id.items():
            if self.combo_type[cid] == "Expense":
                expense[c[0]].append(cid)
        funds = sorted(expense)
        span = (self.fy_last - timedelta(days=1) - self.fy_first).days
        for _ in range(m["count"]):
            while True:
                d = self.fy_first + timedelta(days=self.rng.randrange(span + 1))
                if d.weekday() < 5:
                    break
            fund = self.rng.choice(funds)
            n = self.rng.randint(*m["lines"])
            picks = self.rng.sample(sorted(expense[fund]), n)
            debits = [money(self.rng.uniform(*m["amount"])) for _ in range(n - 1)]
            lines = [(c, a, Decimal(0), "Reclassification") for c, a in zip(picks[:-1], debits)]
            lines.append((picks[-1], Decimal(0), sum(debits, Decimal(0)), "Reclassification"))
            lud = ts(min(d + timedelta(days=self.rng.randint(0, 1)), self.fy_last), 15)
            self.journal("Manual", d, lud, lines)

    def budgets(self) -> None:
        b = self.cfg["budgets"]
        planned: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
        for r in self.stores["journalLines"]:
            if self.combo_type[r["CodeCombinationId"]] == "Expense":
                net = Decimal(r["EnteredDr"] or 0) - Decimal(r["EnteredCr"] or 0)
                planned[(r["CodeCombinationId"], r["PeriodName"])] += net
        periods = []
        d = self.fy_first
        while d <= self.fy_last:
            periods.append(period_name(d))
            d = month_end(d) + timedelta(days=1)
        expense = sorted(cid for cid, t in self.combo_type.items() if t == "Expense")
        for cid in expense:
            for pn in periods:
                base = planned.get((cid, pn), Decimal(0))
                if base > 0:
                    amount = money(round(float(base) * self.rng.uniform(*b["band"]), -2))
                else:
                    amount = money(round(self.rng.uniform(500, 3000), -2))
                row = {"BudgetLineId": self.next_id("bud", 900000), "FiscalYear": self.cfg["fiscal_year"]["name"],
                       "PeriodName": pn, "CodeCombinationId": cid, "BudgetAmount": f"{amount:.2f}",
                       "LastUpdateDate": ts(date(2025, 6, 20), 9)}
                self.stores["budgetLines"].append(row)
                if self.rng.random() < b["revision_share"]:
                    revised = money(round(float(amount) * self.rng.uniform(0.9, 1.1), -2))
                    self.stores["budgetLines"].append({**row, "BudgetAmount": f"{revised:.2f}",
                                                       "LastUpdateDate": ts(b["revision_date"], 9)})

    # ------------------------------------------------------------------ all

    def build(self) -> World:
        self.cost_centers()
        self.accounts()
        self.combo_fund = {cid: c[0] for c, cid in self.combo_id.items()}
        self.staff()
        self.payroll_journal: dict[date, str] = {}
        self.payroll()
        self.suppliers()
        self.payables()
        self.manual_journals()
        self.budgets()
        meta = {"payroll_journal": {d.isoformat(): h for d, h in self.payroll_journal.items()},
                "late_suppliers": self.late_suppliers, "changed_workers": sorted(self.changed),
                "combo_cc": {cid: c[3] for c, cid in self.combo_id.items()},
                "combo_type": dict(self.combo_type), "cc_type": dict(self.cc_type),
                "teacher_workers": {w.number: w.teacher_id for w in self.workers if w.teacher_id},
                "teachers": [t.teacher_id for t in self.edw.teachers]}
        return World(dict(self.stores), self.scd2, [p for _, p in self.pay], meta)
