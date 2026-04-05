"""
Generates strictly valid JSON with cinematic scene prompts (image + video + camera + emotion).
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from app.prompts.prompt_generator import traits_to_string
from app.services.character_parser import extract_character_profile
from app.services.scene_generator import _get_client, _response_text

NEGATIVE_PROMPT = (
    "blurry, distorted face, inconsistent features, extra limbs, low quality, different person"
)
CONSISTENCY_RULES = [
    "same character",
    "consistent face",
    "same hairstyle",
    "same proportions",
]

_SYSTEM_INSTRUCTIONS = """
You are a cinematic prompt engineer for image/video AI (Runway, Pika, SD, etc.).

Output ONLY a single JSON object (no markdown, no code fences, no commentary).

Required top-level keys:
- "character_base": string — one clean paragraph of physical traits distilled from the user's character description (no scene action).
- "style": string — must echo the user's style choice (e.g. cinematic, anime, realistic, cyberpunk).
- "scenes": array of exactly N objects (N = number_of_scenes given by the user).
- "negative_prompt": string — MUST be exactly:
  "blurry, distorted face, inconsistent features, extra limbs, low quality, different person"
- "consistency_rules": array — MUST be exactly these four strings in order:
  "same character", "consistent face", "same hairstyle", "same proportions"

Each object in "scenes" MUST have:
- "scene_number": integer (1..N)
- "title": short cinematic title
- "image_prompt": single string following this pattern:
  "[CHARACTER_BASE], same character, consistent face, same hairstyle, same proportions, [UNIQUE ACTION], [ENVIRONMENT], [EMOTION], [LIGHTING], [CAMERA ANGLE], [STYLE] style"
- "video_prompt": like image_prompt but add clear motion (walking, turning, camera move, etc.)
- "camera_direction": e.g. wide shot slow pan, close-up static, tracking shot, zoom in
- "emotion": one word or short phrase e.g. nervous, determined, relieved

Rules:
- Break the story into sequential phases (setup → build → climax → resolution). Do NOT paste the same story sentence into every scene.
- If the story is short, expand it into distinct cinematic moments.
- Each scene must describe a UNIQUE situation (different action, environment, lighting, camera).
- Do not repeat identical sentence structures across scenes.
- Every image_prompt must include the exact phrases: same character, consistent face, same hairstyle, same proportions
"""


def _clamp_scenes(n: int) -> int:
    return max(4, min(6, int(n)))


def _build_character_base(
    character_description: str, profile: Optional[Dict[str, str]] = None
) -> str:
    profile = profile if profile is not None else extract_character_profile(character_description)
    base = traits_to_string(profile).strip()
    if not base:
        base = (character_description or "").strip()[:500] or "original character design"
    return base


def _ensure_consistency_phrases(image_prompt: str, character_base: str, style: str) -> str:
    req = "same character, consistent face, same hairstyle, same proportions"
    low = image_prompt.lower()
    if req in low:
        return image_prompt
    base = character_base.strip()
    style_tail = f", {style} style" if style and f"{style.lower()} style" not in low else ""
    if not image_prompt.strip():
        return f"{base}, {req}, cinematic moment, dramatic lighting, film still{style_tail}"
    return f"{base}, {req}, {image_prompt}{style_tail}"


def _validate_and_normalize(
    data: Dict[str, Any],
    style: str,
    character_base: str,
    number_of_scenes: int,
) -> Dict[str, Any]:
    n = _clamp_scenes(number_of_scenes)
    cb = str(data.get("character_base") or character_base).strip() or character_base
    out: Dict[str, Any] = {
        "character_base": cb,
        "style": str(data.get("style") or style).strip() or style,
        "negative_prompt": NEGATIVE_PROMPT,
        "consistency_rules": list(CONSISTENCY_RULES),
        "scenes": [],
    }

    raw_scenes = data.get("scenes")
    if not isinstance(raw_scenes, list):
        raw_scenes = []

    for i in range(n):
        s = raw_scenes[i] if i < len(raw_scenes) and isinstance(raw_scenes[i], dict) else {}
        title = str(s.get("title") or f"Scene {i + 1}").strip() or f"Scene {i + 1}"
        img = str(s.get("image_prompt") or "").strip()
        vid = str(s.get("video_prompt") or "").strip()
        cam = str(s.get("camera_direction") or "").strip() or "medium shot, slow push in"
        emo = str(s.get("emotion") or "").strip() or "focused"
        if not img:
            img = _fallback_scene_prompts(out["character_base"], style, i, n, "image")
        else:
            img = _ensure_consistency_phrases(img, out["character_base"], style)
        if not vid:
            vid = _fallback_scene_prompts(out["character_base"], style, i, n, "video")
        out["scenes"].append(
            {
                "scene_number": i + 1,
                "title": title,
                "image_prompt": img,
                "video_prompt": vid,
                "camera_direction": cam,
                "emotion": emo,
            }
        )
    return out


def _phase_title(index: int, total: int) -> str:
    phases = [
        "Setup / introduction",
        "Rising tension",
        "Obstacles intensify",
        "Climax / main action",
        "Immediate aftermath",
        "Resolution / epilogue",
    ]
    if total <= 4:
        pick = [0, 1, 3, 5][:total]
    elif total == 5:
        pick = [0, 1, 2, 3, 5]
    else:
        pick = [0, 1, 2, 3, 4, 5]
    return phases[pick[index]] if index < len(pick) else phases[min(index, len(phases) - 1)]


def _fallback_scene_prompts(
    character_base: str, style: str, index: int, total: int, kind: str
) -> str:
    phase = _phase_title(index, total)
    actions = [
        "studying the horizon, hand on weapon",
        "striding into hostile ground, dust rising",
        "clash at close quarters, sparks and motion blur",
        "kneeling in smoke, breathing hard, victory uncertain",
        "walking away silhouetted against dawn",
        "turning toward camera, eyes locked, slow exhale",
    ]
    envs = [
        "misty ridge at blue hour",
        "war-torn plaza with scattered embers",
        "rain-slick ruins under broken neon",
        "quiet forest clearing with god rays",
        "empty street with drifting ash",
        "rooftop wind with city bokeh",
    ]
    lights = [
        "rim light and soft volumetric fog",
        "harsh side light, deep shadows",
        "neon bounce and rain reflections",
        "warm golden hour key light",
        "cold moonlight fill",
        "dramatic spotlight contrast",
    ]
    cams = [
        "wide establishing shot",
        "low angle medium shot",
        "handheld close-up",
        "slow tracking shot",
        "over-the-shoulder",
        "static close-up",
    ]
    a, e, l, c = actions[index % len(actions)], envs[index % len(envs)], lights[index % len(lights)], cams[
        index % len(cams)
    ]
    emotion = ["tense", "determined", "furious", "exhausted", "relieved", "hopeful"][index % 6]
    base = (
        f"{character_base}, same character, consistent face, same hairstyle, same proportions, "
        f"{phase}: {a}, {e}, {emotion} expression, {l}, {c}, {style} style"
    )
    if kind == "video":
        return (
            f"{base}, camera drifting and following subject, subtle motion in fabric and hair, "
            f"environmental movement (wind, embers, rain), cinematic motion blur"
        )
    return base


def fallback_cinematic_payload(
    story: str,
    character_description: str,
    style: str,
    number_of_scenes: int,
    character_profile: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Always returns a valid cinematic JSON dict (used if LLM output fails or for guarantees)."""
    return _fallback_full_json(
        story, character_description, style, number_of_scenes, character_profile
    )


