"""Phase 2: API loaders into erp_raw (04-test-plan.md § 2)."""
from __future__ import annotations

import os
from datetime import date, datetime

import pytest
import requests

from ingestion.api import ExtractError, extract
from it_helpers import fresh_db, query, run_batch, runner_as_of
from orchestration.run import BatchFailed
from utilities.db import connect
from utilities.resources import RESOURCES

pytestmark = pytest.mark.integration
OCT = date(2025, 10, 31)


def raw_count(settings, entity, batch=None) -> int:
    sql = f"SELECT COUNT(*) FROM erp_raw.{entity}" + (" WHERE BatchID = ?" if batch else "")
    return query(settings, sql, *([batch] if batch else []))[0][0]


@pytest.fixture(scope="module")
def two_batches(dirty):
    s = fresh_db("Ingest")
    b1 = run_batch(s, dirty.out / "api", "full", OCT)
    b2 = run_batch(s, dirty.out / "api", "incremental", date(2026, 6, 30))
    return s, b1, b2


def test_source_to_raw(loaded):
    s, b = loaded["settings"], loaded["batch"]
    rows = query(s, "SELECT Resource, MAX(TotalResults), SUM(ItemCount) FROM erp_etl.PageManifest WHERE BatchID = ? "
                    "GROUP BY Resource", b)
    assert len(rows) == len(RESOURCES)
    for resource, total, items in rows:
        assert total == items == raw_count(s, RESOURCES[resource].entity, b)


def test_page_manifest(loaded):
    s, b = loaded["settings"], loaded["batch"]
    for r in RESOURCES.values():
        pages = query(s, "SELECT PageOffset, ItemCount, HasMore, TotalResults, PayloadSHA256 FROM erp_etl.PageManifest "
                         "WHERE BatchID = ? AND Resource = ? ORDER BY PageOffset", b, r.name)
        offsets = [p.PageOffset for p in pages]
        assert offsets == list(range(0, 500 * len(pages), 500))
        assert all(p.HasMore for p in pages[:-1]) and not pages[-1].HasMore
        assert sum(p.ItemCount for p in pages) == pages[0].TotalResults
        assert all(len(p.PayloadSHA256) == 64 for p in pages)
        # every raw row traces to a page in the manifest
        orphan = query(s, f"SELECT COUNT(*) FROM erp_raw.{r.entity} w WHERE w.BatchID = ? AND NOT EXISTS "
                          "(SELECT 1 FROM erp_etl.PageManifest m WHERE m.BatchID = w.BatchID AND m.Resource = ? "
                          "AND m.PageOffset = w.PageOffset AND w.PagePosition BETWEEN 1 AND m.ItemCount)", b, r.name)[0][0]
        assert orphan == 0


def test_watermark_window(two_batches):
    s, b1, b2 = two_batches
    for r in RESOURCES.values():
        w1 = query(s, "SELECT MIN(WindowFrom), MAX(WindowTo) FROM erp_etl.PageManifest WHERE BatchID = ? AND Resource = ?", b1, r.name)[0]
        w2 = query(s, "SELECT MIN(WindowFrom), MAX(WindowTo) FROM erp_etl.PageManifest WHERE BatchID = ? AND Resource = ?", b2, r.name)[0]
        assert w1[0] == datetime(1900, 1, 1) and w1[1] == datetime(2025, 10, 31, 23, 59, 59, 999000)
        assert w2[0] == w1[1] and w2[1] == datetime(2026, 6, 30, 23, 59, 59, 999000)
    wm = query(s, "SELECT COUNT(*) FROM erp_etl.Watermark WHERE UpdatedBatchID = ? AND WatermarkValue = '2026-06-30T23:59:59.999'", b2)[0][0]
    assert wm == len(RESOURCES)


def test_incremental_gets_only_new(two_batches, loaded):
    """Two windows together receive what one full year-end window receives, for resources with no revisions."""
    s, b1, b2 = two_batches
    for name in ("journalLines", "invoiceLines", "payrollResults", "invoices"):
        e = RESOURCES[name].entity
        assert raw_count(s, e, b1) + raw_count(s, e, b2) == raw_count(loaded["settings"], e, loaded["batch"])


def test_loader_sends_order_and_total(dirty, monkeypatch):
    seen = []
    real = requests.Session.get

    def spy(self, url, params=None, **kw):
        seen.append(params)
        return real(self, url, params=params, **kw)

    monkeypatch.setattr(requests.Session, "get", spy)
    s = fresh_db("Order")
    run_batch(s, dirty.out / "api", "full", OCT)
    assert seen and all(p["totalResults"] == "true" and p["orderBy"].startswith("LastUpdateDate:asc,") for p in seen)


@pytest.mark.parametrize("switch", [
    {"drop_row_at": ("journalLines", 500)},
    {"total_bump": "journalLines"},
    {"fail_page": ("journalLines", 1000)},
])
def test_count_mismatch_fails(dirty, switch, no_fault):
    s = fresh_db("Bad")
    with pytest.raises(BatchFailed) as exc:
        run_batch(s, dirty.out / "api", "full", OCT, **switch)
    assert exc.value.step == "ExtractJournalLines"
    assert raw_count(s, "JournalLine") == 0
    assert query(s, "SELECT COUNT(*) FROM erp_etl.Watermark WHERE SourceName = 'journalLines'")[0][0] == 0
    assert query(s, "SELECT COUNT(*) FROM erp_etl.PageManifest WHERE Resource = 'journalLines'")[0][0] == 0


def test_extract_rerun_same_batch(dirty, no_fault):
    """A failed extract that is retried in the same batch leaves one copy in erp_raw (DoD 3)."""
    s = fresh_db("Retry")
    os.environ["ERP_FAIL_AT_STEP"] = "ExtractJournalLines"
    with runner_as_of(s, dirty.out / "api", OCT) as r:
        with pytest.raises(BatchFailed):
            r.full(OCT)
        assert raw_count(s, "JournalLine") == 0  # rows were written then rolled back with the watermark
        os.environ.pop("ERP_FAIL_AT_STEP")
        b = r.resume()
        once = raw_count(s, "JournalLine", b)
        with connect(s) as conn:  # extract the same resource again inside the same batch
            again = extract(conn, RESOURCES["journalLines"], b, OCT, r.api_url, r.auth)
    assert again.rows_out == once == raw_count(s, "JournalLine", b)
    assert query(s, "SELECT COUNT(*) FROM erp_etl.PageManifest WHERE BatchID = ? AND Resource = 'journalLines'", b)[0][0] \
        == -(-once // 500)


def test_new_batch_refused_while_failed(dirty, no_fault):
    s = fresh_db("Blocked")
    os.environ["ERP_FAIL_AT_STEP"] = "ExtractCostCenters"
    with pytest.raises(BatchFailed):
        run_batch(s, dirty.out / "api", "full", OCT)
    os.environ.pop("ERP_FAIL_AT_STEP")
    with pytest.raises(Exception, match="Resume it"):
        run_batch(s, dirty.out / "api", "full", OCT)
