"""
Loeschen heisst pseudonymisieren (AUDIT.md #18).

Bis 2026-09-10 war jede Loeschung ein ``delete_one`` auf genau eine Sammlung -
**die Rechtslage auf den Kopf gestellt**: der Stammsatz, der geloescht werden
*darf*, verschwand; die Belege, die zehn Jahre aufbewahrt werden *muessen*,
behielten Name, Anschrift und Ansprechpartner. Ein Loeschbegehren nach Art. 17
war technisch nicht erfuellbar, und zurueck blieb ein Kunde, den man nicht mehr
aufrufen, aber auf jedem Beleg lesen konnte.

Die Tests hier decken drei Dinge ab:

* die **Regel** als Unit-Test - was bleibt stehen, was geht,
* den **Sucher**, der Loeschung und Auskunft aneinander bindet: beide muessen
  dieselben Fundstellen kennen, sonst gibt die eine Daten heraus, die die
  andere nicht findet,
* den **Ablauf** gegen die laufende API, mit eigens angelegten Datensaetzen -
  geloescht wird ausschliesslich, was dieser Lauf selbst erzeugt hat.
"""
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import auskunft, loeschen  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"TESTLOESCH{uuid.uuid4().hex[:8].upper()}"


# ---------------------------------------------------------------------------
# Die Regel
# ---------------------------------------------------------------------------

def test_der_firmenname_bleibt_stehen():
    """Er ist Pflichtangabe auf der Rechnung (Paragraf 14 UStG).

    Art. 17 Abs. 3 Buchst. b nimmt genau diesen Fall aus - ohne
    Rechnungsempfaenger waere die Rechnung keine mehr.
    """
    neu = loeschen.kunde_pseudonym({"company": "Mueller GmbH",
                                    "first_name": "Thomas", "last_name": "Mueller"})
    assert "company" not in neu, "der Firmenname wuerde ueberschrieben"
    assert "billing_address" not in neu, "die Rechnungsanschrift wuerde ueberschrieben"
    assert "customer_number" not in neu, "die Belege verweisen auf die Nummer"


def test_bei_einer_firma_geht_der_personenname():
    """Daneben ist er nur Kontaktangabe."""
    neu = loeschen.kunde_pseudonym({"company": "Mueller GmbH",
                                    "first_name": "Thomas", "last_name": "Mueller"})
    assert neu["last_name"] == "(geloescht)"
    assert neu["first_name"] == ""


def test_beim_einzelkunden_bleibt_der_personenname():
    """Der Kern der Unterscheidung.

    Ein Beleg fuehrt ``customer_name = company or "Vorname Nachname"``. Ohne
    Firma **ist** der Personenname der Rechnungsempfaenger; ihn zu loeschen
    hiesse, die Rechnung ihrer Pflichtangabe zu berauben.
    """
    neu = loeschen.kunde_pseudonym({"company": "", "first_name": "Thomas",
                                    "last_name": "Mueller"})
    assert "last_name" not in neu
    assert "first_name" not in neu


def test_ein_kunde_ohne_firmenfeld_zaehlt_genauso():
    neu = loeschen.kunde_pseudonym({"first_name": "Thomas", "last_name": "Mueller"})
    assert "last_name" not in neu


def test_leerzeichen_sind_keine_firma():
    neu = loeschen.kunde_pseudonym({"company": "   ", "first_name": "T", "last_name": "M"})
    assert "last_name" not in neu


@pytest.mark.parametrize("feld", [
    "contacts", "delivery_addresses", "email_order_confirmation",
    "email_invoices", "notes", "internal_notes", "salutation",
])
def test_die_angaben_zur_person_gehen(feld):
    neu = loeschen.kunde_pseudonym({"company": "X GmbH"})
    assert feld in neu
    assert neu[feld] in (None, [])


def test_listenfelder_werden_leer_und_nicht_none():
    """Ein Feld, das im Modell eine Liste ist, darf nicht ``None`` werden -
    sonst schlaegt die naechste Validierung fehl."""
    neu = loeschen.kunde_pseudonym({"company": "X GmbH"})
    assert neu["contacts"] == []
    assert neu["delivery_addresses"] == []


