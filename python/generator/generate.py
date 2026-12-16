"""Generate the ERP and HR API stores and the defect manifest (Phase 1).

    python -m generator.generate [--config datasets/generator_config.yaml] [--out datasets] [--landing DIR] [--clean]

Reads EDW's master files from EDW_LANDING_DIR (D12) and writes:
    <out>/api/<resource>.csv      one store per API resource, every version of every record, as text
    <out>/defect_manifest.json    every planted defect and SCD2 change (01-sources.md § 5)
--clean builds the same world with no defects, for tests that compare the two.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml

from generator.build import Builder
from generator.defects import Planter
from generator.edw_files import read_edw
from utilities.config import REPO_ROOT, landing_dir_only
from utilities.logging_setup import setup_logging
from utilities.resources import RESOURCES

log = logging.getLogger("erp.generator")
DEFAULT_CONFIG = REPO_ROOT / "datasets" / "generator_config.yaml"
DEFAULT_OUT = REPO_ROOT / "datasets"


class VolumeCapExceeded(RuntimeError):
    pass


@dataclass
class Result:
    stores: dict[str, list[dict]]
    manifest: dict
    out: Path


def generate(out: Path = DEFAULT_OUT, config: Path = DEFAULT_CONFIG, landing: Path | None = None,
             clean: bool = False) -> Result:
    cfg = yaml.safe_load(config.read_text())
    edw = read_edw(landing or landing_dir_only())
    world = Builder(cfg, edw).build()
    entries = [] if clean else Planter(world, cfg).plant()

    for name, res in RESOURCES.items():
        rows = world.stores.get(name, [])
        rows.sort(key=lambda r: (r["LastUpdateDate"], r[res.id_field]))  # stable: a copy stays after its original
        if len(rows) > cfg["volume_cap"]:
            raise VolumeCapExceeded(f"{name} would have {len(rows)} rows; the cap is {cfg['volume_cap']}.")
        world.stores[name] = rows

    position = {name: {id(r): i + 2 for i, r in enumerate(rows)} for name, rows in world.stores.items()}
    defects = []
    for e in entries:
        row = e.pop("_row")
        e["row"] = position[e["source"]][id(row)] if row is not None else None
        defects.append(e)
    summary: dict[str, int] = {}
    for e in defects:
        summary[e["defect_code"]] = summary.get(e["defect_code"], 0) + 1
    manifest = {
        "seed": cfg["seed"],
        "config_hash": hashlib.sha256(config.read_bytes()).hexdigest(),
        "edw_files_hash": edw.files_hash,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "clean": clean,
        "defects": defects,
        "scd2_changes": world.scd2_changes,
        "summary": dict(sorted(summary.items())),
        "meta": {"payroll_journal": world.meta["payroll_journal"], "late_suppliers": world.meta["late_suppliers"]},
    }

    api = out / "api"
    api.mkdir(parents=True, exist_ok=True)
    for name, res in RESOURCES.items():
        with (api / f"{name}.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(res.fields)
            for r in world.stores[name]:
                w.writerow([r[c] for c in res.fields])
    (out / "defect_manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=False) + "\n")
    log.info("Wrote %s", ", ".join(f"{n} {len(world.stores[n])}" for n in RESOURCES))
    log.info("Planted %d defects: %s", len(defects), manifest["summary"])
    return Result(world.stores, manifest, out)


def main() -> None:
    p = argparse.ArgumentParser(description="Generate the ERP and HR API stores.")
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--landing", type=Path, default=None, help="EDW landing folder (default: EDW_LANDING_DIR)")
    p.add_argument("--clean", action="store_true", help="no planted defects")
    args = p.parse_args()
    setup_logging()
    generate(args.out, args.config, args.landing, args.clean)


if __name__ == "__main__":
    main()
