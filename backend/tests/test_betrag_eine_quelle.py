"""
Ein Rechnungsbetrag, eine Rechnung (AUDIT.md #17).

``Invoice.gross_total`` summierte schlicht ``item.gross_amount`` - also
**ohne** Klischeekosten, **ohne** den Steuerfall des Kunden und mit dem
Positions-Steuersatz. PDF, ZUGFeRD-XML, Rechnungsliste und DATEV benutzen
dagegen ``utils.tax.document_totals`` (CLAUDE.md 5.6).

Beide Zahlen standen nebeneinander im selben System, und wo sie auseinander
liefen, war es teuer:

* die **Zahlungsinformation** erwartete einen anderen Betrag als auf dem
  Beleg steht - also eine ewige Restforderung oder eine Ueberzahlung,
* der **Skonto** rechnete auf der falschen Grundlage,
* das **Mahnwesen** mahnte den falschen Betrag an,
* die **Provision** wurde vom falschen Rechnungsbetrag berechnet,
* die **Schlussrechnung** wich von ihrem eigenen PDF ab.

Der Test rechnet die beiden Faelle nach, in denen sich die alte und die neue
Rechnung unterscheiden: Klischeekosten und ein steuerfreier Kunde.

Integrationstest gegen die laufende API.
"""
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
MARKE = f"TEST_BETRAG_{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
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
        ids = [i["id"] for i in db.invoices.find({"notes": {"$regex": MARKE}}, {"id": 1})]
        db.dunning_processes.delete_many({"invoice_id": {"$in": ids}})
        db.invoices.delete_many({"id": {"$in": ids}})
        angebote = [q["id"] for q in db.sales_quotes.find(
            {"notes": {"$regex": MARKE}}, {"id": 1})]
        db.order_confirmations.delete_many({"sales_quote_id": {"$in": angebote}})
        db.sales_quotes.delete_many({"id": {"$in": angebote}})
        db.customers.delete_many({"company": {"$regex": MARKE}})
        c.close()
    except Exception:
        pass


def _kunde(session, steuerfrei: bool, land: str = "DE") -> dict:
    suffix = uuid.uuid4().hex[:6]
    r = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-BTR-{suffix}",
        "company": f"{MARKE} {'EU' if steuerfrei else 'Inland'} {suffix}",
        "first_name": "Betrag", "last_name": "Test",
        "is_vat_free": steuerfrei,
        "billing_address": {"address_type": "billing", "street": "Teststr. 1",
                            "city": "Testort", "postal_code": "1000",
                            "country": land},
    })
    assert r.status_code == 200, r.text
    return r.json()


def _rechnung(session, kunde: dict, *, netto: float = 1000.0,
              klischee: float = 0.0, ueberfaellig: bool = False) -> dict:
    position = {
        "article_name": "TEST_Betrag", "quantity": 10000,
        "price_per_1000": netto / 10, "total_price": netto, "tax_rate": 19.0,
    }
    if klischee:
        position["cliche_costs"] = klischee
        position["color_count"] = "1"
    rumpf = {
        "invoice_type": "outgoing", "customer_id": kunde["id"],
        "payment_terms": "net_30", "notes": f"{MARKE} - Betrag",
        "items": [position],
    }
    if ueberfaellig:
        faellig = datetime.now(timezone.utc) - timedelta(days=30)
        rumpf["due_date"] = faellig.isoformat()
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json=rumpf)
    assert r.status_code in (200, 201), r.text
    return r.json()


def _aus_der_liste(session, invoice_id: str) -> dict:
    alle = session.get(f"{BASE_URL}/api/invoices", timeout=TIMEOUT).json()
    treffer = [i for i in alle if i["id"] == invoice_id]
    assert treffer, "Rechnung nicht in der Liste"
    return treffer[0]


def _zahlungsinfo(session, invoice_id: str) -> dict:
    r = session.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------------------
# Der Kern: Liste und Zahlungsinformation nennen denselben Betrag
# ---------------------------------------------------------------------------

def test_ohne_besonderheiten_stimmten_sie_schon_ueberein(session):
    """Bestandsverhalten - der Regelfall war nie das Problem."""
    kunde = _kunde(session, steuerfrei=False)
    rechnung = _rechnung(session, kunde)

    aus_liste = _aus_der_liste(session, rechnung["id"])["gross_total"]
    aus_info = _zahlungsinfo(session, rechnung["id"])["gross_total"]
    assert abs(aus_liste - aus_info) < 0.01
    assert abs(aus_liste - 1190.0) < 0.01


