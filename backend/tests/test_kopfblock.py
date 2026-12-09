"""Kopfblock rechts neben der Anschrift auf Angebot, Bestellung und Rechnung
(CLAUDE.md 5.5g, 5.5i, 5.6f; Entscheidung des Betreibers 2026-10-25).

Bearbeiter, Belegnummer (Markenfarbe, fett), Belegdatum, dann Telefon, Fax
und E-Mail - wie seit 2026-10-21 im Angebot. Bearbeiter ist der Anleger
(``created_by``), seine Durchwahl und Adresse gehen vor, sonst die Firmendaten.
Nummer und Datum stehen nur noch im Kopfblock, nicht mehr in den Kaesten.

Teil 1 prueft `services/templates/kopfblock` (Werte, Rueckfaelle, Escaping),
Teil 2 Bestellung je Sprache und Rechnung (Reihenfolge, keine Dopplung, das
Angebot unveraendert), Teil 3 den Helfer `routes/helpers/bearbeiter` mit
einer Attrappe und die Wege (Sucher), Teil 4 den Weg durch die API bis zum
PDF-Text - samt der automatischen Rechnung, deren Bearbeiter ist, wer
"Abgeholt" gesetzt hat.

Kein `send-email` (CLAUDE.md 5.9).
"""
import ast
import asyncio
import io
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

FETT = "<b>FETT</b>"
FETT_ESC = "&lt;b&gt;FETT&lt;/b&gt;"

FIRMA = {
    "company_name": "ENOL Folien", "legal_form": "GmbH", "street": "Rapsacker 13",
    "postal_code": "23556", "city": "Lübeck", "phone": "0451 880523-0",
    "fax": "0451 880523-99", "email": "info@enol.example", "iban": "DE00 1234",
    "bank_name": "Sparkasse", "vat_id": "DE814544356",
}

BEARBEITER = {"first_name": "Nur", "last_name": "Okuslu", "phone": "0451 880523-14",
              "email": "nur@enol.example", "job_title": "Einkauf"}

LIEFERANT = {
    "id": "l-as", "name": "AS Plastik Ambalaj", "language": "tr",
    "customer_number_at_supplier": "7051",
    "supplier_address": {"street": "Mediha Sok.", "postal_code": "34277",
                         "city": "Istanbul", "country": "Türkei"},
}

KUNDE = {
    "id": "k-1", "company": "Muster Handel GmbH", "customer_number": "5844",
    "vat_id": "DE811203633",
    "billing_address": {"street": "Hauptstr. 1", "postal_code": "65510",
                        "city": "Idstein", "country": "Deutschland"},
}


def _service():
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info(FIRMA)
    s.set_translation_data({}, [])
    s.set_templates_data({})
    s.set_cliche_multipliers({})
    return s


def _bestellung(**felder):
    best = {
        "id": "b-1", "order_number": "BEST-2026-00042", "project_number": "PRJ-2026-00017",
        "supplier_id": "l-as", "created_at": datetime(2026, 10, 21, 9, tzinfo=timezone.utc),
        "shipping_date": datetime(2026, 11, 23, tzinfo=timezone.utc),
        "delivery_date": datetime(2026, 12, 4, tzinfo=timezone.utc),
        "delivery_method": "DAP Lübeck", "payment_terms": 30, "total_amount": 685.0,
        "items": [{"id": "bp-1", "position_number": 1, "article_id": "art-1",
                   "article_name": "Faltenbeutel", "quantity": 50000,
                   "purchase_price_per_1000": 13.7, "total_price": 685.0,
                   "width": 200, "length": 250}],
    }
    best.update(felder)
    return best


def _rechnung(**felder):
    rechnung = {
        "invoice_number": "AR-2026-00042", "invoice_date": "2026-10-22T00:00:00",
        "due_date": "2026-11-21T00:00:00", "customer_id": "k-1",
        "delivery_note_number": "LS-2026-00007", "ordered_by": "Frau Muster",
        "ordered_date": datetime(2026, 10, 13), "internal_reference": "Bestellung 4711",
        "payment_terms": "net_30",
        "items": [{"id": "p-1", "article_id": "art-1", "article_name": "Seitenfaltenbeutel",
                   "quantity": 20000, "price_per_1000": 50.0, "total_price": 1000.0,
                   "tax_rate": 19, "width": 300, "length": 450}],
    }
    rechnung.update(felder)
    return rechnung


