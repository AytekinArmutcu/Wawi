"""
Oeffentliche Angaben fuer Impressum und Datenschutzerklaerung (AUDIT.md #121).

Bis 2026-09-25 standen beide Seiten fest im Frontend - mit dem Entwickler als
Verantwortlichem, mit Cookies, die es nicht gibt, einer offenen Registrierung,
die es nicht gibt, und ohne Resend und Make.com als Empfaenger. Verantwortlich
ist aber, wer die Anwendung betreibt. Deshalb kommen die Angaben jetzt aus
dem, was in der Anwendung ohnehin steht:

* **Betreiber** aus den Firmendaten (Einstellungen -> Unternehmen),
* **Empfaenger** aus ``auskunft.EMPFAENGER`` - dieselbe Liste, die die
  Auskunft nach Art. 15 herausgibt -, und nur die, die eingerichtet sind,
* **Frist des Versandprotokolls** aus ``SENT_EMAILS_AUFBEWAHRUNG_TAGE`` (#120).

**Ohne Anmeldung erreichbar**, weil Impressum und Datenschutzerklaerung vor
dem Login lesbar sein muessen. Herausgegeben wird deshalb nur, was ins
Impressum gehoert (``OEFFENTLICHE_FELDER``) - keine Bankverbindung, keine
Steuernummer, kein Logo. Die Felder stehen als Positivliste: ein neues Feld in
den Firmendaten wird nicht von selbst oeffentlich.

**Firmenauftritt** (seit 2026-11-27): ``GET /public/branding`` liefert
Firmenname und hochgeladenes Logo (``logo_data``) fuer Anmeldeseite,
Startseite und Seitenleiste. Das Logo ist damit bewusst oeffentlich - nur
dieses Bild, die Positivliste des Impressums bleibt unveraendert und nennt es
weiterhin nicht.
"""
import os

from fastapi import APIRouter, Response

from .helpers import get_db
from .helpers.auskunft import EMPFAENGER, EMPFAENGER_SCHALTER
from .helpers.versand import FRIST_VARIABLE, aufbewahrung_tage

router = APIRouter()

#: Was aus den Firmendaten oeffentlich wird: die Angaben nach Paragraf 5 DDG.
OEFFENTLICHE_FELDER = (
    "company_name", "legal_form", "street", "postal_code", "city", "country",
    "phone", "email", "website", "managing_director",
    "commercial_register", "commercial_register_number", "vat_id",
)


def empfaenger_im_betrieb(umgebung=None) -> list:
    """Die Empfaenger aus ``auskunft.EMPFAENGER``, die eingerichtet sind.

    Ein Dienst ohne Schalter (DATEV-Export) gilt immer; einer mit Schaltern,
    sobald einer davon gesetzt ist. Ein nicht eingerichteter Dienst gehoert
    nicht in die Erklaerung - sie behauptete sonst eine Uebermittlung, die es
    nicht gibt.
    """
    umgebung = os.environ if umgebung is None else umgebung
    liste = []
    for eintrag in EMPFAENGER:
        schalter = EMPFAENGER_SCHALTER[eintrag["dienst"]]
        if schalter and not any(str(umgebung.get(s) or "").strip() for s in schalter):
            continue
        liste.append({k: eintrag[k] for k in ("dienst", "sitz", "zweck", "uebermittelt")})
    return liste


@router.get("/public/imprint")
async def oeffentliche_angaben():
    """Betreiber, Empfaenger und Protokollfrist - ohne Anmeldung."""
    db = get_db()
    firma = await db.company_settings.find_one({}, {"_id": 0}) or {}
    betreiber = {feld: firma.get(feld) for feld in OEFFENTLICHE_FELDER}
    if not str(betreiber.get("company_name") or "").strip():
        betreiber = None
    try:
        frist = aufbewahrung_tage(os.environ.get(FRIST_VARIABLE))
    except ValueError:  # haelt ohnehin den Start an (#120); hier nur nichts behaupten
        frist = None
    return {
        "betreiber": betreiber,
        "empfaenger": empfaenger_im_betrieb(),
        "versandprotokoll_tage": frist,
    }


@router.get("/public/branding")
async def firmenauftritt(antwort: Response):
    """Firmenname und Logo fuer den Rahmen der Anwendung - ohne Anmeldung.

    Das Logo geht absichtlich als data-URL im JSON hinaus und **nicht** als
    eigene Bild-Antwort: ein SVG-Logo unter einer eigenen Adresse in unserem
    Origin koennte beim direkten Aufruf Skript ausfuehren; in
    ``<img src="data:...">`` laeuft keines. ``logo_url`` wird nicht
    ausgeliefert: ein fremdes Bild blockiert die CSP (``img-src 'self' data:
    blob:``) ohnehin, und eine fremde Adresse soll nicht oeffentlich werden.

    ``no-cache``: der Browser darf zwischenspeichern, fragt aber jedes Mal
    nach - ein neues Logo wirkt sofort.
    """
    db = get_db()
    firma = await db.company_settings.find_one(
        {}, {"_id": 0, "company_name": 1, "logo_data": 1}) or {}
    name = str(firma.get("company_name") or "").strip() or None
    logo = firma.get("logo_data")
    if not (isinstance(logo, str) and logo.startswith("data:image/")):
        logo = None
    antwort.headers["Cache-Control"] = "no-cache"
    return {"company_name": name, "logo_data": logo}
