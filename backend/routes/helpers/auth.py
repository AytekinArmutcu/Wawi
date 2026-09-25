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
from starlette.concurrency import run_in_threadpool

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


#: Feld am Nutzer und Kennzeichen im Token: die Fassung der Zugangsdaten, mit
#: der ein Token ausgestellt wurde (AUDIT.md #80). Ein Passwortwechsel zaehlt
#: sie hoch, und jedes aeltere Token ist damit sofort ungueltig.
TOKEN_VERSION = "token_version"
TOKEN_VERSION_CLAIM = "tv"


def token_version(user: dict) -> int:
    """Fehlt das Feld, gilt 0 - so bleiben die Tokens von vor der Einfuehrung
    gueltig, bis das Passwort zum ersten Mal wechselt."""
    return int((user or {}).get(TOKEN_VERSION) or 0)


def create_access_token(data: dict, version: int = 0) -> str:
    to_encode = data.copy()
    jetzt = datetime.now(timezone.utc)
    to_encode.update({"iat": jetzt, "exp": jetzt + timedelta(hours=JWT_EXPIRATION_HOURS),
                      TOKEN_VERSION_CLAIM: version})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)


def create_download_token(user_id: str, path: str, version: int = 0) -> str:
    """Kurzlebiges Token fuer **genau einen** Download-Pfad (AUDIT.md #9).

    Beleg-PDFs werden ueber `window.open` geoeffnet, und dabei laesst sich kein
    `Authorization`-Header setzen. Bis 2026-09-09 wanderte deshalb das
    **Anmelde-Token** als `?token=` in die URL - 24 Stunden gueltig, mit vollem
    Zugriff, und damit im uvicorn-Access-Log, in der Browser-History und in der
    Adresszeile des geoeffneten Tabs.

    Dieses Token hier gilt zwei Minuten und nur fuer den Pfad, fuer den es
    ausgestellt wurde. Wer es aus einem Log fischt, hat nichts davon.

    Es gilt ausserdem nur zum **Lesen** (`method: GET`, AUDIT.md #97): mit einem
    Token fuer `/api/auth/download-token` liess sich per POST das naechste
    ausstellen - eine Kette ohne Ablauf.
    """
    ablauf = datetime.now(timezone.utc) + timedelta(seconds=DOWNLOAD_TOKEN_SECONDS)
    return jwt.encode(
        {"sub": user_id, "scope": DOWNLOAD_SCOPE, "path": path, "method": "GET",
         "exp": ablauf, TOKEN_VERSION_CLAIM: version},
        JWT_SECRET, algorithm=JWT_ALGORITHM,
    )


def verify_password(plain_password: str, hashed_password: str) -> bool:
    # Ausdruecklich auf 72 Byte - so hat bcrypt 4 bestehende lange Passwoerter
    # gehasht und geprueft, und bcrypt 5 wirft darueber (AUDIT.md #102). Neue
    # Passwoerter duerfen gar nicht laenger sein (`routes/auth.passwort_fehler`).
    return bcrypt.checkpw(plain_password.encode('utf-8')[:72], hashed_password.encode('utf-8'))


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')


# bcrypt rechnet mit Absicht lange (rund 250 ms). Direkt im Endpunkt
# aufgerufen, stand dabei die Ereignisschleife des einzigen Arbeitsprozesses
# still - jede Anmeldung hielt **alle** Nutzer an, zehn gleichzeitige
# Fehlversuche 2,5 Sekunden lang (AUDIT.md #99). Im Threadpool laeuft es neben
# der Schleife; bcrypt gibt das GIL dabei frei.

async def verify_password_async(plain_password: str, hashed_password: str) -> bool:
    return await run_in_threadpool(verify_password, plain_password, hashed_password)


async def hash_password_async(password: str) -> str:
    return await run_in_threadpool(hash_password, password)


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
        # Nur lesend (AUDIT.md #97). Ein Token von vor der Einfuehrung traegt
        # kein `method` - es laeuft ohnehin nach zwei Minuten ab.
        if request.method not in ("GET", "HEAD") or payload.get("method", "GET") != "GET":
            raise HTTPException(
                status_code=401,
                detail="Download-Token gilt nur zum Abrufen",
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
    # Nach einem Passwortwechsel ist jedes aeltere Token ungueltig (AUDIT.md #80).
    # Vorher blieb ein abgegriffenes Token bis zu 24 Stunden nutzbar - auch nach
    # einem Admin-Reset, also genau dann, wenn jemand einen Missbrauch beenden
    # will. Bewusst eine Versionsnummer und kein Zeitvergleich mit `iat`: `iat`
    # hat nur Sekunden, ein Login in derselben Sekunde nach dem Wechsel waere
    # sonst abgelehnt worden.
    if int(payload.get(TOKEN_VERSION_CLAIM) or 0) != token_version(user):
        raise HTTPException(status_code=401, detail="Sitzung beendet: das Passwort wurde geaendert")
    return User(**user)
