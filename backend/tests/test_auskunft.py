"""
Auskunft nach Art. 15 DSGVO (AUDIT.md #39).

Es gab keinen Endpunkt, der alle Daten einer Person ausgibt. Vorhanden waren
nur Teilansichten je Kunde (Umsatz, Produkte, Belegzeitachse) und die
DATEV-Debitorenliste. Ein Auskunftsbegehren war damit Handarbeit ueber rund
25 Sammlungen - und wer eine vergisst, hat die Auskunft nicht erteilt,
sondern nur so ausgesehen.

Die Tests pruefen drei Dinge:

1. **Vollstaendigkeit** - die Auskunft findet die Belege, die zu der Person
   gehoeren, ueber *alle* Merkmale (ID, Kundennummer, E-Mail-Adresse).
2. **Keine Blobs, keine Hashes** - was nicht in eine Auskunft gehoert, ist auf
   jeder Schachtelungstiefe raus.
3. **Keine vergessene Sammlung** - ein Sucher haelt die Fundstellen-Tabelle
   gegen die Sammlungen, die es wirklich gibt.

Integrationstest gegen die laufende API, dazu Unit-Tests fuer den Helfer.
"""
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import auskunft  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"TEST_AUSKUNFT_{uuid.uuid4().hex[:8]}"


# ---------------------------------------------------------------------------
# Der Helfer
# ---------------------------------------------------------------------------

def test_blobs_verschwinden_auf_jeder_tiefe():
    """Eine Projektion trifft nur die oberste Ebene.

    Base64 steckt aber auch tief in `items[].attachments[].file_data` - ein
    Altbeleg, den `adopt_inline_attachments` noch nicht umgeschrieben hat.
    """
    beleg = {
        "id": "b1",
        "file_data": "AAAA",
        "items": [{"attachments": [{"filename": "Druck.pdf", "file_data": "BBBB"}]}],
        "nutzer": {"email": "a@b.de", "password_hash": "$2b$12$..."},
    }
    sauber = auskunft.ohne_blobs(beleg)

    assert "AAAA" not in str(sauber)
    assert "BBBB" not in str(sauber)
    assert "$2b$12$" not in str(sauber)
    # Der Dateiname bleibt - die Auskunft soll sagen, dass es die Datei gibt.
    assert sauber["items"][0]["attachments"][0]["filename"] == "Druck.pdf"
    assert sauber["nutzer"]["email"] == "a@b.de"


def test_ein_leeres_blobfeld_verschwindet_ganz():
    """`file_data: None` ist kein zurueckgehaltener Inhalt, sondern gar keiner
    - ein Hinweis darauf waere irrefuehrend."""
    sauber = auskunft.ohne_blobs({"id": "b1", "file_data": None})
    assert "file_data" not in sauber


def test_mehrere_merkmale_werden_alle_gesucht():
    """Ein Mitarbeiter steht mal als ID, mal als E-Mail-Adresse am Beleg
    (Befund #35). Der Filter muss beides treffen."""
    f = auskunft.Fundstelle("invoices", ("created_by",), "Rechnungen")
    assert auskunft._filter(f, ["u-1", "a@b.de"]) == {
        "created_by": {"$in": ["u-1", "a@b.de"]}}


def test_mehrere_felder_werden_zu_oder():
    f = auskunft.Fundstelle("packing_items",
                            ("customer_id", "origin_customer_id"), "Lager")
    assert auskunft._filter(f, ["k-1"]) == {"$or": [
        {"customer_id": {"$in": ["k-1"]}},
        {"origin_customer_id": {"$in": ["k-1"]}},
    ]}


def test_ohne_merkmal_wird_nichts_gesucht():
    """Sonst traefe `{"customer_id": {"$in": []}}` zwar nichts, aber ein
    spaeterer Fehler koennte daraus `{}` machen - und das traefe alles."""
    import asyncio

    daten, unvollstaendig = asyncio.get_event_loop_policy().new_event_loop().run_until_complete(
        auskunft.sammle(None, auskunft.KUNDE, [None, ""]))
    assert daten == {} and unvollstaendig == []