def test_klischeekosten_zaehlen_ueberall_mit(session):
    """Der erste Fall: das Klischee steht im PDF als eigene Position."""
    kunde = _kunde(session, steuerfrei=False)
    rechnung = _rechnung(session, kunde, klischee=200.0)

    aus_liste = _aus_der_liste(session, rechnung["id"])["gross_total"]
    aus_info = _zahlungsinfo(session, rechnung["id"])["gross_total"]

    assert abs(aus_liste - aus_info) < 0.01, (
        f"Liste {aus_liste} gegen Zahlungsinformation {aus_info} - das Klischee "
        f"fehlt in einer der beiden")
    assert aus_info > 1190.0, "das Klischee fehlt in beiden"


def test_steuerfreier_kunde_zahlt_keine_steuer(session):
    """Der zweite Fall: ein EU-Kunde mit `is_vat_free`."""
    kunde = _kunde(session, steuerfrei=True, land="AT")
    rechnung = _rechnung(session, kunde)

    aus_liste = _aus_der_liste(session, rechnung["id"])["gross_total"]
    aus_info = _zahlungsinfo(session, rechnung["id"])["gross_total"]

    assert abs(aus_liste - aus_info) < 0.01, (
        f"Liste {aus_liste} gegen Zahlungsinformation {aus_info}")
    assert abs(aus_info - 1000.0) < 0.01, (
        f"{aus_info} statt 1000 - die Zahlungsinformation rechnet 19 % auf eine "
        f"steuerfreie Rechnung")


def test_beides_zusammen(session):
    """Genau das Beispiel aus dem Befund: 1.000 netto + 200 Klischee,
    steuerfrei."""
    kunde = _kunde(session, steuerfrei=True, land="AT")
    rechnung = _rechnung(session, kunde, klischee=200.0)

    aus_liste = _aus_der_liste(session, rechnung["id"])["gross_total"]
    aus_info = _zahlungsinfo(session, rechnung["id"])["gross_total"]

    assert abs(aus_liste - aus_info) < 0.01
    assert abs(aus_info - 1200.0) < 0.01, (
        f"{aus_info} statt 1200,00 - im Befund stand hier 1.190,00")


# ---------------------------------------------------------------------------
# Was daran haengt
# ---------------------------------------------------------------------------

def test_die_offene_forderung_wird_wirklich_null(session):
    """Der Alltagstest: wer den Betrag vom Beleg ueberweist, hat bezahlt."""
    kunde = _kunde(session, steuerfrei=True, land="AT")
    rechnung = _rechnung(session, kunde, klischee=200.0)

    betrag = _aus_der_liste(session, rechnung["id"])["gross_total"]
    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/confirm-payment",
                     timeout=TIMEOUT,
                     json={"amount": betrag, "skonto_applied": False,
                           "is_full_payment": True, "notes": MARKE})
    assert r.status_code == 200, r.text

    info = _zahlungsinfo(session, rechnung["id"])
    assert abs(info["remaining_amount"]) < 0.01, (
        f"nach der vollen Zahlung stehen noch {info['remaining_amount']} offen")


def test_mahnwesen_mahnt_den_belegbetrag_an(session):
    """Vorher haette die Mahnung 1.190 statt 1.200 genannt."""
    kunde = _kunde(session, steuerfrei=True, land="AT")
    rechnung = _rechnung(session, kunde, klischee=200.0, ueberfaellig=True)
    betrag = _aus_der_liste(session, rechnung["id"])["gross_total"]

    r = session.post(f"{BASE_URL}/api/dunning-processes", timeout=TIMEOUT,
                     json={"invoice_id": rechnung["id"],
                           "dunning_level": "zahlungserinnerung"})
    if r.status_code == 400:
        pytest.skip(f"Mahnung nicht moeglich: {r.json().get('detail')}")
    assert r.status_code in (200, 201), r.text
    assert abs(r.json()["due_amount"] - betrag) < 0.01, (
        f"gemahnt werden {r.json()['due_amount']}, auf dem Beleg stehen {betrag}")


def test_vorkasse_deckt_den_belegbetrag(session):
    """`mark-vorkasse` setzt `paid` nur bei voller Deckung (#31) - die Grenze
    muss dieselbe Zahl sein wie auf dem Beleg."""
    kunde = _kunde(session, steuerfrei=True, land="AT")
    rechnung = _rechnung(session, kunde, klischee=200.0)
    betrag = _aus_der_liste(session, rechnung["id"])["gross_total"]

    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse",
                     json={"vorkasse_amount": betrag}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    aktuell = session.get(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT).json()
    assert aktuell["status"] == "paid", (
        "die volle Vorauszahlung deckt den Beleg nicht - die beiden Betraege "
        "laufen immer noch auseinander")


