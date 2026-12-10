"""
Belegübersichten: gekappt, aber nicht mehr stillschweigend (AUDIT.md #41).

Dreizehn Übersichten lasen ihre Belege mit ``to_list(1000)`` bzw.
``to_list(5000)`` - ohne Seitenzahl, ohne Hinweis. Bei rund 1.000 Belegen im
Jahr verschwinden damit die **ältesten** wortlos: die Rechnungen von 2025 sind
irgendwann einfach nicht mehr da, und wer sie sucht, erfährt nicht, warum.

Zwei Sorten Stellen, zwei Antworten:

* **Übersichten** bekommen ``?skip=``/``?limit=`` und die Kopfzeilen
  ``X-Total-Count``/``X-Truncated``, dazu ``?q=`` und ``?jahr=``, damit ein
  alter Beleg wieder auffindbar ist.
* **Summen und Zählungen** dürfen gar nicht gekappt werden. Das Kundenguthaben
  summierte die ersten 1.000 offenen Gutschriften; ab der 1.001. war es
  schlicht zu niedrig. Solche Stellen lesen jetzt alles.

Integrationstest gegen die laufende API, dazu Unit-Tests für die Filter und
ein Sucher über alle Routen.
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

from routes.helpers import listen  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"TEST_KAPPUNG_{uuid.uuid4().hex[:8]}"

#: Übersichten mit Seitenzahl und Kopfzeilen. `jahr` sagt, ob der Endpunkt
#: zusätzlich einen Jahresfilter kennt - die Eingangsrechnung nicht, ihre
#: Nummer ist die des Lieferanten und folgt keinem eigenen Nummernkreis.
UEBERSICHTEN = [
    ("/api/invoices", True),
    ("/api/sales-inquiries", True),
    ("/api/sales-quotes", True),
    ("/api/order-confirmations", True),
    ("/api/purchase-inquiries", True),
    ("/api/purchase-orders", True),
    ("/api/credit-notes", True),
    ("/api/dunning-processes", True),
    ("/api/delivery-notes", True),
    ("/api/registered-freight", False),
    ("/api/packing-items", False),
    ("/api/incoming-invoices", False),
    ("/api/commissions", False),
]


# ---------------------------------------------------------------------------
# Die Filter
# ---------------------------------------------------------------------------

def test_grenzen_deckeln_nach_oben_und_unten():
    assert listen.grenzen(0, 0) == (0, listen.STANDARD_LISTE)
    assert listen.grenzen(-5, 10) == (0, 10)
    assert listen.grenzen(0, 999999) == (0, listen.MAX_LISTE)


def test_jahr_wird_zur_zahl_nicht_zum_regex():
    """`jahr` kommt aus der Anfrage. Ohne `int()` waere es ein Regex-Fragment
    mitten in einer Query (dieselbe Falle wie #26/#27)."""
    assert listen.jahr_filter(2026, "invoice_number") == {
        "invoice_number": {"$regex": r"-2026-\d"}}
    for boese in ("2026|.*", "(a+)+", "abc", 12, 99999):
        with pytest.raises(HTTPException) as exc:
            listen.jahr_filter(boese, "invoice_number")
        assert exc.value.status_code == 422


def test_ohne_jahr_kein_filter():
    for leer in (None, "", 0):
        assert listen.jahr_filter(leer, "invoice_number") == {}


def test_der_jahresfilter_laeuft_ueber_die_nummer_nicht_ueber_ein_datum():
    """`created_at` liegt je nach Erzeuger als Zeichenkette oder als BSON-Date
    vor (CLAUDE.md 5.5a). Ein `$gte`/`$lt` darauf vergleicht quer ueber zwei
    BSON-Typen und liefert stillschweigend das Falsche."""
    filter_ = listen.jahr_filter(2025, "quote_number")
    assert "created_at" not in str(filter_)
    assert "quote_number" in filter_


def test_zwei_oder_bedingungen_verdraengen_sich_nicht():
    """`such_filter` bringt ein `$or` mit, ein Aufrufer-Filter kann ein
    zweites mitbringen. Ein flaches `dict`-Update verloere eines davon."""
    a = listen.such_filter("abc", ("invoice_number",))
    b = {"$or": [{"status": "sent"}, {"status": "overdue"}]}
    verbunden = listen.uebersicht_filter(a, b)
    assert verbunden == {"$and": [a, b]}
    assert listen.uebersicht_filter({}, b) == b
    assert listen.uebersicht_filter({}, {}) == {}


def test_suchbegriff_wird_escaped():
    muster = listen.such_filter("2.5", ("invoice_number",))
    assert muster["$or"][0]["invoice_number"]["$regex"] == r"2\.5"


# ---------------------------------------------------------------------------
# Keine Stelle uebersehen
# ---------------------------------------------------------------------------

def codezeilen(quelle: str) -> list:
    """Die Codezeilen ohne Begruendungen.

    Die Kommentare nennen die alte Fassung beim Namen ("nicht mehr
    `to_list(1000)`") - ein Sucher ueber den rohen Quelltext stolperte
    ueber genau die Begruendung, die er bestaetigt.
    """
    return [z for z in quelle.splitlines() if not z.lstrip().startswith("#")]


def test_keine_belegliste_haengt_mehr_an_einer_festen_zahl():
    """Der Sucher: `to_list(1000)`/`to_list(5000)` ueber einer Belegsammlung.

    Ohne ihn waere die naechste Uebersicht wieder still gekappt.
    """
    import re

    backend = Path(__file__).resolve().parents[1]
    belege = ("invoices", "credit_notes", "dunning_processes", "sales_quotes",
              "sales_inquiries", "order_confirmations", "purchase_orders",
              "purchase_inquiries", "delivery_notes", "registered_freight",
              "packing_items", "incoming_invoices", "commissions",
              "customer_history")
    offen = []
    for datei in sorted((backend / "routes").rglob("*.py")):
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if zeile.lstrip().startswith("#"):
                continue
            if not re.search(r"to_list\((1000|5000)\)", zeile):
                continue
            if any(f"db.{b}." in zeile for b in belege):
                offen.append(f"{datei.name}:{nr}: {zeile.strip()[:90]}")
    assert not offen, "feste Grenze ueber einer Belegsammlung:\n  " + "\n  ".join(offen)


def test_der_sucher_findet_ueberhaupt_etwas():
    """Absicherung gegen einen Sucher, der aus Versehen nichts mehr prueft."""
    backend = Path(__file__).resolve().parents[1]
    quelle = (backend / "routes" / "invoices.py").read_text(encoding="utf-8")
    assert "uebersicht(" in quelle
    assert "alle_dokumente(" in quelle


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
    yield s


#: Sammlungen, die in einer Testdatenbank leer bleiben - sie entstehen erst
#: weit hinten im Ablauf (Fracht, Eingangsrechnung, Provision). Ohne je zwei
#: Datensaetze koennte der Kappungs-Test dort nichts pruefen und wuerde
#: uebersprungen; genau die Endpunkte waeren dann ungetestet. Die AB gehoert
#: seit 2026-10-12 dazu: vorher blieben aus anderen Tests Dutzende stehen,
#: deren Bestellung geloescht war - die raeumt jetzt
#: `_testdaten.bestellungen_direkt_entfernen` mit ab.
DUENN = {
    "order_confirmations": {"confirmation_number": MARKE, "customer_name": MARKE,
                            "status": "draft", "items": []},
    # Ebenso die Einkaufsanfrage, seit `test_conversion_material_look_print_motif`
    # seine aus der Verkaufsanfrage entstandene wieder abraeumt.
    "purchase_inquiries": {"inquiry_number": MARKE, "customer_id": MARKE,
                           "customer_name": MARKE, "created_by": MARKE,
                           "status": "pending", "items": []},
    "registered_freight": {"status": "angemeldet", "customer_name": MARKE},
    "incoming_invoices": {"invoice_number": MARKE, "supplier_name": MARKE},
    "commissions": {"partner_id": MARKE, "invoice_id": MARKE,
                    "customer_id": MARKE, "commission_amount": 1.0,
                    "commission_rate": 1.0, "invoice_amount": 100.0,
                    "period_start": "2026-01-01T00:00:00+00:00",
                    "period_end": "2026-12-31T00:00:00+00:00"},
}


@pytest.fixture(scope="module", autouse=True)
def genug_daten():
    """Je zwei Datensaetze in den duennen Sammlungen - danach wieder weg."""
    if not os.environ.get("MONGO_URL"):
        yield
        return
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    db = client[os.environ.get("DB_NAME", "business_central")]
    angelegt = []
    for sammlung, vorlage in DUENN.items():
        fehlt = 2 - db[sammlung].count_documents({})
        for i in range(max(0, fehlt)):
            eintrag = {**vorlage, "id": f"{MARKE}-{sammlung}-{i}",
                       "created_at": f"2026-0{i + 1}-01T00:00:00+00:00"}
            db[sammlung].insert_one(eintrag)
            angelegt.append((sammlung, eintrag["id"]))
    try:
        yield
    finally:
        for sammlung, eintrag_id in angelegt:
            db[sammlung].delete_one({"id": eintrag_id})
        client.close()


@braucht_api
@pytest.mark.parametrize("pfad,mit_jahr", UEBERSICHTEN)
def test_jede_uebersicht_nennt_ihre_gesamtzahl(session, pfad, mit_jahr):
    """`X-Total-Count` steht **immer** dabei - auch wenn nichts fehlt."""
    r = session.get(f"{BASE_URL}{pfad}", params={"limit": 2}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert "x-total-count" in {k.lower() for k in r.headers}, (
        f"{pfad} sagt nicht, wie viele es insgesamt sind")


@braucht_api
@pytest.mark.parametrize("pfad,mit_jahr", UEBERSICHTEN)
def test_eine_gekappte_uebersicht_sagt_es(session, pfad, mit_jahr):
    """Der Kern des Befunds: die Kappung war **still**."""
    r = session.get(f"{BASE_URL}{pfad}", params={"limit": 1}, timeout=TIMEOUT)
    gesamt = int(r.headers.get("X-Total-Count", 0))
    if gesamt <= 1:
        pytest.skip(f"{pfad}: {gesamt} Eintraege - keine Kappung moeglich")
    assert r.headers.get("X-Truncated") == "true", (
        f"{pfad} liefert 1 von {gesamt} Eintraegen, ohne es zu sagen")
    assert len(r.json()) == 1


@braucht_api
@pytest.mark.parametrize("pfad,mit_jahr", UEBERSICHTEN)
def test_ohne_kappung_kein_hinweis(session, pfad, mit_jahr):
    """Ein Hinweis bei jeder Anfrage waere nur noch Rauschen."""
    r = session.get(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
    gesamt = int(r.headers.get("X-Total-Count", 0))
    if gesamt > listen.STANDARD_LISTE:
        pytest.skip(f"{pfad}: {gesamt} Eintraege - hier ist die Kappung echt")
    assert "X-Truncated" not in r.headers, f"{pfad} meldet eine Kappung, die es nicht gibt"


@braucht_api
def test_skip_liefert_die_naechste_seite(session):
    erste = session.get(f"{BASE_URL}/api/invoices",
                        params={"limit": 2, "skip": 0}, timeout=TIMEOUT).json()
    zweite = session.get(f"{BASE_URL}/api/invoices",
                         params={"limit": 2, "skip": 2}, timeout=TIMEOUT).json()
    if len(erste) < 2 or len(zweite) < 2:
        pytest.skip("zu wenige Rechnungen")
    assert {i["id"] for i in erste}.isdisjoint({i["id"] for i in zweite})


@braucht_api
def test_limit_ist_gedeckelt(session):
    """Ein `?limit=999999` darf nicht die ganze Sammlung ziehen."""
    r = session.get(f"{BASE_URL}/api/invoices", params={"limit": 999999},
                    timeout=TIMEOUT)
    assert r.status_code == 200
    assert len(r.json()) <= listen.MAX_LISTE


@braucht_api
@pytest.mark.parametrize("pfad,mit_jahr", [(p, j) for p, j in UEBERSICHTEN if j])
def test_der_jahresfilter_schraenkt_ein(session, pfad, mit_jahr):
    alle = int(session.get(f"{BASE_URL}{pfad}", params={"limit": 1},
                           timeout=TIMEOUT).headers.get("X-Total-Count", 0))
    heuer = int(session.get(f"{BASE_URL}{pfad}", params={"limit": 1, "jahr": 2026},
                            timeout=TIMEOUT).headers.get("X-Total-Count", 0))
    vorjahr = int(session.get(f"{BASE_URL}{pfad}", params={"limit": 1, "jahr": 1999},
                              timeout=TIMEOUT).headers.get("X-Total-Count", 0))
    assert heuer <= alle
    assert vorjahr == 0, f"{pfad}: 1999 kann es nicht geben"


@braucht_api
def test_ein_unsinniges_jahr_ist_ein_422(session):
    for boese in ("abc", "2026|.*", "1"):
        r = session.get(f"{BASE_URL}/api/invoices", params={"jahr": boese},
                        timeout=TIMEOUT)
        assert r.status_code == 422, f"jahr={boese} kam durch: {r.status_code}"


@braucht_api
def test_die_suche_findet_eine_belegnummer(session):
    alle = session.get(f"{BASE_URL}/api/invoices", params={"limit": 1},
                       timeout=TIMEOUT).json()
    if not alle:
        pytest.skip("keine Rechnung vorhanden")
    nummer = alle[0]["invoice_number"]

    r = session.get(f"{BASE_URL}/api/invoices", params={"q": nummer}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert any(i["invoice_number"] == nummer for i in r.json())


@braucht_api
def test_ein_regex_im_suchbegriff_bleibt_text(session):
    """Der Suchbegriff laeuft durch `suchmuster` (#27) - kein ReDoS und keine
    falschen Treffer."""
    r = session.get(f"{BASE_URL}/api/invoices", params={"q": "(a+)+"}, timeout=TIMEOUT)
    assert r.status_code == 200
    assert r.json() == []


# ---------------------------------------------------------------------------
# Was nicht gekappt werden darf
# ---------------------------------------------------------------------------

@braucht_api
def test_das_kundenguthaben_kennt_alle_gutschriften(session):
    """`to_list(1000)` ueber einer **Summe**: ab der 1.001. offenen Gutschrift
    war das Guthaben zu niedrig, ohne jeden Hinweis."""
    import inspect

    from routes.invoices import get_customer_credit_balance

    code = codezeilen(inspect.getsource(get_customer_credit_balance))
    assert any("alle_dokumente" in z for z in code)
    assert not any("to_list(1000)" in z for z in code)

    kunden = session.get(f"{BASE_URL}/api/customers", params={"limit": 5},
                         timeout=TIMEOUT).json()
    if not kunden:
        pytest.skip("kein Kunde vorhanden")
    r = session.get(f"{BASE_URL}/api/customers/{kunden[0]['id']}/credit-balance",
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert "total_credit" in r.json()


@braucht_api
def test_die_mahn_zusammenfassung_zaehlt_vollstaendig(session):
    """Eine Kennzahl, die nur die ersten 5.000 Belege kennt, ist keine."""
    import inspect

    from routes.dunning import get_dunning_summary

    code = codezeilen(inspect.getsource(get_dunning_summary))
    assert sum("alle_dokumente" in z for z in code) >= 2
    assert not any("to_list(5000)" in z for z in code)

    r = session.get(f"{BASE_URL}/api/dunning-processes/summary", timeout=TIMEOUT)
    if r.status_code == 404:
        pytest.skip("Endpunkt liegt woanders")
    assert r.status_code == 200, r.text


def test_die_pickliste_wird_vollstaendig_gedruckt():
    """Eine gedruckte Pickliste, der die letzten Positionen fehlen, schickt
    jemanden mit halber Ware los."""
    import inspect

    from routes.logistics import export_packing_list_pdf

    code = codezeilen(inspect.getsource(export_packing_list_pdf))
    assert any("alle_dokumente" in z for z in code)
    assert not any("to_list(1000)" in z for z in code)


def test_die_provisionsabrechnung_ist_vollstaendig():
    """Sie wird ausgezahlt."""
    import inspect

    from routes.commissions import get_commission_report

    quelle = inspect.getsource(get_commission_report)
    assert "alle_dokumente" in quelle


def test_eine_zu_grosse_auswertung_bricht_ab_statt_zu_luegen():
    """`alle_dokumente` hat keine zweite Seite. Reisst die Grenze, ist eine
    Fehlermeldung die bessere Antwort als eine falsche Zahl."""
    import asyncio

    class _Cursor:
        def __init__(self, n):
            self._n = n

        async def to_list(self, _limit):
            return [{"id": str(i)} for i in range(self._n)]

    class _Sammlung:
        def __init__(self, n):
            self._n = n

        def find(self, *_a, **_k):
            return _Cursor(self._n)

    class _Db:
        def __init__(self, n):
            self._n = n

        def __getitem__(self, _name):
            return _Sammlung(self._n)

    # Innerhalb der Grenze: geht durch.
    assert len(asyncio.run(listen.alle_dokumente(_Db(3), "invoices", {}))) == 3

    # Darueber: 500 statt einer zu kleinen Summe.
    with pytest.raises(HTTPException) as exc:
        asyncio.run(listen.alle_dokumente(
            _Db(listen.MAX_VOLLSTAENDIG + 1), "invoices", {}, zweck="Die Probe"))
    assert exc.value.status_code == 500
    assert "Die Probe" in exc.value.detail


# ---------------------------------------------------------------------------
# Die Oberflaeche
# ---------------------------------------------------------------------------

def test_der_jahresfilter_geht_an_den_server():
    """Ein Jahresfilter, der nur die geladene Liste durchsucht, hilft genau
    dort nicht, wo er gebraucht wird - bei den fehlenden Belegen."""
    frontend = Path(__file__).resolve().parents[2] / "frontend" / "src"
    for datei, aufruf in [
        ("components/accounting/OutgoingInvoicesTab.js", "'/invoices'"),
        ("components/sales/SalesQuotesPage.js", "'/sales-quotes'"),
        ("components/sales/OrderConfirmationsPage.js", "'/order-confirmations'"),
        ("components/purchase/PurchaseOrdersPage.js", "'/purchase-orders'"),
    ]:
        quelle = (frontend / datei).read_text(encoding="utf-8")
        assert "JahrFilter" in quelle, datei
        zeilen = [z for z in quelle.splitlines() if aufruf in z and "apiClient.get" in z]
        assert zeilen, f"{datei}: Aufruf {aufruf} nicht gefunden"
        assert any("jahr" in z for z in zeilen), (
            f"{datei}: der Jahresfilter wird nicht mitgeschickt")


def test_die_jahresliste_kommt_nicht_aus_den_geladenen_belegen():
    """Genau die fehlenden Jahre stuenden dann nicht zur Wahl."""
    quelle = (Path(__file__).resolve().parents[2] / "frontend" / "src"
              / "components" / "shared" / "JahrFilter.jsx").read_text(encoding="utf-8")
    assert "getFullYear" in quelle
