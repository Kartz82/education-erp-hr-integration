"""Load one API resource into erp_raw (03-etl.md § 4, ERP-DEC-05, ERP-DEC-06).

Window: q=LastUpdateDate > <watermark> and LastUpdateDate <= <AsOfDate 23:59:59.999>. The first run starts
from 1900-01-01. A repeat inside the same batch asks for the same window again, from the watermark's
PreviousValue (EDW DEC-27).

Paging: limit=500, offset from 0, orderBy=LastUpdateDate:asc,<Id>:asc and totalResults=true on every
request, until hasMore is false. The step fails unless each page's count equals its items, totalResults
stays the same on every page, and the rows received equal totalResults.

Then one transaction replaces this batch's raw rows and page-manifest rows for the resource, writes one
page-manifest row per page (with the payload's SHA-256), and moves the watermark: the watermark never moves
without its rows.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass
from datetime import date, datetime, time

import pyodbc
import requests

from utilities.resources import Resource

log = logging.getLogger("erp.ingestion")
START = datetime(1900, 1, 1)
PAGE_LIMIT = 500
CHUNK = 5000


class ExtractError(RuntimeError):
    """The API answer didn't add up."""


class FaultInjected(RuntimeError):
    """Raised on purpose by ERP_FAIL_AT_STEP, after partial writes and before commit (04-test-plan.md § 1)."""


def maybe_fail(step: str) -> None:
    if os.environ.get("ERP_FAIL_AT_STEP") == step:
        raise FaultInjected(f"Fault injected in {step} (ERP_FAIL_AT_STEP).")


@dataclass
class Page:
    offset: int
    items: list[dict]
    has_more: bool
    total: int
    sha256: str


@dataclass
class ExtractStats:
    rows_in: int
    rows_out: int
    pages: int
    window: tuple[datetime, datetime]


def _iso(d: datetime) -> str:
    return d.isoformat(timespec="milliseconds")


def window_for(cur: pyodbc.Cursor, resource: Resource, batch_id: int, as_of: date) -> tuple[datetime, datetime]:
    row = cur.execute("SELECT WatermarkValue, PreviousValue, UpdatedBatchID FROM erp_etl.Watermark WHERE SourceName = ?;",
                      resource.name).fetchone()
    if row is None:
        since = START
    elif row.UpdatedBatchID == batch_id:
        since = row.PreviousValue
    else:
        since = row.WatermarkValue
    return since, datetime.combine(as_of, time(23, 59, 59, 999000))


def fetch(api_url: str, auth: tuple[str, str], resource: Resource, since: datetime, until: datetime,
          session: requests.Session | None = None) -> list[Page]:
    s = session or requests.Session()
    params = {"limit": PAGE_LIMIT, "totalResults": "true",
              "orderBy": f"LastUpdateDate:asc,{resource.id_field}:asc",
              "q": f"LastUpdateDate > '{_iso(since)}' and LastUpdateDate <= '{_iso(until)}'"}
    pages: list[Page] = []
    offset, total = 0, None
    while True:
        r = s.get(api_url.rstrip("/") + resource.path, params={**params, "offset": offset}, auth=auth, timeout=60)
        r.raise_for_status()
        body = r.json()
        if "totalResults" not in body:
            raise ExtractError(f"{resource.name}: the API didn't return totalResults.")
        if body["count"] != len(body["items"]):
            raise ExtractError(f"{resource.name} offset {offset}: count {body['count']} but {len(body['items'])} items.")
        if total is None:
            total = body["totalResults"]
        elif body["totalResults"] != total:
            raise ExtractError(f"{resource.name}: totalResults changed while paging, {total} then {body['totalResults']}.")
        digest = hashlib.sha256(json.dumps(body["items"], sort_keys=True).encode()).hexdigest()
        pages.append(Page(offset, body["items"], body["hasMore"], total, digest))
        if not body["hasMore"]:
            break
        if len(body["items"]) < PAGE_LIMIT:
            raise ExtractError(f"{resource.name} offset {offset}: a short page with hasMore true.")
        offset += PAGE_LIMIT
    received = sum(len(p.items) for p in pages)
    if received != total:
        raise ExtractError(f"{resource.name}: received {received} rows; the API reported totalResults {total}.")
    return pages


