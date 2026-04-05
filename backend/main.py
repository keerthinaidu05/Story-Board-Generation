"""
Uvicorn entry: `uvicorn main:app` from the `backend/` directory.
Application code lives under `src/app/`.
"""
import sys
from pathlib import Path

_root = Path(__file__).resolve().parent
_src = _root / "src"
if str(_src) not in sys.path:
    sys.path.insert(0, str(_src))

from app.main import app  # noqa: E402

__all__ = ["app"]
