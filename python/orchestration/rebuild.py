"""The one command (DoD; `make rebuild`): `python -m orchestration.rebuild [--as-of 2026-06-30]`.

1. Checks the EDW pin and that EduDW has a succeeded EDW batch (ERP-DEC-11, ERP-DEC-07).
2. Drops and redeploys only the erp_* schemas (never EDW's objects).
3. Generates the API stores from the seed and EDW's files.
4. Serves the mock API in-process and runs a full batch as of --as-of.
5. Prints the reconciliation, the business checks, the quarantine against the manifest, and the proof check.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import date

from generator.generate import generate
from mock_api.serve import DEFAULT_STORE, ApiServer
from orchestration.run import BatchFailed, Runner
from utilities.config import REPO_ROOT, load_settings
from utilities.db import connect
from utilities.deploy import deploy
from utilities.edw_pin import EdwPinError, check_database, check_repo
from utilities.logging_setup import setup_logging
from validation.manifest_check import compare
from validation.proof import PROOF, build
from validation.proof import compare as compare_proof

log = logging.getLogger("erp.rebuild")
TABLES = ["erp_dw.DimCostCenter", "erp_dw.DimAccount", "erp_dw.DimSupplier", "erp_dw.DimPosition", "erp_dw.DimWorker",
          "erp_dw.FactBudget", "erp_dw.FactGLLine", "erp_dw.FactInvoiceLine", "erp_dw.FactPayroll", "erp_dw.FactStaffing"]


def main(argv: list[str] | None = None) -> int:
    import json
    parser = argparse.ArgumentParser(prog="orchestration.rebuild")
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 6, 30))
    args = parser.parse_args(argv)
    setup_logging()
    started = time.monotonic()
    settings = load_settings()

    log.info("1/5 Checking EDW")
    try:
        check_repo(settings)
        edw_batch = check_database(settings)
    except EdwPinError as exc:
        log.error("%s", exc)
        return 1
    log.info("  EDW pinned; %s has succeeded EDW batch %d", settings.db_name, edw_batch)
    log.info("2/5 Redeploying the erp_* schemas in %s", settings.db_name)
    deploy(settings, drop=True)
    log.info("3/5 Generating the API stores")
    result = generate(landing=settings.edw_landing_dir)
    log.info("4/5 Full batch as of %s", args.as_of)
    try:
        with ApiServer(DEFAULT_STORE, args.as_of, settings.api_user, settings.api_password) as url:
            batch = Runner(settings, api_url=url).full(args.as_of)
    except BatchFailed as exc:
        log.error("%s", exc)
        return 1

    log.info("5/5 Checking the result")
    with connect(settings) as c:
        cur = c.cursor()
        for t in TABLES:
            log.info("  %-24s %8s rows", t, f"{cur.execute(f'SELECT COUNT(*) FROM {t} WHERE 1 = 1').fetchone()[0]:,}")
        recon = cur.execute("SELECT Entity, Status FROM erp_etl.Reconciliation WHERE BatchID = ? ORDER BY Entity", batch).fetchall()
        log.info("  Reconciliation: %s", ", ".join(f"{e} {s}" for e, s in recon))
        checks = cur.execute("SELECT CheckCode, Status, COUNT(*) FROM erp_etl.BusinessCheck WHERE BatchID = ? "
                             "GROUP BY CheckCode, Status ORDER BY CheckCode, Status", batch).fetchall()
        log.info("  Business checks: %s", ", ".join(f"{c_} {s} {n}" for c_, s, n in checks))
        m = compare(c, result.out / "defect_manifest.json", DEFAULT_STORE)
        current = build(c, result.out / "defect_manifest.json")
    mismatches = sum(m["missing"].values()) + sum(m["extra"].values())
    log.info("  Defect manifest: %d quarantine rows expected, %d found, %d mismatches", m["expected"], m["found"], mismatches)
    proof_ok = True
    if PROOF.exists():
        problems = compare_proof(json.loads(PROOF.read_text()), current)
        proof_ok = not problems
        log.info("  Proof (%s): %s", PROOF.relative_to(REPO_ROOT), "matches" if proof_ok else "; ".join(problems))
    ok = mismatches == 0 and all(s == "Pass" for _, s in recon) and proof_ok
    log.info("Rebuild %s in %.0f s (batch %d)", "succeeded" if ok else "FAILED", time.monotonic() - started, batch)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