def insert_rows(cur: pyodbc.Cursor, sql: str, rows: list[tuple], n_text: int) -> None:
    """Bulk insert with fixed parameter types, so a NULL in the first row doesn't confuse the driver."""
    if not rows:
        return
    cur.fast_executemany = True
    cur.setinputsizes([(pyodbc.SQL_INTEGER, 0, 0), (pyodbc.SQL_WVARCHAR, 300, 0), (pyodbc.SQL_INTEGER, 0, 0),
                       (pyodbc.SQL_INTEGER, 0, 0)] + [(pyodbc.SQL_WVARCHAR, 200, 0)] * n_text)
    for i in range(0, len(rows), CHUNK):
        cur.executemany(sql, rows[i:i + CHUNK])
    cur.fast_executemany = False
    cur.setinputsizes(None)


def extract(conn: pyodbc.Connection, resource: Resource, batch_id: int, as_of: date, api_url: str,
            auth: tuple[str, str]) -> ExtractStats:
    """`conn` must have autocommit off."""
    cur = conn.cursor()
    since, until = window_for(cur, resource, batch_id, as_of)
    conn.commit()
    pages = fetch(api_url, auth, resource, since, until)
    total = pages[0].total
    endpoint = f"{resource.path}?q=LastUpdateDate > '{_iso(since)}' and LastUpdateDate <= '{_iso(until)}'"
    rows = [(batch_id, endpoint, p.offset, pos, *[item.get(f) for f in resource.fields])
            for p in pages for pos, item in enumerate(p.items, start=1)]
    cols = ", ".join(f"[{f}]" for f in resource.fields)
    try:
        cur.execute(f"DELETE erp_raw.{resource.entity} WHERE BatchID = ?;", batch_id)
        cur.execute("DELETE erp_etl.PageManifest WHERE BatchID = ? AND Resource = ?;", batch_id, resource.name)
        insert_rows(cur, f"INSERT erp_raw.{resource.entity} (BatchID, SourceEndpoint, PageOffset, PagePosition, {cols}) "
                         f"VALUES ({', '.join('?' * (4 + len(resource.fields)))});", rows, len(resource.fields))
        for p in pages:
            cur.execute("INSERT erp_etl.PageManifest (BatchID, Resource, WindowFrom, WindowTo, PageOffset, PageLimit, "
                        "ItemCount, HasMore, TotalResults, PayloadSHA256) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                        batch_id, resource.name, since, until, p.offset, PAGE_LIMIT, len(p.items), p.has_more, total, p.sha256)
        maybe_fail(resource.step)  # fault injection: rows written, watermark not moved, nothing committed
        cur.execute("""
            MERGE erp_etl.Watermark AS t
            USING (SELECT ? AS SourceName, ? AS NewValue, ? AS Since, ? AS BatchID) AS s
            ON t.SourceName = s.SourceName
            WHEN MATCHED THEN UPDATE SET
                t.PreviousValue = CASE WHEN t.UpdatedBatchID = s.BatchID THEN t.PreviousValue ELSE t.WatermarkValue END,
                t.WatermarkValue = s.NewValue, t.UpdatedBatchID = s.BatchID, t.UpdatedAt = SYSUTCDATETIME()
            WHEN NOT MATCHED THEN INSERT (SourceName, WatermarkValue, PreviousValue, UpdatedBatchID)
                VALUES (s.SourceName, s.NewValue, s.Since, s.BatchID);""", resource.name, until, since, batch_id)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    log.info("%s window %s to %s: %d rows in %d pages", resource.name, _iso(since), _iso(until), total, len(pages))
    return ExtractStats(total, len(rows), len(pages), (since, until))
