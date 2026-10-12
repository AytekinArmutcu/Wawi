"""
Am Beleg steht die Nutzer-ID, nicht die Adresse (AUDIT.md #35).

An Belegen, Historien und Bewegungen stand die **E-Mail-Adresse** des
Mitarbeiters: in ``audit_log[].user_email``, an ``created_by``/``updated_by``
der Bestellung, an der Eingangsrechnung (``uploaded_by``), im Statusverlauf
der Fracht (``changed_by``), an Musterbewegungen (``created_by_email``) und im
Freitext der Lager-Historie („abgespalten durch max@firma.de").

Gebraucht wird davon nur, **wer** es war. Die Adresse ist zugleich
Anmeldekennung und Kontaktkanal und lag damit verstreut ueber ein Dutzend
Sammlungen - jede einzelne muesste ein Loeschbegehren anfassen, und die
Auskunft (#39) muss bis heute nach ID *und* Adresse suchen.

Dazu kam ein stiller Fehler: ``getattr(current_user, "full_name", None)``
gab es am Modell gar nicht. Der Ausdruck lieferte immer ``None`` und fiel auf
``current_user.email`` zurueck - genau das, was er vermeiden sollte.

Integrationstest gegen die laufende API, dazu Unit-Tests fuer die Helfer und
ein Lauf des Migrationsskripts auf einem kuenstlichen Altbestand.
"""
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from models import User, UserRole  # noqa: E402
from _testdaten import Testdaten, sitzung  # noqa: E402
from routes.helpers import nutzer  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
braucht_db = pytest.mark.skipif(not os.environ.get("MONGO_URL"), reason="MONGO_URL fehlt")

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"TEST_NUTZERID_{uuid.uuid4().hex[:8]}"


# ---------------------------------------------------------------------------
# `full_name` gab es nicht
# ---------------------------------------------------------------------------

def _user(**felder) -> User:
    return User(id="u-1", email="max@firma.de", role=UserRole.EMPLOYEE, **felder)


def test_full_name_existiert_und_nimmt_den_namen():
    """Zwei Stellen schrieben `getattr(current_user, "full_name", None) or
    current_user.email` - das `getattr` lieferte immer `None`."""
    assert _user(first_name="Max", last_name="Mustermann").full_name == "Max Mustermann"
    assert _user(first_name="Max").full_name == "Max"


def test_full_name_faellt_nur_ganz_ohne_namen_auf_die_adresse():
    """Ein leeres Feld waere in einer Historie schlimmer als eine Adresse."""
    assert _user().full_name == "max@firma.de"


def test_label_nimmt_den_namen_fuer_den_freitext():
    """„abgespalten durch Max Mustermann" - nicht die Adresse (zu viel) und
    nicht die ID (fuer einen Menschen wertlos)."""
    assert nutzer.label(_user(first_name="Max", last_name="Mustermann")) == "Max Mustermann"
    assert nutzer.label(None) == ""


# ---------------------------------------------------------------------------
# Aufloesen beim Lesen
# ---------------------------------------------------------------------------

def test_bekannte_id_wird_zum_namen():
    assert nutzer.anzeigename("u-1", {"u-1": "Max Mustermann"}) == "Max Mustermann"


def test_altbestand_bleibt_lesbar():
    """Eine alte Zeile traegt eine Adresse. Sie zu einem Strich zu machen,
    nur weil sie alt ist, waere schlechter als sie zu zeigen."""
    assert nutzer.anzeigename("max@firma.de", {"u-1": "Max"}) == "max@firma.de"
    assert nutzer.anzeigename(None, {}) == ""


class _FakeCursor:
    def __init__(self, docs):
        self._docs = docs

    async def to_list(self, _n):
        return self._docs


class _FakeUsers:
    def __init__(self, docs):
        self._docs = docs
        self.aufrufe = 0

    def find(self, filter_, _projection):
        self.aufrufe += 1
        ids = filter_["id"]["$in"]
        return _FakeCursor([d for d in self._docs if d["id"] in ids])


class _FakeDb:
    def __init__(self, docs):
        self.users = _FakeUsers(docs)


def test_ein_zugriff_fuer_alle_belege():
    """Ein Zugriff je Beleg waere N+1 - dieselbe Ueberlegung wie bei
    `load_cliche_multipliers`."""
    import asyncio

    db = _FakeDb([{"id": "u-1", "first_name": "Max", "last_name": "Mustermann"},
                  {"id": "u-2", "first_name": "Eva", "last_name": "Beispiel"}])
    belege = [{"created_by": "u-1"}, {"created_by": "u-2"}, {"created_by": "u-1"}]

    ergebnis = asyncio.run(nutzer.mit_namen(db, belege))

    assert db.users.aufrufe == 1, f"{db.users.aufrufe} Zugriffe fuer 3 Belege"
    assert [b["created_by_name"] for b in ergebnis] == [
        "Max Mustermann", "Eva Beispiel", "Max Mustermann"]
    # Das Originalfeld bleibt unberuehrt - die Feldnamen sind Vertrag.
    assert [b["created_by"] for b in ergebnis] == ["u-1", "u-2", "u-1"]


