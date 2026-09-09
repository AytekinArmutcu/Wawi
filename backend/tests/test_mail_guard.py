"""
Absicherung des E-Mail-Versands (AUDIT.md #7).

Fuenf Endpunkte verschicken Post ueber das Resend-Konto der Firma und nahmen
Empfaenger, Betreff, Text und Anhang unveraendert aus dem Request. Der Text
landete **roh** im Mail-HTML, der Anhang ohne jede Pruefung - und die
Abweichungs-Mail im Wareneingang brauchte nicht einmal einen Belegbezug.

Reiner Unit-Test. **Kein `send-email` wird aufgerufen**: Resend verschickt mit
gueltigem Key echte Mails (CLAUDE.md 5.9).
"""
import base64
import os
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from utils.attachments import MAX_CUSTOMER_FILE_BYTES  # noqa: E402
from utils.mail_guard import (  # noqa: E402
    clean_attachment,
    clean_recipient,
    clean_subject,
    clean_text_block,
)


# ---------------------------------------------------------------------------
# Empfaenger
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("adresse", [
    "kunde@firma.de",
    "vorname.nachname+tag@sub.firma.co.uk",
    "  mit@leerzeichen.de  ",
])
def test_gueltige_adressen(adresse):
    assert clean_recipient(adresse) == adresse.strip()


@pytest.mark.parametrize("adresse", [
    "", "   ", None,
    "keine-adresse",
    "ohne@punkt",
    "zwei@@at.de",
    "mit leerzeichen@firma.de",
    "a@b.de, c@d.de",          # zwei Adressen in einem Feld
    "a@b.de\nBcc: heimlich@x.de",  # Umbruch im Feld
])
def test_ungueltige_adressen(adresse):
    with pytest.raises(HTTPException):
        clean_recipient(adresse)


def test_fehlende_adresse_ist_400_nicht_422():
    with pytest.raises(HTTPException) as exc:
        clean_recipient("")
    assert exc.value.status_code == 400


# ---------------------------------------------------------------------------
# Betreff
# ---------------------------------------------------------------------------

def test_betreff_ohne_umbrueche():
    assert "\n" not in clean_subject("Zeile1\nZeile2")
    assert "\r" not in clean_subject("Zeile1\r\nZeile2")


def test_betreff_faellt_auf_die_vorgabe_zurueck():
    assert clean_subject("", "Angebot ANG-1") == "Angebot ANG-1"
    assert clean_subject(None, "Angebot ANG-1") == "Angebot ANG-1"
    assert clean_subject("Eigener", "Angebot ANG-1") == "Eigener"


def test_betreff_wird_gekuerzt():
    assert len(clean_subject("x" * 500)) == 200


# ---------------------------------------------------------------------------
# Freitext
# ---------------------------------------------------------------------------

def test_freitext_wird_escaped():
    """Der Kern: kein fremdes Markup, keine fremden Links in einer Mail,
    die mit Absender und Briefkopf der Firma rausgeht."""
    boese = '<a href="https://angreifer.example">Jetzt Zahlung bestaetigen</a>'
    ergebnis = clean_text_block(boese)
    assert "<a href" not in ergebnis
    assert "&lt;a href" in ergebnis


def test_freitext_behaelt_umbrueche():
    assert clean_text_block("Zeile1\nZeile2") == "Zeile1<br>Zeile2"


def test_freitext_leer():
    assert clean_text_block("") == ""
    assert clean_text_block(None) == ""


# ---------------------------------------------------------------------------
# Anhang
# ---------------------------------------------------------------------------

def _anhang(name: str, groesse: int = 100):
    return {"filename": name, "content": base64.b64encode(b"x" * groesse).decode()}


def test_kein_anhang():
    assert clean_attachment(None) is None
    assert clean_attachment({}) is None
    assert clean_attachment({"filename": "x.pdf"}) is None  # ohne Inhalt


@pytest.mark.parametrize("name", ["Angebot.pdf", "Bild.PNG", "Liste.xlsx", "Druck.ai"])
def test_erlaubte_dateitypen(name):
    ergebnis = clean_attachment(_anhang(name))
    assert ergebnis["filename"] == name


@pytest.mark.parametrize("name", ["schad.exe", "skript.bat", "makro.js", "ohne_endung"])
def test_verbotene_dateitypen(name):
    """Vorher ging jeder Base64-Inhalt unter jedem Namen raus."""
    with pytest.raises(HTTPException) as exc:
        clean_attachment(_anhang(name))
    assert exc.value.status_code == 422


def test_pfad_im_dateinamen_wird_entfernt():
    ergebnis = clean_attachment(_anhang("..\\\\..\\\\windows\\\\system32\\\\datei.pdf"))
    assert ergebnis["filename"] == "datei.pdf"


def test_zu_grosser_anhang():
    with pytest.raises(HTTPException) as exc:
        clean_attachment(_anhang("gross.pdf", MAX_CUSTOMER_FILE_BYTES + 1))
    assert exc.value.status_code == 413


def test_kaputte_base64_daten():
    with pytest.raises(HTTPException) as exc:
        clean_attachment({"filename": "x.pdf", "content": "das ist kein base64!!!"})
    assert exc.value.status_code == 422


# ---------------------------------------------------------------------------
# Abweichungs-Mail: Belegbezug ist Pflicht
# ---------------------------------------------------------------------------

def _client():
    from starlette.testclient import TestClient

    from models import User, UserPermissions, UserRole
    from routes.helpers.auth import get_current_user
    from server import app

    admin = User(id="a1", email="a@test.de", role=UserRole.ADMIN,
                 permissions=UserPermissions())
    app.dependency_overrides[get_current_user] = lambda: admin
    return TestClient(app)


@pytest.mark.parametrize("rumpf", [
    {"to_email": "opfer@example.com", "subject": "Ihre Rechnung", "body": "<a href=x>klick</a>"},
    {"to_email": "opfer@example.com", "body": "x", "order_id": "abc"},          # ohne item_index
    {"to_email": "opfer@example.com", "body": "x", "item_index": 0},            # ohne order_id
])
def test_abweichungsmail_ohne_belegbezug_wird_abgelehnt(rumpf):
    """Der Kern des Befunds: ohne Bezug war das ein allgemeiner Mailversand
    ueber das Resend-Konto der Firma - mit freiem Empfaenger, Betreff und
    rohem HTML-Rumpf.

    Die Pruefung greift **vor** dem Datenbankzugriff, deshalb laeuft der Test
    ohne MongoDB - und ein Angreifer kaeme gar nicht erst bis dorthin.
    """
    antwort = _client().post("/api/warehouse/incoming/send-deviation-email", json=rumpf)
    assert antwort.status_code == 400, antwort.text
    assert "Bestellposition" in antwort.json()["detail"]


def test_abweichungsmail_prueft_den_typ_des_bezugs():
    antwort = _client().post(
        "/api/warehouse/incoming/send-deviation-email",
        json={"to_email": "a@b.de", "body": "x", "order_id": 5, "item_index": "nein"},
    )
    assert antwort.status_code == 422
