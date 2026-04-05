import re

from fastapi import HTTPException, status
from pydantic import BaseModel, EmailStr, Field, model_validator


class RegisterRequest(BaseModel):
    username: str
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class GenerateScenesRequest(BaseModel):
    story: str


class GeneratePromptsRequest(BaseModel):
    story: str
    character_description: str
    style: str
    number_of_scenes: int = Field(default=5, ge=4, le=6)


class CharacterEntry(BaseModel):
    name: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)


class GenerateSceneImagesRequest(BaseModel):
    story: str = Field(..., min_length=1)
    style: str = Field(default="cinematic", min_length=1)
    number_of_scenes: int = Field(default=4, ge=1, le=10)
    characters: list[CharacterEntry] | None = None
    character_description: str | None = None
    include_prompts: bool = False

    @model_validator(mode="after")
    def at_least_one_character_source(self):
        has_list = self.characters and len(self.characters) > 0
        has_legacy = bool((self.character_description or "").strip())
        if not has_list and not has_legacy:
            raise ValueError("Provide `characters` (list) or `character_description` (string).")
        return self


def validate_password(password: str) -> None:
    if not isinstance(password, str) or not password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password is required")

    if len(password) < 12:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 12 characters long.",
        )

    if not re.search(r"[A-Z]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must include at least one uppercase letter (A-Z).",
        )

    if not re.search(r"[a-z]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must include at least one lowercase letter (a-z).",
        )

    if not re.search(r"[0-9]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must include at least one number (0-9).",
        )

    if not re.search(r"[^A-Za-z0-9]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must include at least one special character (e.g. ! @ # $ %).",
        )