# ---------------------------------------------------------------------------
# Der Helfer
# ---------------------------------------------------------------------------

def test_es_gibt_nur_noch_eine_quelle():
    """Ein Sucher: `gross_total` aus dem Modell darf in `invoices.py` nicht
    mehr fuer Betraege benutzt werden - ebenso wenig in den Routern, die seit
    2026-12-10 daraus hervorgegangen sind (Mahnwesen, Provisionen,
    Eingangsrechnungen)."""
    import re
    from pathlib import Path

    routes = Path(__file__).resolve().parents[1] / "routes"
    quelle = "\n".join((routes / name).read_text(encoding="utf-8")
                       for name in ("invoices.py", "dunning.py", "commissions.py",
                                    "incoming_invoices.py"))
    treffer = [z.strip() for z in quelle.splitlines()
               if re.search(r"\b(inv_obj|invoice_obj|cn_obj)\.gross_total\b", z)]
    assert not treffer, "Betrag noch aus dem Modell: " + "; ".join(treffer)


def test_der_helfer_beruecksichtigt_den_kunden():
    """Ohne Kunden faellt `document_totals` auf den Regelsatz zurueck - fuer
    einen Beleg ohne Kunden ist das richtig."""
    import inspect

    from routes.helpers.betraege import invoice_totals

    quelle = inspect.getsource(invoice_totals)
    assert "customers.find_one" in quelle
    assert "load_cliche_multipliers" in quelle


# ---------------------------------------------------------------------------
# Angebot und Auftragsbestaetigung: derselbe Kunde, derselbe Steuerfall
# ---------------------------------------------------------------------------
#
# Die zweite Haelfte des Befunds. `recalculate_totals` rechnete fest 19 %, und
# die PDF-Vorlagen schrieben „MwSt. (19%)" in den Text. Ein steuerfreier
# EU-Kunde bekam damit ein Angebot mit ausgewiesener Mehrwertsteuer, sagte zu,
# und die Rechnung nannte einen anderen Endbetrag.

def _artikel(session) -> dict:
    """Angebotspositionen brauchen eine `article_id`."""
    r = session.get(f"{BASE_URL}/api/articles", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    artikel = r.json()
    if artikel:
        return artikel[0]
    neu = session.post(f"{BASE_URL}/api/articles", timeout=TIMEOUT, json={
        "name": f"{MARKE} Produkt", "category": "beutel",
    })
    assert neu.status_code in (200, 201), neu.text
    # Der Endpunkt antwortet mit {"article": {...}}, nicht mit dem Produkt selbst.
    return neu.json().get("article") or neu.json()


def _angebot(session, kunde: dict, netto: float = 1000.0) -> dict:
    artikel = _artikel(session)
    r = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": kunde["id"],
        "notes": f"{MARKE} - Angebot",
        "items": [{
            "position_number": 1, "article_id": artikel["id"],
            "article_name": artikel.get("name") or "TEST_Betrag",
            "quantity": 10000, "price_per_1000": netto / 10,
            "unit_price": netto / 10000, "total_price": netto,
        }],
    })
    assert r.status_code in (200, 201), r.text
    return r.json()


def test_angebot_weist_keine_steuer_aus(session):
    kunde = _kunde(session, steuerfrei=True, land="AT")
    angebot = _angebot(session, kunde)

    geladen = session.get(f"{BASE_URL}/api/sales-quotes/{angebot['id']}",
                          timeout=TIMEOUT).json()
    assert abs(geladen["tax_amount"]) < 0.01, (
        f"{geladen['tax_amount']} EUR Steuer auf einem steuerfreien Angebot")
    assert abs(geladen["total_amount"] - 1000.0) < 0.01


def test_angebot_im_regelfall_bleibt_bei_19_prozent(session):
    """Bestandsverhalten - der Umbau darf den Normalfall nicht treffen."""
    kunde = _kunde(session, steuerfrei=False)
    angebot = _angebot(session, kunde)

    geladen = session.get(f"{BASE_URL}/api/sales-quotes/{angebot['id']}",
                          timeout=TIMEOUT).json()
    assert abs(geladen["tax_amount"] - 190.0) < 0.01
    assert abs(geladen["total_amount"] - 1190.0) < 0.01


