"""Phase 5: runner integration, full and restart runs, EDW untouched, schema freeze, proof (04-test-plan.md § 2)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date

import pytest

from it_helpers import BASE, YEAR_END, fresh_db, query, run_batch, runner_as_of
from orchestration.run import BatchFailed
from orchestration.step import run_one
from utilities.config import load_settings
from utilities.db import call, connect
from utilities.schema import FREEZE_FILE, diff, fingerprint
from validation.checksum import table_checksums
from validation.proof import PROOF, build
from validation.proof import compare as compare_proof

pytestmark = pytest.mark.integration
OCT = date(2025, 10, 31)


def checksums(settings) -> dict:
    with connect(settings) as c:
        return table_checksums(c)


@pytest.fixture(scope="module")
def reference(loaded):
    return checksums(loaded["settings"])


def edw(args: list[str], db: str, code: str | None = None) -> subprocess.CompletedProcess:
    """Run one of EDW's own commands against a scenario database (EDW's packages, EDW's .env)."""
    s = load_settings()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ERP_", "EDW_"))}
    env.update(EDW_DB_NAME=db, PYTHONPATH="python")
    cmd = [sys.executable, "-c", code] if code else [sys.executable, "-m", *args]
    return subprocess.run(cmd, cwd=s.edw_repo_dir, env=env, capture_output=True, text=True)


def test_full_equals_incremental(dirty, reference):
    s = fresh_db("Incremental")
    run_batch(s, dirty.out / "api", "full", OCT)
    run_batch(s, dirty.out / "api", "incremental", YEAR_END)
    assert checksums(s) == reference
    assert all(r.Status == "Pass" for r in query(s, "SELECT Status FROM erp_etl.Reconciliation"))


def test_rerun_no_change(dirty, reference):
    s = fresh_db("Rerun")
    b = run_batch(s, dirty.out / "api", "full", YEAR_END)
    with runner_as_of(s, dirty.out / "api", YEAR_END) as r:
        r.rerun(b)
    assert checksums(s) == reference
    assert all(r.Status == "Pass" for r in query(s, "SELECT Status FROM erp_etl.Reconciliation WHERE BatchID = ?", b))


@pytest.mark.parametrize("step", ["ExtractJournalLines", "erp_stg.usp_LoadJournalLine", "erp_dw.usp_LoadFactGLLine"])
def test_resume_after_failure(dirty, reference, step, no_fault):
    s = fresh_db("Resume")
    os.environ["ERP_FAIL_AT_STEP"] = step
    with runner_as_of(s, dirty.out / "api", YEAR_END) as r:
        with pytest.raises(BatchFailed) as exc:
            r.full(YEAR_END)
        assert exc.value.step == step
        os.environ.pop("ERP_FAIL_AT_STEP")
        b = r.resume()
    skipped = query(s, "SELECT COUNT(*) FROM erp_etl.StepRun WHERE BatchID = ? AND Status = 'Skipped'", b)[0][0]
    before = query(s, "SELECT COUNT(*) FROM erp_etl.Step WHERE StepOrder < (SELECT StepOrder FROM erp_etl.Step WHERE StepName = ?)", step)[0][0]
    assert skipped == before
    assert tuple(query(s, "SELECT Status, ResumeCount FROM erp_etl.BatchRun WHERE BatchID = ?", b)[0]) == ("Succeeded", 1)
    assert checksums(s) == reference


def test_step_command_matches_runner(dirty, reference):
    """A batch run one step at a time through `orchestration.step` (what SSIS calls) builds the same warehouse."""
    s = fresh_db("Steps")
    with runner_as_of(s, dirty.out / "api", YEAR_END) as r:
        with connect(s, autocommit=True) as c:
            b = call(c.cursor(), "DECLARE @b int; EXEC erp_etl.usp_StartBatch @BatchType = 'Full', @AsOfDate = ?, "
                                 "@Orchestrator = 'SSIS', @BatchID = @b OUTPUT;", YEAR_END)[0]
            steps = [x.StepName for x in c.cursor().execute("SELECT StepName FROM erp_etl.Step ORDER BY StepOrder").fetchall()]
        for step in steps:
            assert run_one(r, b, step) == 0, step
        with connect(s, autocommit=True) as c:
            c.cursor().execute("EXEC erp_etl.usp_EndBatch @BatchID = ?, @Status = 'Succeeded';", b)
    assert checksums(s) == reference