def test_eingebettete_verlaeufe_werden_mit_aufgeloest():
    """`audit_log` und der Statusverlauf der Fracht liegen **im** Beleg -
    ohne sie blieben dort nackte UUIDs stehen."""
    import asyncio

    db = _FakeDb([{"id": "u-1", "first_name": "Max", "last_name": "Mustermann"}])
    beleg = {
        "audit_log": [{"user_id": "u-1", "field": "quantity"},
                      {"user_email": "alt@firma.de", "field": "quantity"}],
        "outgoing_status_history": [{"changed_by": "u-1"}],
    }

    ergebnis = asyncio.run(nutzer.mit_namen(db, beleg))

    assert ergebnis["audit_log"][0]["user_name"] == "Max Mustermann"
    assert "user_name" not in ergebnis["audit_log"][1], "alter Eintrag angefasst"
    assert ergebnis["outgoing_status_history"][0]["changed_by_name"] == "Max Mustermann"


def test_unbekannte_id_wird_nicht_zu_nichts():
    import asyncio

    db = _FakeDb([])
    ergebnis = asyncio.run(nutzer.mit_namen(db, [{"created_by": "geloescht"}]))
    assert ergebnis[0]["created_by_name"] == "geloescht"


# ---------------------------------------------------------------------------
# Keine Adresse mehr im Code
# ---------------------------------------------------------------------------

def test_kein_endpunkt_speichert_mehr_die_adresse():
    """Der Sucher: `current_user.email` darf ausserhalb von `auth.py` nirgends
    mehr in ein Dokument gehen."""
    import re

    backend = Path(__file__).resolve().parents[1]
    treffer = []
    for datei in sorted((backend / "routes").rglob("*.py")):
        if datei.name == "auth.py":
            continue  # dort wird angemeldet, da gehoert die Adresse hin
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if zeile.lstrip().startswith("#"):
                continue
            if re.search(r"current_user\.email", zeile):
                treffer.append(f"{datei.name}:{nr}: {zeile.strip()[:80]}")
    assert not treffer, "Adresse statt ID:\n  " + "\n  ".join(treffer)


def test_der_sucher_findet_ueberhaupt_etwas():
    backend = Path(__file__).resolve().parents[1]
    quelle = (backend / "routes" / "auth.py").read_text(encoding="utf-8")
    assert "current_user" in quelle


def test_das_audit_log_fuehrt_die_id():
    from routes.helpers.audit import build_item_audit_entries

    eintraege = build_item_audit_entries(
        [{"position_number": 1, "quantity": 100}],
        [{"position_number": 1, "quantity": 200}],
        user_id="u-1",
    )
    assert eintraege, "kein Eintrag erzeugt"
    assert eintraege[0]["user_id"] == "u-1"
    assert "user_email" not in eintraege[0]


# ---------------------------------------------------------------------------
# Die Endpunkte
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    s.angemeldet = r.json()["user"]
    yield s
    _aufraeumen()


def _db():
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


def _aufraeumen():
    """Netz fuer die Altbestands-Dokumente der Migrationstests - nur ueber die
    ID, die mit der Marke beginnt. Bis 2026-10-12 ging es ueber die Notiz, und
    weil der Bestellungs-Test die Marke in eine fremde Bestellung schrieb,
    loeschte das Aufraeumen eben diese fremde Bestellung."""
    try:
        client, db = _db()
        for sammlung in ("purchase_orders", "incoming_invoices", "registered_freight"):
            db[sammlung].delete_many({"id": {"$regex": f"^{MARKE}"}})
        client.close()
    except Exception:
        pass


@pytest.fixture(scope="module")
def daten():
    """Eigene Belege (CLAUDE.md §8). Vorher nahmen die Tests die erstbeste
    Bestellung im Entwurf bzw. die erstbeste AB der Datenbank und sprangen
    ohne liegengebliebene Belege anderer Tests aus."""
    d = Testdaten(sitzung(), MARKE)
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def eigene_bestellung(daten):
    """Bestellung im Entwurf aus einem freigegebenen Angebot."""
    angebot = daten.angebot()
    daten.freigeben(angebot["id"])
    return daten.bestellen(angebot["id"])


