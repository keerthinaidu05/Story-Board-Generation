from typing import List, Dict
import os
import json


def _get_client():
    from openai import OpenAI
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise ValueError("OPENAI_API_KEY environment variable is not set")
    return OpenAI(api_key=key)


def _fallback_scenes(story: str) -> List[Dict[str, str]]:
    story = (story or "").strip()
    # Simple 3-scene fallback for when OPENAI_API_KEY is missing.
    # We only use the user story text to keep the app functional.
    parts = [p.strip() for p in story.replace("\n", " ").split(" and ") if p.strip()]
    base = parts[:3] if parts else []
    if not base:
        base = [story or "a scene", story or "another scene", story or "a final scene"]
    # Pad to exactly 3 items to avoid index errors.
    while len(base) < 3:
        base.append(story or "a scene")
    titles = ["Opening", "Turning Point", "Conclusion"]
    return [
        {"id": i + 1, "title": titles[i], "description": f"{base[i]}."}
        for i in range(3)
    ]


def _response_text(response) -> str:
    """
    Best-effort extraction of the assistant's text from the OpenAI Responses API.
    Avoids brittle indexing into response.output[0].content[0].text.
    """
    # Newer SDKs may expose output_text directly.
    text = getattr(response, "output_text", None)
    if isinstance(text, str) and text.strip():
        return text

    # Fallback: walk the response structure and find any `text` field.
    for out in getattr(response, "output", []) or []:
        for c in getattr(out, "content", []) or []:
            maybe_text = getattr(c, "text", None)
            if isinstance(maybe_text, str) and maybe_text.strip():
                return maybe_text

    return ""


def generate_scenes_from_story(story: str) -> List[Dict[str, str]]:
    """
    Use the OpenAI API to split a story into 3-5 concise scene descriptions.
    Returns a list of objects: { "id": int, "title": str, "description": str }.
    """
    prompt = f"""
You are an assistant that breaks a story into clear visual scenes for illustration.

Split the following story into 3 to 5 key scenes.
For each scene, return:
  - id: a 1-based index
  - title: a short title
  - description: 1-2 sentences describing what visually happens

Return ONLY valid JSON OBJECT with a single key "scenes".
Value of "scenes" must be an array of objects with keys "id", "title", "description".

Story:
\"\"\"{story}\"\"\"
"""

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
        scenes = parsed.get("scenes")
        if isinstance(scenes, list):
            return scenes
    except Exception:
        # If OpenAI isn't configured or JSON parsing fails, fall back.
        return _fallback_scenes(story)

    return _fallback_scenes(story)

