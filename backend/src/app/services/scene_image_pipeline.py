"""
Story + cast → planned scenes → cinematic prompts → image URLs (gpt-image-1 preferred).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.prompts.multi_character_storyboard import run_multi_character_pipeline
from app.services.characters_input import normalize_character_cast


def run_scene_image_pipeline(
    story: str,
    character_description: Optional[str],
    style: str,
    number_of_scenes: int,
    include_prompts: bool,
    characters: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Returns { "images": [ { "scene_number", "title", "image_url", "characters", "prompt"? } ] }.
    """
    cast = normalize_character_cast(characters, character_description)
    if not cast:
        raise ValueError("Provide at least one character (characters[] or character_description).")
    return run_multi_character_pipeline(
        story,
        cast,
        style,
        number_of_scenes,
        include_prompts,
    )