def _bestell_html(sprache="de", bearbeiter=BEARBEITER, **felder):
    return _service().generate_purchase_order_html(
        _bestellung(**felder), LIEFERANT, language=sprache,
        kontext={"bearbeiter": bearbeiter})


def _rechnungs_html(bearbeiter=BEARBEITER, **felder):
    return _service().generate_invoice_html(_rechnung(**felder), KUNDE, {"bearbeiter": bearbeiter})


def _text(html: str) -> str:
    """Sichtbarer Text, Leerraum zusammengezogen."""
    rumpf = html.split("<body>", 1)[-1]
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", rumpf)).strip()


def _info(html: str) -> str:
    """Text des Kopfblocks rechts neben der Anschrift."""
    return _text("<body>" + html.split('<td class="info">')[1].split("</table></div></td>")[0])


def _kaesten(html: str) -> list:
    teile = html.split('<td class="kasten">')[1:]
    return [_text("<body>" + t.split("</td></tr></table>")[0]) for t in teile]


def _firma():
    from services.pdf_service import PRIMARY_COLOR
    return _service()._extract_company_display(PRIMARY_COLOR)


# ---------------------------------------------------------------------------
# Teil 1: die Werte des Kopfblocks
# ---------------------------------------------------------------------------

def test_kopfwerte_mit_durchwahl_und_eigener_adresse():
    from services.templates.kopfblock import kopfwerte
    # Seit 2026-12-09 ohne Fax (Rueckmeldung des Kunden).
    assert kopfwerte(BEARBEITER, _firma()) == {
        "bearbeiter": "Nur Okuslu", "tel": "0451 880523-14", "email": "nur@enol.example"}


@pytest.mark.parametrize("bearbeiter", [
    None, {}, {"first_name": "Nur", "last_name": "Okuslu"},
    {"first_name": "Nur", "last_name": "Okuslu", "phone": "  ", "email": None},
])
def test_kopfwerte_ohne_durchwahl_und_adresse_die_firma(bearbeiter):
    from services.templates.kopfblock import kopfwerte
    werte = kopfwerte(bearbeiter, _firma())
    assert werte["tel"] == "0451 880523-0"
    assert "fax" not in werte
    assert werte["email"] == "info@enol.example"
    assert werte["bearbeiter"] == ("Nur Okuslu" if bearbeiter and bearbeiter.get("last_name") else "")


def test_kopfwerte_nur_ein_name():
    from services.templates.kopfblock import bearbeiter_name
    assert bearbeiter_name({"first_name": " Nur ", "last_name": None}) == "Nur"
    assert bearbeiter_name({"last_name": "Okuslu"}) == "Okuslu"
    assert bearbeiter_name(None) == ""


def test_kopfwerte_escaped():
    from services.templates.kopfblock import kopfwerte
    werte = kopfwerte({"first_name": FETT, "last_name": "O", "phone": "<i>14</i>",
                       "email": "a<b>@x.example"}, _firma())
    assert werte["bearbeiter"] == f"{FETT_ESC} O"
    assert werte["tel"] == "&lt;i&gt;14&lt;/i&gt;"
    assert werte["email"] == "a&lt;b&gt;@x.example"


@pytest.mark.parametrize("beleg", ["bestellung", "rechnung", "angebot"])
def test_kein_fax_im_kopfblock(beleg):
    """Seit 2026-12-09 steht das Fax in keinem Kopfblock mehr - auch wenn die
    Firmendaten eines tragen (in der Fusszeile bleibt es)."""
    if beleg == "bestellung":
        html = _bestell_html()
    elif beleg == "rechnung":
        html = _rechnungs_html()
    else:
        angebot = {"id": "a-1", "quote_number": "ANG-2026-00077", "customer_id": "k-1",
                   "quote_date": "2026-10-21T00:00:00", "items": []}
        html = _service().generate_sales_quote_html(angebot, KUNDE, language="de",
                                                    business_rules={}, kontext={"bearbeiter": BEARBEITER})
    info = _info(html)
    assert "Fax" not in info and "0451 880523-99" not in info
    assert "Tel.:" in info and "E-Mail:" in info