def test_datum_wird_zu_text():
    from datetime import datetime, timezone

    fertig = auskunft.auskunft(
        art="kunde", betroffener={"id": "k-1"},
        daten={"invoices": {"eintraege": [
            {"created_at": datetime(2026, 9, 9, tzinfo=timezone.utc)}]}},
        unvollstaendig=[], gesucht_nach=["k-1"])
    wert = fertig["daten"]["invoices"]["eintraege"][0]["created_at"]
    assert isinstance(wert, str) and wert.startswith("2026-09-09")


def test_dateiname_ohne_sonderzeichen():
    name = auskunft.dateiname("mitarbeiter", "a.b+c@firma.de")
    assert "@" not in name and "+" not in name
    assert name.startswith("Auskunft_mitarbeiter_") and name.endswith(".json")


# ---------------------------------------------------------------------------
# Keine Sammlung vergessen
# ---------------------------------------------------------------------------

def _alle_fundstellen():
    return (auskunft.KUNDE + auskunft.LIEFERANT + auskunft.PARTNER
            + auskunft.MITARBEITER)


#: Sammlungen ohne Personenbezug - hier steht kein Name und keine Adresse.
#: Wer eine neue anlegt, traegt sie entweder hier oder in einer
#: Fundstellen-Tabelle ein. Genau das ist der Zweck des Suchers.
OHNE_PERSONENBEZUG = {
    "articles", "business_rules", "company_settings",
    "email_attachments", "field_library",
    "note_templates", "number_counters", "product_settings",
    "product_template_versions", "stock_articles",
    "transport_providers",
    # Die Marke der Demodaten (`services/demo_seed`): Version, Datum, Mengen -
    # bewusst ohne Nutzer oder Adresse.
    "demo_seed",
    # Die drei Mail-Signaturen (CLAUDE.md 5.9c): Firmenangaben, bewusst ohne
    # `updated_by` - niemand steht darin.
    "mail_signaturen",
    # `settings` las bis 2026-10-20 der Lieferschein (`{"type": "company"}`),
    # geschrieben wurde sie nie - die Sammlung gibt es nicht. Seitdem liest
    # niemand mehr daraus; der Eintrag schadet nicht.
    "settings",
    # Ordner tragen nur einen Namen und den Ersteller; sie stehen bewusst
    # nicht in der Auskunft - ein Ordnername ist keine Angabe ueber die
    # Person, sondern eine Sortierhilfe des Mitarbeiters.
    "confirmation_folders", "order_folders", "purchase_folders",
    "quote_folders", "sales_folders",
}


def test_jede_sammlung_ist_zugeordnet():
    """Der Sucher: welche Sammlung spricht der Code an, und wo steht sie?

    Ohne diesen Test waere die Auskunft genau so lange vollstaendig, bis
    jemand die naechste Sammlung anlegt.
    """
    import re

    backend = Path(__file__).resolve().parents[1]
    benutzt = set()
    for datei in list((backend / "routes").rglob("*.py")) + \
            list((backend / "services").rglob("*.py")):
        for treffer in re.finditer(r"\bdb\.([a-z_]+)\.", datei.read_text(encoding="utf-8")):
            benutzt.add(treffer.group(1))

    erfasst = {f.sammlung for f in _alle_fundstellen()}
    offen = sorted(benutzt - erfasst - OHNE_PERSONENBEZUG)
    assert not offen, (
        "Sammlung weder in einer Fundstellen-Tabelle noch als "
        "OHNE_PERSONENBEZUG eingetragen: " + ", ".join(offen))


def test_der_sucher_findet_ueberhaupt_etwas():
    """Absicherung gegen einen Sucher, der aus Versehen nichts mehr prueft."""
    erfasst = {f.sammlung for f in _alle_fundstellen()}
    for pflicht in ("customers", "invoices", "sales_quotes", "users",
                    "packing_items", "commission_partners"):
        assert pflicht in erfasst, pflicht


def test_keine_fundstelle_gibt_einen_hash_heraus():
    for f in _alle_fundstellen():
        if f.sammlung == "users":
            assert "password_hash" in f.ohne
    # und der Riegel gilt ohnehin fuer alle
    assert "password_hash" in auskunft.IMMER_OHNE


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
    # Einen Endpunkt `/auth/me` gibt es nicht - der angemeldete Nutzer steht
    # in der Login-Antwort.
    s.angemeldet = r.json()["user"]
    yield s
    _aufraeumen()


