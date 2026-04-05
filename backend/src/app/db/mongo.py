import json
import os
from pathlib import Path
from typing import Any

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "character_consistency")
USE_MEMORY_DB = os.getenv("USE_MEMORY_DB", "").lower() in ("1", "true", "yes")

_client = None
_collections: dict = {}  # collection_name -> list of docs
_FALLBACK_PATH = Path(__file__).resolve().parent / "users_fallback.json"


def _load_fallback() -> None:
    global _collections
    try:
        if _FALLBACK_PATH.exists():
            with open(_FALLBACK_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                _collections = loaded
    except Exception:
        _collections = {}


def _persist_fallback() -> None:
    try:
        with open(_FALLBACK_PATH, "w", encoding="utf-8") as f:
            json.dump(_collections, f, ensure_ascii=True)
    except Exception:
        pass


_load_fallback()


class _MemoryCollection:
    """In-memory collection that mimics pymongo find_one/insert_one for users."""

    def __init__(self, name: str):
        self._name = name
        if name not in _collections:
            _collections[name] = []
        self._docs = _collections[name]

    def find_one(self, query: dict) -> dict | None:
        if "$or" in query:
            for cond in query["$or"]:
                for doc in self._docs:
                    if all(doc.get(k) == v for k, v in cond.items()):
                        return dict(doc)
            return None
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in query.items()):
                return dict(doc)
        return None

    def insert_one(self, document: dict) -> Any:
        import uuid

        doc = dict(document)
        doc["_id"] = str(uuid.uuid4())
        self._docs.append(doc)
        _persist_fallback()
        return type("Result", (), {"inserted_id": doc["_id"]})()


class _MemoryDB:
    def __init__(self, name: str):
        self._name = name

    def __getitem__(self, collection_name: str):
        return _MemoryCollection(collection_name)


_fallback_memory = False


def get_db():
    global _client, _fallback_memory
    if USE_MEMORY_DB or _fallback_memory:
        return _MemoryDB(MONGODB_DB_NAME)
    try:
        from pymongo import MongoClient

        if _client is None:
            _client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=3000)
            _client.admin.command("ping")
        return _client[MONGODB_DB_NAME]
    except Exception:
        _fallback_memory = True
        return _MemoryDB(MONGODB_DB_NAME)
