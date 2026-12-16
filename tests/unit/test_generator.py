"""Phase 1: the generator (04-test-plan.md § 2)."""
from __future__ import annotations

import csv
import hashlib
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from gen_helpers import EDW_LANDING, run_generator
from generator.edw_files import EdwFilesMissing, read_edw
from generator.generate import DEFAULT_CONFIG, VolumeCapExceeded
from utilities.resources import RESOURCES


def store_rows(out: Path, name: str) -> list[list[str]]:
    with (out / "api" / f"{name}.csv").open(newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def file_hashes(out: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((out / "api").glob("*.csv"))}


def test_seed_determinism(dirty, tmp_path):
    again = run_generator(tmp_path)
    assert file_hashes(again.out) == file_hashes(dirty.out)
    a, b = dict(dirty.manifest), dict(again.manifest)
    a.pop("generated_at"), b.pop("generated_at")
    assert a == b


def test_needs_edw_files(tmp_path):
    with pytest.raises(EdwFilesMissing):
        read_edw(tmp_path)


def test_reads_edw_world():
    edw = read_edw(EDW_LANDING)
    assert len(edw.schools) == 10 and len(edw.teachers) == 250
    assert all(t.teacher_id.startswith("T") for t in edw.teachers)


def test_fiscal_calendar(clean):
    periods = {r[2] for r in store_rows(clean.out, "budgetLines")[1:]}
    assert len(periods) == 12 and {"Jul-25", "Jun-26"} <= periods
    pay = sorted({(r[3], r[4]) for r in store_rows(clean.out, "payrollResults")[1:]})
    assert len(pay) == 26
    for end, paid in pay:
        assert date.fromisoformat(end).weekday() == 4
        assert date.fromisoformat(paid) == date.fromisoformat(end) + timedelta(days=7)
        assert date(2025, 7, 1) <= date.fromisoformat(end) and date.fromisoformat(paid) <= date(2026, 6, 30)


def test_volume_cap(tmp_path):
    cfg = yaml.safe_load(DEFAULT_CONFIG.read_text())
    cfg["volume_cap"] = 1000
    small = tmp_path / "cap.yaml"
    small.write_text(yaml.safe_dump(cfg))
    with pytest.raises(VolumeCapExceeded):
        run_generator(tmp_path / "out", config=small)


def test_volume_under_cap(dirty):
    cap = yaml.safe_load(DEFAULT_CONFIG.read_text())["volume_cap"]
    for name in RESOURCES:
        assert len(store_rows(dirty.out, name)) - 1 <= cap


def test_manifest_complete(dirty, clean):
    """Every row that differs from the clean world is in the manifest, and nothing else is."""
    changed: set[tuple[str, int]] = set()
    for name in RESOURCES:
        d, c = store_rows(dirty.out, name), store_rows(clean.out, name)
        clean_count = Counter(tuple(r) for r in c[1:])
        for line, row in enumerate(d[1:], start=2):
            key = tuple(row)
            if clean_count[key] > 0:
                clean_count[key] -= 1
            else:
                changed.add((name, line))
    listed: set[tuple[str, int]] = set()
    jnl_line = {r[0]: i for i, r in enumerate(store_rows(dirty.out, "journalLines")[1:], start=2)}
    for e in dirty.manifest["defects"]:
        if e["row"] is not None and e["defect_code"] not in ("LATE_ARRIVING_DIM",):
            listed.add((e["source"], e["row"]))
        if e["defect_code"] == "PAYROLL_GL_MISMATCH":
            listed.add(("journalLines", jnl_line[e["detail"]["credit_JeLineId"]]))
    # A CROSSWALK_DUPLICATE partner is listed but unchanged: it's rejected because another row now shares its value.
    partners = {(e["source"], e["row"]) for e in dirty.manifest["defects"]
                if e["defect_code"] == "CROSSWALK_DUPLICATE" and (e["source"], e["row"]) not in changed}
    assert changed == listed - partners
    assert len(partners) == dirty.manifest["summary"]["CROSSWALK_DUPLICATE"] // 2
    removed = {e["record_key"]["PersonNumber"] for e in dirty.manifest["defects"] if e["defect_code"] == "CROSSWALK_MISSING"}
    dirty_people = {r[1] for r in store_rows(dirty.out, "workerExternalIdentifiers")[1:]}
    assert removed and not removed & dirty_people


def test_one_defect_per_row(dirty):
    rows = Counter((e["source"], e["row"]) for e in dirty.manifest["defects"]
                   if e["row"] is not None and e["defect_code"] != "LATE_ARRIVING_FACT")
    assert max(rows.values()) == 1


def test_defects_never_touch_ids(dirty, clean):
    for name, res in RESOURCES.items():
        assert {r[0] for r in store_rows(dirty.out, name)[1:]} <= {r[0] for r in store_rows(clean.out, name)[1:]}


def test_scd2_changes_complete(clean):
    """Consecutive date-effective assignment rows differ exactly where scd2_changes says."""
    rows = store_rows(clean.out, "assignments")
    head = rows[0]
    latest: dict[str, dict] = {}
    for r in rows[1:]:
        rec = dict(zip(head, r))
        if rec["AssignmentRecordId"] not in latest or rec["LastUpdateDate"] >= latest[rec["AssignmentRecordId"]]["LastUpdateDate"]:
            latest[rec["AssignmentRecordId"]] = rec
    chains = defaultdict(list)
    for rec in latest.values():
        chains[rec["AssignmentNumber"]].append(rec)
    found = set()
    for number, chain in chains.items():
        chain.sort(key=lambda x: x["EffectiveStartDate"])
        for a, b in zip(chain, chain[1:]):
            assert date.fromisoformat(a["EffectiveEndDate"]) == date.fromisoformat(b["EffectiveStartDate"]) - timedelta(days=1)
            for col in ("PositionCode", "CostCenterCode", "FTE", "AssignmentStatus"):
                if a[col] != b[col]:
                    found.add((number, col, a[col], b[col], b["EffectiveStartDate"]))
    expected = {(c["id"], c["attribute"], c["old"], c["new"], c["effective_date"]) for c in clean.manifest["scd2_changes"]}
    assert found == expected and len(expected) > 0


def test_principal_changes_follow_edw(clean):
    edw = read_edw(EDW_LANDING)
    moves = {(c["effective_date"]) for c in clean.manifest["scd2_changes"] if c["change"] == "EDW_NEW_PRINCIPAL"}
    assert moves == {d.isoformat() for _, d, _, _ in edw.principal_changes}


def journals(out: Path) -> dict[str, list[dict]]:
    rows = store_rows(out, "journalLines")
    by = defaultdict(list)
    for r in rows[1:]:
        by[r[1]].append(dict(zip(rows[0], r)))
    return by


def unbalanced(out: Path) -> set[str]:
    bad = set()
    for header, lines in journals(out).items():
        dr = sum(Decimal(l["EnteredDr"]) for l in lines if l["EnteredDr"] and l["EnteredDr"] != "n/a")
        cr = sum(Decimal(l["EnteredCr"]) for l in lines if l["EnteredCr"])
        if dr != cr and not any(l["EnteredDr"] == "n/a" for l in lines):
            bad.add(header)
    return bad


def payroll_ties(out: Path) -> dict[tuple[str, str], Decimal]:
    """(PaymentDate, cost center) -> GL payroll expense minus pay results."""
    acc = store_rows(out, "accountCombinations")
    cc = {r[0]: r[4] for r in acc[1:]}
    kind = {r[0]: r[5] for r in acc[1:]}
    diff: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for r in store_rows(out, "payrollResults")[1:]:
        diff[(r[4], cc[r[7]])] -= Decimal(r[6])
    for lines in journals(out).values():
        for l in lines:
            if l["JournalSource"] == "Payroll" and kind.get(l["CodeCombinationId"]) == "Expense":
                diff[(l["AccountingDate"], cc[l["CodeCombinationId"]])] += Decimal(l["EnteredDr"] or 0)
    return {k: v for k, v in diff.items() if v != 0}


def test_source_ties_clean(clean):
    assert unbalanced(clean.out) == set()
    assert payroll_ties(clean.out) == {}
    teachers = {t.teacher_id for t in read_edw(EDW_LANDING).teachers}
    xids = store_rows(clean.out, "workerExternalIdentifiers")
    assert {r[3] for r in xids[1:]} == teachers


def test_source_ties_dirty_match_manifest(dirty):
    m = dirty.manifest["defects"]
    rows = store_rows(dirty.out, "journalLines")
    header_at = {line: r[1] for line, r in enumerate(rows[1:], start=2)}
    other = {header_at[e["row"]] for e in m if e["source"] == "journalLines"
             and e["defect_code"] not in ("UNBALANCED_JOURNAL", "LATE_ARRIVING_FACT", "PAYROLL_GL_MISMATCH")}
    planted = {e["detail"]["JeHeaderId"] for e in m if e["defect_code"] == "UNBALANCED_JOURNAL"}
    assert unbalanced(dirty.out) - other == planted and not planted & other
    mismatch = {(e["detail"]["PaymentDate"], e["detail"]["CostCenterCode"]): Decimal(e["detail"]["difference"])
                for e in m if e["defect_code"] == "PAYROLL_GL_MISMATCH"}
    dirty_pairs = payroll_ties(dirty.out)
    for pair, delta in mismatch.items():
        assert dirty_pairs[pair] == delta
    # Pairs off by a planted duplicate pay result are explained by DUPLICATE entries, not by the GL.
    assert set(mismatch) <= set(dirty_pairs)