def _aufraeumen():
    try:
        from pymongo import MongoClient
        url = os.environ.get("MONGO_URL")
        if not url:
            return
        c = MongoClient(url, serverSelectionTimeoutMS=3000)
        db = c[os.environ.get("DB_NAME", "business_central")]
        kunden = [k["id"] for k in db.customers.find(
            {"company": {"$regex": MARKE}}, {"id": 1})]
        db.invoices.delete_many({"customer_id": {"$in": kunden}})
        db.customer_history.delete_many({"customer_id": {"$in": kunden}})
        db.customers.delete_many({"id": {"$in": kunden}})
        c.close()
    except Exception:
        pass


@pytest.fixture(scope="module")
def kunde_mit_spuren(session):
    """Ein Kunde, zu dem es Stammsatz, Historie und eine Rechnung gibt."""
    suffix = uuid.uuid4().hex[:6]
    r = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-AUS-{suffix}",
        "company": f"{MARKE} GmbH", "first_name": "Anna", "last_name": "Auskunft",
        "email_invoices": f"anna.{suffix}@example.com",
        "billing_address": {"address_type": "billing", "street": "Teststr. 1",
                            "city": "Testort", "postal_code": "10000",
                            "country": "DE"},
    })
    assert r.status_code == 200, r.text
    kunde = r.json()

    historie = session.post(
        f"{BASE_URL}/api/customers/{kunde['id']}/history", timeout=TIMEOUT,
        json={"customer_id": kunde["id"], "interaction_type": "phone",
              "subject": f"{MARKE} Anruf", "description": "Rueckruf vereinbart"})
    assert historie.status_code in (200, 201), historie.text
    session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"],
        "payment_terms": "net_30", "notes": f"{MARKE} - Auskunft",
        "items": [{"article_name": "TEST_Auskunft", "quantity": 1000,
                   "price_per_1000": 100.0, "total_price": 100.0, "tax_rate": 19.0}],
    })

    # Ein Angebot mit Einkaufspreis und Lieferant an der Position - genau das,
    # was in einer Kundenauskunft nichts zu suchen hat.
    # Ein eigener Artikel: frueher nahm der Test den erstbesten vorhandenen.
    # Auf einer leeren Datenbank (CI) gab es keinen, das Angebot entstand nicht,
    # und der Test darunter scheiterte mit "keins der internen Felder kam vor".
    r = session.post(f"{BASE_URL}/api/articles", timeout=TIMEOUT,
                     json={"name": f"{MARKE} Produkt"})
    assert r.status_code == 200, r.text
    artikel = [r.json()["article"]]
    if artikel:
        session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
            "customer_id": kunde["id"], "notes": f"{MARKE} - Angebot",
            "internal_notes": "interne Notiz, gehoert dem Betreiber",
            "items": [{
                "position_number": 1, "article_id": artikel[0]["id"],
                "article_name": artikel[0].get("name") or "TEST_Auskunft",
                "quantity": 1000, "price_per_1000": 100.0, "unit_price": 0.1,
                "total_price": 100.0,
                "purchase_price_per_1000": 60.0,
                "supplier_name": "Geheimer Lieferant GmbH",
            }],
        })
    return kunde


