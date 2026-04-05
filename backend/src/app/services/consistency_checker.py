from typing import Dict, List


def compute_consistency(character_profile: Dict[str, str], prompts: List[Dict[str, str]]):
    """
    Naive consistency check: ensure all non-empty character traits appear
    in each generated prompt string.
    """
    # Flatten traits into list of tokens/phrases to check
    traits = []
    for key, value in character_profile.items():
        if not value:
            continue
        traits.append(value.strip())

    if not traits or not prompts:
        return {
            "consistency_percentage": 0.0,
            "missing_traits_by_scene": [],
        }

    total_traits = len(traits)
    scene_reports = []
    scene_scores = []

    for prompt_entry in prompts:
        prompt_text = (prompt_entry.get("prompt") or "").lower()
        missing_for_scene = []
        present_count = 0
        for trait in traits:
            if trait.lower() in prompt_text:
                present_count += 1
            else:
                missing_for_scene.append(trait)

        score = present_count / total_traits if total_traits else 0.0
        scene_scores.append(score)
        scene_reports.append(
            {
                "scene_id": prompt_entry.get("scene_id"),
                "scene_title": prompt_entry.get("scene_title"),
                "missing_traits": missing_for_scene,
                "scene_consistency": round(score * 100, 2),
            }
        )

    overall = sum(scene_scores) / len(scene_scores) if scene_scores else 0.0
    return {
        "consistency_percentage": round(overall * 100, 2),
        "missing_traits_by_scene": scene_reports,
    }

