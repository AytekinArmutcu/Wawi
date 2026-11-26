"""
Kundenreferenz an Verkaufsanfrage und Angebot (seit 2026-11-26, CLAUDE.md §5.13).

Die Bestell- oder Vorgangsnummer des Kunden stand bis dahin nur am
Laufzettel - und der entsteht erst nach der Freigabe. Das Angebots-PDF zeigte
bei „Ihre Anfrage" deshalb fast immer „–". Heute:

* ``customer_reference`` an Verkaufsanfrage und Angebot (gekuerzt, hoechstens
  200 Zeichen, leer = ``None``); ein Teilrumpf ohne das Feld loescht es nicht;
* sie laeuft VA -> Angebot und VA -> EA -> Angebot mit, aber nie in Mail oder
  PDF an den Lieferanten;
* Duplizieren und „Als Kopie neu bestellen" nehmen sie nicht mit (neuer
  Vorgang), das Sammelangebot fuehrt die Referenzen der Quellen zusammen;
* das PDF nimmt die des Angebots, sonst die des Laufzettels; der Laufzettel
  bekommt sie als Vorbelegung, die AB faellt auf sie zurueck;
* die Schnellanlage eines Interessenten nimmt optional die Rechnungsanschrift.

Die Referenz traegt eine Marke aus Buchstaben und Ziffern - PyPDF2 bricht an
Bindestrichen um.
"""
import io
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from models.sales import KUNDENREFERENZ_MAX, SalesInquiryCreate, kundenreferenz  # noqa: E402
from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402

api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt - braucht laufendes Backend")

_LAUF = uuid.uuid4().hex[:8].upper()


def _ref(name: str) -> str:
    return f"REF{name}{_LAUF}"


# ---------------------------------------------------------------------------
# Das Feld
# ---------------------------------------------------------------------------

def test_feld_wird_gekuerzt_und_leer_ist_none():
    assert kundenreferenz("  PO 4711 ") == "PO 4711"
    assert kundenreferenz("   ") is None
    assert kundenreferenz("") is None
    assert kundenreferenz(None) is None
    assert SalesInquiryCreate(customer_id="k", items=[], customer_reference=" X ").customer_reference == "X"


def test_feld_ist_begrenzt():
    assert kundenreferenz("x" * KUNDENREFERENZ_MAX) == "x" * KUNDENREFERENZ_MAX
    with pytest.raises(ValueError):
        kundenreferenz("x" * (KUNDENREFERENZ_MAX + 1))


# ---------------------------------------------------------------------------
# Hilfen fuer die API-Tests
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    d = Testdaten(sitzung(), "TEST_Kundenref")
    yield d
    d.aufraeumen()


def _ok(r):
    assert r.status_code in (200, 201), f"{r.request.method} {r.url}: {r.status_code} {r.text[:300]}"
    return r.json()


