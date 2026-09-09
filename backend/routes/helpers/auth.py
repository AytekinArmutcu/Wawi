"""
Authentication helpers: JWT, password hashing, current-user dependency.
"""
from datetime import datetime, timezone, timedelta
from typing import Optional
import os

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Query, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from models import User
from ._state import get_db


JWT_SECRET = os.environ.get('JWT_SECRET')
if not JWT_SECRET:
    # Hard fail when the secret is not configured – never use a hardcoded dev default.
    raise ValueError("JWT_SECRET environment variable must be set.")

JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24

#: Lebensdauer eines Download-Tokens. Es wird unmittelbar vor dem Klick geholt
#: und sofort benutzt - zwei Minuten decken auch eine lahme Verbindung ab.
DOWNLOAD_TOKEN_SECONDS = 120

#: Kennzeichen im Token. Ein Anmelde-Token traegt es **nicht** und wird als
#: Query-Parameter deshalb abgelehnt - und umgekehrt.
DOWNLOAD_SCOPE = "download"

security = HTTPBearer(auto_error=False)


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRATION_HOURS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)


def create_download_token(user_id: str, path: str) -> str:
    """Kurzlebiges Token fuer **genau einen** Download-Pfad (AUDIT.md #9).

    Beleg-PDFs werden ueber `window.open` geoeffnet, und dabei laesst sich kein
    `Authorization`-Header setzen. Bis 2026-09-09 wanderte deshalb das
    **Anmelde-Token** als `?token=` in die URL - 24 Stunden gueltig, mit vollem
    Zugriff, und damit im uvicorn-Access-Log, in der Browser-History und in der
    Adresszeile des geoeffneten Tabs.

    Dieses Token hier gilt zwei Minuten und nur fuer den Pfad, fuer den es
    ausgestellt wurde. Wer es aus einem Log fischt, hat nichts davon.
    """
    ablauf = datetime.now(timezone.utc) + timedelta(seconds=DOWNLOAD_TOKEN_SECONDS)
    return jwt.encode(
        {"sub": user_id, "scope": DOWNLOAD_SCOPE, "path": path, "exp": ablauf},
        JWT_SECRET, algorithm=JWT_ALGORITHM,
    )


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    token: Optional[str] = Query(None, include_in_schema=False),
):
    """Angemeldeten Nutzer aus dem ``Authorization``-Header oder aus ``?token=``.

    Der Query-Weg gibt es fuer Downloads, die ueber ``window.open`` laufen -
    dort laesst sich kein Header setzen. Er nimmt aber **nur** ein
    Download-Token (`create_download_token`): kurzlebig und an genau einen Pfad
    gebunden. Ein Anmelde-Token wird dort abgelehnt, sonst waere die
    Einschraenkung wertlos (AUDIT.md #9).
    """
    raw_token: Optional[str] = None
    aus_query = False
    if credentials and credentials.credentials:
        raw_token = credentials.credentials
    elif token:
        raw_token = token
        aus_query = True
    if not raw_token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(raw_token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    scope = payload.get("scope")
    if aus_query:
        if scope != DOWNLOAD_SCOPE:
            raise HTTPException(
                status_code=401,
                detail="Als Query-Parameter ist nur ein Download-Token zulaessig",
            )
        if payload.get("path") != request.url.path:
            raise HTTPException(
                status_code=401,
                detail="Download-Token gilt nicht fuer diesen Pfad",
            )
    elif scope == DOWNLOAD_SCOPE:
        # Ein Download-Token oeffnet nicht die ganze API.
        raise HTTPException(status_code=401, detail="Download-Token ist kein Anmelde-Token")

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
