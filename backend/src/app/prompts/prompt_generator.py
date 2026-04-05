from typing import List, Dict


PROMPT_TEMPLATE = (
    "[{traits}], in a scene where [{scene_description}], style: [{style}], "
    "cinematic lighting, highly detailed"
)


def traits_to_string(character_profile: Dict[str, str]) -> str:
    parts = []
    gender = character_profile.get("gender") or ""
    age = character_profile.get("age") or ""
    hair = character_profile.get("hair") or ""
    eyes = character_profile.get("eyes") or ""
    clothing = character_profile.get("clothing") or ""
    unique = character_profile.get("unique_features") or ""

    for value in [gender, age, hair, eyes, clothing, unique]:
        if value:
            parts.append(value)
    return ", ".join(parts)


def generate_prompts_for_scenes(
    scenes: List[Dict[str, str]], character_profile: Dict[str, str], style: str
) -> List[Dict[str, str]]:
    traits_str = traits_to_string(character_profile)
    prompts = []
    for scene in scenes:
        scene_desc = scene.get("description", "")
        full_prompt = PROMPT_TEMPLATE.format(
            traits=traits_str, scene_description=scene_desc, style=style
        )
        prompts.append(
            {
                "scene_id": scene.get("id"),
                "scene_title": scene.get("title"),
                "scene_description": scene_desc,
                "prompt": full_prompt,
            }
        )
    return prompts