def test_der_satz_wird_gesperrt_und_datiert():
    neu = loeschen.kunde_pseudonym({"company": "X GmbH"})
    assert neu["is_active"] is False
    assert neu["geloescht_am"]


def test_beim_lieferanten_bleibt_der_name_immer():
    """Er ist auf jeder Eingangsrechnung der Rechnungsaussteller."""
    neu = loeschen.lieferant_pseudonym({"name": "Folien AG"})
    assert "name" not in neu
    assert neu["contacts"] == []
    assert neu["is_active"] is False


def test_der_mitarbeiter_behaelt_seine_id():
    """Sein Datensatz ist die Aufloesungstabelle fuer `created_by` & Co.
    (CLAUDE.md 5.11). Ohne ihn zeigte jeder Beleg wieder eine nackte UUID."""
    neu = loeschen.mitarbeiter_pseudonym({"id": "u-1", "email": "max@firma.de"})
    assert "id" not in neu, "die ID wuerde ueberschrieben"
    assert neu["first_name"] == "Geloeschter"
    assert neu["last_name"] == "Nutzer"
    # Die Signatur der Kundenmails traegt Name und Durchwahl (CLAUDE.md 5.9c).
    assert "email_signature" in neu and neu["email_signature"] is None


def test_die_adresse_des_mitarbeiters_wird_unbrauchbar_und_eindeutig():
    """Sie ist zugleich Anmeldekennung - zwei geloeschte Nutzer duerfen sich
    nicht dieselbe teilen (es gibt einen Unique-Index auf `email`)."""
    a = loeschen.mitarbeiter_pseudonym({"id": "u-1"})["email"]
    b = loeschen.mitarbeiter_pseudonym({"id": "u-2"})["email"]
    assert a != b
    assert a.endswith("@example.com"), "reservierte Domain (RFC 2606), nimmt keine Post an"
    assert "u-1" in a


def test_die_ersatzadresse_kommt_durch_den_validator():
    """`User.email` ist ein `EmailStr`, und `GET /users` baut jede Zeile durch
    das Modell.

    Ein `@geloescht.invalid` lehnt `email-validator` als reservierte Domain ab -
    damit lief die **ganze Mitarbeiterliste** in einen 500, nicht nur die eine
    Zeile. Genau das ist am 2026-09-10 im Gesamtlauf aufgeschlagen.
    """
    from models import User

    pseudonym = loeschen.mitarbeiter_pseudonym({"id": "u-1"})
    User(**{"id": "u-1", "first_name": "x", "last_name": "y",
            "role": "employee", "password_hash": "x", **pseudonym})


def test_der_zugang_behaelt_einen_gueltigen_hash():
    """``None`` liesse den Passwortvergleich beim naechsten Anmeldeversuch mit
    einem 500 auflaufen statt mit einem 401."""
    neu = loeschen.mitarbeiter_pseudonym({"id": "u-1"})
    assert isinstance(neu["password_hash"], str)
    assert neu["password_hash"]
    assert neu["is_active"] is False


def test_zweimal_pseudonymisieren_gibt_nicht_denselben_hash():
    a = loeschen.mitarbeiter_pseudonym({"id": "u-1"})["password_hash"]
    b = loeschen.mitarbeiter_pseudonym({"id": "u-1"})["password_hash"]
    assert a != b


def test_der_belegtext_bleibt_stehen():
    """`notes` wird auf dem Beleg gedruckt und ist damit Teil des Belegs.

    Ihn zu leeren aenderte ein Dokument, das unveraendert bleiben muss
    (CLAUDE.md 5.6a). Die interne Notiz steht auf keinem Beleg und geht.
    """
    assert "notes" not in loeschen.BELEG_GEHT
    assert "internal_notes" in loeschen.BELEG_GEHT


def test_am_beleg_geht_der_ansprechpartner():
    for feld in ("contact_person", "contacts"):
        assert feld in loeschen.BELEG_GEHT


def test_ein_gesperrter_satz_laesst_sich_nicht_mehr_aendern():
    """Ohne diesen Riegel liesse sich ein geloeschter Kunde ueber ein simples
    „Speichern" wiederbeleben - die Formularmodelle tragen `is_active: True`
    als Vorgabe."""
    with pytest.raises(HTTPException) as fehler:
        loeschen.assert_nicht_pseudonymisiert(
            {"geloescht_am": "2026-09-10T00:00:00+00:00"}, "Dieser Kunde")
    assert fehler.value.status_code == 409