# ---------------------------------------------------------------------------
# Teil 2: Bestellung und Rechnung
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("sprache,erwartet", [
    ("de", "Bestell-Nr.: BEST-2026-00042 Bestelldatum: 21.10.2026 "
           "Tel.: 0451 880523-0 E-Mail: info@enol.example"),
    ("en", "Order No.: BEST-2026-00042 Order date: 21.10.2026 "
           "Phone: 0451 880523-0 Email: info@enol.example"),
    ("tr", "Sipariş No: BEST-2026-00042 Sipariş tarihi: 21.10.2026 "
           "Tel.: 0451 880523-0 E-posta: info@enol.example"),
])
def test_bestellung_kopfblock_je_sprache(sprache, erwartet):
    """Seit 2026-12-09 (Rueckmeldung des Kunden): kein Bearbeiter, Zentrale
    und allgemeine Adresse der Firma, kein Fax. Vorher standen Name,
    Durchwahl und Adresse des Anlegers da - fuer den Lieferanten oft der
    falsche Name."""
    html = _bestell_html(sprache)
    assert _info(html) == erwartet
    assert '<td class="nr">BEST-2026-00042</td>' in html
    for wort in ("Nur Okuslu", "Bearbeiter", "Handled by", "İlgili:", "880523-14", "nur@enol.example"):
        assert wort not in _info(html), wort


def test_bestellung_kopfblock_wie_im_angebot():
    """Anschrift links (58 %), Kopfblock rechts (42 %) mit Linie, Nummer in
    der Markenfarbe fett, Logo weiter als Running Element."""
    from services.pdf_service import PRIMARY_COLOR
    from services.templates.kopfblock import kopfblock_css
    html = _bestell_html()
    assert kopfblock_css(PRIMARY_COLOR) in html
    assert f".info .nr {{ color: {PRIMARY_COLOR}; font-weight: 700; }}" in html
    assert "width: 58%" in html and "width: 42%" in html
    # Die Linie haengt am Block, nicht an der (hohen) Zelle.
    assert ".infoblock { display: inline-block; border-left: 1px solid" in html
    assert '<td class="info"><div class="infoblock"><table>' in html
    assert "position: running(kopf)" in html
    stellen = [html.index(t) for t in ('<div class="absender">', '<td class="empfaenger">',
                                       '<td class="info">', "<h1>")]
    assert stellen == sorted(stellen)
    assert "AS Plastik Ambalaj" in _text("<body>" + html.split('<td class="empfaenger">')[1]
                                         .split("</td>")[0])


def test_bestellung_gleich_mit_und_ohne_bearbeiter():
    """Der Anleger spielt fuer den Kopfblock der Bestellung keine Rolle mehr."""
    assert _info(_bestell_html(bearbeiter=None)) == _info(_bestell_html()) == (
        "Bestell-Nr.: BEST-2026-00042 Bestelldatum: 21.10.2026 "
        "Tel.: 0451 880523-0 E-Mail: info@enol.example")


def test_bestellung_bestelldatum_vor_dem_anlagedatum():
    html = _bestell_html(order_date=datetime(2026, 10, 19, tzinfo=timezone.utc))
    assert "Bestelldatum: 19.10.2026" in _info(html)


def test_bestellung_drei_kaesten_ohne_dopplung():
    """Kunde/Projekt, Termine, Konditionen - Nummer und Datum nur im
    Kopfblock (Nachtrag des Betreibers 2026-10-25)."""
    html = _bestell_html()
    text = _text(html)
    assert '<table class="kaesten">' in html and "kaesten zwei" not in html
    assert _kaesten(html) == [
        "Unsere Kundennummer : 7051 Projekt-Nr. : PRJ-2026-00017",
        "Liefertermin : 04.12.2026 Versanddatum : 23.11.2026",
        "Lieferart : DAP Lübeck Zahlungsfrist : 30 Tage netto"]
    assert text.count("BEST-2026-00042") == 1
    assert text.count("Bestell-Nr.") == 1 and text.count("21.10.2026") == 1


