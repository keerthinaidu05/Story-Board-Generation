from typing import Dict
import os
import json


def _get_client():
    from openai import OpenAI
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise ValueError("OPENAI_API_KEY environment variable is not set")
    return OpenAI(api_key=key)


def _fallback_character_profile(raw_description: str) -> Dict[str, str]:
    # Minimal fallback to keep the UI working even without OpenAI.
    return {
        "gender": "",
        "age": "",
        "hair": "",
        "eyes": "",
        "clothing": "",
        "unique_features": (raw_description or "").strip(),
    }


def _response_text(response) -> str:
    """
    Best-effort extraction of the assistant's text from the OpenAI Responses API.
    Avoids brittle indexing into response.output[0].content[0].text.
    """
    text = getattr(response, "output_text", None)
    if isinstance(text, str) and text.strip():
        return text

    for out in getattr(response, "output", []) or []:
        for c in getattr(out, "content", []) or []:
            maybe_text = getattr(c, "text", None)
            if isinstance(maybe_text, str) and maybe_text.strip():
                return maybe_text

    return ""


def extract_character_profile(raw_description: str) -> Dict[str, str]:
    prompt = f"""
You are an assistant that extracts structured character traits from a natural language description.

Return a JSON object with the following keys:
  "gender", "age", "hair", "eyes", "clothing", "unique_features"

Description:
\"\"\"{raw_description}\"\"\"

Respond with ONLY valid JSON, no extra text.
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

        data = json.loads(content)

        # Ensure all expected keys exist
        default_keys = ["gender", "age", "hair", "eyes", "clothing", "unique_features"]
        for key in default_keys:
            data.setdefault(key, "")
        return data
    except Exception:
        return _fallback_character_profile(raw_description)