def test_ein_normaler_satz_bleibt_aenderbar():
    loeschen.assert_nicht_pseudonymisiert({"company": "X"}, "Dieser Kunde")


# ---------------------------------------------------------------------------
# Der Sucher: Loeschung und Auskunft muessen dasselbe wissen
# ---------------------------------------------------------------------------

def test_geloescht_wird_ueber_dieselbe_tabelle_wie_die_auskunft():
    """Der eigentliche Schutz gegen Auseinanderlaufen.

    Eine zweite Fundstellen-Liste waere die naechste, die veraltet: dann gaebe
    die Auskunft Daten heraus, die das Loeschen nicht findet - und der
    Betreiber haette schriftlich, dass er etwas hat, das er nicht loeschen
    kann.
    """
    import inspect

    quelle = inspect.getsource(loeschen)
    assert "auskunft._filter" in quelle
    assert "from . import auskunft" in quelle


def test_das_loeschen_kennt_keine_eigene_sammlungsliste():
    """Es laeuft die uebergebene Tabelle ab, statt Sammlungen aufzuzaehlen.

    Stuende hier eine eigene Liste, waere sie die naechste, die veraltet -
    genau die Trennung, die den Befund ausgemacht hat. Einzige Ausnahme ist
    `GANZ_WEG`: dort steht **nicht**, wo gesucht wird, sondern was mit einer
    Fundstelle geschieht.
    """
    import inspect
    import re

    for funktion in (loeschen.referenzen, loeschen.belege_bereinigen,
                     loeschen.ganz_weg):
        quelle = inspect.getsource(funktion)
        zeilen = [z for z in quelle.splitlines() if not z.lstrip().startswith("#")]
        code = chr(10).join(zeilen)
        assert "for fundstelle in fundstellen" in code, funktion.__name__
        # keine fest verdrahtete Sammlung im Code
        fest = re.findall(r'db\.([a-z_]{4,})\.', code)
        assert not fest, f"{funktion.__name__} greift fest auf {fest} zu"


def test_die_kontakthistorie_und_die_dateien_gehen_ganz():
    """Angaben **ueber** die Person ohne Belegfunktion - samt Base64-Inhalt."""
    # Seit AUDIT.md #117 auch die kundenspezifischen Schmueckungen, seit
    # 2026-11-11 die gemerkten Kunden-Artikelnummern.
    assert set(loeschen.GANZ_WEG) == {"customer_history", "customer_files", "decorated_articles",
                                      "customer_article_numbers"}
    erfasst = {f.sammlung for f in auskunft.KUNDE}
    for sammlung in loeschen.GANZ_WEG:
        assert sammlung in erfasst, f"{sammlung} steht nicht in auskunft.KUNDE"


def test_kein_endpunkt_loescht_einen_partner_noch_hart():
    """Der Sucher ueber die Routen: ein `delete_one`/`delete_many` auf
    `customers`, `suppliers`, `users` oder (seit #85) `commission_partners`
    waere der alte Zustand."""
    import re

    backend = Path(__file__).resolve().parents[1]
    offen = []
    for datei in sorted((backend / "routes").glob("*.py")):
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if zeile.lstrip().startswith("#"):
                continue
            if re.search(r"db\.(customers|suppliers|users|commission_partners)\.delete_(one|many)", zeile):
                offen.append(f"{datei.name}:{nr}: {zeile.strip()[:80]}")
    # `loeschen.py` selbst darf es - dort steht der gepruefte Weg.
    assert not offen, "harte Loeschung eines Geschaeftspartners:\n  " + "\n  ".join(offen)


def test_der_sucher_findet_ueberhaupt_etwas():
    """Absicherung gegen einen Sucher, der aus Versehen nichts mehr prueft."""
    import re

    backend = Path(__file__).resolve().parents[1]
    quelle = (backend / "routes" / "helpers" / "loeschen.py").read_text(encoding="utf-8")
    assert re.search(r"db\[sammlung\]\.delete_one", quelle), \
        "der gepruefte Weg loescht gar nichts mehr"


# ---------------------------------------------------------------------------
# Der Ablauf gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    yield s
    s.close()


