"""Vercel entry point: every /api/* request is rewritten here (vercel.json) and served by the
FastAPI app in backend/app."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.main import app  # noqa: F401