def _fallback_full_json(
    story: str,
    character_description: str,
    style: str,
    number_of_scenes: int,
    character_profile: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    n = _clamp_scenes(number_of_scenes)
    character_base = _build_character_base(character_description, profile=character_profile)
    story_bits = [p.strip() for p in re.split(r"[\n\.]+", (story or "").strip()) if p.strip()]
    beat_focus = [
        "establishing geography and emotional stakes",
        "rising tension and new complications",
        "obstacles sharpen; momentum builds",
        "main confrontation or decisive action",
        "immediate fallout and shifted reality",
        "resolution, breath, and closing image",
    ]
    scenes: List[Dict[str, Any]] = []
    for i in range(n):
        title = _phase_title(i, n)
        hint = story_bits[i % len(story_bits)] if story_bits else "story moment"
        focus = beat_focus[i] if i < len(beat_focus) else beat_focus[-1]
        img = (
            f"{character_base}, same character, consistent face, same hairstyle, same proportions, "
            f"cinematic beat: {title.lower()} — {focus}; story anchor (do not copy verbatim elsewhere): {hint}, "
            f"unique composition vs other scenes, rich environment, expressive emotion, dramatic lighting, dynamic camera, {style} style"
        )
        vid = (
            f"{img}, motion: character moving through space, camera push or track, "
            f"wind and secondary motion, readable action for video"
        )
        scenes.append(
            {
                "scene_number": i + 1,
                "title": title,
                "image_prompt": img,
                "video_prompt": vid,
                "camera_direction": ["wide shot, slow pan", "tracking shot", "close-up, static", "zoom out reveal"][
                    i % 4
                ],
                "emotion": ["nervous", "determined", "aggressive", "relieved", "hopeful", "stoic"][i % 6],
            }
        )
    return {
        "character_base": character_base,
        "style": style,
        "scenes": scenes,
        "negative_prompt": NEGATIVE_PROMPT,
        "consistency_rules": list(CONSISTENCY_RULES),
    }


def generate_cinematic_json(
    story: str,
    character_description: str,
    style: str,
    number_of_scenes: int = 5,
    character_profile: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Returns a dict matching the strict cinematic JSON schema.
    Uses OpenAI when OPENAI_API_KEY is set; otherwise deterministic fallback.
    """
    n = _clamp_scenes(number_of_scenes)
    character_base = _build_character_base(character_description, profile=character_profile)

    prompt = f"""{_SYSTEM_INSTRUCTIONS}

User inputs:
- number_of_scenes: {n} (produce exactly this many scenes)
- style: {style}
- story:
\"\"\"{story}\"\"\"

- character_description:
\"\"\"{character_description}\"\"\"

Precomputed character_base hint (you may refine but keep it faithful):
\"\"\"{character_base}\"\"\"

Return ONLY the JSON object."""

    try:
        client = _get_client()
        response = client.responses.create(
            model="gpt-4.1-mini",
            input=prompt,
            response_format={"type": "json_object"},
        )
        content = _response_text(response)
        if not content:
            raise ValueError("OpenAI response had no text output")
        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            raise ValueError("Expected JSON object")
        return _validate_and_normalize(parsed, style, character_base, n)
    except Exception:
        return _fallback_full_json(
            story, character_description, style, n, character_profile=character_profile
        )


def ensure_cinematic_dict(
    cinematic: Any,
    story: str,
    character_description: str,
    style: str,
    number_of_scenes: int,
    character_profile: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """If generation returned nothing or invalid data, substitute deterministic payload."""
    if isinstance(cinematic, dict) and isinstance(cinematic.get("scenes"), list):
        if len(cinematic["scenes"]) > 0:
            return cinematic
    return fallback_cinematic_payload(
        story, character_description, style, number_of_scenes, character_profile=character_profile
    )