def test_rechnung_kopfblock():
    html = _rechnungs_html()
    assert _info(html) == ("Bearbeiter: Nur Okuslu Rechnungs-Nr.: AR-2026-00042 "
                           "Rechnungsdatum: 22.10.2026 Tel.: 0451 880523-14 "
                           "E-Mail: nur@enol.example")
    assert '<td class="nr">AR-2026-00042</td>' in html
    stellen = [html.index(t) for t in ('<div class="absender">', '<td class="empfaenger">',
                                       '<td class="info">', "<h1>RECHNUNG</h1>")]
    assert stellen == sorted(stellen)
    assert "Muster Handel GmbH" in _text("<body>" + html.split('<td class="empfaenger">')[1]
                                         .split("</td>")[0])


def test_rechnung_ohne_bearbeiter_die_firmendaten():
    info = _info(_rechnungs_html(bearbeiter=None))
    assert info == ("Bearbeiter: Rechnungs-Nr.: AR-2026-00042 Rechnungsdatum: 22.10.2026 "
                    "Tel.: 0451 880523-0 E-Mail: info@enol.example")


def test_rechnung_kasten_eins_mit_lieferschein_und_referenz():
    """Kasten 1 Lieferschein-Nr. und Referenz, Kasten 2 Bestellt von und am,
    Kasten 3 Kunde (Nachtrag des Betreibers 2026-10-25)."""
    html = _rechnungs_html()
    text = _text(html)
    assert _kaesten(html) == [
        "Lieferschein-Nr. : LS-2026-00007 Referenz : Bestellung 4711",
        "Bestellt von : Frau Muster Bestellt am : 13.10.2026",
        "Kunden-Nr. : 5844 USt-Nr. : DE811203633"]
    assert text.count("AR-2026-00042") == 1
    assert text.count("Rechnungs-Nr.") == 1 and "Rechnungs-Datum" not in text
    assert text.count("22.10.2026") == 1


def test_rechnung_datum_aus_dem_anlagedatum():
    html = _rechnungs_html(invoice_date=None, created_at=datetime(2026, 10, 20, 8))
    assert "Rechnungsdatum: 20.10.2026" in _info(html)


@pytest.mark.parametrize("beleg", ["bestellung", "rechnung"])
def test_kopfblock_escaped(beleg):
    feind = {"first_name": FETT, "last_name": "O", "phone": "<i>14</i>", "email": "a<b>@x.example"}
    html = _bestell_html(bearbeiter=feind) if beleg == "bestellung" else _rechnungs_html(bearbeiter=feind)
    info = html.split('<td class="info">')[1].split("</table></div></td>")[0]
    assert FETT not in html and "<i>14</i>" not in html and "a<b>@" not in html
    if beleg == "rechnung":
        assert FETT_ESC in info and "&lt;i&gt;14&lt;/i&gt;" in info and "a&lt;b&gt;@x.example" in info
    else:
        # Die Bestellung liest den Bearbeiter gar nicht mehr.
        assert "FETT" not in info and "x.example" not in info


def test_angebot_mit_demselben_kopfblock():
    """Das Angebot setzt seinen Kopf seit 2026-10-25 ueber denselben Baustein
    - Aufbau und Werte wie vorher."""
    from services.pdf_service import PRIMARY_COLOR
    from services.templates.kopfblock import kopfblock_css
    angebot = {"id": "a-1", "quote_number": "ANG-2026-00077", "customer_id": "k-1",
               "quote_date": "2026-10-21T00:00:00", "items": []}
    html = _service().generate_sales_quote_html(angebot, KUNDE, language="de",
                                                business_rules={}, kontext={"bearbeiter": BEARBEITER})
    assert kopfblock_css(PRIMARY_COLOR) in html
    assert _info(html) == ("Bearbeiter: Nur Okuslu Angebots-Nr.: ANG-2026-00077 "
                           "Angebotsdatum: 21.10.2026 Tel.: 0451 880523-14 "
                           "E-Mail: nur@enol.example")


# ---------------------------------------------------------------------------
# Teil 3: der Helfer und die Wege
# ---------------------------------------------------------------------------

class _Cursor:
    def __init__(self, dokumente=()):
        self._dokumente = list(dokumente)

    def __aiter__(self):
        self._iter = iter(self._dokumente)
        return self

    async def __anext__(self):
        try:
            return dict(next(self._iter))
        except StopIteration:
            raise StopAsyncIteration

    async def to_list(self, _=None):
        return list(self._dokumente)