@braucht_api
def test_kundenauskunft_findet_die_spuren(session, kunde_mit_spuren):
    r = session.get(f"{BASE_URL}/api/customers/{kunde_mit_spuren['id']}/export",
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    daten = r.json()["daten"]
    assert daten["customers"]["anzahl"] == 1
    assert daten["invoices"]["anzahl"] >= 1, "die Rechnung fehlt in der Auskunft"
    assert daten["customer_history"]["anzahl"] >= 1, "die Historie fehlt"

    stamm = daten["customers"]["eintraege"][0]
    assert stamm["last_name"] == "Auskunft"
    assert stamm["billing_address"]["street"] == "Teststr. 1"


@braucht_api
def test_die_auskunft_kommt_als_datei(session, kunde_mit_spuren):
    r = session.get(f"{BASE_URL}/api/customers/{kunde_mit_spuren['id']}/export",
                    timeout=TIMEOUT)
    disposition = r.headers.get("content-disposition", "")
    assert disposition.startswith("attachment;"), disposition
    assert ".json" in disposition
    assert "application/json" in r.headers.get("content-type", "")


@braucht_api
def test_die_auskunft_nennt_empfaenger_und_grenzen(session, kunde_mit_spuren):
    """Art. 15 verlangt mehr als die Daten - und eine Auskunft, die ihre
    eigenen Grenzen verschweigt, behauptet Vollstaendigkeit."""
    inhalt = session.get(f"{BASE_URL}/api/customers/{kunde_mit_spuren['id']}/export",
                         timeout=TIMEOUT).json()
    hinweise = inhalt["hinweise"]

    dienste = {e["dienst"] for e in hinweise["empfaenger"]}
    assert {"Resend", "Make.com"} <= dienste
    assert hinweise["speicherdauer"]
    assert len(hinweise["nicht_erfasst"]) >= 3
    assert inhalt["auskunft_nach"] == "Art. 15 DSGVO"
    assert inhalt["betroffene_person"]["kundennummer"] == kunde_mit_spuren["customer_number"]


@braucht_api
def test_unbekannter_kunde_ist_404(session):
    r = session.get(f"{BASE_URL}/api/customers/gibt-es-nicht/export", timeout=TIMEOUT)
    assert r.status_code == 404, r.text


@braucht_api
def test_mitarbeiterauskunft_sucht_auch_ueber_die_adresse(session):
    """Ein Teil der Anwendung legt die E-Mail statt der ID ab (Befund #35).
    Wer nur nach der ID suchte, faende die Haelfte nicht."""
    ich = session.angemeldet
    r = session.get(f"{BASE_URL}/api/users/{ich['id']}/export", timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    inhalt = r.json()
    assert ich["email"] in inhalt["gesucht_nach"]
    assert ich["id"] in inhalt["gesucht_nach"]
    assert inhalt["daten"]["users"]["anzahl"] == 1


@braucht_api
def test_die_mitarbeiterauskunft_gibt_kein_passwort_heraus(session):
    ich = session.angemeldet
    roh = session.get(f"{BASE_URL}/api/users/{ich['id']}/export", timeout=TIMEOUT).text
    assert "password_hash" not in roh
    assert "$2b$" not in roh, "ein bcrypt-Hash steht in der Auskunft"


@braucht_api
def test_keine_auskunft_enthaelt_base64_inhalte(session, kunde_mit_spuren):
    """Die Druckdaten werden benannt, nicht mitgeliefert - sonst waere die
    Auskunft ein Speicherabzug."""
    roh = session.get(f"{BASE_URL}/api/customers/{kunde_mit_spuren['id']}/export",
                      timeout=TIMEOUT).json()
    import json
    text = json.dumps(roh)
    for datei in roh["daten"].get("customer_files", {}).get("eintraege", []):
        assert "file_data" not in datei or not str(datei.get("file_data", "")).startswith("JVBER")
    assert "JVBERi0" not in text, "ein PDF steckt als Base64 in der Auskunft"


@braucht_api
def test_lieferantenauskunft(session):
    lieferanten = session.get(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT).json()
    if not lieferanten:
        pytest.skip("kein Lieferant vorhanden")
    r = session.get(f"{BASE_URL}/api/suppliers/{lieferanten[0]['id']}/export",
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["daten"]["suppliers"]["anzahl"] == 1


@braucht_api
def test_nur_administratoren_duerfen_fremde_auskunft_ziehen(session, kunde_mit_spuren):
    """Der Modul-Waechter liesse einen GET schon bei `can_view_master_data`
    durch - ein vollstaendiges Dossier auf einen Klick ist aber etwas anderes
    als die Kundenmaske."""
    passwort = "Kollege-Auskunft-1!"
    adresse = f"auskunft.{uuid.uuid4().hex[:8]}@example.com"
    angelegt = session.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": adresse, "password": passwort, "role": "employee",
        "first_name": "Kim", "last_name": "Kollege",
        "permissions": {"can_view_master_data": True},
    })
    if angelegt.status_code not in (200, 201):
        pytest.skip(f"Testkonto nicht anlegbar: {angelegt.text[:120]}")

    kollege = requests.Session()
    kollege.headers.update({"Content-Type": "application/json"})
    an = kollege.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT,
                      json={"email": adresse, "password": passwort})
    assert an.status_code == 200, an.text
    kollege.headers.update({"Authorization": f"Bearer {an.json()['access_token']}"})
    neuer = an.json().get("user", {}).get("id") or angelegt.json().get("id")

    try:
        # Die Kundenmaske darf er sehen ...
        assert kollege.get(f"{BASE_URL}/api/customers/{kunde_mit_spuren['id']}",
                           timeout=TIMEOUT).status_code == 200
        # ... die Auskunft nicht.
        verwehrt = kollege.get(
            f"{BASE_URL}/api/customers/{kunde_mit_spuren['id']}/export", timeout=TIMEOUT)
        assert verwehrt.status_code == 403, verwehrt.text

        # Seine eigene Mitarbeiterauskunft aber schon: Art. 15 ist sein Recht.
        if neuer:
            eigen = kollege.get(f"{BASE_URL}/api/users/{neuer}/export", timeout=TIMEOUT)
            assert eigen.status_code == 200, eigen.text
            fremd = kollege.get(f"{BASE_URL}/api/users/{uuid.uuid4()}/export",
                                timeout=TIMEOUT)
            assert fremd.status_code == 403, fremd.text
    finally:
        if neuer:
            session.delete(f"{BASE_URL}/api/users/{neuer}", timeout=TIMEOUT)