def _pdf_text(daten, pfad: str, **params) -> str:
    r = daten.s.get(f"{BASE_URL}{pfad}", params=params, timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF"), pfad
    PyPDF2 = pytest.importorskip("PyPDF2")
    text = " ".join(s.extract_text() or "" for s in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    return re.sub(r"\s+", "", text)


def _vorschau(daten, pfad: str, **rumpf) -> str:
    """Die Mail-Vorschau - verschickt nichts (CLAUDE.md 5.9)."""
    return _ok(daten.s.post(f"{BASE_URL}{pfad}", json={"language": "de", **rumpf},
                            timeout=TIMEOUT))["html"]


def _put(daten, pfad: str, rumpf: dict):
    return daten.s.put(f"{BASE_URL}{pfad}", json=rumpf, timeout=TIMEOUT)


def _lieferant_und_position(daten, **felder):
    lieferant = daten.lieferant()
    position = daten.position(daten.artikel(), supplier_id=lieferant["id"],
                              supplier_name=lieferant["name"], **felder)
    return lieferant, position


ANFRAGE = {"de": "IhreAnfrage:", "en": "Yourenquiry:", "tr": "Talebiniz:"}


# ---------------------------------------------------------------------------
# Speichern, Lesen, Teilrumpf
# ---------------------------------------------------------------------------

@api
def test_verkaufsanfrage_speichert_liest_und_teilrumpf_behaelt(daten):
    va = daten.verkaufsanfrage(customer_reference="  PO 4711  ")
    assert va["customer_reference"] == "PO 4711"
    pfad = f"/api/sales-inquiries/{va['id']}"
    assert daten.lesen(pfad)["customer_reference"] == "PO 4711"

    rumpf = {"customer_id": va["customer_id"], "items": va["items"], "notes": "neu"}
    assert _ok(_put(daten, pfad, rumpf))["customer_reference"] == "PO 4711"   # ohne Feld: bleibt

    rumpf["customer_reference"] = "PO 4712"
    assert _ok(_put(daten, pfad, rumpf))["customer_reference"] == "PO 4712"
    rumpf["customer_reference"] = "   "
    assert _ok(_put(daten, pfad, rumpf))["customer_reference"] is None        # leer = entfernen

    zu_lang = daten.s.post(f"{BASE_URL}/api/sales-inquiries", timeout=TIMEOUT, json={
        "customer_id": va["customer_id"], "items": va["items"],
        "customer_reference": "x" * (KUNDENREFERENZ_MAX + 1)})
    assert zu_lang.status_code == 422, zu_lang.text


@api
def test_angebot_speichert_liest_und_teilrumpf_behaelt(daten):
    angebot = daten.angebot(customer_reference=" ANG 1 ")
    pfad = f"/api/sales-quotes/{angebot['id']}"
    assert daten.lesen(pfad)["customer_reference"] == "ANG 1"
    _ok(_put(daten, pfad, {"notes": "nur Notiz"}))
    assert daten.lesen(pfad)["customer_reference"] == "ANG 1"
    _ok(_put(daten, pfad, {"customer_reference": "ANG 2"}))
    assert daten.lesen(pfad)["customer_reference"] == "ANG 2"
    _ok(_put(daten, pfad, {"customer_reference": ""}))
    assert daten.lesen(pfad)["customer_reference"] is None
    assert _put(daten, pfad, {"customer_reference": "x" * (KUNDENREFERENZ_MAX + 1)}).status_code == 422


@api
def test_suche_findet_die_referenz(daten):
    ref = _ref("SUCHE")
    va = daten.verkaufsanfrage(customer_reference=ref)
    angebot = daten.angebot(customer_reference=ref)
    vas = _ok(daten.s.get(f"{BASE_URL}/api/sales-inquiries", params={"q": ref}, timeout=TIMEOUT))
    angebote = _ok(daten.s.get(f"{BASE_URL}/api/sales-quotes", params={"q": ref}, timeout=TIMEOUT))
    assert [a["id"] for a in vas] == [va["id"]]
    assert [a["id"] for a in angebote] == [angebot["id"]]


# ---------------------------------------------------------------------------
# Umwandlungen bis ins PDF
# ---------------------------------------------------------------------------

@api
@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
def test_verkaufsanfrage_zum_angebot_bis_ins_pdf(daten, sprache):
    ref = _ref(f"VA{sprache.upper()}")
    va = daten.verkaufsanfrage(customer_reference=ref)
    qid = _ok(daten.s.post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-quote",
                           timeout=TIMEOUT))["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")
    assert daten.lesen(f"/api/sales-quotes/{qid}")["customer_reference"] == ref
    text = _pdf_text(daten, f"/api/sales-quotes/{qid}/pdf", language=sprache)
    assert f"{ANFRAGE[sprache]}{ref}" in text, text[:600]


@pytest.fixture(scope="module")
def ea_kette(daten):
    """VA (mit Referenz und Notiz) -> EA -> Angebot -> Freigabe -> Bestellung."""
    s = daten.s
    lieferant, position = _lieferant_und_position(daten, quantity=10000)
    ref = _ref("EAKETTE")
    va = daten.verkaufsanfrage(positionen=[position], customer_reference=ref, notes="NOTIZFUERALLE")
    ea_id = _ok(s.post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-purchase",
                       timeout=TIMEOUT))["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    ea = daten.lesen(f"/api/purchase-inquiries/{ea_id}")
    ea["items"][0].update(purchase_price_per_1000=70.0, delivery_time_min=3, delivery_time_max=4)
    _ok(s.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": ea["items"]},
              timeout=TIMEOUT))
    qid = _ok(s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/convert-to-quote",
                     timeout=TIMEOUT))["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")
    daten.freigeben(qid)
    bestellung = daten.bestellen(qid)
    return {"ref": ref, "lieferant": lieferant, "ea_id": ea_id, "quote_id": qid,
            "bestellung": bestellung}