class _Nutzer:
    """`db.users` mit Projektion wie MongoDB (nur Einschluss)."""

    def __init__(self, dokumente):
        self.dokumente = dokumente
        self.projektionen = []

    async def find_one(self, filter_, projektion=None):
        self.projektionen.append(projektion)
        (feld, wert), = filter_.items()
        treffer = next((d for d in self.dokumente if d.get(feld) == wert), None)
        if treffer is None:
            return None
        if projektion:
            return {k: v for k, v in treffer.items() if projektion.get(k)}
        return dict(treffer)


class _Leer:
    async def find_one(self, *_a, **_k):
        return None

    def find(self, *_a, **_k):
        return _Cursor()


class _Db:
    def __init__(self, nutzer):
        self.users = _Nutzer(nutzer)

    def __getattr__(self, name):
        return _Leer()


NUTZER = [
    {"id": "u-1", "email": "nur@enol.example", "first_name": "Nur", "last_name": "Okuslu",
     "phone": "0451 880523-14", "job_title": "Einkauf", "hashed_password": "GEHEIM",
     "permissions": {"can_view_sales": True}},
    {"id": "u-weg", "email": "geloescht-u-weg@example.com", "first_name": "Geloeschter",
     "last_name": "Nutzer", "geloescht_am": datetime(2026, 10, 1, tzinfo=timezone.utc)},
]


def _bearbeiter(wert, nutzer=NUTZER):
    from routes.helpers.bearbeiter import bearbeiter_des_belegs
    db = _Db(nutzer)
    return asyncio.run(bearbeiter_des_belegs(db, wert)), db


def test_helfer_ueber_die_id():
    zugang, db = _bearbeiter("u-1")
    assert zugang == {"first_name": "Nur", "last_name": "Okuslu", "email": "nur@enol.example",
                      "phone": "0451 880523-14", "job_title": "Einkauf"}
    # nur die Felder des Kopfs, nie Passwort oder Rechte
    from routes.helpers.bearbeiter import BEARBEITER_FELDER
    assert set(k for k, v in BEARBEITER_FELDER.items() if v) == {
        "first_name", "last_name", "email", "phone", "job_title", "geloescht_am"}
    assert all(p == BEARBEITER_FELDER for p in db.users.projektionen)


def test_helfer_altbestand_mit_der_e_mail_adresse():
    """Altbestand traegt in `created_by` mitunter die Adresse (CLAUDE.md 5.11)."""
    zugang, _ = _bearbeiter("nur@enol.example")
    assert zugang["last_name"] == "Okuslu" and zugang["phone"] == "0451 880523-14"


@pytest.mark.parametrize("wert", ["u-weg", "geloescht-u-weg@example.com"])
def test_helfer_pseudonymisiert_zaehlt_nicht(wert):
    """Ein pseudonymisierter Zugang (CLAUDE.md 5.12a): "Geloeschter Nutzer"
    gehoert auf keinen Beleg, dort stehen die Firmendaten."""
    assert _bearbeiter(wert)[0] is None


@pytest.mark.parametrize("wert", [None, "", "system", "u-unbekannt", 42, {"$ne": None}, ["u-1"]])
def test_helfer_ohne_treffer(wert):
    zugang, db = _bearbeiter(wert)
    assert zugang is None
    if not isinstance(wert, str) or not wert:
        assert db.users.projektionen == []   # kein Operator, keine Liste in die Query


def test_rechnungs_kontext_traegt_den_bearbeiter():
    from routes.invoices import _rechnungs_kontext
    db = _Db(NUTZER)
    kontext = asyncio.run(_rechnungs_kontext(db, _rechnung(created_by="u-1")))
    assert kontext["bearbeiter"]["last_name"] == "Okuslu"
    kontext = asyncio.run(_rechnungs_kontext(_Db(NUTZER), _rechnung(created_by="u-weg")))
    assert kontext["bearbeiter"] is None


def _funktion(datei: str, name: str) -> str:
    quelle = (BACKEND / datei).read_text(encoding="utf-8")
    for knoten in ast.walk(ast.parse(quelle)):
        if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)) and knoten.name == name:
            return ast.get_source_segment(quelle, knoten)
    raise AssertionError(f"{datei}: {name} fehlt")


