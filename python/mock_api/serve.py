"""Run the mock API: `python -m mock_api.serve --as-of 2026-06-30 [--port 8100]`.

Credentials come from .env (ERP_API_USER, ERP_API_PASSWORD). `ApiServer` runs the app in a background
thread for `make rebuild` and the integration tests (EDW's pattern).
"""
from __future__ import annotations

import argparse
import os
import socket
import threading
import time
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

from mock_api.app import create_app
from utilities.config import REPO_ROOT

DEFAULT_STORE = REPO_ROOT / "datasets" / "api"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ApiServer:
    """`with ApiServer(folder, "2025-10-31", user, password) as url:` serves the API until the block ends."""

    def __init__(self, folder: Path, as_of, user: str, password: str, port: int | None = None,
                 host: str = "127.0.0.1", **switches):
        self.host, self.port = host, port or free_port()
        config = uvicorn.Config(create_app(folder, as_of, user, password, **switches), host=host, port=self.port,
                                log_level="warning")
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def __enter__(self) -> str:
        self.thread.start()
        deadline = time.monotonic() + 30
        while not self.server.started:
            if not self.thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError(f"The mock API didn't start on port {self.port}.")
            time.sleep(0.05)
        return self.url

    def __exit__(self, *exc) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=30)


def main() -> None:
    load_dotenv(REPO_ROOT / ".env", override=False)
    p = argparse.ArgumentParser(description="Serve the ERP + HR mock API.")
    p.add_argument("--as-of", required=True, help="a date (end of that day) or an ISO datetime")
    p.add_argument("--store", type=Path, default=DEFAULT_STORE)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8100)
    args = p.parse_args()
    user, password = os.environ.get("ERP_API_USER", ""), os.environ.get("ERP_API_PASSWORD", "")
    if not user or not password:
        raise SystemExit("Set ERP_API_USER and ERP_API_PASSWORD in .env.")
    uvicorn.run(create_app(args.store, args.as_of, user, password), host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