@api
def test_ueber_die_einkaufsanfrage_ins_angebot(daten, ea_kette):
    angebot = daten.lesen(f"/api/sales-quotes/{ea_kette['quote_id']}")
    assert angebot["customer_reference"] == ea_kette["ref"]
    text = _pdf_text(daten, f"/api/sales-quotes/{ea_kette['quote_id']}/pdf", language="de")
    assert f"IhreAnfrage:{ea_kette['ref']}" in text


@api
def test_nie_an_den_lieferanten(daten, ea_kette):
    ref = ea_kette["ref"]
    ea_id, oid = ea_kette["ea_id"], ea_kette["bestellung"]["id"]
    ea_mail = _vorschau(daten, f"/api/purchase-inquiries/{ea_id}/email-preview",
                        filter_supplier_id=ea_kette["lieferant"]["id"])
    assert "NOTIZFUERALLE" in ea_mail, "Gegenprobe: die Notiz steht in der Lieferantenmail"
    assert ref not in ea_mail
    best_pdf = _pdf_text(daten, f"/api/purchase-orders/{oid}/pdf")
    assert ea_kette["bestellung"]["order_number"].replace("-", "") in best_pdf.replace("-", "")
    assert ref not in best_pdf
    assert ref not in _vorschau(daten, f"/api/purchase-orders/{oid}/email-preview")


# ---------------------------------------------------------------------------
# Angebot vor Laufzettel, Vorbelegung, AB
# ---------------------------------------------------------------------------

@api
def test_angebot_vor_laufzettel_und_vorbelegung(daten):
    # Ohne Referenz am Angebot gilt die des Laufzettels.
    ohne = daten.angebot()
    lz_ref = _ref("LAUFZETTEL")
    daten._anlegen("/api/running-sheets", {"quote_id": ohne["id"], "customer_name": "X",
                                           "customer_reference": lz_ref})
    assert f"IhreAnfrage:{lz_ref}" in _pdf_text(daten, f"/api/sales-quotes/{ohne['id']}/pdf")

    # Mit Referenz am Angebot gilt die des Angebots.
    ang_ref = _ref("ANGEBOT")
    _ok(_put(daten, f"/api/sales-quotes/{ohne['id']}", {"customer_reference": ang_ref}))
    text = _pdf_text(daten, f"/api/sales-quotes/{ohne['id']}/pdf")
    assert f"IhreAnfrage:{ang_ref}" in text and lz_ref not in text

    # Ein neuer Laufzettel ohne Referenz bekommt die des Angebots ...
    mit = daten.angebot(customer_reference=ang_ref)
    lz = daten._anlegen("/api/running-sheets", {"quote_id": mit["id"], "customer_name": "X"})
    assert lz["customer_reference"] == ang_ref
    # ... einer mit eigener behaelt sie.
    eigen = daten.angebot(customer_reference=ang_ref)
    lz = daten._anlegen("/api/running-sheets", {"quote_id": eigen["id"], "customer_name": "X",
                                                "customer_reference": lz_ref})
    assert lz["customer_reference"] == lz_ref