@pytest.mark.parametrize("datei,funktion,aufruf", [
    # Das Angebot nennt seit 2026-11-26 den Verkaeufer, nicht den Anleger
    # (CLAUDE.md 5.11) - ueber denselben Helfer.
    ("routes/helpers/angebot_pdf.py", "angebot_pdf_kontext",
     'await verkaeufer_des_angebots(db, angebot) or angebot.get("created_by")'),
    ("routes/purchase.py", "bestell_pdf_html", 'bearbeiter_des_belegs(db, order.get("created_by"))'),
    ("routes/invoices.py", "_rechnungs_kontext",
     'bearbeiter_des_belegs(db, invoice.get("created_by"))'),
])
def test_alle_drei_belege_ueber_einen_helfer(datei, funktion, aufruf):
    quelle = _funktion(datei, funktion)
    assert aufruf in quelle
    assert "bearbeiter_des_belegs(" in quelle


def test_kein_zweiter_helfer():
    """Den Zugang des Anlegers laedt nur `helpers/bearbeiter` - das Angebot
    hatte bis 2026-10-25 eine eigene Fassung (`bearbeiter_des_angebots`)."""
    for datei in (BACKEND / "routes").rglob("*.py"):
        if datei.name == "bearbeiter.py":
            continue
        quelle = datei.read_text(encoding="utf-8")
        assert "BEARBEITER_FELDER" not in quelle, datei
        assert "def bearbeiter_des" not in quelle, datei
    assert "db.users" not in (BACKEND / "routes/helpers/angebot_pdf.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("funktion", ["generate_sales_quote_html", "generate_purchase_order_html",
                                      "generate_invoice_html"])
def test_renderer_setzen_den_kopf_ueber_kopfwerte(funktion):
    rumpf = _funktion("services/pdf_service.py", funktion)
    assert 'kopfwerte(' in rumpf
    # keine eigene Rueckfall-Logik mehr neben dem Baustein
    assert 'bearbeiter.get("phone")' not in rumpf


@pytest.mark.parametrize("vorlage,mit", [
    ("sales_quote.py", True), ("purchase_order.py", True), ("invoice.py", True),
    ("credit_note.py", False), ("storno_invoice.py", False), ("order_confirmation.py", False),
    ("delivery_note.py", False), ("dunning.py", False),
])
def test_vorlagen_mit_und_ohne_kopfblock(vorlage, mit):
    """Gutschrift, Storno, AB, Lieferschein und Mahnbrief bleiben, wie sie sind."""
    quelle = (BACKEND / "services/templates" / vorlage).read_text(encoding="utf-8")
    assert ("from .kopfblock import" in quelle) is mit
    if mit:
        assert "anschriften(" in quelle and "kopfblock_css(" in quelle
        assert 'class="info"' not in quelle   # nur der Baustein baut ihn


def test_automatische_rechnung_traegt_wer_abgeholt_setzte():
    """Die Rechnung beim Warenausgang legt an, wer "Abgeholt" setzt - sein
    Zugang steht im Kopfblock (CLAUDE.md 5.6f)."""
    status = _funktion("routes/warehouse.py", "update_outgoing_status")
    assert "_rechnung_zur_fracht(db, freight, current_user)" in status
    zur_fracht = _funktion("routes/warehouse.py", "_rechnung_zur_fracht")
    assert "_auto_create_outgoing_invoice(db, freight, current_user)" in zur_fracht
    anlegen = _funktion("routes/warehouse.py", "_auto_create_outgoing_invoice")
    assert '"created_by": current_user.id' in anlegen


