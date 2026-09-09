"""
Authentication helpers: JWT, password hashing, current-user dependency.
"""
from datetime import datetime, timezone, timedelta
from typing import Optional
import os

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from models import User
from ._state import get_db


JWT_SECRET = os.environ.get('JWT_SECRET')
if not JWT_SECRET:
    # Hard fail when the secret is not configured – never use a hardcoded dev default.
    raise ValueError("JWT_SECRET environment variable must be set.")

JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24

security = HTTPBearer(auto_error=False)


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRATION_HOURS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    token: Optional[str] = Query(None, include_in_schema=False),
):
    """Resolve the authenticated user from either the Authorization header
    or the ``?token=`` query parameter. The query-param path exists specifically
    for file downloads triggered from sandboxed iframes where injecting an
    ``Authorization`` header is not possible (e.g. ``window.open(url)``)."""
    raw_token: Optional[str] = None
    if credentials and credentials.credentials:
        raw_token = credentials.credentials
    elif token:
        raw_token = token
    if not raw_token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(raw_token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    user = await get_db().users.find_one({"id": user_id})
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    # Ein deaktivierter Zugang ist sofort draussen - auch mit einem Token, das
    # noch gueltig waere. Vorher hatte `is_active` ueberhaupt keine Wirkung:
    # "Mitarbeiter deaktivieren" aenderte ein Feld, das niemand las, und der
    # Betroffene arbeitete bis zum Ablauf seines Tokens weiter (AUDIT.md #3).
    if user.get("is_active") is False:
        raise HTTPException(status_code=401, detail="Account deactivated")
    return User(**user)