@api
def test_ab_faellt_auf_das_angebot_zurueck(daten):
    ref = _ref("ABANGEBOT")
    angebot = daten.angebot(customer_reference=ref)
    ab = daten.auftragsbestaetigung(angebot["id"])
    assert f"Referenz:{ref}" in _pdf_text(daten, f"/api/order-confirmations/{ab['id']}/pdf")


@api
def test_ab_nimmt_den_laufzettel_vor_dem_angebot(daten):
    ref, lz_ref = _ref("ABANG"), _ref("ABLZ")
    angebot = daten.angebot(customer_reference=ref)
    daten._anlegen("/api/running-sheets", {"quote_id": angebot["id"], "customer_name": "X",
                                           "customer_reference": lz_ref})
    ab = daten.auftragsbestaetigung(angebot["id"])
    text = _pdf_text(daten, f"/api/order-confirmations/{ab['id']}/pdf")
    assert f"Referenz:{lz_ref}" in text and ref not in text


# ---------------------------------------------------------------------------
# Kopie und Sammelangebot
# ---------------------------------------------------------------------------

@api
def test_kopie_fuer_neue_bestellung_nimmt_sie_nicht_mit(daten):
    angebot = daten.angebot(customer_reference=_ref("KOPIE"))
    daten.freigeben(angebot["id"])
    daten.bestellen(angebot["id"])
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/copy-for-new-order",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    daten.merken(f"/api/sales-quotes/{r.json()['id']}")
    assert daten.lesen(f"/api/sales-quotes/{r.json()['id']}").get("customer_reference") is None


@api
def test_sammelangebot_fuehrt_die_referenzen_zusammen(daten):
    kunde = daten.kunde()
    a = daten.angebot(kunde=kunde, customer_reference="PO A")
    b = daten.angebot(kunde=kunde, customer_reference="PO B")
    c = daten.angebot(kunde=kunde, customer_reference="PO A")
    d = daten.angebot(kunde=kunde)
    sammel = _ok(daten.s.post(f"{BASE_URL}/api/sales-quotes/combine", timeout=TIMEOUT,
                              json={"quote_ids": [a["id"], b["id"], c["id"], d["id"]]}))
    sid = sammel.get("id") or sammel.get("quote_id")
    daten.merken(f"/api/sales-quotes/{sid}")
    assert daten.lesen(f"/api/sales-quotes/{sid}")["customer_reference"] == "PO A / PO B"

    e = daten.angebot(kunde=kunde)
    f = daten.angebot(kunde=kunde)
    sammel = _ok(daten.s.post(f"{BASE_URL}/api/sales-quotes/combine", timeout=TIMEOUT,
                              json={"quote_ids": [e["id"], f["id"]]}))
    sid = sammel.get("id") or sammel.get("quote_id")
    daten.merken(f"/api/sales-quotes/{sid}")
    assert daten.lesen(f"/api/sales-quotes/{sid}").get("customer_reference") is None


# ---------------------------------------------------------------------------
# Auskunft und Loeschen
# ---------------------------------------------------------------------------