# ---------------------------------------------------------------------------
# Teil 4: durch die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")
PASSWORT = "Kopfblock-Test-2026!"
ZUSATZ = uuid.uuid4().hex[:6]


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_Kopfblock")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def profil(daten):
    """Name und Durchwahl am Testzugang, Telefon, Fax und E-Mail in den
    Firmendaten - danach der alte Stand."""
    import requests
    s = daten.s
    r = requests.post(f"{BASE_URL}/api/auth/login", timeout=30, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    vorher = r.json()["user"]
    firma = daten.lesen("/api/company-settings")
    r = s.patch(f"{BASE_URL}/api/users/me", timeout=30, json={
        "first_name": "Petra", "last_name": "Prüfer", "phone": "0451 99-77",
        "job_title": "Einkauf"})
    assert r.status_code == 200, r.text
    ich = r.json()
    r = s.put(f"{BASE_URL}/api/company-settings", timeout=30, json={
        **firma, "phone": "0451 880523-0", "fax": "0451 880523-99",
        "email": "info@kopfblock.example"})
    assert r.status_code == 200, r.text
    yield ich
    s.patch(f"{BASE_URL}/api/users/me", timeout=30, json={
        "first_name": vorher.get("first_name") or "", "last_name": vorher.get("last_name") or "",
        "phone": vorher.get("phone"), "job_title": vorher.get("job_title")})
    s.put(f"{BASE_URL}/api/company-settings", timeout=30, json=firma)


def _pdf_text(daten, pfad) -> str:
    r = daten.s.get(f"{BASE_URL}{pfad}", timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    PyPDF2 = pytest.importorskip("PyPDF2")
    text = " ".join(seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    return re.sub(r"\s+", "", text)


def _bestellung_bei(daten, lieferant) -> dict:
    position = daten.position(daten.artikel(), purchase_price_per_1000=80.0,
                              supplier_id=lieferant["id"], supplier_name=lieferant["name"])
    angebot = daten.angebot(positionen=[position])
    daten.freigeben(angebot["id"])
    return daten.bestellen(angebot["id"])


def _datum(wert) -> str:
    return datetime.fromisoformat(str(wert)[:10]).strftime("%d.%m.%Y")


@braucht_api
def test_api_bestellung_deutsch(daten, profil):
    bestellung = _bestellung_bei(daten, daten.lieferant(language="de"))
    assert bestellung["created_by"] == profil["id"]
    text = _pdf_text(daten, f"/api/purchase-orders/{bestellung['id']}/pdf")
    nummer = bestellung["order_number"]
    # Seit 2026-12-09: Firmendaten statt Anleger, kein Fax.
    kopf = (f"Bestell-Nr.:{nummer}"
            f"Bestelldatum:{_datum(bestellung.get('order_date') or bestellung['created_at'])}"
            f"Tel.:0451880523-0E-Mail:info@kopfblock.example")
    assert kopf in text, text[:400]
    assert "PetraPrüfer" not in text and "Bearbeiter" not in text and "045199-77" not in text
    assert text.index(kopf) < text.index("BESTELLUNG")
    assert text.count(nummer) == 1
    assert "UnsereKundennummer" in text and "Liefertermin" in text


@braucht_api
def test_api_bestellung_tuerkisch(daten, profil):
    bestellung = _bestellung_bei(daten, daten.lieferant(language="tr"))
    text = _pdf_text(daten, f"/api/purchase-orders/{bestellung['id']}/pdf")
    nummer = bestellung["order_number"]
    for teil in (f"SiparişNo:{nummer}", "Sipariştarihi:", "Tel.:0451880523-0",
                 "E-posta:info@kopfblock.example", "SİPARİŞ"):
        assert teil in text, teil
    assert "Bearbeiter" not in text and text.count(nummer) == 1
    kopf = text.split("SİPARİŞ")[0]
    assert "İlgili:" not in kopf and "PetraPrüfer" not in text and "Faks:" not in kopf


@pytest.fixture(scope="module")
def vorgang(daten, profil):
    """Kette bis zum Lieferschein, eine Rechnung aus der Vorbelegung (Anleger:
    der Testzugang) und die automatische Rechnung - "Abgeholt" setzt ein
    eigener Lager-Mitarbeiter mit Durchwahl."""
    import requests
    s = daten.s
    lieferant = daten.lieferant()
    k = daten.lieferkette(positionen=[daten.position(
        daten.artikel(), quantity=10000, price_per_1000=50.0, purchase_price_per_1000=30.0,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])

    vor_ls = daten.lesen(f"/api/invoices/prefill-from-delivery-note/{k['lieferschein_id']}")
    felder = {f: vor_ls.get(f) for f in (
        "customer_id", "delivery_note_number", "order_confirmation_id", "ordered_by",
        "ordered_date", "customer_vat_id", "internal_reference", "sales_quote_id",
        "quote_number", "order_number", "customer_name", "payment_terms")}
    r = s.post(f"{BASE_URL}/api/invoices", timeout=30, json={
        "invoice_type": "outgoing", **felder, "notes": f"TEST_Kopfblock {ZUSATZ}",
        "items": [{f: v for f, v in i.items() if f != "price_missing"} for i in vor_ls["items"]]})
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    daten.merken(f"/api/invoices/{rechnung['id']}")

    email = f"kopfblock-lager-{ZUSATZ}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", timeout=30, json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": "Lena", "last_name": "Lager",
        "permissions": {"can_view_stock": True, "can_edit_stock": True}})
    assert r.status_code in (200, 201), r.text
    lager_id = r.json()["id"]
    lager = requests.Session()
    r = lager.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PASSWORT},
                   timeout=30)
    assert r.status_code == 200, r.text
    lager.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    r = lager.patch(f"{BASE_URL}/api/users/me", timeout=30, json={"phone": "0451 99-12"})
    assert r.status_code == 200, r.text

    try:
        for status in ("packed", "labeled", "ready"):
            r = s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=30,
                      json={"freight_id": k["fracht"]["id"], "new_status": status})
            assert r.status_code == 200, f"{status}: {r.text}"
        r = lager.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=30,
                      json={"freight_id": k["fracht"]["id"], "new_status": "picked_up"})
        assert r.status_code == 200, r.text
        r = s.get(f"{BASE_URL}/api/invoices", params={"q": k["kunde"]["company"]}, timeout=30)
        auto = next(i for i in r.json() if i.get("freight_id") == k["fracht"]["id"])
        daten.merken(f"/api/invoices/{auto['id']}")
        yield {**k, "rechnung": rechnung, "auto": auto, "lager_id": lager_id,
               "lager_email": email}
    finally:
        # Mitarbeiter werden immer pseudonymisiert (CLAUDE.md 5.12a); ein
        # zweiter Aufruf ist harmlos.
        s.delete(f"{BASE_URL}/api/users/{lager_id}", timeout=30)


