"""
Eine gekappte Liste ist nicht mehr still (AUDIT.md #20).

`GET /customers` hatte fest `limit(500)` mit `sort created_at desc`, `GET
/articles` ein `limit(500)` **ganz ohne Sortierung**. Ab dem 501. Datensatz
fehlten die aeltesten Kunden bzw. beliebige Produkte in **jedem** Auswahlfeld -
fuer einen Altkunden liess sich damit kein Beleg mehr anlegen, und niemand sah,
warum. Ein Verpackungshaendler mit einigen Jahren Historie erreicht das.

Drei Dinge sind jetzt anders:

* `?q=` sucht **serverseitig** - man muss den Stamm nicht mehr komplett laden,
  um einen alten Kunden zu finden.
* `?skip=`/`?limit=` kommen an den Rest; `limit` ist gedeckelt, damit ein
  `?limit=999999` nicht die ganze Sammlung zieht.
* `X-Total-Count` und `X-Truncated` sagen, dass etwas fehlt. Das Frontend macht
  daraus **an einer Stelle** einen sichtbaren Hinweis (Response-Interceptor),
  statt an 21 Aufrufstellen.

Integrationstest gegen die laufende API.
"""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"KAPPUNG_{uuid.uuid4().hex[:6]}"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture(scope="module")
def kunden(session):
    """Drei Kunden, deren Namen sich gezielt suchen lassen."""
    ids = []
    for i in range(3):
        r = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
            "customer_number": f"K-{MARKE}-{i}",
            "company": f"{MARKE} Handel {i}",
            "first_name": "Kapp", "last_name": f"Ung{i}",
        })
        assert r.status_code == 200, r.text
        ids.append(r.json()["id"])
    yield ids
    for kid in ids:
        session.delete(f"{BASE_URL}/api/customers/{kid}", timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# Die Kappung ist sichtbar
# ---------------------------------------------------------------------------

def test_gekappte_liste_sagt_es(session, kunden):
    """Der Kern des Befunds."""
    r = session.get(f"{BASE_URL}/api/customers", params={"limit": 1}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert len(r.json()) == 1
    assert r.headers.get("X-Truncated") == "true"
    assert int(r.headers["X-Total-Count"]) > 1


def test_vollstaendige_liste_sagt_nichts(session, kunden):
    r = session.get(f"{BASE_URL}/api/customers", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert "X-Truncated" not in r.headers
    assert int(r.headers["X-Total-Count"]) == len(r.json())


def test_artikel_liste_ebenso(session):
    r = session.get(f"{BASE_URL}/api/articles", params={"limit": 1}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert "X-Total-Count" in r.headers


# ---------------------------------------------------------------------------
# Man kommt an die uebrigen heran
# ---------------------------------------------------------------------------

def test_suche_findet_gezielt(session, kunden):
    """Ohne serverseitige Suche muesste man den ganzen Stamm laden.

    Seit 2026-11-24 muss jedes Wort *irgendwo* vorkommen (Kundenliste,
    `test_kundenliste.py`). „Handel 1“ traf damit alle drei, sobald die
    zufaellige Marke eine 1 enthielt - gesucht wird deshalb ueber den
    eindeutigen Nachnamen.
    """
    r = session.get(f"{BASE_URL}/api/customers", params={"q": f"{MARKE} Ung1"},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert len(r.json()) == 1
    assert r.json()[0]["company"] == f"{MARKE} Handel 1"


def test_suche_geht_auch_ueber_die_kundennummer(session, kunden):
    r = session.get(f"{BASE_URL}/api/customers", params={"q": f"K-{MARKE}-2"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert len(r.json()) == 1


def test_suchbegriff_ist_text_kein_regex(session, kunden):
    """Wie in #27 - der Begriff darf kein Muster sein."""
    r = session.get(f"{BASE_URL}/api/customers", params={"q": ".*"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json() == [], "`.*` hat als Muster gewirkt"


def test_blaettern_erreicht_die_uebrigen(session, kunden):
    erste = session.get(f"{BASE_URL}/api/customers", params={"limit": 1, "skip": 0},
                        timeout=TIMEOUT).json()
    zweite = session.get(f"{BASE_URL}/api/customers", params={"limit": 1, "skip": 1},
                         timeout=TIMEOUT).json()
    assert erste and zweite
    assert erste[0]["id"] != zweite[0]["id"]


def test_limit_ist_gedeckelt(session):
    """Sonst zoege ein `?limit=999999` die ganze Sammlung."""
    from routes.customers import MAX_LISTE

    r = session.get(f"{BASE_URL}/api/customers", params={"limit": 999999}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert len(r.json()) <= MAX_LISTE


# ---------------------------------------------------------------------------
# Die schlanke Liste fuer Auswahlfelder
# ---------------------------------------------------------------------------

def test_lookup_liefert_nur_was_ein_dropdown_braucht(session, kunden):
    r = session.get(f"{BASE_URL}/api/customers/lookup", params={"q": MARKE}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert len(r.json()) == 3
    eintrag = r.json()[0]
    # Seit 2026-11-24 die vollstaendige Kundenauswahl (CLAUDE.md §5.10), die
    # Felder im Einzelnen haelt `test_kundenauswahl.py` fest.
    assert set(eintrag) <= {"id", "customer_number", "name", "company", "first_name",
                            "last_name", "city", "postal_code", "customer_type",
                            "is_active", "is_internal_warehouse", "is_vat_free",
                            "language", "has_email"}
    assert "contacts" not in eintrag
    assert "billing_address" not in eintrag


def test_lookup_kollidiert_nicht_mit_der_kunden_id(session):
    """`/customers/lookup` muss **vor** `/customers/{id}` stehen, sonst waere
    `lookup` eine Kundennummer."""
    r = session.get(f"{BASE_URL}/api/customers/lookup", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), list)


# ---------------------------------------------------------------------------
# Das Frontend meldet es
# ---------------------------------------------------------------------------

def test_interceptor_meldet_die_kappung():
    from pathlib import Path

    quelle = (Path(__file__).resolve().parents[2]
              / "frontend" / "src" / "utils" / "apiClient.js").read_text(encoding="utf-8")
    assert "x-truncated" in quelle
    assert "liste-gekappt" in quelle


def test_oberflaeche_zeigt_den_hinweis():
    from pathlib import Path

    app = (Path(__file__).resolve().parents[2]
           / "frontend" / "src" / "App.js").read_text(encoding="utf-8")
    assert "liste-gekappt" in app
    assert "unvoll" in app.lower()


def test_header_sind_fuer_das_frontend_sichtbar():
    """Ohne `expose_headers` saehe das Frontend sie im Entwicklungs-Setup nicht."""
    from pathlib import Path

    server = (Path(__file__).resolve().parents[1] / "server.py").read_text(encoding="utf-8")
    assert "X-Truncated" in server
    assert "X-Total-Count" in server
