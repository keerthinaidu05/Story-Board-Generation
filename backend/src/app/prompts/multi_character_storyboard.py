"""
Multi-character story → N scenes → cinematic prompts → image URLs (gpt-image-1 preferred).
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List

from app.services.character_image import generate_scene_image_url, generate_scene_image_url_production
from app.services.scene_generator import _get_client, _response_text

CONSISTENCY = (
    "consistent character appearance: same face, hair, skin tone, body type, and clothing as described"
)
CONTINUITY_RULES = (
    "Continuity lock across scenes: keep wardrobe, colors, accessories, and hairstyle unchanged unless "
    "the story explicitly states a change. If a character is holding an object/animal (for example, a cat), "
    "keep that object in the same hand/arm position and relative placement unless the story explicitly "
    "shows the character moving or putting it down."
)
STRICT_VISUAL_LOCK = (
    "Do not change garment type between scenes (example: full-sleeve shirt must not become a t-shirt). "
    "Do not change sleeve length, neckline, fabric color blocks, or main outfit silhouette unless the story "
    "explicitly says the character changed clothes. Avoid random redesigns."
)
PROP_CONTINUITY_RULE = (
    "For recurring props (for example sweets/candy), keep the same object type, color, size, and packaging "
    "across scenes unless the story explicitly states a change."
)
NO_FUTURE_LEAK_RULE = (
    "Depict only this exact story moment. Do not include future events, future characters, or actions that "
    "happen in later scenes."
)
NO_EXTRA_CHARACTERS_RULE = (
    "Include only the people required for this exact moment. Do not add extra people, bystanders, crowds, "
    "or characters from earlier or later story beats."
)

MAX_DESC_PER_CHARACTER = 420
MAX_ACTION_CHARS = 500
MAX_PARALLEL_IMAGE_JOBS = 6
_IMAGE_CACHE: Dict[str, str] = {}


def _truncate(s: str, max_len: int) -> str:
    s = (s or "").strip()
    if len(s) <= max_len:
        return s
    return s[: max_len - 1].rstrip() + "…"


def _split_story_into_clauses(story: str) -> List[str]:
    """
    Split a story into narrative clauses (events) without mangling order.
    Handles: sentence endings; long unpunctuated text split on new subjects
    (e.g. '...TV a boy opens...', '...hand the old woman goes...').
    """
    text = (story or "").strip()
    if not text:
        return []

    # 1) Sentence-level
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if not sentences:
        sentences = [text]

    clauses: List[str] = []
    for sent in sentences:
        blob = sent.strip()
        if not blob:
            continue
        # 2) Within one long sentence, split before a new clause starting with article + subject
        parts = re.split(
            r"(?<=[\s,;])(?=[aA]\s+(?:boy|girl|young|little|man|woman|child|kid|few|group|couple|someone|some|two|three|the)\b)",
            blob,
        )
        if len(parts) == 1:
            parts = re.split(
                r"\s+(?=[tT]he\s+old\s+(?:man|men|woman|women|lady|boy|girl)\b)",
                blob,
            )
        if len(parts) == 1:
            parts = re.split(
                r"(?<=[\s,;])(?=[tT]he\s+(?:boy|girl|man|woman|child|kid))\b",
                blob,
            )
        for p in parts:
            p = p.strip()
            if p:
                clauses.append(p)

    # Sub-split any clause that still contains a later beat (e.g. "...hand the old woman...")
    _old_subj = r"\s+(?=[tT]he\s+old\s+(?:man|men|woman|women|lady|boy|girl)\b)"
    refined: List[str] = []
    for c in clauses:
        sub = re.split(_old_subj, c.strip())
        if len(sub) > 1:
            refined.extend(s.strip() for s in sub if s.strip())
        else:
            refined.append(c.strip())
    clauses = [c for c in refined if c]

    if len(clauses) <= 1 and len(sentences) == 1:
        # 3) Semicolons / heavy commas (two independent clauses)
        blob = sentences[0]
        semi = [s.strip() for s in re.split(r"\s*;\s*", blob) if s.strip()]
        if len(semi) > 1:
            clauses = semi

    return clauses if clauses else [text]


def _pack_clauses_into_n(clauses: List[str], n: int) -> List[str]:
    """Merge or repeat clauses so we have exactly n contiguous beats."""
    if n <= 0:
        return []
    if not clauses:
        return [""] * n
    if len(clauses) >= n:
        out: List[str] = []
        base = len(clauses) // n
        extra = len(clauses) % n
        start = 0
        for i in range(n):
            take = base + (1 if i < extra else 0)
            seg = " ".join(clauses[start : start + take])
            out.append(seg.strip())
            start += take
        return out
    # Fewer clauses than scenes: split largest clause by commas, else repeat last
    merged = list(clauses)
    while len(merged) < n:
        longest_i = max(range(len(merged)), key=lambda i: len(merged[i]))
        longest = merged[longest_i]
        comma_parts = [p.strip() for p in re.split(r",\s+", longest) if len(p.strip()) > 12]
        if len(comma_parts) >= 2:
            merged.pop(longest_i)
            for j, cp in enumerate(comma_parts):
                merged.insert(longest_i + j, cp)
        else:
            merged.append(merged[-1])
    if len(merged) > n:
        return _pack_clauses_into_n(merged, n)
    return merged[:n]


def _segment_story_into_n_beats(story: str, n: int) -> List[str]:
    """
    Split the user's story into n contiguous text beats so each scene maps to a
    distinct part of the narrative (order preserved; avoids word-chunking long sentences).
    """
    text = (story or "").strip()
    if not text:
        return [f"Scene {i + 1} beat." for i in range(n)]

    clauses = _split_story_into_clauses(text)
    packed = _pack_clauses_into_n(clauses, n)
    return [_truncate(b, 600) if b else _truncate(text, 600) for b in packed]


def _title_from_beat(beat: str, fallback: str) -> str:
    t = (beat or "").strip().replace("\n", " ")
    if not t:
        return fallback
    words = t.split()[:6]
    return " ".join(words) + ("…" if len(t.split()) > 6 else "")


def _cast_names_appearing_in_text(text: str, cast: List[Dict[str, str]]) -> List[str]:
    """Return cast members whose names appear in the beat (substring match, case-insensitive)."""
    blob = (text or "").lower()
    found: List[str] = []
    for c in cast:
        nm = str(c.get("name") or "").strip()
        if len(nm) < 2:
            continue
        if nm.lower() in blob:
            found.append(nm)
    return found


def _beat_implies_two_characters(beat: str) -> bool:
    """Heuristic: pronouns / verbs that usually mean two people in frame."""
    b = (beat or "").lower()
    hints = (
        " spot ",
        " spots ",
        " meet ",
        " sees ",
        " find ",
        " argue ",
        " fight ",
        " kiss ",
        " hug ",
        " with ",
        " together ",
        " both ",
        " they ",
    )
    return any(h in f" {b} " for h in hints)


def _pick_characters_for_beat(
    beat: str,
    cast: List[Dict[str, str]],
    scene_index: int,
    n_scenes: int,
) -> List[str]:
    """
    Prefer characters named in this story beat; otherwise fall back to protagonist
    / midpoint two-shot for duo stories.
    """
    names = [c["name"] for c in cast if c.get("name")]
    if not names:
        return []
    main = names[0]
    in_text = _cast_names_appearing_in_text(beat, cast)
    if len(in_text) >= 2:
        return in_text[:4]
    if len(in_text) == 1:
        only = in_text[0]
        if only != main and _beat_implies_two_characters(beat):
            return [main, only]
        return [only]
    antagonist = names[1] if len(names) > 1 else None
    if antagonist and scene_index == n_scenes // 2:
        return [main, antagonist]
    return [main]


def _infer_human_count_from_action(action_text: str) -> int | None:
    """
    Estimate visible humans from role words in the beat text.
    This helps single-character mode follow multi-person story moments.
    """
    text = (action_text or "").lower()
    if not text:
        return None

    # Generic human-role detector (works for many story styles, not one testcase).
    noun_pattern = (
        r"\b("
        r"man|men|woman|women|person|people|boy|boys|girl|girls|child|children|kid|kids|"
        r"teen|teenager|adult|elder|elderly|gentleman|lady|mother|father|mom|dad|"
        r"grandmother|grandfather|grandma|grandpa|wife|husband|son|daughter|friend|"
        r"teacher|student|doctor|nurse|police|officer|guard|chef|waiter|waitress|driver"
        r")\b"
    )
    quant_map = {
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
        "nine": 9,
        "ten": 10,
    }

    # 1) Explicit numeric count like "3 people" / "two men"
    m_num = re.search(rf"\b(\d+|{'|'.join(quant_map.keys())})\s+{noun_pattern}", text)
    if m_num:
        raw = m_num.group(1)
        if raw.isdigit():
            return max(1, int(raw))
        return quant_map.get(raw, None)

    # 2) Count distinct person nouns mentioned.
    nouns = [m.group(1) for m in re.finditer(noun_pattern, text)]
    if not nouns:
        return None
    unique = set(nouns)
    if any(k in text for k in (" and ", " with ", " together ", " both ")):
        return max(2, len(unique))
    return max(1, len(unique))


def _infer_roles_from_beat(beat: str) -> List[str]:
    """Ordered actor phrases mentioned in this beat (generic, story-agnostic)."""
    text = (beat or "").lower()
    if not text:
        return []
    noun_pattern = (
        r"(?:man|men|woman|women|person|people|boy|boys|girl|girls|child|children|kid|kids|"
        r"teen|teenager|adult|elder|elderly|gentleman|lady|mother|father|mom|dad|"
        r"grandmother|grandfather|grandma|grandpa|wife|husband|son|daughter|friend|"
        r"teacher|student|doctor|nurse|police|officer|guard|chef|waiter|waitress|driver)"
    )
    # Capture short noun phrases like "an old woman", "the young boy".
    phrase_pattern = rf"\b(?:a|an|the)\s+(?:\w+\s+){{0,2}}{noun_pattern}\b"
    matches: List[tuple[int, str]] = []
    for m in re.finditer(phrase_pattern, text):
        phrase = re.sub(r"\s+", " ", m.group(0)).strip()
        matches.append((m.start(), phrase))
    # Fallback to bare nouns if no phrase found.
    if not matches:
        for m in re.finditer(rf"\b{noun_pattern}\b", text):
            matches.append((m.start(), m.group(0).strip()))

    matches.sort(key=lambda x: x[0])
    out: List[str] = []
    seen: set[str] = set()
    for _, label in matches:
        if label in seen:
            continue
        seen.add(label)
        out.append(label)
    return out[:6]


def _match_cast_for_roles(beat: str, roles: List[str], cast: List[Dict[str, str]]) -> List[str]:
    """Map actor phrases to cast entries using names in beat + description keyword overlap."""
    if not cast or not roles:
        return []
    beat_l = (beat or "").lower()
    used: set[str] = set()
    out: List[str] = []
    for role in roles:
        kws = tuple(w for w in re.split(r"\s+", role) if w)
        best: str | None = None
        for c in cast:
            nm = str(c.get("name") or "").strip()
            if not nm or nm in used:
                continue
            if nm.lower() in beat_l:
                best = nm
                break
            desc = (c.get("description") or "").lower()
            if any(k in desc for k in kws):
                best = nm
                break
        if best:
            used.add(best)
            out.append(best)
    return out


def _resolve_characters_for_beat(beat: str, cast: List[Dict[str, str]]) -> List[str]:
    """
    Characters visible in this beat only — never merge people from other beats.
    Prefer cast names literally present in the beat; else infer roles and match cast.
    """
    if not cast:
        return []
    in_text = _cast_names_appearing_in_text(beat, cast)
    if in_text:
        return in_text[:5]
    roles = _infer_roles_from_beat(beat)
    if not roles:
        return [cast[0]["name"]]
    if len(cast) == 1:
        return [cast[0]["name"]]
    matched = _match_cast_for_roles(beat, roles, cast)
    if matched:
        return matched[:5]
    n = min(len(roles), len(cast))
    return [cast[i]["name"] for i in range(n)]


def _plan_scenes_with_llm(
    story: str,
    cast: List[Dict[str, str]],
    n: int,
    style: str,
) -> List[Dict[str, Any]]:
    names = [c["name"] for c in cast]
    cast_json = json.dumps(cast, ensure_ascii=False)
    prompt = f"""You are a film storyboard director. Split the story into EXACTLY {n} sequential scenes.