def test_die_liste_zeigt_dasselbe_wie_die_detailseite(session):
    """Der Listen-Endpunkt rechnet je Beleg neu - mit einem Kundenzugriff
    fuer alle statt einem je Angebot."""
    kunde = _kunde(session, steuerfrei=True, land="AT")
    angebot = _angebot(session, kunde)

    alle = session.get(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT).json()
    treffer = [q for q in alle if q["id"] == angebot["id"]]
    assert treffer, "Angebot nicht in der Liste"
    assert abs(treffer[0]["tax_amount"]) < 0.01, (
        f"Liste: {treffer[0]['tax_amount']} EUR Steuer auf einem steuerfreien Angebot")


def test_die_auftragsbestaetigung_erbt_den_steuerfall(session):
    kunde = _kunde(session, steuerfrei=True, land="AT")
    angebot = _angebot(session, kunde)

    frei = session.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/approve",
                        timeout=TIMEOUT)
    assert frei.status_code == 200, frei.text

    r = session.post(
        f"{BASE_URL}/api/sales-quotes/{angebot['id']}/convert-to-confirmation",
        timeout=TIMEOUT)
    assert r.status_code in (200, 201), r.text
    ab_id = r.json().get("id") or r.json().get("confirmation_id")

    ab = session.get(f"{BASE_URL}/api/order-confirmations/{ab_id}",
                     timeout=TIMEOUT).json()
    assert abs(ab["tax_amount"]) < 0.01, (
        f"{ab['tax_amount']} EUR Steuer auf der AB eines steuerfreien Kunden")
    assert abs(ab["total_amount"] - 1000.0) < 0.01


def test_die_freigabe_rechnet_mit(session):
    """`approve` schreibt die Summen fest - auch dort zaehlt der Kunde."""
    kunde = _kunde(session, steuerfrei=True, land="AT")
    angebot = _angebot(session, kunde)
    assert session.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/approve",
                        timeout=TIMEOUT).status_code == 200

    from pymongo import MongoClient
    url = os.environ.get("MONGO_URL")
    if not url:
        pytest.skip("MONGO_URL fehlt")
    c = MongoClient(url, serverSelectionTimeoutMS=3000)
    db = c[os.environ.get("DB_NAME", "business_central")]
    roh = db.sales_quotes.find_one({"id": angebot["id"]}, {"_id": 0})
    c.close()
    assert abs(roh["tax_amount"]) < 0.01, (
        f"gespeichert sind {roh['tax_amount']} EUR Steuer")


# ---------------------------------------------------------------------------
# Die PDF-Vorlagen
# ---------------------------------------------------------------------------

def test_keine_vorlage_behauptet_mehr_fest_19_prozent():
    """Der Text stand fest in den Sprachtabellen - unabhaengig vom Betrag
    darunter."""
    from pathlib import Path

    vorlagen = Path(__file__).resolve().parents[1] / "services" / "templates"
    treffer = []
    for name in ("sales_quote.py", "order_confirmation.py", "credit_note.py",
                 "invoice.py"):
        for nr, zeile in enumerate((vorlagen / name).read_text(encoding="utf-8")
                                   .splitlines(), 1):
            if zeile.lstrip().startswith("#"):
                continue  # Begruendungen duerfen den alten Text nennen
            if "19%" in zeile or "%19" in zeile:
                treffer.append(f"{name}:{nr}: {zeile.strip()[:80]}")
    assert not treffer, "fester Steuersatz im Belegtext:\n  " + "\n  ".join(treffer)


def test_die_bestellung_rechnet_mit_dem_lieferanten():
    """`purchase_order.py` geht an einen **Lieferanten** (CLAUDE.md 5.5g).

    `is_vat_free` des **Kunden** sagt ueber den Einkauf nichts aus. Seit
    2026-10-21 entscheidet der Betreiber: 0 % mit "steuerfrei", wenn der
    **Lieferant** `is_vat_free` traegt, sonst 19 % - beides ueber
    `utils.pricing.bestellsummen`, nicht als fester Text in der Vorlage.
    """
    from utils.pricing import bestellsummen

    items = [{"total_price": 100.0}]
    assert bestellsummen(items) == (100.0, 19.0, 19.0, 119.0)
    assert bestellsummen(items, steuerfrei=True) == (100.0, 0.0, 0.0, 100.0)
    html = _pdf_service().generate_purchase_order_html(
        {"order_number": "BEST-TEST", "items": [BELEG_POSITION]},
        {"id": "l-1", "name": "Lieferant GmbH", "is_vat_free": True})
    assert "MwSt. (0%)" in html and "steuerfrei" in html and "MwSt. (19%)" not in html