def _kunde(session, **extra) -> dict:
    """Ein Kunde dieses Laufs. Die Marke steht im Firmennamen."""
    rumpf = {
        "company": f"{MARKE} GmbH",
        "first_name": "Thomas",
        "last_name": "Testkunde",
        "customer_type": "kunde",
        "email_invoices": "buchhaltung@testkunde.example.com",
        "contacts": [{
            "first_name": "Lisa", "last_name": "Weber", "function": "buyer",
            "email": "lisa@testkunde.example.com", "is_primary": True,
        }],
        "billing_address": {
            "address_type": "billing", "street": "Teststr. 1",
            "city": "Musterstadt", "postal_code": "12345", "country": "Deutschland",
        },
        "notes": "Notiz zum Testkunden",
        **extra,
    }
    r = session.post(f"{BASE_URL}/api/customers", json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


@braucht_api
def test_ein_kunde_ohne_belege_wird_wirklich_geloescht(session):
    """Ohne Beleg gibt es nichts aufzubewahren - Art. 17 laesst sich dann
    vollstaendig erfuellen."""
    kunde = _kunde(session)
    r = session.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["art"] == "geloescht"
    nach = session.get(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
    assert nach.status_code == 404


@braucht_api
def test_ein_kunde_mit_beleg_wird_pseudonymisiert(session):
    kunde = _kunde(session)
    r = session.post(f"{BASE_URL}/api/sales-inquiries", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "items": [], "notes": MARKE,
    })
    assert r.status_code == 200, r.text
    anfrage = r.json()

    loeschung = session.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
    assert loeschung.status_code == 200, loeschung.text
    assert loeschung.json()["art"] == "pseudonymisiert"

    nach = session.get(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
    assert nach.status_code == 200, "der Stammsatz muss stehen bleiben"
    satz = nach.json()
    assert satz["company"] == f"{MARKE} GmbH", "der Firmenname ist Pflichtangabe"
    assert satz["billing_address"], "die Rechnungsanschrift ist Pflichtangabe"
    assert satz["contacts"] == [], "die Ansprechpartner muessen weg sein"
    assert not satz.get("email_invoices")
    assert satz["is_active"] is False
    assert satz["geloescht_am"]

    # Der Beleg bleibt - genau darum geht es.
    beleg = session.get(f"{BASE_URL}/api/sales-inquiries/{anfrage['id']}", timeout=TIMEOUT)
    assert beleg.status_code == 200
    assert beleg.json()["customer_name"] == f"{MARKE} GmbH"

    session.delete(f"{BASE_URL}/api/sales-inquiries/{anfrage['id']}", timeout=TIMEOUT)


@braucht_api
def test_ein_pseudonymisierter_kunde_steht_nicht_mehr_zur_wahl(session):
    kunde = _kunde(session)
    session.post(f"{BASE_URL}/api/sales-inquiries", timeout=TIMEOUT,
                 json={"customer_id": kunde["id"], "items": [], "notes": MARKE})
    session.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)

    offen = session.get(f"{BASE_URL}/api/customers", timeout=TIMEOUT,
                        params={"q": MARKE}).json()
    assert kunde["id"] not in [k["id"] for k in offen]

    mit = session.get(f"{BASE_URL}/api/customers", timeout=TIMEOUT,
                      params={"q": MARKE, "geloescht": "true"}).json()
    assert kunde["id"] in [k["id"] for k in mit], "ueber ?geloescht=true auffindbar"


@braucht_api
def test_ein_pseudonymisierter_kunde_laesst_sich_nicht_wiederbeleben(session):
    kunde = _kunde(session)
    session.post(f"{BASE_URL}/api/sales-inquiries", timeout=TIMEOUT,
                 json={"customer_id": kunde["id"], "items": [], "notes": MARKE})
    session.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)

    r = session.put(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT, json={
        "company": "Wieder da GmbH", "first_name": "Thomas", "last_name": "Testkunde",
        "customer_type": "kunde",
    })
    assert r.status_code == 409, r.text


