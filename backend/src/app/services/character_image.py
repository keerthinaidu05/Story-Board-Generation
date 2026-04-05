"""
Character portrait URL for UI preview: OpenAI DALL·E 3 when configured, else Pollinations.

Optional: Nano Banana 2-compatible HTTP API (e.g. banana2api.com) via NANO_BANANA_API_KEY —
typically includes free starter credits after signup, not unlimited free use.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.paths import BACKEND_ROOT


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 60.0,
) -> Optional[Dict[str, Any]]:
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    h = {"Accept": "application/json"}
    if headers:
        h.update(headers)
    if data is not None:
        h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode()
            return json.loads(raw) if raw.strip() else None
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None


def _nano_banana_image_url(prompt: str) -> Optional[str]:
    """
    Nano Banana 2-style API: POST /api/generate, poll GET /api/status until SUCCESS.
    Default base https://banana2api.com — override with NANO_BANANA_API_BASE.
    """
    key = (os.getenv("NANO_BANANA_API_KEY") or os.getenv("BANANA2_API_KEY") or "").strip()
    if not key:
        return None
    base = (os.getenv("NANO_BANANA_API_BASE") or "https://banana2api.com").rstrip("/")
    aspect = (os.getenv("NANO_BANANA_ASPECT_RATIO") or "16:9").strip()
    resolution = (os.getenv("NANO_BANANA_RESOLUTION") or "1k").strip().lower()
    if resolution not in ("1k", "2k", "4k"):
        resolution = "1k"
    poll_timeout = float(os.getenv("NANO_BANANA_POLL_TIMEOUT") or "120")
    interval = float(os.getenv("NANO_BANANA_POLL_INTERVAL") or "2.5")

    text = (prompt or "").strip() or "cinematic scene, high quality"
    gen = _http_json(
        f"{base}/api/generate",
        method="POST",
        payload={
            "prompt": text[:20000],
            "type": "text-to-image",
            "aspect_ratio": aspect,
            "resolution": resolution,
            "output_format": "png",
        },
        headers={"Authorization": f"Bearer {key}"},
        timeout=60.0,
    )
    if not gen or not isinstance(gen, dict):
        return None
    code = gen.get("code")
    err = {401, 402, 400, 404, 500, "401", "402", "400", "404", "500"}
    if code in err:
        return None
    data = gen.get("data")
    if not isinstance(data, dict):
        return None
    task_id = data.get("task_id")
    if not task_id:
        return None

    deadline = time.monotonic() + max(15.0, poll_timeout)
    while time.monotonic() < deadline:
        q = urllib.parse.urlencode({"task_id": task_id})
        st = _http_json(
            f"{base}/api/status?{q}",
            method="GET",
            headers={"Authorization": f"Bearer {key}"},
            timeout=45.0,
        )
        if not st or not isinstance(st, dict):
            time.sleep(interval)
            continue
        inner = st.get("data")
        if not isinstance(inner, dict):
            time.sleep(interval)
            continue
        status = (inner.get("status") or "").upper()
        if status == "FAILED":
            return None
        if status == "SUCCESS":
            resp = inner.get("response")
            if isinstance(resp, list) and resp:
                first = resp[0]
                if isinstance(first, str) and first.startswith(("http://", "https://")):
                    return first
            return None
        time.sleep(interval)
    return None


def _portrait_prompt(character_base: str, style: str) -> str:
    base = (character_base or "").strip()[:3500]
    st = (style or "cinematic").strip()
    return (
        f"Single character portrait, one subject, centered, full body or three-quarter view, "
        f"{st} style, highly detailed, professional lighting, soft neutral background. "
        f"Character description: {base}. "
        f"No text, no watermark, no border, no duplicate faces."
    )


def _gpt_refine_portrait_prompt(character_base: str, style: str, base_prompt: str) -> str:
    """
    Uses `gpt-5.4-nano` to refine the final image prompt string.
    Falls back to `base_prompt` if anything fails.
    """
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return base_prompt

    try:
        from openai import OpenAI

        text_model = (os.getenv("OPENAI_TEXT_MODEL") or "gpt-5.4-nano").strip()
        client = OpenAI(api_key=key)

        refine_input = {
            "character_base": (character_base or "").strip(),
            "style": (style or "cinematic").strip(),
            "base_prompt": (base_prompt or "").strip(),
        }

        response = client.responses.create(
            model=text_model,
            input=(
                "You are a prompt engineer for text-to-image generation.\n\n"
                "Given the character description and style, rewrite the prompt so it is optimized for portrait generation.\n"
                "Requirements:\n"
                "- Single character portrait, one subject, centered, full body or three-quarter view\n"
                "- Must preserve the character identity details from `character_base`\n"
                "- Include professional lighting + soft neutral background\n"
                "- No text, no watermark, no border, no duplicate faces\n"
                "- Output ONLY JSON in this exact shape: {\"image_prompt\": \"...\"}\n\n"
                f"{json.dumps(refine_input)}"
            ),
            response_format={"type": "json_object"},
        )

        # Best-effort extraction: match how other files do it.
        text = getattr(response, "output_text", None)
        if isinstance(text, str) and text.strip():
            parsed = json.loads(text)
        else:
            # Fallback: walk structure and find a string
            parsed = None
            for out in getattr(response, "output", []) or []:
                for c in getattr(out, "content", []) or []:
                    maybe_text = getattr(c, "text", None)
                    if isinstance(maybe_text, str) and maybe_text.strip():
                        try:
                            parsed = json.loads(maybe_text)
                        except Exception:
                            parsed = None
                        break
                if parsed is not None:
                    break

        if isinstance(parsed, dict):
            img_prompt = parsed.get("image_prompt")
            if isinstance(img_prompt, str) and img_prompt.strip():
                return img_prompt.strip()
    except Exception:
        pass

    return base_prompt


def _image_url_to_data_uri(url: str, timeout: float = 45.0) -> Optional[str]:
    """
    Convert a remote image URL into a stable data URI for consistent frontend rendering.
    """
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        return None
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            blob = resp.read()
            ctype = resp.headers.get("Content-Type") or "image/png"
        if not blob:
            return None
        import base64

        b64 = base64.b64encode(blob).decode("ascii")
        return f"data:{ctype};base64,{b64}"
    except Exception:
        return None


def _read_key_from_env_file(path: Path, key_name: str) -> Optional[str]:
    if not path.exists():
        return None
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() != key_name:
                continue
            value = v.strip().strip('"').strip("'")
            if value:
                return value
    except Exception:
        return None
    return None


def _resolve_openai_api_key() -> str:
    """
    Resolve OpenAI key robustly across runtime environments.
    Priority:
    1) process env
    2) backend/.env
    3) backend/.env.example (as user requested in this project)
    """
    key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if key:
        return key

    base_dir = BACKEND_ROOT
    for file_name in (".env", ".env.example"):
        k = _read_key_from_env_file(base_dir / file_name, "OPENAI_API_KEY")
        if k:
            # Cache in process env for subsequent calls
            os.environ["OPENAI_API_KEY"] = k
            return k
    return ""


def _pollinations_url(prompt: str) -> str:
    # Pollinations URLs can fail when prompts are too long after encoding.
    # Keep a concise, deterministic fallback prompt for reliable image fetch.
    compact = re.sub(r"\s+", " ", (prompt or "").strip())
    compact = re.sub(r"[^a-zA-Z0-9 ,.\-]", " ", compact)
    compact = compact[:420].strip() or "cinematic storyboard scene, detailed, consistent character"
    q = urllib.parse.quote(compact)
    return f"https://image.pollinations.ai/prompt/{q}?width=768&height=768&nologo=true"


def _stable_image_src(url: str) -> str:
    """
    Prefer a data URI to avoid broken/expired remote URLs in frontend rendering.
    Falls back to original URL if fetch/encoding fails.
    """
    data_uri = _image_url_to_data_uri(url)
    return data_uri or url


def generate_scene_image_url_production(image_prompt: str) -> str:
    """
    Production path: OpenAI image models (if configured), then optional Nano Banana 2 API,
    then Pollinations URL fallback.
    """
    prompt = (image_prompt or "").strip() or "cinematic scene, high quality, detailed"
    key = os.getenv("OPENAI_API_KEY")
    if key:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=key)
            for model in ("gpt-image-1", "gpt-image-1-mini", "dall-e-3"):
                try:
                    kwargs: Dict[str, Any] = {
                        "model": model,
                        "prompt": prompt[:4000],
                        "n": 1,
                    }
                    if model.startswith("dall-e"):
                        kwargs["size"] = "1024x1024"
                        kwargs["quality"] = "standard"
                    else:
                        kwargs["size"] = "1024x1024"
                    r = client.images.generate(**kwargs)
                    d = r.data[0]
                    url = getattr(d, "url", None)
                    if url:
                        return _stable_image_src(url)
                    b64 = getattr(d, "b64_json", None)
                    if b64:
                        return f"data:image/png;base64,{b64}"
                except Exception:
                    continue
        except Exception:
            pass

    nb = _nano_banana_image_url(prompt)
    if nb:
        return _stable_image_src(nb)

    return _stable_image_src(_pollinations_url(prompt))


def generate_scene_image_url(image_prompt: str, prefer_openai: bool = False) -> str:
    """
    One scene image URL from a full image_prompt string.
    Default: Pollinations (fast, no key). If prefer_openai and OPENAI_API_KEY: DALL·E 3.
    """
    prompt = (image_prompt or "").strip()
    if not prompt:
        prompt = "cinematic scene, high quality, detailed"
    key = os.getenv("OPENAI_API_KEY")
    if prefer_openai and key:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=key)
            r = client.images.generate(
                model="dall-e-3",
                prompt=prompt[:4000],
                size="1024x1024",
                quality="standard",
                n=1,
            )
            url = r.data[0].url
            if url:
                return url
        except Exception:
            pass
    return _pollinations_url(prompt)


def get_character_preview_image(character_base: str, style: str) -> Dict[str, Any]:
    """
    Returns { "url": str, "source": "openai" | "pollinations" }.
    Always returns a URL suitable for <img src>.
    """
    base_prompt = _portrait_prompt(character_base, style)
    key = _resolve_openai_api_key()

    # 1) Strict path: use OpenAI only for portrait generation.
    # We intentionally do not fall back to unrelated/random providers because
    # the UI requirement is "exact image from character description".
    prompt = base_prompt
    if not key:
        raise ValueError(
            "OPENAI_API_KEY is not set. Configure backend/.env with a valid key to generate character images."
        )

    prompt = _gpt_refine_portrait_prompt(character_base, style, base_prompt)

    try:
        from openai import OpenAI

        client = OpenAI(api_key=key)
        image_model = (os.getenv("OPENAI_IMAGE_MODEL") or "gpt-image-1").strip()
        kwargs: Dict[str, Any] = {
            "model": image_model,
            "prompt": prompt[:4000],
            "size": "1024x1024",
            "n": 1,
        }
        if image_model.startswith("dall-e"):
            kwargs["quality"] = "standard"

        r = client.images.generate(**kwargs)
        d = r.data[0]
        b64 = getattr(d, "b64_json", None)
        if b64:
            return {"url": f"data:image/png;base64,{b64}", "source": "openai"}
        url = getattr(d, "url", None)
        if url:
            data_uri = _image_url_to_data_uri(url)
            if data_uri:
                return {"url": data_uri, "source": "openai"}
            # Final fallback if URL fetch is blocked; still return OpenAI output URL.
            return {"url": url, "source": "openai"}
        raise ValueError("OpenAI image API returned no usable image URL.")
    except Exception as e:
        raise ValueError(f"OpenAI image generation failed: {str(e)}")