@braucht_api
def test_api_rechnung_aus_dem_formular(daten, profil, vorgang):
    rechnung = daten.lesen(f"/api/invoices/{vorgang['rechnung']['id']}")
    assert rechnung["created_by"] == profil["id"]
    text = _pdf_text(daten, f"/api/invoices/{rechnung['id']}/pdf")
    nummer = rechnung["invoice_number"]
    kopf = (f"Bearbeiter:PetraPrüferRechnungs-Nr.:{nummer}"
            f"Rechnungsdatum:{_datum(rechnung['invoice_date'])}"
            f"Tel.:045199-77E-Mail:{profil['email']}")
    assert kopf in text, text[:400]
    assert text.index(kopf) < text.index("RECHNUNG")
    assert text.count(nummer) == 1 and "Rechnungs-Datum" not in text
    assert f"Lieferschein-Nr.:{rechnung['delivery_note_number']}" in text


@braucht_api
def test_api_automatische_rechnung_von_wer_abgeholt_setzte(daten, profil, vorgang):
    auto = daten.lesen(f"/api/invoices/{vorgang['auto']['id']}")
    assert auto["created_by"] == vorgang["lager_id"]
    pfad = f"/api/invoices/{auto['id']}/pdf"
    text = _pdf_text(daten, pfad)
    assert (f"Bearbeiter:LenaLagerRechnungs-Nr.:{auto['invoice_number']}" in text), text[:400]
    assert "Tel.:045199-12" in text and f"E-Mail:{vorgang['lager_email']}" in text
    assert "PetraPrüfer" not in text

    # Pseudonymisiert: der Kopfblock zeigt die Firmendaten, nicht "Geloeschter Nutzer".
    r = daten.s.delete(f"{BASE_URL}/api/users/{vorgang['lager_id']}", timeout=30)
    assert r.status_code == 200, r.text
    text = _pdf_text(daten, pfad)
    assert f"Bearbeiter:Rechnungs-Nr.:{auto['invoice_number']}" in text, text[:400]
    assert "Tel.:0451880523-0E-Mail:info@kopfblock.example" in text.split("RECHNUNG")[0]
    assert "LenaLager" not in text and "Geloeschter" not in text
