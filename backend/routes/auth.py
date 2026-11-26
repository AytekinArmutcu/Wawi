"""
Auth & User Routes für das ERP-System
"""
from fastapi import APIRouter, Body, Depends, HTTPException, Request
from typing import List, Optional
import hashlib
import logging

from models import User, UserCreate, UserLogin, UserUpdate, UserRole, UserPermissions
from datetime import datetime, timezone

from pydantic import BaseModel
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from .helpers.nutzer import assert_email_frei
from .helpers import (
    get_db, get_current_user, create_access_token, 
    hash_password, hash_password_async, verify_password_async,
    client_ip, login_account_limiter, login_ip_limiter, password_change_limiter,
    konto_herkunft, login_account_global_limiter, login_sperren_aufheben,
    require_admin,
    create_download_token, DOWNLOAD_TOKEN_SECONDS,
    TOKEN_VERSION, token_version,
    auskunft,
    loeschen,
)

router = APIRouter()


# ============================================================================
# AUTH ROUTES
# ============================================================================

#: Mindestlaenge fuer neue Passwoerter. Es gibt keinen Login-Bremsklotz
#: (kein Rate-Limit, keine Sperre nach Fehlversuchen), deshalb ist die Laenge
#: die einzige Huerde gegen Durchprobieren.
MIN_PASSWORD_LENGTH = 12

#: bcrypt verarbeitet nur die ersten 72 **Byte** und kuerzte den Rest bisher
#: still (AUDIT.md #102): ein Passwort aus 80 Zeichen galt schon mit den ersten
#: 72 als richtig. Umlaute zaehlen in UTF-8 doppelt. bcrypt 5 wirft hier einen
#: Fehler statt zu kuerzen - auch deshalb die Grenze vorher.
MAX_PASSWORD_BYTES = 72