def _menge_aendern(positionen):
    """Positionen mit geaenderter Menge - daraus entsteht ein Audit-Eintrag."""
    return [{**p, "quantity": (p.get("quantity") or 0) + 1000} for p in positionen]


@braucht_api
@braucht_db
def test_die_bestellung_speichert_die_id(session, eigene_bestellung):
    """Am Beleg steht die ID: `created_by` aus der Umwandlung und der
    Audit-Eintrag, den `PUT /purchase-orders/{id}` bei einer Mengenaenderung
    schreibt. Ein `updated_by` schreibt der Endpunkt gar nicht; vorher pruefte
    der Test es nur, wenn es eins gab, und bestand damit immer."""
    r = session.put(f"{BASE_URL}/api/purchase-orders/{eigene_bestellung['id']}", timeout=TIMEOUT,
                    json={"notes": f"{MARKE} - Nutzerbezug",
                          "items": _menge_aendern(eigene_bestellung["items"])})
    assert r.status_code == 200, r.text

    client, db = _db()
    roh = db.purchase_orders.find_one(
        {"id": eigene_bestellung["id"]},
        {"_id": 0, "created_by": 1, "updated_by": 1, "audit_log": 1})
    client.close()
    ich = session.angemeldet["id"]
    assert roh["created_by"] == ich
    assert "@" not in (roh.get("updated_by") or ""), roh["updated_by"]
    assert roh.get("audit_log"), "die Mengenaenderung hat keinen Audit-Eintrag geschrieben"
    for eintrag in roh["audit_log"]:
        assert eintrag.get("user_id") == ich, eintrag
        assert "user_email" not in eintrag, eintrag


@braucht_api
def test_die_bestellung_liefert_den_namen_dazu(session, eigene_bestellung):
    """Gespeichert wird die ID, angezeigt der Name - aufgeloest beim Lesen."""
    einzeln = session.get(
        f"{BASE_URL}/api/purchase-orders/{eigene_bestellung['id']}", timeout=TIMEOUT).json()
    assert einzeln["created_by"] == session.angemeldet["id"], (
        "das Originalfeld wurde veraendert - die Feldnamen sind Vertrag")
    assert "created_by_name" in einzeln, "der Name fehlt in der Antwort"
    assert einzeln["created_by_name"], "der Name ist leer"
    assert einzeln["created_by_name"] != einzeln["created_by"], "die ID statt des Namens"


@braucht_api
def test_die_auftragsbestaetigung_loest_das_audit_log_auf(session, daten):
    """Eine Mengenaenderung an der AB schreibt einen Audit-Eintrag mit der ID;
    die Detailseite bekommt den Namen dazu. Vorher pruefte der Test nur
    Eintraege, die es zufaellig schon gab - auf einer frischen AB keinen."""
    ab = daten.auftragsbestaetigung(daten.angebot()["id"])
    r = session.put(f"{BASE_URL}/api/order-confirmations/{ab['id']}", timeout=TIMEOUT,
                    json={"items": _menge_aendern(ab["items"])})
    assert r.status_code == 200, r.text

    einzeln = session.get(
        f"{BASE_URL}/api/order-confirmations/{ab['id']}", timeout=TIMEOUT).json()
    assert einzeln.get("audit_log"), "kein Audit-Eintrag nach der Mengenaenderung"
    for eintrag in einzeln["audit_log"]:
        assert eintrag.get("user_id") == session.angemeldet["id"], eintrag
        assert eintrag.get("user_name"), "user_id ohne aufgeloesten Namen"
        assert eintrag["user_name"] != eintrag["user_id"]


# ---------------------------------------------------------------------------
# Das Migrationsskript
# ---------------------------------------------------------------------------