@api
def test_auskunft_nennt_die_referenz(daten):
    ref = _ref("AUSKUNFT")
    kunde = daten.kunde()
    daten.angebot(kunde=kunde, customer_reference=ref)
    r = daten.s.get(f"{BASE_URL}/api/customers/{kunde['id']}/export", timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    assert ref in r.text


@api
def test_pseudonymisieren_laesst_die_referenz_am_beleg(daten):
    """Sie steht auf dem gedruckten Angebot - wie ``notes`` (CLAUDE.md §5.12a)."""
    from pymongo import MongoClient

    if not os.environ.get("MONGO_URL"):
        pytest.skip("MONGO_URL fehlt")
    ref = _ref("LOESCHEN")
    kunde = daten.kunde()
    va = daten.verkaufsanfrage(kunde=kunde, customer_reference=ref)
    angebot = daten.angebot(kunde=kunde, customer_reference=ref)
    r = daten.s.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
    try:
        db = client[os.environ.get("DB_NAME", "business_central")]
        assert db.sales_inquiries.find_one({"id": va["id"]})["customer_reference"] == ref
        assert db.sales_quotes.find_one({"id": angebot["id"]})["customer_reference"] == ref
    finally:
        client.close()


# ---------------------------------------------------------------------------
# Schnellanlage eines Interessenten
# ---------------------------------------------------------------------------

def _schnell(daten, **rumpf):
    return daten.s.post(f"{BASE_URL}/api/customers/quick-create", json=rumpf, timeout=TIMEOUT)


@api
def test_schnellanlage_mit_anschrift_bis_ins_angebot(daten):
    strasse = f"Teststrasse{_LAUF}"
    r = _schnell(daten, company=f"TEST_Kundenref Firma {_LAUF}", billing_address={
        "street": f" {strasse} 7 ", "postal_code": "12345", "city": "Musterstadt", "country": "Österreich"})
    kunde = _ok(r)
    daten.merken(f"/api/customers/{kunde['id']}")
    assert kunde["customer_type"] == "interessent" and kunde["customer_number"].startswith("INT")
    adresse = daten.lesen(f"/api/customers/{kunde['id']}")["billing_address"]
    assert (adresse["street"], adresse["postal_code"], adresse["city"], adresse["country"]) \
        == (f"{strasse} 7", "12345", "Musterstadt", "Österreich")
    assert adresse["address_type"] == "billing" and adresse["id"]

    angebot = daten.angebot(kunde=kunde)
    text = _pdf_text(daten, f"/api/sales-quotes/{angebot['id']}/pdf")
    assert strasse in text and "12345Musterstadt" in text


@api
@pytest.mark.parametrize("anschrift", [
    {"street": "", "postal_code": "12345", "city": "Ort"},
    {"street": "Weg 1", "postal_code": "12345"},
    {"street": None, "postal_code": "12345", "city": "Ort"},
    {"street": "Weg 1", "postal_code": "   ", "city": "Ort"},
])
def test_schnellanlage_mit_unvollstaendiger_anschrift_ist_422(daten, anschrift):
    r = _schnell(daten, company=f"TEST_Kundenref Falsch {uuid.uuid4().hex[:6]}",
                 billing_address=anschrift)
    assert r.status_code == 422, r.text
    if r.status_code in (200, 201):
        daten.merken(f"/api/customers/{r.json()['id']}")


@api
def test_schnellanlage_ohne_anschrift_wie_bisher(daten):
    kunde = _ok(_schnell(daten, company=f"TEST_Kundenref Ohne {_LAUF}"))
    daten.merken(f"/api/customers/{kunde['id']}")
    assert kunde["billing_address"] is None
    assert kunde["customer_type"] == "interessent"
    assert _schnell(daten, company="   ").status_code == 400


# ---------------------------------------------------------------------------
# Rechnung und Lieferschein: Laufzettel, sonst Angebot (seit 2026-11-26)
# ---------------------------------------------------------------------------

FAELLE = {
    "laufzettel": (_ref("RGANG"), _ref("RGLZ"), _ref("RGLZ")),   # Laufzettel gewinnt
    "angebot": (_ref("RGNURANG"), None, _ref("RGNURANG")),       # ohne Laufzettel: Angebot
    "keine": (None, None, ""),                                     # ohne beides: leer
}


@pytest.fixture(scope="module", params=list(FAELLE))
def kette(request, daten):
    angebot_ref, lz_ref, erwartet = FAELLE[request.param]
    _, position = _lieferant_und_position(daten, purchase_price_per_1000=80.0)
    angebot = daten.angebot(positionen=[position],
                            **({"customer_reference": angebot_ref} if angebot_ref else {}))
    laufzettel = {"customer_reference": lz_ref} if lz_ref else None
    k = daten.lieferkette(angebot=daten.lesen(f"/api/sales-quotes/{angebot['id']}"),
                          laufzettel=laufzettel)
    k["erwartet"] = erwartet
    return k


@api
@pytest.mark.parametrize("art", ["delivery-note", "order-confirmation"])
def test_rechnungs_vorbelegung(daten, kette, art):
    beleg_id = kette["lieferschein_id"] if art == "delivery-note" else kette["ab"]["id"]
    data = daten.lesen(f"/api/invoices/prefill-from-{art}/{beleg_id}")
    assert data["internal_reference"] == kette["erwartet"]


@api
def test_lieferschein(daten, kette):
    text = _pdf_text(daten, f"/api/delivery-notes/{kette['lieferschein_id']}/pdf")
    if kette["erwartet"]:
        assert f"Referenz:{kette['erwartet']}" in text, text[:600]
    else:
        assert "RGANG" not in text and "RGLZ" not in text and "RGNURANG" not in text


@api
def test_automatische_rechnung(daten, kette):
    fracht_id = kette["fracht"]["id"]
    for status in ("packed", "labeled", "ready", "picked_up"):
        r = daten.s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=TIMEOUT,
                        json={"freight_id": fracht_id, "new_status": status})
        assert r.status_code == 200, f"{status}: {r.text}"
    r = daten.s.get(f"{BASE_URL}/api/invoices", params={"q": kette["kunde"]["company"]},
                    timeout=TIMEOUT)
    rechnung = next(i for i in r.json() if i.get("freight_id") == fracht_id)
    daten.merken(f"/api/invoices/{rechnung['id']}")
    assert (rechnung.get("internal_reference") or "") == kette["erwartet"]


