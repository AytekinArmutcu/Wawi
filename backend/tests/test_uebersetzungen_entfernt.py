"""
Die halbfertige Uebersetzung der Verkaufsanfrage ist entfernt (Backlog, CLAUDE.md 7).

Vier Endpunkte unter `/sales-inquiries/{id}/translations` nahmen Notizen und
Positionen in weiteren Sprachen an und legten sie in `inquiry_translations`
ab - gelesen hat sie **niemand**, weder PDF noch E-Mail. Das Frontend hatte
nur eine leere `TranslationModal.js`, die seit 2026-09-16 entfernt ist. Die
Sammlung wuchs also nur ueber direkte API-Aufrufe, stand in keiner Auskunft
(als "ohne Personenbezug" gefuehrt, obwohl `notes` Freitext ist) und wurde
beim Loeschen einer Anfrage nicht mitgenommen.

Weg sind: die vier Endpunkte und die beiden Modelle. Der DB-Reset leert die
Sammlung weiter, damit Altbestand dort verschwindet. Wer die Funktion baut,
faengt neu an - mit einem Leser.
"""
import os
import re
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 30)

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}


def test_keine_uebersetzungsroute_mehr():
    from server import app
    from _routen import api_routen

    treffer = [r.path for r in api_routen(app) if "translation" in (r.path or "")]
    assert not treffer, treffer


def test_kein_code_spricht_die_sammlung_noch_an():
    offen = []
    for ordner in ("routes", "services", "utils", "models"):
        for datei in (BACKEND / ordner).rglob("*.py"):
            quelle = datei.read_text(encoding="utf-8")
            if re.search(r"db\.inquiry_translations\b|InquiryTranslation", quelle):
                offen.append(str(datei.relative_to(BACKEND)))
    assert not offen, offen


def test_die_modelle_sind_weg():
    import models
    assert not hasattr(models, "InquiryTranslation")
    assert not hasattr(models, "InquiryTranslationCreate")


def test_der_reset_raeumt_den_altbestand_weiter_ab():
    import inspect
    from routes import settings

    assert '"inquiry_translations"' in inspect.getsource(settings.reset_database)


@pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
def test_die_api_kennt_den_pfad_nicht_mehr():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=60)
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    for methode, pfad in (("POST", "/translations"), ("GET", "/translations"),
                          ("GET", "/translations/en"), ("DELETE", "/translations/en")):
        antwort = s.request(methode, f"{BASE_URL}/api/sales-inquiries/gibt-es-nicht{pfad}",
                            json={"language": "en"} if methode == "POST" else None, timeout=60)
        assert antwort.status_code in (404, 405), (methode, pfad, antwort.status_code)
        assert "Sales inquiry not found" not in antwort.text \
            and "Translation not found" not in antwort.text, "der Endpunkt lebt noch"
