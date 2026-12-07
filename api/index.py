"""Vercel Serverless FastAPI entrypoint for HACKIOL Terminal & Vista Clara."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
IOL_TERMINAL_DIR = ROOT_DIR / "antigravity IDE" / "iol_terminal"

if str(IOL_TERMINAL_DIR) not in sys.path:
    sys.path.insert(0, str(IOL_TERMINAL_DIR))

from terminal_server import app  # noqa: E402, F401