@braucht_api
def test_die_auskunft_geht_auch_danach_noch(session):
    """Art. 15 endet nicht mit der Loeschung: was noch da ist, muss auskunftbar
    bleiben - sonst kann der Betreiber nicht belegen, was er aufbewahrt."""
    kunde = _kunde(session)
    session.post(f"{BASE_URL}/api/sales-inquiries", timeout=TIMEOUT,
                 json={"customer_id": kunde["id"], "items": [], "notes": MARKE})
    session.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)

    r = session.get(f"{BASE_URL}/api/customers/{kunde['id']}/export", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert "sales_inquiries" in r.json()["daten"]


def _direkt():
    """Verbindung fuer Vorbereitung und Kontrolle.

    Angefasst wird ausschliesslich, was dieser Lauf selbst angelegt hat -
    erkennbar an der eigenen ID (CLAUDE.md, Umgang mit der lokalen Datenbank).
    """
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


@braucht_api
def test_die_interne_notiz_verschwindet_vom_beleg(session):
    """Die zweite Haelfte des Befunds.

    Der Stammsatz zu saeubern genuegt nicht - die persoenliche Bemerkung steht
    am Beleg, und der bleibt zehn Jahre stehen.
    """
    client, db = _direkt()
    kunde = _kunde(session)
    r = session.post(f"{BASE_URL}/api/sales-inquiries", timeout=TIMEOUT,
                     json={"customer_id": kunde["id"], "items": [], "notes": MARKE})
    anfrage = r.json()
    try:
        db.sales_inquiries.update_one(
            {"id": anfrage["id"]},
            {"$set": {"internal_notes": "Herr Weber ruft immer freitags an",
                      "contact_person": "Lisa Weber"}})
        vorher = db.sales_inquiries.find_one({"id": anfrage["id"]})
        assert vorher.get("internal_notes"), "Vorbereitung hat nicht gegriffen"

        session.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)

        nachher = db.sales_inquiries.find_one({"id": anfrage["id"]})
        assert nachher is not None, "der Beleg selbst muss stehen bleiben"
        assert "internal_notes" not in nachher
        assert "contact_person" not in nachher
        # und der Belegtext bleibt
        assert nachher.get("notes") == MARKE
    finally:
        db.sales_inquiries.delete_one({"id": anfrage["id"]})
        client.close()


@braucht_api
def test_die_kontakthistorie_geht_wirklich_weg(session):
    """Eine Angabe ueber die Person ohne Belegfunktion."""
    client, db = _direkt()
    kunde = _kunde(session)
    r = session.post(f"{BASE_URL}/api/customers/{kunde['id']}/history", timeout=TIMEOUT,
                     json={"customer_id": kunde["id"], "interaction_type": "note",
                           "subject": MARKE, "description": "Telefonat mit Herrn Weber"})
    assert r.status_code == 200, r.text
    try:
        assert db.customer_history.count_documents({"customer_id": kunde["id"]}) == 1
        session.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
        assert db.customer_history.count_documents({"customer_id": kunde["id"]}) == 0
    finally:
        db.customer_history.delete_many({"customer_id": kunde["id"]})
        client.close()


@braucht_api
def test_ein_mitarbeiter_wird_nie_geloescht_sondern_umbenannt(session):
    """Sein Datensatz bleibt die Aufloesungstabelle fuer `created_by`."""
    client, db = _direkt()
    adresse = f"loeschtest-{uuid.uuid4().hex[:8]}@example.com"
    r = session.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": adresse, "password": "EinLangesPasswort123!",
        "first_name": "Test", "last_name": "Mitarbeiter", "role": "employee",
    })
    assert r.status_code == 200, r.text
    nutzer_id = (r.json().get("user") or r.json()).get("id")
    try:
        weg = session.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=TIMEOUT)
        assert weg.status_code == 200, weg.text
        assert weg.json()["art"] == "pseudonymisiert"

        satz = db.users.find_one({"id": nutzer_id})
        assert satz is not None, "der Datensatz muss stehen bleiben"
        assert satz["last_name"] == "Nutzer"
        assert satz["email"].endswith("@example.com")
        assert satz["is_active"] is False
        assert satz["geloescht_am"]

        # Die alte Adresse kommt nicht mehr hinein.
        anmeldung = requests.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT,
                                  json={"email": adresse, "password": "EinLangesPasswort123!"})
        assert anmeldung.status_code in (401, 403, 429), anmeldung.text
    finally:
        db.users.delete_one({"id": nutzer_id})
        client.close()