def passwort_fehler(passwort: str) -> Optional[str]:
    """Warum ein **neues** Passwort nicht taugt, oder `None`. Die Anmeldung
    prueft das bewusst nicht - bestehende Passwoerter bleiben gueltig."""
    if len(passwort) < MIN_PASSWORD_LENGTH:
        return f"Passwort muss mindestens {MIN_PASSWORD_LENGTH} Zeichen haben"
    if len(passwort.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return (f"Passwort darf hoechstens {MAX_PASSWORD_BYTES} Byte lang sein "
                "(Umlaute und Sonderzeichen zaehlen doppelt)")
    return None


def pruefe_neues_passwort(passwort: str) -> None:
    fehler = passwort_fehler(passwort)
    if fehler:
        raise HTTPException(status_code=422, detail=fehler)


@router.post("/auth/register", response_model=User)
async def register(user_data: UserCreate, current_user: User = Depends(get_current_user)):
    """Einen neuen Nutzer anlegen - **nur Admins**.

    Bis 2026-09-09 war dieser Endpunkt unauthentifiziert und uebernahm `role`
    aus dem Request. Ein einziger POST mit `{"role": "admin"}` genuegte damit
    fuer Vollzugriff auf Kundendaten, Rechnungen, den E-Mail-Versand im
    Firmennamen und den Datenbank-Reset. Die Rolle darf weiterhin mitgegeben
    werden - sie kommt jetzt aber von einem Admin, der ohnehin jede Rolle
    vergeben duerfte.

    Den allerersten Admin legt `backend/scripts/create_admin.py` an. Ueber die
    API geht das nicht, denn dafuer braeuchte man bereits einen.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    pruefe_neues_passwort(user_data.password)

    db = get_db()
    
    # Ohne Gross-/Kleinschreibung (AUDIT.md #101); Status und Text wie bisher.
    await assert_email_frei(db, user_data.email, status_code=400,
                            detail="Email already registered")

    # Hash password and create user
    hashed_password = await hash_password_async(user_data.password)
    
    # Set default permissions if not provided
    permissions = user_data.permissions
    if not permissions and user_data.role == UserRole.EMPLOYEE:
        # Default: Allow viewing all modules but no editing/deleting
        permissions = UserPermissions(
            can_view_sales=True,
            can_view_purchase=True,
            can_view_master_data=True,
            can_view_stock=True,
            can_view_logistics=True,
            can_view_accounting=True,
            can_view_commissions=True,
            can_view_settings=True
        )
    
    user = User(
        email=user_data.email, 
        role=user_data.role,
        first_name=user_data.first_name,
        last_name=user_data.last_name,
        permissions=permissions
    )
    user_dict = user.dict()
    user_dict["password_hash"] = hashed_password

    try:
        await db.users.insert_one(user_dict)
    except DuplicateKeyError:
        # Zwei gleichzeitige Anlagen: die Pruefung oben sah beide Male nichts,
        # der Index `user_email` laesst nur eine durch.
        raise HTTPException(status_code=400, detail="Email already registered")
    return user


#: Wird geprueft, wenn es die E-Mail-Adresse gar nicht gibt. Ohne das lief
#: bcrypt nur bei existierenden Konten (~250 ms) und fehlte sonst (~1 ms) - die
#: Antwortzeit verriet damit, welche Adressen im Haus sind, obwohl die
#: Fehlermeldung fuer beide Faelle dieselbe ist.
_DUMMY_PASSWORD_HASH = hash_password("nur-zum-angleichen-der-antwortzeit")


#: Das Anmeldeprotokoll (AUDIT.md #79). Vorher schrieb der Login **keine**
#: Zeile - weder Erfolg noch Fehlversuch noch Sperre -, und nach einem Vorfall
#: liess sich nicht sagen, wer sich wann angemeldet oder wer Passwoerter
#: durchprobiert hatte. Die Zeilen stehen im Container-Log (`docker compose
#: logs backend`); wie lange sie dort bleiben, ist eine Betreiberentscheidung
#: (AUDIT.md Abschnitt C).
#:
#: **Datensparsam:** bei Erfolg nur die Nutzer-ID, die IP allein beim
#: Fehlversuch und bei der Sperre. Eine unbekannte Adresse erscheint nie im
#: Klartext, nur als Fingerabdruck - im Adressfeld landet gelegentlich das
#: Passwort, und so lassen sich wiederholte Versuche auf dieselbe Adresse
#: trotzdem zusammenfuehren.
anmeldelog = logging.getLogger("wawi.anmeldung")


def _fingerabdruck(adresse: str) -> str:
    return "h:" + hashlib.sha256((adresse or "").encode("utf-8")).hexdigest()[:12]


def _too_many_attempts(retry_after: float, was: str = "Anmeldeversuche") -> HTTPException:
    seconds = max(1, int(retry_after + 0.5))
    return HTTPException(
        status_code=429,
        detail=f"Zu viele {was}. Bitte in {seconds} Sekunden erneut versuchen.",
        headers={"Retry-After": str(seconds)},
    )


@router.post("/auth/login")
async def login(request: Request, user_data: UserLogin):
    """Anmelden und ein JWT erhalten.

    Gebremst wird in drei Dimensionen (AUDIT.md #23, #82): je Herkunfts-IP,
    je Konto **und** Herkunft (die eigentliche Sperre) und je Konto allein mit
    deutlich hoeherer Grenze (verteiltes Raten). Gezaehlt werden nur
    **Fehlversuche**; eine erfolgreiche Anmeldung raeumt die Zaehler ab, damit
    der normale Betrieb nie in die Sperre laeuft.
    """
    ip = client_ip(request)
    account = (user_data.email or "").strip().lower()
    zaehler = ((login_ip_limiter, ip),
               (login_account_limiter, konto_herkunft(account, ip)),
               (login_account_global_limiter, account))

    for (limiter, key), art in zip(zaehler, ("herkunft", "konto+herkunft", "konto")):
        wait = limiter.retry_after(key)
        if wait is not None:
            anmeldelog.warning("Anmeldung gesperrt sperre=%s ip=%s konto=%s",
                               art, ip, _fingerabdruck(account))
            raise _too_many_attempts(wait)

    db = get_db()
    user = await db.users.find_one({"email": user_data.email})

    # Immer pruefen, auch ohne Treffer - siehe _DUMMY_PASSWORD_HASH.
    password_ok = await verify_password_async(
        user_data.password, user["password_hash"] if user else _DUMMY_PASSWORD_HASH
    )

    # Ein deaktivierter Zugang kommt nicht mehr hinein. Bereits ausgegebene
    # Tokens sperrt `get_current_user` ueber `is_active` (AUDIT.md #3), nach
    # einem Passwortwechsel ueber `token_version` (AUDIT.md #80).
    if not user or not password_ok or user.get("is_active") is False:
        for limiter, key in zaehler:
            limiter.record_failure(key)
        grund = ("unbekannt" if not user else
                 "passwort" if not password_ok else "deaktiviert")
        anmeldelog.warning("Anmeldung fehlgeschlagen grund=%s ip=%s konto=%s", grund, ip,
                           user["id"] if user else _fingerabdruck(account))
        raise HTTPException(status_code=401, detail="Invalid credentials")

    for limiter, key in zaehler:
        limiter.reset(key)
    anmeldelog.info("Anmeldung erfolgreich nutzer=%s", user["id"])

    access_token = create_access_token(data={"sub": user["id"]}, version=token_version(user))
    return {"access_token": access_token, "token_type": "bearer", "user": User(**user)}


class DownloadTokenRequest(BaseModel):
    path: str


@router.post("/auth/download-token")
async def issue_download_token(data: DownloadTokenRequest,
                               current_user: User = Depends(get_current_user)):
    """Kurzlebiges Token fuer **einen** Download-Pfad (AUDIT.md #9).

    Beleg-PDFs oeffnet das Frontend per `window.open`; einen
    `Authorization`-Header kann es dabei nicht setzen. Frueher hing deshalb das
    Anmelde-Token als `?token=` an der URL - 24 Stunden gueltig, mit vollem
    Zugriff, und damit im Access-Log, in der Browser-History und in der
    Adresszeile des Tabs. Dieses Token gilt zwei Minuten und nur fuer den
    angefragten Pfad.
    """
    pfad = (data.path or "").strip()
    # Nur eigene API-Pfade: mit einer absoluten URL liesse sich ein Token fuer
    # etwas ausstellen, das gar nicht zu dieser Anwendung gehoert.
    if not pfad.startswith("/api/") or "//" in pfad[1:] or ".." in pfad:
        raise HTTPException(status_code=400, detail="Ungueltiger Download-Pfad")
    # Unter /api/auth/ gibt es nichts herunterzuladen - wohl aber den Aussteller
    # selbst (AUDIT.md #97).
    if pfad.startswith("/api/auth/"):
        raise HTTPException(status_code=400, detail="Fuer diesen Pfad gibt es kein Download-Token")
    return {
        "token": create_download_token(
            current_user.id, pfad,
            version=token_version(await get_db().users.find_one(
                {"id": current_user.id}, {"_id": 0, TOKEN_VERSION: 1}))),
        "expires_in": DOWNLOAD_TOKEN_SECONDS,
    }


# ============================================================================
# PASSWORT
# ============================================================================

async def _passwort_setzen(db, user_id: str, neues_passwort: str) -> dict:
    """Passwort setzen und alle bis dahin ausgestellten Tokens entwerten.

    `token_version` wird hochgezaehlt (AUDIT.md #80); `get_current_user`
    lehnt jedes Token mit einer anderen Version ab. Gibt den Nutzer im neuen
    Stand zurueck, damit der Aufrufer ein passendes Token ausstellen kann.
    """
    neuer_hash = await hash_password_async(neues_passwort)
    return await db.users.find_one_and_update(
        {"id": user_id},
        {"$set": {"password_hash": neuer_hash,
                  "password_changed_at": datetime.now(timezone.utc)},
         "$inc": {TOKEN_VERSION: 1}},
        projection={"_id": 0, TOKEN_VERSION: 1},
        return_document=ReturnDocument.AFTER,
    )


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


class PasswordReset(BaseModel):
    new_password: str


@router.post("/auth/change-password")
async def change_password(data: PasswordChange, current_user: User = Depends(get_current_user)):
    """Das eigene Passwort aendern.

    Bis 2026-09-09 gab es diesen Weg gar nicht: `UserUpdate` kennt kein
    Passwortfeld, und die Profilseite zeigte nur eine Erfolgsmeldung, ohne
    etwas zu senden. Ein kompromittiertes Passwort liess sich damit nur durch
    Loeschen des Zugangs entschaerfen.
    """
    db = get_db()
    # Gebremst wie der Login (AUDIT.md #81), mit eigenem Zaehler je Nutzer -
    # siehe `rate_limit.password_change_limiter`. Geprueft wird **vor** bcrypt,
    # sonst kostete jeder gesperrte Versuch trotzdem die volle Rechenzeit.
    schluessel = current_user.id
    wait = password_change_limiter.retry_after(schluessel)
    if wait is not None:
        anmeldelog.warning("Passwortwechsel gesperrt nutzer=%s", current_user.id)
        raise _too_many_attempts(wait, "Passwortwechsel-Versuche")
    user = await db.users.find_one({"id": current_user.id})
    if not user or not await verify_password_async(data.current_password, user["password_hash"]):
        password_change_limiter.record_failure(schluessel)
        anmeldelog.warning("Passwortwechsel abgelehnt grund=passwort nutzer=%s", current_user.id)
        raise HTTPException(status_code=400, detail="Aktuelles Passwort ist falsch")
    password_change_limiter.reset(schluessel)
    pruefe_neues_passwort(data.new_password)
    nachher = await _passwort_setzen(db, current_user.id, data.new_password)
    anmeldelog.info("Passwort geaendert nutzer=%s", current_user.id)
    # Alle anderen Sitzungen sind damit beendet (AUDIT.md #80) - diese nicht:
    # sie bekommt ein neues Token, sonst floege genau der raus, der gerade
    # sein Passwort geaendert hat.
    return {"message": "Passwort geaendert",
            "access_token": create_access_token(
                data={"sub": current_user.id}, version=token_version(nachher))}


@router.post("/users/{user_id}/set-password")
async def set_user_password(user_id: str, data: PasswordReset,
                            current_user: User = Depends(require_admin)):
    """Passwort eines Mitarbeiters neu setzen - nur Admins.

    Notwendig, weil es kein Selbstzuruecksetzen per E-Mail gibt: wer sein
    Passwort vergisst, kaeme sonst nur durch Loeschen und Neuanlage des
    Zugangs wieder hinein - und verloere damit die Zuordnung aller Belege,
    die auf seine ID zeigen.
    """
    db = get_db()
    ziel = await db.users.find_one({"id": user_id}, {"_id": 0, "email": 1, "geloescht_am": 1})
    if not ziel:
        raise HTTPException(status_code=404, detail="User not found")
    # Ein geloeschter Zugang bleibt gesperrt - auch fuers Passwort (AUDIT.md
    # #118). Wirkungslos war es vorher schon, weil `is_active` false bleibt;
    # aber ein Riegel, den ein Weg umgeht, ist keiner (wie `PUT /users/{id}`).
    loeschen.assert_nicht_pseudonymisiert(ziel, "Dieser Zugang")
    pruefe_neues_passwort(data.new_password)
    nachher = await _passwort_setzen(db, user_id, data.new_password)
    anmeldelog.info("Passwort gesetzt nutzer=%s durch=%s", user_id, current_user.id)
    # Der Reset ist der Ausweg aus einer Sperre (AUDIT.md #82): vorher blieb
    # sie stehen, weil nur eine erfolgreiche Anmeldung sie raeumte.
    login_sperren_aufheben((ziel.get("email") or "").strip().lower())
    password_change_limiter.reset(user_id)
    antwort = {"message": "Passwort gesetzt"}
    if user_id == current_user.id:
        # Ein Admin, der sein eigenes Passwort hier setzt, bleibt angemeldet.
        antwort["access_token"] = create_access_token(
            data={"sub": user_id}, version=token_version(nachher))
    return antwort


# ============================================================================
# USER MANAGEMENT ROUTES
# ============================================================================

# ============================================================================
# DER LETZTE ADMIN (AUDIT.md #22)
# ============================================================================
#
# `delete_user` schuetzte nur das eigene Konto, `update_user` gar nichts. Ein
# Admin konnte sich selbst auf `employee` setzen, deaktivieren oder den
# einzigen anderen Admin loeschen. Danach kommt niemand mehr an die
# Nutzerverwaltung, an die Geschaeftsregeln oder an die Registrierung - und
# **es gibt keinen Weg zurueck ueber die Oberflaeche**: `create_admin.py` legt
# nur an, solange *kein* Admin existiert, und `POST /auth/register` verlangt
# selbst einen Admin-Token. Uebrig bliebe der Direktzugriff auf die Datenbank.


async def assert_nicht_letzter_admin(db, user_id: str, was: str) -> None:
    """Verbietet den Schritt, wenn danach kein aktiver Admin mehr uebrig ist.

    Gezaehlt werden **aktive** Admins ausser dem betroffenen: ein
    deaktivierter Zugang kommt seit AUDIT.md #23 nicht mehr hinein und ist
    damit kein Rueckweg.
    """
    ziel = await db.users.find_one({"id": user_id}, {"_id": 0, "role": 1})
    if not ziel or ziel.get("role") != UserRole.ADMIN:
        return
    weitere = await db.users.count_documents({
        "role": UserRole.ADMIN,
        "id": {"$ne": user_id},
        "is_active": {"$ne": False},
    })
    if weitere == 0:
        raise HTTPException(
            status_code=409,
            detail=(f"{was} nicht moeglich: Das ist der letzte aktive Admin. "
                    f"Ohne ihn kaeme niemand mehr an die Nutzerverwaltung."),
        )


#: Hoechstlaenge der eigenen E-Mail-Signatur (CLAUDE.md 5.9c). Eine Signatur
#: hat ein paar Zeilen; mehr ist ein Versehen (eingefuegter Mailverlauf).
MAX_SIGNATUR = 2000


def _signatur_eingabe(wert):
    """``email_signature`` aus dem Rumpf: Text oder ``None``, leer heisst ``None``."""
    if wert is None:
        return None
    if not isinstance(wert, str):
        raise HTTPException(status_code=422, detail="Die E-Mail-Signatur muss Text sein")
    wert = wert.strip()
    if len(wert) > MAX_SIGNATUR:
        raise HTTPException(
            status_code=422,
            detail=f"Die E-Mail-Signatur darf hoechstens {MAX_SIGNATUR} Zeichen haben")
    return wert or None


#: Erlaubte Anreden eines Zugangs - dieselben Schluessel wie am
#: Ansprechpartner (`models/common.Anrede`).
ANREDEN = ("frau", "herr", "keine")


def _anrede_eingabe(wert):
    """``salutation`` aus dem Rumpf: ``frau``/``herr``/``keine`` (Gross/klein
    egal) oder ``None``; leer heisst ``None``, alles andere 422."""
    if wert is None:
        return None
    if not isinstance(wert, str):
        raise HTTPException(status_code=422, detail="Die Anrede muss Text sein")
    wert = wert.strip().lower()
    if not wert:
        return None
    if wert not in ANREDEN:
        raise HTTPException(status_code=422, detail="Anrede: erlaubt sind Frau, Herr oder keine")
    return wert


#: Hoechstlaengen von Durchwahl und Funktion des Zugangs (CLAUDE.md 5.5i).
MAX_DURCHWAHL = 40
MAX_FUNKTION = 60


def _profiltext_eingabe(wert, bezeichnung: str, hoechstens: int):
    """Durchwahl bzw. Funktion aus dem Rumpf: Text oder ``None``, außen
    bereinigt, leer heisst ``None``; zu lang oder kein Text 422."""
    if wert is None:
        return None
    if not isinstance(wert, str):
        raise HTTPException(status_code=422, detail=f"{bezeichnung} muss Text sein")
    wert = wert.strip()
    if len(wert) > hoechstens:
        raise HTTPException(
            status_code=422,
            detail=f"{bezeichnung} darf hoechstens {hoechstens} Zeichen haben")
    return wert or None


@router.patch("/users/me", response_model=User)
async def update_own_profile(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Den eigenen Namen, die Anrede, Durchwahl, Funktion und die E-Mail-Signatur
    aendern - ohne Admin-Recht.

    Die Profilseite schickte dafuer `PUT /users/{id}`; fuer einen Mitarbeiter
    endete jedes Speichern in einem 403 (AUDIT.md #22). Rolle, Rechte,
    `is_active` und die E-Mail bleiben hier bewusst aussen vor: das sind
    Entscheidungen der Verwaltung, nicht des Nutzers.

    ``email_signature`` steht unter Angebots- und AB-Mails (CLAUDE.md 5.9c);
    ``null`` oder leer loescht sie, dann gilt der Rueckfall aus Name und
    Firmendaten.

    ``salutation`` steht in der Unterschrift des Mahnbriefs (CLAUDE.md 5.6c):
    "Frau N. Okuslu"; ``null`` oder leer loescht sie, dann "Vorname Nachname".

    ``phone`` (Durchwahl) und ``job_title`` (Funktion, "Verkauf / Sales")
    stehen im Kopf und in der Unterschrift des Angebots-PDFs (CLAUDE.md
    5.5i); ``null`` oder leer loescht sie, dann gilt das Firmentelefon bzw.
    nur der Name.
    """
    db = get_db()
    erlaubt = {"first_name", "last_name"}
    update = {k: v for k, v in data.items() if k in erlaubt and isinstance(v, str)}
    if "email_signature" in data:
        update["email_signature"] = _signatur_eingabe(data["email_signature"])
    if "salutation" in data:
        update["salutation"] = _anrede_eingabe(data["salutation"])
    if "phone" in data:
        update["phone"] = _profiltext_eingabe(data["phone"], "Die Durchwahl", MAX_DURCHWAHL)
    if "job_title" in data:
        update["job_title"] = _profiltext_eingabe(data["job_title"], "Die Funktion", MAX_FUNKTION)
    if not update:
        raise HTTPException(status_code=400, detail="Nichts zu aendern")

    await db.users.update_one({"id": current_user.id}, {"$set": update})
    user = await db.users.find_one({"id": current_user.id})
    return User(**user)


@router.get("/users", response_model=List[User])
async def get_users(current_user: User = Depends(get_current_user)):
    """Get all users (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    users = await db.users.find({}, {"_id": 0}).to_list(1000)
    return [User(**user) for user in users]


class MitarbeiterKurz(BaseModel):
    """Ein Eintrag der schlanken Mitarbeiterliste - genau diese Felder, keine
    E-Mail-Adresse, keine Rolle, keine Rechte (CLAUDE.md 5.8, 5.11)."""
    id: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    is_active: bool
    kuerzel: str


@router.get("/users/lookup", response_model=List[MitarbeiterKurz])
async def mitarbeiter_nachschlagen(current_user: User = Depends(get_current_user)):
    """Die schlanke Mitarbeiterliste fuer **jeden Angemeldeten** (seit
    2026-11-26, CLAUDE.md 5.8 Nachschlagedaten).

    Die Belegübersichten zeigen in der Spalte „Vertreter“ ein Kuerzel, der
    Ersteller-Filter Namen, das Feld „Verkaeufer“ die Kollegen. `GET /users`
    ist Admins vorbehalten - ein Mitarbeiter sah dort bisher „–“, einen leeren
    Filter und als Verkaeufer nur sich selbst.

    * Je Zugang ``id``, ``first_name``, ``last_name``, ``is_active`` und das
      fertige ``kuerzel`` nach `utils.format.vertreter_kuerzel` (die Regel
      des Browsers, gespiegelt). Die Adresse geht nur in diese Regel ein
      (ohne Vornamen ihre ersten drei Zeichen - wie auf dem Laufzettel),
      die Antwort traegt sie nicht.
    * Deaktivierte: ``is_active: false`` - sie stehen an alten Belegen
      (Kuerzel ja), als Verkaeufer waehlbar sind sie nicht.
    * Pseudonymisierte (``geloescht_am``, CLAUDE.md 5.12a) **fehlen**. Ihr
      Name ist nur noch der Platzhalter „Geloeschter Nutzer“: als Kuerzel
      sahe er aus wie eine Person, im Ersteller-Filter stuende er dutzendfach
      gleich lautend. An einem alten Beleg steht dann „–“; den Platzhalter
      dort liefert weiter `helpers.nutzer.mit_namen` (``created_by_name``).

    Muss **vor** ``/users/{user_id}`` stehen, sonst faengt die Einzelabfrage
    den Pfad ab (``tests/test_mitarbeiter_lookup.py``).
    """
    from utils.format import vertreter_kuerzel

    db = get_db()
    nutzer = await db.users.find(
        {}, {"_id": 0, "id": 1, "first_name": 1, "last_name": 1, "email": 1,
             "is_active": 1, "geloescht_am": 1}).to_list(5000)
    liste = []
    for n in nutzer:
        if not n.get("id") or n.get("geloescht_am"):
            continue
        liste.append(MitarbeiterKurz(
            id=n["id"],
            first_name=n.get("first_name") if isinstance(n.get("first_name"), str) else None,
            last_name=n.get("last_name") if isinstance(n.get("last_name"), str) else None,
            is_active=bool(n.get("is_active", True)),
            kuerzel=vertreter_kuerzel(n),
        ))
    return sorted(liste, key=lambda m: ((m.last_name or "").lower(), (m.first_name or "").lower(), m.id))


@router.get("/users/{user_id}", response_model=User)
async def get_user(user_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific user"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    user = await db.users.find_one({"id": user_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return User(**user)


@router.get("/users/{user_id}/export")
async def export_user(user_id: str, current_user: User = Depends(get_current_user)):
    """Auskunft nach Art. 15 DSGVO zu einem Mitarbeiter (AUDIT.md #39).

    **Administrator oder die Person selbst.** Anders als bei Kunde und
    Lieferant ist die Selbstauskunft hier der Regelfall: Art. 15 ist das Recht
    *dieser* Person, und sie hat einen Zugang. Dieselbe Regel gilt schon fuer
    `GET /users/{id}`.

    Gesucht wird ueber ID **und** E-Mail-Adresse. Ein Teil der Anwendung legt
    an `created_by`/`updated_by`/`uploaded_by` die Adresse statt der ID ab
    (Befund #35); solange das so ist, faende eine Suche nur nach der ID die
    Haelfte nicht.
    """
    if current_user.role != UserRole.ADMIN and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    db = get_db()
    nutzer = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not nutzer:
        raise HTTPException(status_code=404, detail="User not found")

    merkmale = [user_id, nutzer.get("email")]
    daten, unvollstaendig = await auskunft.sammle(db, auskunft.MITARBEITER, merkmale)

    inhalt = auskunft.auskunft(
        art="mitarbeiter",
        betroffener={
            "id": user_id,
            "email": nutzer.get("email"),
            "bezeichnung": " ".join(filter(None, [
                nutzer.get("first_name"), nutzer.get("last_name")])).strip(),
        },
        daten=daten, unvollstaendig=unvollstaendig, gesucht_nach=merkmale,
    )
    return auskunft.als_download(
        inhalt, auskunft.dateiname("mitarbeiter", nutzer.get("email") or user_id))


@router.put("/users/{user_id}", response_model=User)
async def update_user(user_id: str, user_update: UserUpdate, current_user: User = Depends(get_current_user)):
    """Update a user (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    existing_user = await db.users.find_one({"id": user_id})
    if not existing_user:
        raise HTTPException(status_code=404, detail="User not found")

    loeschen.assert_nicht_pseudonymisiert(existing_user, "Dieser Zugang")

    # Prepare update data
    update_data = {}
    if user_update.email is not None:
        # Vorher ungeprueft (AUDIT.md #101): ein Admin konnte einem Zugang die
        # Adresse eines anderen geben, und der Login nahm danach das erstbeste
        # Konto - je nach Reihenfolge in der Datenbank.
        await assert_email_frei(db, user_update.email, ausser_id=user_id)
        update_data["email"] = user_update.email
    if user_update.first_name is not None:
        update_data["first_name"] = user_update.first_name
    if user_update.last_name is not None:
        update_data["last_name"] = user_update.last_name
    if user_update.role is not None:
        if user_update.role != UserRole.ADMIN:
            await assert_nicht_letzter_admin(db, user_id, "Rolle herabstufen")
        update_data["role"] = user_update.role
    if user_update.permissions is not None:
        update_data["permissions"] = user_update.permissions.dict()
    if user_update.is_active is not None:
        if user_update.is_active is False:
            await assert_nicht_letzter_admin(db, user_id, "Deaktivieren")
        update_data["is_active"] = user_update.is_active
    
    if update_data:
        try:
            await db.users.update_one(
                {"id": user_id},
                {"$set": update_data}
            )
        except DuplicateKeyError:
            raise HTTPException(
                status_code=409,
                detail="Diese E-Mail-Adresse gehoert bereits zu einem anderen Zugang")

    user = await db.users.find_one({"id": user_id})
    return User(**user)


@router.delete("/users/{user_id}")
async def delete_user(user_id: str, current_user: User = Depends(get_current_user)):
    """Delete a user (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete your own account")
    
    await assert_nicht_letzter_admin(db, user_id, "Loeschen")
    
    nutzer = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not nutzer:
        raise HTTPException(status_code=404, detail="User not found")

    # Ein Mitarbeiter wird **nie** geloescht, immer pseudonymisiert
    # (AUDIT.md #18): sein Datensatz ist die Aufloesungstabelle fuer
    # `created_by` & Co. (CLAUDE.md 5.11). Ohne ihn zeigte jeder Beleg wieder
    # eine nackte UUID, und die Angabe „wer war das" waere ersatzlos weg.
    return await loeschen.loesche_mitarbeiter(db, nutzer)