CAST (use these exact names when assigning characters):
{cast_json}

STORY:
\"\"\"{story}\"\"\"

STYLE HINT: {style}

Return ONLY valid JSON with key "scenes" — an array of exactly {n} objects, each with:
- "scene_number": integer 1..{n}
- "title": short unique title (no two scenes share the same title)
- "character_names": array of names from the cast present in this scene (1 or more)
- "action": specific visible action
- "environment": setting / background
- "emotion": mood
- "camera_angle": one of: wide shot, close-up, tracking shot, medium shot, low angle

Rules:
- Scene 1 is ONLY the first story beat; do not put later events or characters into scene 1.
- Each scene must be ONE distinct moment — only characters who act or appear in that moment belong in "character_names".
- Do not add people who belong to a different beat (no mixing scenes).
- Only use names from the cast list.
- Each "action" MUST describe a concrete moment that happens in the STORY (paraphrase is fine); do not invent unrelated events.
- "environment" MUST match the place/time implied by that moment in the STORY.
- Keep strict chronology: scene i must not depict actions/characters that first appear in scene i+1 or later.
- If the story has sequential events (for example "A happens, then B, then C"), map one event per scene in order.
"""

    try:
        client = _get_client()
        response = client.responses.create(
            model="gpt-4.1-mini",
            input=prompt,
            response_format={"type": "json_object"},
        )
        text = _response_text(response)
        if not text:
            raise ValueError("empty response")
        data = json.loads(text)
        scenes = data.get("scenes")
        if isinstance(scenes, list) and len(scenes) == n:
            return scenes
    except Exception:
        pass
    return _fallback_plan(story, cast, n)


def _fallback_plan(story: str, cast: List[Dict[str, str]], n: int) -> List[Dict[str, Any]]:
    beats = _segment_story_into_n_beats(story, n)
    scenes: List[Dict[str, Any]] = []
    for i in range(n):
        beat = beats[i] if i < len(beats) else (story or "").strip()
        beat = _truncate(beat, 600)
        t = _title_from_beat(beat, f"Scene {i + 1}")
        ch = _pick_characters_for_beat(beat, cast, i, n)
        scenes.append(
            {
                "scene_number": i + 1,
                "title": t,
                "character_names": ch,
                "action": _truncate(beat, MAX_ACTION_CHARS),
                "environment": f"setting consistent with this story moment: {_truncate(beat, 120)}",
                "emotion": "matching the tone of this story beat",
                "camera_angle": ["wide shot", "close-up", "tracking shot", "medium shot"][i % 4],
            }
        )
    return scenes


def _lookup_descriptions(cast: List[Dict[str, str]]) -> Dict[str, str]:
    return {c["name"]: c["description"] for c in cast}


def build_image_prompt(
    scene: Dict[str, Any],
    desc_by_name: Dict[str, str],
    style: str,
) -> str:
    """
    Image models attend strongly to the start of the prompt. Order: story beat,
    then locked-in character looks, then setting/camera/style.
    """
    raw_names = scene.get("character_names") or []
    if not isinstance(raw_names, list):
        raw_names = []
    names = [str(x).strip() for x in raw_names if str(x).strip()]
    action = _truncate(str(scene.get("action") or "").strip(), MAX_ACTION_CHARS)
    env_ = _truncate(str(scene.get("environment") or "").strip(), 320)
    emotion = _truncate(str(scene.get("emotion") or "").strip(), 120)
    cam = str(scene.get("camera_angle") or "wide shot").strip()
    st = (style or "cinematic").strip()

    if not names:
        names = list(desc_by_name.keys())[:1] or ["Lead"]

    role_phrases = _infer_roles_from_beat(action)
    role_clause = ""
    if role_phrases:
        role_clause = (
            f" Visible people in this shot only (match the story): {', '.join(role_phrases)}. "
            f"{NO_EXTRA_CHARACTERS_RULE} "
        )

    story_beat = (
        f"Story moment to depict: {action}. {role_clause}".strip()
        if action
        else "Cinematic story moment."
    )

    char_lines: List[str] = []
    for nm in names:
        raw = desc_by_name.get(nm, nm)
        desc = _truncate(str(raw), MAX_DESC_PER_CHARACTER)
        char_lines.append(f'{nm}: {desc}; {CONSISTENCY}')

    characters_block = " ".join(char_lines)

    tail = (
        f"Setting: {env_}. Mood: {emotion}. {cam}. Cinematic lighting. "
        f"{st} style storyboard frame. {CONTINUITY_RULES} {STRICT_VISUAL_LOCK} "
        f"{PROP_CONTINUITY_RULE} {NO_FUTURE_LEAK_RULE} {NO_EXTRA_CHARACTERS_RULE} "
        f"Single coherent image, no collage. No text, no watermark."
    )

    # One subject vs ensemble — keep names explicit and lock human count.
    inferred_count = _infer_human_count_from_action(action)
    expected_count = inferred_count if inferred_count is not None else len(names)
    if len(names) == 1:
        if expected_count <= 1:
            return (
                f"{story_beat} Character in frame ({names[0]}) — {characters_block} "
                f"Show exactly one human person in the frame. Do not add any other people, "
                f"men, women, children, crowds, or background humans. {tail}"
            )
        return (
            f"{story_beat} Character in frame ({names[0]}) — {characters_block} "
            f"Show exactly {expected_count} human people in frame according to this story moment. "
            f"Do not add extra background humans beyond those required for this moment. {tail}"
        )

    who = ", ".join(names)
    human_count = expected_count if expected_count > 0 else len(names)
    return (
        f"{story_beat} Characters in this shot ({who}) — {characters_block} "
        f"Show exactly {human_count} human people in frame, matching only these named characters. "
        f"They belong to the same scene. {tail}"
    )


def _valid_cast_names(cast: List[Dict[str, str]]) -> set[str]:
    return {str(c["name"]).strip() for c in cast if c.get("name")}


def _normalize_scene_for_sync(
    scene: Dict[str, Any],
    valid_names: set[str],
    cast: List[Dict[str, str]],
    beat_by_number: Dict[int, str],
) -> None:
    """Align each scene to one story beat: action text + only characters in that beat."""
    by_lower = {c["name"].lower(): c["name"] for c in cast if c.get("name")}

    try:
        sn = int(scene.get("scene_number"))
    except (TypeError, ValueError):
        return

    beat = beat_by_number.get(sn, "").strip()
    if beat:
        scene["action"] = _truncate(beat, MAX_ACTION_CHARS)
    act = str(scene.get("action") or "").strip()

    resolved = _resolve_characters_for_beat(act, cast)
    fixed: List[str] = []
    for nm in resolved:
        if nm in valid_names:
            fixed.append(nm)
        else:
            low = nm.lower()
            if low in by_lower:
                fixed.append(by_lower[low])
    if not fixed and cast:
        fixed = [cast[0]["name"]]
    scene["character_names"] = fixed[:5]


def run_multi_character_pipeline(
    story: str,
    cast: List[Dict[str, str]],
    style: str,
    number_of_scenes: int,
    include_prompts: bool,
) -> Dict[str, Any]:
    n = max(1, min(10, int(number_of_scenes)))
    if not cast:
        return {"images": []}

    scenes = _plan_scenes_with_llm(story, cast, n, style)
    desc_by = _lookup_descriptions(cast)
    valid_names = _valid_cast_names(cast)
    story_beats = _segment_story_into_n_beats(story, n)
    beat_by_number = {i + 1: story_beats[i] for i in range(len(story_beats))}

    for scene in scenes:
        if isinstance(scene, dict):
            _normalize_scene_for_sync(scene, valid_names, cast, beat_by_number)

    jobs: List[Dict[str, Any]] = []
    for scene in scenes:
        if not isinstance(scene, dict):
            continue
        sn = scene.get("scene_number")
        try:
            sn = int(sn)
        except (TypeError, ValueError):
            continue
        title = str(scene.get("title") or f"Scene {sn}").strip()
        names = scene.get("character_names")
        if not isinstance(names, list):
            names = []
        names = [str(x).strip() for x in names if str(x).strip()]
        prompt = build_image_prompt(scene, desc_by, style)
        jobs.append(
            {
                "scene_number": sn,
                "title": title,
                "characters": names,
                "prompt": prompt,
            }
        )

    images: List[Dict[str, Any]] = []
    max_workers = max(1, min(MAX_PARALLEL_IMAGE_JOBS, len(jobs)))
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        future_to_job = {}
        for job in jobs:
            prompt = job["prompt"]
            cached = _IMAGE_CACHE.get(prompt)
            if cached:
                row: Dict[str, Any] = {
                    "scene_number": job["scene_number"],
                    "title": job["title"],
                    "image_url": cached,
                    "characters": job["characters"],
                }
                if include_prompts:
                    row["prompt"] = prompt
                images.append(row)
                continue
            future_to_job[ex.submit(generate_scene_image_url_production, prompt)] = job

        for fut in as_completed(future_to_job):
            job = future_to_job[fut]
            prompt = job["prompt"]
            try:
                image_url = fut.result()
            except Exception:
                image_url = generate_scene_image_url(prompt, prefer_openai=False)
            _IMAGE_CACHE[prompt] = image_url
            row = {
                "scene_number": job["scene_number"],
                "title": job["title"],
                "image_url": image_url,
                "characters": job["characters"],
            }
            if include_prompts:
                row["prompt"] = prompt
            images.append(row)

    images.sort(key=lambda x: x["scene_number"])
    return {"images": images}
