"""Shared fixtures. The generator runs at most once per pytest session per mode."""
import pytest
from dotenv import load_dotenv

from utilities.config import REPO_ROOT

load_dotenv(REPO_ROOT / ".env", override=False)

from gen_helpers import run_generator  # noqa: E402  (after .env, so EDW_LANDING_DIR is known)


@pytest.fixture(scope="session")
def dirty(tmp_path_factory):
    return run_generator(tmp_path_factory.mktemp("dirty"))


@pytest.fixture(scope="session")
def clean(tmp_path_factory):
    return run_generator(tmp_path_factory.mktemp("clean"), clean=True)
