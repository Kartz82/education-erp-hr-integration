"""Read the district's schools and teachers from EDW's generated master files (D12, ERP-DEC-09).

EDW plants defects in its own files (EDW DEC-25: a corrupted copy placed right after the real row, or a
malformed line). This reader takes, per file, the first well-formed row of each ID: that's the real one.
"""
from __future__ import annotations

import csv
import hashlib
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

SCHOOL_COLS = ["SchoolID", "SchoolName", "SchoolLevel", "Region", "PrincipalName", "ExtractDate"]
TEACHER_COLS = ["TeacherID", "FirstName", "LastName", "SchoolID", "Department", "ExtractDate"]
_SCHOOL_ID = re.compile(r"^SCH\d{2}$")
_TEACHER_ID = re.compile(r"^T\d{4}$")
_DATED = re.compile(r"^(schools|teachers)_(\d{8})\.csv$")


class EdwFilesMissing(RuntimeError):
    """EDW_LANDING_DIR has no EDW master files: run EDW's `make generate` first."""


@dataclass(frozen=True)
class School:
    school_id: str
    name: str
    level: str
    principal: str


@dataclass(frozen=True)
class Teacher:
    teacher_id: str
    first: str
    last: str
    school_id: str


@dataclass
class EdwWorld:
    schools: list[School]                                # as of the first snapshot
    teachers: list[Teacher]                              # from the first teachers file
    principal_changes: list[tuple[str, date, str, str]]  # (SchoolID, effective date, old name, new name)
    files_hash: str                                      # sha256 over every file read, in name order


def _files(landing: Path, kind: str) -> list[tuple[date, Path]]:
    out = []
    for p in landing.glob(f"{kind}_*.csv"):
        m = _DATED.match(p.name)
        if m:
            d = m.group(2)
            out.append((date(int(d[:4]), int(d[4:6]), int(d[6:])), p))
    return sorted(out)


def _rows(path: Path, cols: list[str], id_re: re.Pattern) -> dict[str, dict]:
    seen: dict[str, dict] = {}
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        if next(reader) != cols:
            raise ValueError(f"{path.name} doesn't have the expected EDW columns.")
        for rec in reader:
            if len(rec) != len(cols) or any(v.strip() == "" for v in rec):
                continue
            row = dict(zip(cols, rec))
            if id_re.match(row[cols[0]]) and row[cols[0]] not in seen:
                seen[row[cols[0]]] = row
    return seen


def read_edw(landing: Path) -> EdwWorld:
    schools_files, teacher_files = _files(landing, "schools"), _files(landing, "teachers")
    if not schools_files or not teacher_files:
        raise EdwFilesMissing(f"No EDW schools_*.csv / teachers_*.csv in {landing}. "
                              "Run EDW's `make generate` and set EDW_LANDING_DIR.")
    digest = hashlib.sha256()
    for _, p in sorted(schools_files + teacher_files, key=lambda t: t[1].name):
        digest.update(p.name.encode())
        digest.update(p.read_bytes())

    snapshots = [(d, _rows(p, SCHOOL_COLS, _SCHOOL_ID)) for d, p in schools_files]
    first = snapshots[0][1]
    schools = [School(s, r["SchoolName"], r["SchoolLevel"], r["PrincipalName"]) for s, r in sorted(first.items())]
    changes, current = [], {s: r["PrincipalName"] for s, r in first.items()}
    for d, snap in snapshots[1:]:
        for s, r in sorted(snap.items()):
            if s in current and r["PrincipalName"] != current[s]:
                changes.append((s, d, current[s], r["PrincipalName"]))
                current[s] = r["PrincipalName"]

    trows = _rows(teacher_files[0][1], TEACHER_COLS, _TEACHER_ID)
    teachers = [Teacher(t, r["FirstName"], r["LastName"], r["SchoolID"]) for t, r in sorted(trows.items())]
    return EdwWorld(schools, teachers, changes, digest.hexdigest())
