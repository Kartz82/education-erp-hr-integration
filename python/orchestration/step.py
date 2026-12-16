"""Run one step of an existing batch: the command the SSIS master package calls (03-etl.md § 7; EDW DEC-35).

    python -m orchestration.step --batch-id 7 --step ExtractJournalLines [--api-url http://localhost:8100]

The attempt is recorded in erp_etl.StepRun exactly as the Python runner records it; exit code 0 on success,
1 on failure. The batch itself stays with the caller: SSIS calls erp_etl.usp_StartBatch, asks
erp_etl.usp_StepSucceeded before each step, and calls erp_etl.usp_EndBatch.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date

from orchestration.run import Runner, StepFailed
from utilities.config import load_settings
from utilities.db import call, connect
from utilities.logging_setup import setup_logging


def run_one(runner: Runner, batch_id: int, step: str) -> int:
    with connect(runner.settings, autocommit=True) as c:
        cur = c.cursor()
        row = call(cur, "SELECT b.AsOfDate, b.Status, s.StepType FROM erp_etl.BatchRun b CROSS JOIN erp_etl.Step s "
                        "WHERE b.BatchID = ? AND s.StepName = ?;", batch_id, step)
        if row is None:
            raise SystemExit(f"Batch {batch_id} or step {step} doesn't exist.")
        as_of, status, step_type = row
        if status != "Running":
            raise SystemExit(f"Batch {batch_id} is {status}; a step can only run inside a Running batch.")
        try:
            runner.run_step(cur, batch_id, step, step_type, as_of if isinstance(as_of, date) else date.fromisoformat(as_of))
        except StepFailed:
            return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="orchestration.step")
    parser.add_argument("--batch-id", required=True, type=int)
    parser.add_argument("--step", required=True)
    parser.add_argument("--api-url", default=None, help="default: ERP_API_URL")
    args = parser.parse_args(argv)
    setup_logging()
    return run_one(Runner(load_settings(), api_url=args.api_url), args.batch_id, args.step)


if __name__ == "__main__":
    sys.exit(main())
