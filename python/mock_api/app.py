"""Oracle-Fusion-style mock of the district's Financials and HCM REST APIs (01-sources.md § 2, D1).

    GET /fscmRestApi/resources/11.13.18.05/<resource>?limit=&offset=&totalResults=&orderBy=&q=
    GET /hcmRestApi/resources/11.13.18.05/<resource>?...
    GET /health

The app is built for one as_of, fixed at start-up (EDW DEC-04 pattern). Per source Id it serves the latest
version with LastUpdateDate on or before as_of; rows tied at that time (a planted duplicate or corrupted
copy) are all served. `q` filters that state by LastUpdateDate. Without `orderBy`, rows come back shuffled,
as Fusion warns unordered pages can (ERP-DEC-05). HTTP Basic auth; credentials are passed in at start-up.

Test-only switches (04-test-plan.md § 1), passed to create_app, never read from requests:
    drop_row_at=(resource, offset)   the page starting at that offset loses its first row
    total_bump=resource              totalResults grows by one after the first page
    fail_page=(resource, offset)     that page answers HTTP 500
"""
from __future__ import annotations

import csv
import random
import re
import secrets
from datetime import date, datetime, time
from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from utilities.resources import RESOURCES

MAX_LIMIT = 500
DEFAULT_LIMIT = 25
END_OF_DAY = time(23, 59, 59, 999000)
_Q = re.compile(r"^\s*(?P<a>LastUpdateDate\s*(>|<=)\s*'[^']+')(\s+and\s+(?P<b>LastUpdateDate\s*(>|<=)\s*'[^']+'))?\s*$")
_COND = re.compile(r"LastUpdateDate\s*(>|<=)\s*'([^']+)'")
_ORDER = re.compile(r"^[A-Za-z]+(:(asc|desc))?$")


def as_of_limit(value: date | datetime | str) -> str:
    """The last moment served, as an ISO text comparable with LastUpdateDate."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value) if ("T" in value or " " in value) else date.fromisoformat(value)
    if not isinstance(value, datetime):
        value = datetime.combine(value, END_OF_DAY)
    return value.isoformat(timespec="milliseconds")


def _ts(text: str) -> str:
    try:
        return datetime.fromisoformat(text).isoformat(timespec="milliseconds")
    except ValueError as exc:
        raise HTTPException(400, f"Unreadable timestamp in q: {text!r}") from exc


class Store:
    """Every resource's rows as served at as_of."""

    def __init__(self, folder: Path, as_of):
        self.as_of = as_of_limit(as_of)
        self.rows: dict[str, list[dict]] = {}
        for name, res in RESOURCES.items():
            with (folder / f"{name}.csv").open(newline="", encoding="utf-8") as f:
                reader = csv.reader(f)
                if next(reader) != list(res.fields):
                    raise ValueError(f"{name}.csv doesn't have the columns {res.fields}.")
                latest: dict[str, str] = {}
                kept: list[list[str]] = []
                for rec in reader:
                    lud, rid = rec[-1], rec[0]
                    if lud <= self.as_of:
                        kept.append(rec)
                        if lud > latest.get(rid, ""):
                            latest[rid] = lud
            self.rows[name] = [{k: (v if v != "" else None) for k, v in zip(res.fields, rec)}
                               for rec in kept if rec[-1] == latest[rec[0]]]

    @lru_cache(maxsize=64)
    def select(self, name: str, since: str | None, until: str | None, order: tuple[tuple[str, bool], ...]) -> tuple[int, ...]:
        rows = self.rows[name]
        idx = [i for i, r in enumerate(rows)
               if (since is None or r["LastUpdateDate"] > since) and (until is None or r["LastUpdateDate"] <= until)]
        for fld, desc in reversed(order):  # stable sorts, last key first
            idx.sort(key=lambda i: rows[i][fld] or "", reverse=desc)
        return tuple(idx)


def create_app(store_folder: Path, as_of, user: str, password: str, *, drop_row_at: tuple[str, int] | None = None,
               total_bump: str | None = None, fail_page: tuple[str, int] | None = None) -> FastAPI:
    store = Store(store_folder, as_of)
    app = FastAPI(title="ERP + HR mock API (Fusion style)", version="1.0")
    basic = HTTPBasic()
    served_once: set[str] = set()

    def auth(creds: HTTPBasicCredentials = Depends(basic)) -> None:
        ok = secrets.compare_digest(creds.username, user) and secrets.compare_digest(creds.password, password)
        if not ok:
            raise HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Basic"})

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "as_of": store.as_of, "rows": {n: len(r) for n, r in store.rows.items()}}

    def collection(name: str, request: Request, limit: int, offset: int, totalResults: bool,
                   orderBy: str | None, q: str | None) -> dict:
        since = until = None
        if q:
            if not _Q.match(q):
                raise HTTPException(400, "Only q=LastUpdateDate > '<ts>' [and LastUpdateDate <= '<ts>'] is supported.")
            for op, value in _COND.findall(q):
                if op == ">":
                    since = _ts(value)
                else:
                    until = _ts(value)
        order: tuple[tuple[str, bool], ...] = ()
        if orderBy:
            parts = [p.strip() for p in orderBy.split(",")]
            if not all(_ORDER.match(p) and p.split(":")[0] in RESOURCES[name].fields for p in parts):
                raise HTTPException(400, f"Unreadable orderBy: {orderBy!r}")
            order = tuple((p.split(":")[0], p.endswith(":desc")) for p in parts)
        idx = list(store.select(name, since, until, order))
        if not order:
            random.Random(secrets.randbits(32)).shuffle(idx)
        if fail_page == (name, offset):
            raise HTTPException(500, "Injected failure (test switch).")
        rows = store.rows[name]
        page = [rows[i] for i in idx[offset:offset + limit]]
        if drop_row_at == (name, offset) and page:
            page = page[1:]
        total = len(idx)
        if total_bump == name:
            if name in served_once:
                total += 1
            served_once.add(name)
        has_more = offset + limit < len(idx)
        body = {"items": page, "count": len(page), "hasMore": has_more, "limit": limit, "offset": offset,
                "links": [{"rel": "self", "href": str(request.url)}]}
        if totalResults:
            body["totalResults"] = total
        return body

    def make(name: str):
        def endpoint(request: Request, limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
                     offset: int = Query(0, ge=0), totalResults: bool = False, orderBy: str | None = None,
                     q: str | None = None, _auth: None = Depends(auth)) -> dict:
            return collection(name, request, limit, offset, totalResults, orderBy, q)
        return endpoint

    for res in RESOURCES.values():
        app.add_api_route(res.path, make(res.name), methods=["GET"], name=res.name)

    async def bad_params(request, exc):  # FastAPI's validation errors become 400, as Fusion answers
        return JSONResponse({"detail": str(exc)}, status_code=400)

    app.add_exception_handler(RequestValidationError, bad_params)
    return app
