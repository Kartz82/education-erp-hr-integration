"""Run the generator into a temporary folder (shared by unit and integration tests)."""
from __future__ import annotations

import os
from pathlib import Path

from generator.generate import DEFAULT_CONFIG, generate

EDW_LANDING = Path(os.environ.get("EDW_LANDING_DIR", "../enterprise-education-data-warehouse/datasets/landing"))


def run_generator(out: Path, clean: bool = False, config: Path = DEFAULT_CONFIG):
    return generate(out, config, EDW_LANDING, clean)
