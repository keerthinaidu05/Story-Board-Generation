"""
Parse user character input into [{ "name": str, "description": str }, ...].
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List


def parse_characters_field(text: str | None) -> List[Dict[str, str]]:
    """Accept JSON array, or lines like 'Name | desc' / 'Name: desc'."""
    raw = (text or "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            out: List[Dict[str, str]] = []
            for item in data:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name") or item.get("Name") or "").strip()
                desc = str(item.get("description") or item.get("Description") or "").strip()
                if name and desc:
                    out.append({"name": name, "description": desc})
            return out
    except json.JSONDecodeError:
        pass

    out: List[Dict[str, str]] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "|" in line:
            parts = line.split("|", 1)
        elif re.match(r"^[^:\n]+:\s*.+", line):
            parts = line.split(":", 1)
        else:
            continue
        if len(parts) == 2:
            name, desc = parts[0].strip(), parts[1].strip()
            if name and desc:
                out.append({"name": name, "description": desc})
    return out


def normalize_character_cast(
    characters: List[Dict[str, Any]] | None,
    character_description: str | None,
) -> List[Dict[str, str]]:
    """Build a non-empty cast list for the pipeline."""
    if characters:
        cleaned = []
        for c in characters:
            if not isinstance(c, dict):
                continue
            name = str(c.get("name") or "").strip()
            desc = str(c.get("description") or "").strip()
            if name and desc:
                cleaned.append({"name": name, "description": desc})
        if cleaned:
            return cleaned
    desc = (character_description or "").strip()
    if desc:
        return [{"name": "Protagonist", "description": desc}]
    return []
