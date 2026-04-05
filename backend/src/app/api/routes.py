import urllib.error
import urllib.request

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from fastapi.security import OAuth2PasswordRequestForm

from app.core.security import (
    authenticate_user,
    create_access_token,
    get_current_user,
    get_password_hash,
    oauth2_scheme,
)
from app.db import USERS_COLLECTION, get_db
from app.prompts.cinematic_prompt_generator import (
    ensure_cinematic_dict,
    fallback_cinematic_payload,
    generate_cinematic_json,
)
from app.schemas.requests import (
    GeneratePromptsRequest,
    GenerateSceneImagesRequest,
    GenerateScenesRequest,
    RegisterRequest,
    TokenResponse,
    validate_password,
)
from app.services.character_image import get_character_preview_image
from app.services.character_parser import extract_character_profile
from app.services.consistency_checker import compute_consistency
from app.services.scene_generator import generate_scenes_from_story
from app.services.scene_image_pipeline import run_scene_image_pipeline

router = APIRouter()


@router.get("/health")
def health():
    """Public: use to verify API is running (no auth)."""
    return {"status": "ok", "service": "character-consistency-api"}


@router.get("/image-proxy")
def image_proxy(url: str):
    """Proxy external image URLs so browser rendering is reliable."""
    raw = (url or "").strip()
    if not raw.startswith(("http://", "https://")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid image URL")
    req = urllib.request.Request(
        raw,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "image/*,*/*;q=0.8",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            blob = resp.read()
            ctype = resp.headers.get("Content-Type") or "image/png"
        if not blob:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Empty image response")
        return Response(content=blob, media_type=ctype)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Failed to fetch image")


@router.post("/register", status_code=201)
def register_user(payload: RegisterRequest):
    db = get_db()
    validate_password(payload.password)
    existing = db[USERS_COLLECTION].find_one(
        {"$or": [{"email": payload.email}, {"username": payload.username}]}
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email or username already exists",
        )
    user_doc = {
        "username": payload.username,
        "email": payload.email,
        "password_hash": get_password_hash(payload.password),
    }
    result = db[USERS_COLLECTION].insert_one(user_doc)
    return {"id": str(result.inserted_id), "username": payload.username, "email": payload.email}


@router.post("/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    db = get_db()
    user = authenticate_user(db, email=form_data.username, password=form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token({"sub": user["email"]})
    return TokenResponse(access_token=access_token)


@router.post("/generate-scene-images")
def generate_scene_images(
    payload: GenerateSceneImagesRequest, token: str = Depends(oauth2_scheme)
):
    """
    Story → scenes → prompts → image URLs. All processing server-side.
    Omits `prompt` on each image unless include_prompts=true.
    """
    db = get_db()
    _current_user = get_current_user(token, db=db)
    try:
        chars = None
        if payload.characters:
            chars = [{"name": c.name, "description": c.description} for c in payload.characters]
        return run_scene_image_pipeline(
            payload.story,
            payload.character_description,
            payload.style,
            payload.number_of_scenes,
            payload.include_prompts,
            characters=chars,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scene image generation failed: {str(e)}")


@router.post("/generate-scenes")
def generate_scenes(payload: GenerateScenesRequest, token: str = Depends(oauth2_scheme)):
    db = get_db()
    _current_user = get_current_user(token, db=db)
    try:
        scenes = generate_scenes_from_story(payload.story)
        return {"scenes": scenes}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scene generation failed: {str(e)}")


@router.post("/generate-prompts")
def generate_prompts(payload: GeneratePromptsRequest, token: str = Depends(oauth2_scheme)):
    db = get_db()
    _current_user = get_current_user(token, db=db)
    character_profile = extract_character_profile(payload.character_description)
    try:
        cinematic = generate_cinematic_json(
            payload.story,
            payload.character_description,
            payload.style,
            payload.number_of_scenes,
            character_profile=character_profile,
        )
        cinematic = ensure_cinematic_dict(
            cinematic,
            payload.story,
            payload.character_description,
            payload.style,
            payload.number_of_scenes,
            character_profile=character_profile,
        )
    except Exception:
        cinematic = fallback_cinematic_payload(
            payload.story,
            payload.character_description,
            payload.style,
            payload.number_of_scenes,
            character_profile=character_profile,
        )
    try:
        prompt_entries = [
            {
                "scene_id": s.get("scene_number"),
                "scene_title": s.get("title"),
                "prompt": s.get("image_prompt") or "",
            }
            for s in cinematic.get("scenes", [])
        ]
        consistency = compute_consistency(character_profile, prompt_entries)
        character_base = (cinematic.get("character_base") or "").strip() or (
            payload.character_description or ""
        ).strip()
        character_image = get_character_preview_image(character_base, payload.style)
        return {
            "cinematic": cinematic,
            "character_profile": character_profile,
            "consistency": consistency,
            "character_image": character_image,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Prompt generation failed: {str(e)}")
