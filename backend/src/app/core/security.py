import hashlib
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from fastapi import HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt

from app.db import USERS_COLLECTION, get_db

SECRET_KEY = os.getenv("JWT_SECRET_KEY") or os.getenv("SECRET_KEY") or "CHANGE_ME_SECRET"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login")


def _password_bytes(password: str) -> bytes:
    """Normalize password to fixed-length bytes for bcrypt (avoids 72-byte limit issues)."""
    return hashlib.sha256(password.encode()).hexdigest().encode()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Backward-compatible bcrypt verification.

    We support two password hashing schemes:
    - Current: bcrypt(hash(sha256(password)))  (sha256 bytes go into bcrypt)
    - Legacy: bcrypt(password) with bcrypt's <=72 byte constraint
    """
    if hashed_password is None:
        return False

    if isinstance(hashed_password, bytes):
        hashed_bytes = hashed_password
    else:
        hashed_bytes = str(hashed_password).encode()

    try:
        if bcrypt.checkpw(_password_bytes(plain_password), hashed_bytes):
            return True
    except Exception:
        pass

    try:
        pwd72 = plain_password.encode()[:72]
        if bcrypt.checkpw(pwd72, hashed_bytes):
            return True
    except Exception:
        pass

    return False


def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(_password_bytes(password), bcrypt.gensalt()).decode()


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def get_user_by_email(db, email: str) -> Optional[dict]:
    return db[USERS_COLLECTION].find_one({"email": email})


def authenticate_user(db, email: str, password: str) -> Optional[dict]:
    user = get_user_by_email(db, email=email)
    if not user:
        return None
    if not verify_password(password, user["password_hash"]):
        return None
    return user


def get_current_user(token: str, db=None) -> dict:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if db is None:
        db = get_db()
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    user = get_user_by_email(db, email=email)
    if user is None:
        raise credentials_exception
    return user
