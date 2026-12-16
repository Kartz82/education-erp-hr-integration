"""Phase 1: the mock API (01-sources.md § 2, 04-test-plan.md § 2)."""
from __future__ import annotations

import csv
import warnings
from collections import Counter

import pytest

warnings.filterwarnings("ignore", category=DeprecationWarning)
from fastapi.testclient import TestClient  # noqa: E402

from mock_api.app import create_app  # noqa: E402
from utilities.resources import RESOURCES  # noqa: E402

AUTH = ("reader", "secret")
YEAR_END = "2026-06-30"


@pytest.fixture(scope="module")
def api(dirty):
    return TestClient(create_app(dirty.out / "api", YEAR_END, *AUTH))


def get(client, name, **params):
    r = client.get(RESOURCES[name].path, params=params, auth=AUTH)
    assert r.status_code == 200, r.text
    return r.json()


def page_all(client, name, limit=500, **params):
    order = f"LastUpdateDate:asc,{RESOURCES[name].id_field}:asc"
    items, offset, total = [], 0, None
    while True:
        body = get(client, name, limit=limit, offset=offset, orderBy=order, totalResults="true", **params)
        total = body["totalResults"] if total is None else total
        items += body["items"]
        if not body["hasMore"]:
            return items, total
        offset += limit


def served_state(dirty, name, as_of="2026-06-30T23:59:59.999", since=None):
    """What the API should serve: per Id, every row at its latest LastUpdateDate on or before as_of."""
    with (dirty.out / "api" / f"{name}.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))[1:]
    rows = [r for r in rows if r[-1] <= as_of]
    latest = {}
    for r in rows:
        latest[r[0]] = max(latest.get(r[0], ""), r[-1])
    keep = [tuple(r) for r in rows if r[-1] == latest[r[0]] and (since is None or r[-1] > since)]
    return Counter(keep)


def as_tuple(name, item):
    return tuple("" if item[f] is None else item[f] for f in RESOURCES[name].fields)


@pytest.mark.parametrize("name", list(RESOURCES))
def test_paging_complete(api, dirty, name):
    items, total = page_all(api, name)
    assert len(items) == total
    assert Counter(as_tuple(name, i) for i in items) == served_state(dirty, name)


def test_default_limit_and_no_total(api):
    body = get(api, "costCenters")
    assert body["limit"] == 25 and "totalResults" not in body


def test_unordered_without_orderby(api):
    ids = lambda: [r["JeLineId"] for r in get(api, "journalLines", limit=200)["items"]]
    assert ids() != ids()


def test_q_window(api, dirty):
    since, until = "2025-10-31T23:59:59.999", "2026-01-31T23:59:59.999"
    items, total = page_all(api, "journalLines", q=f"LastUpdateDate > '{since}' and LastUpdateDate <= '{until}'")
    expect = served_state(dirty, "journalLines", as_of=until, since=since)
    # The window is applied to the year-end state; for journal lines (never revised) that equals the as-of state.
    assert Counter(as_tuple("journalLines", i) for i in items) == expect and total == sum(expect.values())


def test_as_of(dirty):
    client = TestClient(create_app(dirty.out / "api", "2025-10-31", *AUTH))
    items, _ = page_all(client, "budgetLines")
    assert all(i["LastUpdateDate"] <= "2025-10-31T23:59:59.999" for i in items)
    assert Counter(as_tuple("budgetLines", i) for i in items) == served_state(dirty, "budgetLines", "2025-10-31T23:59:59.999")


def test_latest_version_only(api, dirty):
    """A revised budget line is served once, as its revision."""
    items, _ = page_all(api, "budgetLines")
    ids = Counter(i["BudgetLineId"] for i in items)
    revised = [b for b, n in Counter(r[0] for r in csv.reader((dirty.out / "api" / "budgetLines.csv").open())).items() if n > 1]
    assert revised and all(ids[b] == 1 for b in revised)


def test_auth_and_errors(api):
    path = RESOURCES["workers"].path
    assert api.get(path).status_code == 401
    assert api.get(path, auth=("reader", "wrong")).status_code == 401
    assert api.get(path, params={"limit": 501}, auth=AUTH).status_code == 400
    assert api.get(path, params={"offset": -1}, auth=AUTH).status_code == 400
    assert api.get(path, params={"q": "PersonNumber = 'E1'"}, auth=AUTH).status_code == 400
    assert api.get(path, params={"orderBy": "Nope:asc"}, auth=AUTH).status_code == 400
    assert api.get("/health").json()["as_of"] == "2026-06-30T23:59:59.999"
