"""The checksum proof file (D11, A-04): how this project shows that another machine built the same warehouse.

    python -m validation.proof write     write datasets/proof/erp_proof.json from the deployed warehouse
    python -m validation.proof verify    compare the deployed warehouse with datasets/proof/erp_proof.json

Nothing but code travels between machines: Windows regenerates the same data from the seed and EDW's files,
loads it, and must match this file, table by table. The file holds the seed and config hash, the EDW pin,
the batches, each erp_dw table's row count and checksum, and the reconciliation totals.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pyodbc

from utilities.config import REPO_ROOT, load_settings
from utilities.db import connect
from utilities.edw_pin import PINNED_EDW_COMMIT, PINNED_FREEZE_SHA256
from validation.checksum import table_checksums

PROOF = REPO_ROOT / "datasets" / "proof" / "erp_proof.json"
MANIFEST = REPO_ROOT / "datasets" / "defect_manifest.json"


def build(conn: pyodbc.Connection, manifest: Path = MANIFEST) -> dict:
    cur = conn.cursor()
    m = json.loads(manifest.read_text()) if manifest.exists() else {}
    batches = [[r.BatchType, r.AsOfDate.isoformat() if hasattr(r.AsOfDate, "isoformat") else str(r.AsOfDate), r.Status]
               for r in cur.execute("SELECT BatchType, AsOfDate, Status FROM erp_etl.BatchRun ORDER BY BatchID").fetchall()]
    recon = {r.Entity: {"rows": r.StgRows, "quarantined": r.QuarantinedRows,
                        "amount": None if r.StgAmount is None else f"{r.StgAmount:.2f}"}
             for r in cur.execute("SELECT Entity, SUM(StgRows) AS StgRows, SUM(QuarantinedRows) AS QuarantinedRows, "
                                  "SUM(StgAmount) AS StgAmount FROM erp_etl.Reconciliation GROUP BY Entity ORDER BY Entity").fetchall()}
    sums = table_checksums(conn)
    return {"seed": m.get("seed"), "config_hash": m.get("config_hash"), "edw_files_hash": m.get("edw_files_hash"),
            "edw_pin": {"freeze_sha256": PINNED_FREEZE_SHA256, "commit": PINNED_EDW_COMMIT},
            "batches": batches, "tables": {t: {"rows": n, "sha256": h} for t, (h, n) in sums.items()},
            "reconciliation": recon}


def compare(proof: dict, current: dict) -> list[str]:
    problems = []
    for key in ("seed", "config_hash", "edw_files_hash", "edw_pin"):
        if proof.get(key) != current.get(key):
            problems.append(f"{key}: proof {proof.get(key)!r}, here {current.get(key)!r}")
    for t, v in proof["tables"].items():
        if current["tables"].get(t) != v:
            problems.append(f"{t}: proof {v['rows']} rows {v['sha256'][:12]}…, here "
                            f"{current['tables'].get(t, {}).get('rows')} rows {current['tables'].get(t, {}).get('sha256', '')[:12]}…")
    return problems


def main() -> int:
    p = argparse.ArgumentParser(prog="validation.proof")
    p.add_argument("command", choices=["write", "verify"])
    p.add_argument("--proof", type=Path, default=PROOF)
    args = p.parse_args()
    with connect(load_settings()) as c:
        current = build(c)
    if args.command == "write":
        args.proof.parent.mkdir(parents=True, exist_ok=True)
        args.proof.write_text(json.dumps(current, indent=1) + "\n")
        print(f"Wrote {args.proof}")
        return 0
    problems = compare(json.loads(args.proof.read_text()), current)
    print("\n".join(problems) if problems else
          "The warehouse matches the proof: seed, EDW pin, and every erp_dw table's rows and checksum.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
