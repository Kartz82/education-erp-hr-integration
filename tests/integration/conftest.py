"""Integration fixtures (04-test-plan.md § 1): each scenario gets its own database, restored from an
EDW-loaded base, so tests never share state. `loaded` is the real year, one full batch as of year end.
"""
from __future__ import annotations

import os

import pytest

from it_helpers import YEAR_END, fresh_db, run_batch


@pytest.fixture(scope="session")
def loaded(dirty):
    settings = fresh_db("Full")
    batch = run_batch(settings, dirty.out / "api", "full", YEAR_END)
    return {"settings": settings, "out": dirty.out, "manifest": dirty.manifest, "batch": batch,
            "store": dirty.out / "api"}


@pytest.fixture
def no_fault():
    os.environ.pop("ERP_FAIL_AT_STEP", None)
    yield
    os.environ.pop("ERP_FAIL_AT_STEP", None)
