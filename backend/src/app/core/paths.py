"""Filesystem roots for config and env file discovery."""

from pathlib import Path

# backend/src/app/core/paths.py → backend/
BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent.parent