def test_edw_gate(dirty):
    s = fresh_db("Gate")
    with connect(s, role="sa", autocommit=True) as c:
        edw_batch = c.cursor().execute("SELECT MAX(BatchID) FROM etl.BatchRun").fetchone()[0]
        c.cursor().execute("SET IDENTITY_INSERT etl.BatchRun ON; INSERT etl.BatchRun (BatchID, BatchType, AsOfDate, Orchestrator, Status) "
                           "VALUES (?, 'Incremental', '2026-06-01', 'PythonRunner', 'Failed'); SET IDENTITY_INSERT etl.BatchRun OFF;",
                           edw_batch + 1)
    with pytest.raises(Exception, match="EDW's latest batch"):
        run_batch(s, dirty.out / "api", "full", OCT)
    with connect(s, role="sa", autocommit=True) as c:
        c.cursor().execute("DELETE etl.BatchRun WHERE BatchID = ?", edw_batch + 1)
    b = run_batch(s, dirty.out / "api", "full", OCT)
    assert query(s, "SELECT EdwBatchID FROM erp_etl.BatchRun WHERE BatchID = ?", b)[0][0] == edw_batch


def test_edw_untouched(dirty, no_fault):
    """After ERP deploys, fails, resumes and loads: EDW's own freeze check passes, EDW's warehouse checksums equal the
    base's, and EDW's runner still runs an incremental batch."""
    s = fresh_db("Untouched")
    os.environ["ERP_FAIL_AT_STEP"] = "erp_stg.usp_LoadPayrollResult"
    with runner_as_of(s, dirty.out / "api", YEAR_END) as r:
        with pytest.raises(BatchFailed):
            r.full(YEAR_END)
        os.environ.pop("ERP_FAIL_AT_STEP")
        r.resume()
    freeze = edw(["utilities.schema"], s.db_name)
    assert freeze.returncode == 0 and "Schema matches the freeze." in freeze.stdout, freeze.stdout + freeze.stderr
    sums = edw(["validation.checksum", "--db", BASE, "--other", s.db_name], s.db_name)
    assert sums.returncode == 0 and "DIFFERENT" not in sums.stdout, sums.stdout + sums.stderr
    run = edw([], s.db_name, code=(
        "from datetime import date\n"
        "from mock_api.serve import ApiServer\nfrom orchestration.run import Runner\nfrom utilities.config import load_settings\n"
        "from mock_api.serve import DEFAULT_STORE\n"
        "s = load_settings()\n"
        "with ApiServer(DEFAULT_STORE, date(2026, 6, 1)) as url:\n"
        "    print('EDW batch', Runner(s, api_url=url).incremental(date(2026, 6, 1)))\n"))
    assert run.returncode == 0 and "EDW batch" in run.stdout, run.stdout + run.stderr[-2000:]
    assert query(s, "SELECT TOP (1) Status FROM etl.BatchRun ORDER BY BatchID DESC", role="sa")[0][0] == "Succeeded"


def test_schema_frozen():
    s = fresh_db("Freeze")
    with connect(s) as c:
        changes = diff(json.loads(FREEZE_FILE.read_text()), fingerprint(c))
    assert changes == []


def test_proof_file(loaded):
    with connect(loaded["settings"]) as c:
        current = build(c, loaded["out"] / "defect_manifest.json")
    proof = json.loads(PROOF.read_text())
    assert compare_proof(proof, current) == []
    assert proof["edw_pin"]["commit"] == "bb5bcf0" and len(proof["tables"]) == 10