# ---------------------------------------------------------------------------
# Schnellanlage mit Ansprechpartner (seit 2026-11-26)
# ---------------------------------------------------------------------------

@api
def test_schnellanlage_mit_ansprechpartner_zhd_auf_dem_angebot(daten):
    kunde = _ok(_schnell(daten, company=f"TEST_Kundenref Kontakt {_LAUF}", contact={
        "first_name": " Petra ", "last_name": f"Probe{_LAUF}", "function": "buyer",
        "email": "petra@kontakt-test.example.com", "phone": "0221 123"}))
    daten.merken(f"/api/customers/{kunde['id']}")
    gelesen = daten.lesen(f"/api/customers/{kunde['id']}")
    assert (gelesen["first_name"], gelesen["last_name"]) == ("Petra", f"Probe{_LAUF}")
    [kontakt] = gelesen["contacts"]
    assert (kontakt["first_name"], kontakt["function"], kontakt["email"], kontakt["phone"],
            kontakt["is_primary"]) == ("Petra", "buyer", "petra@kontakt-test.example.com",
                                       "0221 123", True)
    angebot = daten.angebot(kunde=gelesen)
    text = _pdf_text(daten, f"/api/sales-quotes/{angebot['id']}/pdf")
    assert f"z.Hd.PetraProbe{_LAUF}" in text, text[:500]


@api
def test_schnellanlage_nur_ein_name_reicht(daten):
    kunde = _ok(_schnell(daten, company=f"TEST_Kundenref Nachname {uuid.uuid4().hex[:6]}",
                         contact={"first_name": "", "last_name": "Nurnach", "function": "other"}))
    daten.merken(f"/api/customers/{kunde['id']}")
    assert [k["last_name"] for k in kunde["contacts"]] == ["Nurnach"]


@api
@pytest.mark.parametrize("kontakt", [
    {"first_name": "", "last_name": "  ", "function": "buyer"},           # kein Name
    {"first_name": "A", "last_name": "B", "function": "chef"},             # Funktion unbekannt
    {"first_name": "A", "last_name": "B"},                                  # Funktion fehlt
    {"first_name": "A", "last_name": "B", "function": "buyer", "email": "keine-adresse"},
])
def test_schnellanlage_ansprechpartner_unsinn_ist_422(daten, kontakt):
    r = _schnell(daten, company=f"TEST_Kundenref Unsinn {uuid.uuid4().hex[:6]}", contact=kontakt)
    if r.status_code in (200, 201):
        daten.merken(f"/api/customers/{r.json()['id']}")
    assert r.status_code == 422, r.text