@braucht_db
def test_die_migration_schreibt_altbestand_um(session):
    """Kuenstlicher Altbestand, dann der echte Skriptlauf.

    Auf beiden Wegwerf-Datenbanken gab es keine Adressen mehr an Belegen - die
    betroffenen Schreibpfade waren in den Testdaten nie gelaufen. Ohne diesen
    Fall waere das Skript ungetestet.
    """
    client, db = _db()
    ich = session.angemeldet
    adresse = ich["email"]
    bestell_id = f"{MARKE}-po"
    fracht_id = f"{MARKE}-fracht"

    db.purchase_orders.insert_one({
        "id": bestell_id, "order_number": f"{MARKE}-1",
        "notes": f"{MARKE} - Altbestand",
        "created_by": adresse, "updated_by": adresse,
        "audit_log": [{"timestamp": "2026-01-01T00:00:00+00:00",
                       "user_email": adresse, "field": "quantity"}],
    })
    db.registered_freight.insert_one({
        "id": fracht_id,
        "outgoing_status_history": [{"changed_by": adresse, "to_status": "packed"}],
    })
    db.incoming_invoices.insert_one({
        "id": f"{MARKE}-er", "notes": f"{MARKE}", "uploaded_by": adresse})

    try:
        umgebung = dict(os.environ)
        umgebung["DB_NAME"] = os.environ.get("DB_NAME", "business_central")
        lauf = subprocess.run(
            [sys.executable, "-m", "backend.scripts.migrate_nutzer_ids"],
            cwd=str(Path(__file__).resolve().parents[2]),
            env=umgebung, capture_output=True, text=True, timeout=180)
        assert lauf.returncode == 0, lauf.stderr[-800:]

        po = db.purchase_orders.find_one({"id": bestell_id}, {"_id": 0})
        assert po["created_by"] == ich["id"], po["created_by"]
        assert po["updated_by"] == ich["id"]
        assert po["audit_log"][0]["user_id"] == ich["id"]
        assert "user_email" not in po["audit_log"][0]

        fracht = db.registered_freight.find_one({"id": fracht_id}, {"_id": 0})
        assert fracht["outgoing_status_history"][0]["changed_by"] == ich["id"]

        er = db.incoming_invoices.find_one({"id": f"{MARKE}-er"}, {"_id": 0})
        assert er["uploaded_by"] == ich["id"]

        # Zweiter Lauf: nichts mehr zu tun.
        nochmal = subprocess.run(
            [sys.executable, "-m", "backend.scripts.migrate_nutzer_ids", "--dry-run"],
            cwd=str(Path(__file__).resolve().parents[2]),
            env=umgebung, capture_output=True, text=True, timeout=180)
        assert "nichts zu tun" in nochmal.stdout, nochmal.stdout[-500:]
    finally:
        db.purchase_orders.delete_one({"id": bestell_id})
        db.registered_freight.delete_one({"id": fracht_id})
        db.incoming_invoices.delete_one({"id": f"{MARKE}-er"})
        client.close()


@braucht_db
def test_eine_unbekannte_adresse_bleibt_stehen(session):
    """Ein Mitarbeiter, den es nicht mehr gibt, laesst sich nicht aufloesen.
    Seine Adresse zu loeschen vernichtete die Angabe „wer war das" ersatzlos -
    das ist eine Entscheidung des Betreibers, nicht des Skripts."""
    client, db = _db()
    bestell_id = f"{MARKE}-fremd"
    db.purchase_orders.insert_one({
        "id": bestell_id, "notes": f"{MARKE} - fremd",
        "created_by": "gibt.es.nicht.mehr@firma.de",
    })
    try:
        umgebung = dict(os.environ)
        umgebung["DB_NAME"] = os.environ.get("DB_NAME", "business_central")
        lauf = subprocess.run(
            [sys.executable, "-m", "backend.scripts.migrate_nutzer_ids"],
            cwd=str(Path(__file__).resolve().parents[2]),
            env=umgebung, capture_output=True, text=True, timeout=180)
        assert lauf.returncode == 0, lauf.stderr[-500:]
        assert "gibt.es.nicht.mehr@firma.de" in lauf.stdout

        po = db.purchase_orders.find_one({"id": bestell_id}, {"_id": 0})
        assert po["created_by"] == "gibt.es.nicht.mehr@firma.de"
    finally:
        db.purchase_orders.delete_one({"id": bestell_id})
        client.close()


# ---------------------------------------------------------------------------
# Was im Browser liegen bleibt
# ---------------------------------------------------------------------------

def test_der_browser_speichert_nur_das_noetige():
    """`localStorage.user` enthielt den kompletten Datensatz aus der
    Login-Antwort, inklusive `email` und `created_at`."""
    quelle = (Path(__file__).resolve().parents[2] / "frontend" / "src"
              / "utils" / "sessionUser.js").read_text(encoding="utf-8")
    assert "'id', 'role', 'first_name', 'last_name', 'permissions'" in quelle
    assert "email" not in quelle.split("ERLAUBTE_FELDER")[1].split("]")[0]


def test_app_js_speichert_nur_den_schlanken_nutzer():
    quelle = (Path(__file__).resolve().parents[2] / "frontend" / "src"
              / "App.js").read_text(encoding="utf-8")
    # Nirgends darf die rohe Login-Antwort gespeichert werden.
    for zeile in quelle.splitlines():
        if "localStorage.setItem('user'" in zeile:
            assert "userData" not in zeile, (
                "die vollstaendige Login-Antwort wandert in den Browser: " + zeile.strip())
    assert "schlankerNutzer" in quelle