@braucht_api
def test_ein_download_token_umgeht_die_pruefung_nicht(session, kunde_mit_spuren):
    """Das Frontend laedt ueber `window.open` mit einem `?token=` in der URL
    (AUDIT.md #9). Das Token traegt die Nutzer-ID - die Rechtepruefung im
    Endpunkt gilt also weiter. Ein Weg um sie herum waere hier besonders
    aergerlich: der Download ist genau der bequeme Pfad.
    """
    passwort = "Kollege-Auskunft-2!"
    adresse = f"auskunft.{uuid.uuid4().hex[:8]}@example.com"
    angelegt = session.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": adresse, "password": passwort, "role": "employee",
        "first_name": "Toni", "last_name": "Token",
        "permissions": {"can_view_master_data": True},
    })
    if angelegt.status_code not in (200, 201):
        pytest.skip(f"Testkonto nicht anlegbar: {angelegt.text[:120]}")

    kollege = requests.Session()
    kollege.headers.update({"Content-Type": "application/json"})
    an = kollege.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT,
                      json={"email": adresse, "password": passwort})
    assert an.status_code == 200, an.text
    kollege.headers.update({"Authorization": f"Bearer {an.json()['access_token']}"})
    neuer = an.json().get("user", {}).get("id")

    pfad = f"/api/customers/{kunde_mit_spuren['id']}/export"
    try:
        marke = kollege.post(f"{BASE_URL}/api/auth/download-token", timeout=TIMEOUT,
                             json={"path": pfad})
        assert marke.status_code == 200, marke.text

        # Ohne Authorization-Header, nur mit dem Download-Token - so ruft der
        # Browser die URL auf.
        roh = requests.get(f"{BASE_URL}{pfad}", timeout=TIMEOUT,
                           params={"token": marke.json()["token"]})
        assert roh.status_code == 403, (
            f"Auskunft ueber den Download-Weg trotz fehlender Rechte: {roh.status_code}")
    finally:
        if neuer:
            session.delete(f"{BASE_URL}/api/users/{neuer}", timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# Die Auskunft ist zum Herausgeben da
# ---------------------------------------------------------------------------
#
# Sie landet beim Betroffenen. Was darin steht, hat er damit auch. Deshalb
# darf sie nichts enthalten, das einem anderen gehoert - Art. 15 Abs. 4 nimmt
# die Rechte anderer ausdruecklich aus.

#: Der Platzhalter, den `ohne_blobs` statt des Werts einsetzt. Das Feld bleibt
#: absichtlich sichtbar - wer die Auskunft liest, soll sehen, dass dort etwas
#: stand und warum es fehlt. Der **Wert** darf nirgends mehr auftauchen.
PLATZHALTER = "<Inhalt nicht Teil der Auskunft"


def _werte_zu(daten: dict, sammlung: str, feld: str) -> list:
    """Alle Werte, die unter `feld` in dieser Sammlung stehen - beliebig tief."""
    gefunden = []

    def lauf(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == feld:
                    gefunden.append(v)
                lauf(v)
        elif isinstance(o, list):
            for v in o:
                lauf(v)

    lauf(daten.get(sammlung, {}))
    return gefunden


@braucht_api
def test_kundenauskunft_verraet_weder_lieferant_noch_marge(session, kunde_mit_spuren):
    """Zum Auftrag eines Kunden gehoert eine Einkaufsanfrage - und die traegt
    den Lieferanten und den Einkaufspreis. Wer die Auskunft weiterreicht,
    legte sonst offen, bei wem er kauft und was er verdient."""
    inhalt = session.get(f"{BASE_URL}/api/customers/{kunde_mit_spuren['id']}/export",
                         timeout=TIMEOUT).json()
    gepruefte = 0
    for sammlung in ("purchase_inquiries", "purchase_orders", "sales_quotes",
                     "order_confirmations"):
        for feld in auskunft.INTERN_IM_KUNDENEXPORT:
            for wert in _werte_zu(inhalt["daten"], sammlung, feld):
                gepruefte += 1
                assert isinstance(wert, str) and wert.startswith(PLATZHALTER), (
                    f"{sammlung}.{feld} steht im Klartext in der Kundenauskunft: {wert!r}")
    assert gepruefte, "keins der internen Felder kam vor - der Test prueft nichts"


@braucht_api
def test_lieferantenauskunft_nennt_keinen_fremden_kunden(session):
    """Spiegelbildlich: der Endkunde ist eine andere Person."""
    lieferanten = session.get(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT).json()
    if not lieferanten:
        pytest.skip("kein Lieferant vorhanden")
    inhalt = session.get(f"{BASE_URL}/api/suppliers/{lieferanten[0]['id']}/export",
                         timeout=TIMEOUT).json()
    for sammlung in ("purchase_inquiries", "purchase_orders"):
        for feld in auskunft.INTERN_IM_LIEFERANTENEXPORT:
            for wert in _werte_zu(inhalt["daten"], sammlung, feld):
                assert isinstance(wert, str) and wert.startswith(PLATZHALTER), (
                    f"{sammlung}.{feld} steht im Klartext in der Lieferantenauskunft: {wert!r}")


@braucht_api
def test_mitarbeiterauskunft_gibt_nur_belegkoepfe(session):
    """Die Angabe ueber die Person ist „hat Beleg X am Tag Y angelegt" - nicht
    der Inhalt des Belegs. Sonst haendigte die Selbstauskunft eines
    Mitarbeiters die halbe Geschaeftsdatenbank aus."""
    ich = session.angemeldet
    inhalt = session.get(f"{BASE_URL}/api/users/{ich['id']}/export", timeout=TIMEOUT).json()

    rechnungen = inhalt["daten"].get("invoices", {}).get("eintraege", [])
    if not rechnungen:
        pytest.skip("keine von diesem Nutzer angelegte Rechnung vorhanden")

    erlaubt = set(auskunft.NUR_BELEGKOPF)
    for beleg in rechnungen[:20]:
        ueberzaehlig = set(beleg) - erlaubt
        assert not ueberzaehlig, f"Belegdetails in der Mitarbeiterauskunft: {ueberzaehlig}"
    assert "items" not in rechnungen[0], "die Positionen stehen in der Auskunft"


def test_die_belegkopf_liste_enthaelt_das_verweisende_feld():
    """Ohne `created_by` & Co. stuende in der Auskunft ein Beleg ohne den
    Grund, warum er dort steht."""
    for feld in ("created_by", "updated_by", "approved_by", "uploaded_by",
                 "picked_by", "created_by_email"):
        assert feld in auskunft.NUR_BELEGKOPF, feld