def test_die_vorlagen_bauen_die_steuerzeile_aus_dem_fall():
    import inspect

    from services.templates import order_confirmation, sales_quote

    quelle = inspect.getsource(order_confirmation.render)
    assert "tax_exempt" in quelle and "vat_label" in quelle
    # Das Angebot fuehrt seit 2026-10-21 keine Summen mehr (CLAUDE.md 5.5i),
    # nur den Satz zur Mehrwertsteuer - ebenfalls aus dem Steuerfall.
    quelle = inspect.getsource(sales_quote.render)
    assert "tax_exempt" in quelle and "steuerhinweis(" in quelle


# ---------------------------------------------------------------------------
# Der Belegtext
# ---------------------------------------------------------------------------
#
# Das **Rendern** des PDF laesst sich hier nicht pruefen: WeasyPrint findet
# lokal `pango_context_set_round_glyph_positions` nicht (falsche Pango-DLL),
# und zwar auf jedem Stand gleichermassen. Die Aenderung sitzt aber eine Stufe
# davor - in der HTML-Erzeugung. Die ist ohne WeasyPrint pruefbar.

STEUERFREI = {
    "id": "k-eu", "company": "EU GmbH", "is_vat_free": True,
    "billing_address": {"address_type": "billing", "country": "AT"},
}
INLAND = {
    "id": "k-de", "company": "Inland GmbH", "is_vat_free": False,
    "billing_address": {"address_type": "billing", "country": "DE"},
}
BELEG_POSITION = {
    "position_number": 1, "article_name": "TEST_Betrag", "quantity": 10000,
    "price_per_1000": 100.0, "unit_price": 0.1, "total_price": 1000.0,
}


def _pdf_service():
    from services.pdf_service import PDFService
    return PDFService()


def test_angebots_html_steuerfrei_nennt_den_grund():
    """Das Angebot nennt seit 2026-10-21 keine Summen, nur einen Satz zur
    Mehrwertsteuer (CLAUDE.md 5.5i) - beim steuerfreien Kunden mit Grund."""
    html = _pdf_service().generate_sales_quote_html(
        {"quote_number": "ANG-TEST", "items": [BELEG_POSITION]}, STEUERFREI)
    assert "MwSt. (19%)" not in html, "der feste Satz steht noch im Belegtext"
    assert "zzgl. der gesetzlichen Mehrwertsteuer" not in html
    assert "innergemeinschaftliche Lieferung" in html
    assert "100,00 €" in html   # deutsche Schreibweise (test_belegbetraege.py)


def test_angebots_html_im_regelfall_unveraendert():
    html = _pdf_service().generate_sales_quote_html(
        {"quote_number": "ANG-TEST", "items": [BELEG_POSITION]}, INLAND)
    assert "zzgl. der gesetzlichen Mehrwertsteuer" in html
    assert "190,00 €" not in html and "1.190,00 €" not in html   # keine Summen


def test_englisches_angebot_bleibt_englisch():
    """Der Befreiungsgrund aus `utils.tax` ist deutsch - auf einem englischen
    Beleg steht deshalb der neutrale Satz."""
    html = _pdf_service().generate_sales_quote_html(
        {"quote_number": "ANG-TEST", "items": [BELEG_POSITION]}, STEUERFREI,
        language="en")
    assert "VAT (19%)" not in html
    assert "innergemeinschaftliche" not in html
    assert "net prices, exempt from VAT" in html
    assert "100.00 €" in html   # englische Schreibweise (test_belegbetraege.py)


def test_ab_html_folgt_demselben_fall():
    html = _pdf_service().generate_order_confirmation_html(
        {"confirmation_number": "AB-TEST", "items": [BELEG_POSITION]}, STEUERFREI)
    assert "MwSt. (19%)" not in html
    assert "innergemeinschaftliche Lieferung" in html


def test_bestell_html_bleibt_beim_regelsatz():
    """Gegenprobe zur Entscheidung: die Bestellung geht an einen Lieferanten."""
    html = _pdf_service().generate_purchase_order_html(
        {"order_number": "BEST-TEST", "items": [BELEG_POSITION]},
        {"id": "l-1", "company": "Lieferant GmbH"})
    assert "MwSt. (19%)" in html
