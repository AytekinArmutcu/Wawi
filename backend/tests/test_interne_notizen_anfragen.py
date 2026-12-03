"""
Interne Notizen an Verkaufs- und Einkaufsanfrage (seit 2026-11-25, CLAUDE.md §5.1d).

Bis dahin hatten beide Anfragen am Kopf nur ``notes`` - und was dort stand,
ging nach aussen: in die Mail der Einkaufsanfrage an **jeden** angeschriebenen
Lieferanten, ins Angebot und die AB als „Bemerkungen" fuer den Kunden, in
Bestell-PDF und -Mail fuer den Lieferanten. Heute gibt es daneben
``internal_notes``; der Text laeuft bei jeder Umwandlung intern weiter
(`helpers/notizen.interne_notiz`) und steht in keiner Ausgabe nach aussen.

Der interne Text traegt eine auffaellige Marke (:data:`INTERN`), die nirgends
nach aussen auftauchen darf. Jede Pruefung „steht nicht drin" hat eine
Gegenprobe mit der normalen Notiz (:data:`NORMAL`), die dort steht - sonst
waere der Test still gruen, wenn die Ausgabe gar keine Notiz zeigte.

Dazu die beiden Fehler aus derselben Runde:

* ``PUT /purchase-orders/{id}`` verwarf ``internal_notes`` still;
* die KW-Verschiebung im Wareneingang schrieb ihren Vermerk in ``notes`` -
  also auf Bestell-PDF und -Mail.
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

from routes.helpers.notizen import hat_herkunft, interne_notiz, sammelnotiz  # noqa: E402
from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402

api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt - braucht laufendes Backend")

_LAUF = uuid.uuid4().hex[:8]
#: Nur Buchstaben und Ziffern: PyPDF2 bricht sonst an Bindestrichen um.
INTERN = f"INTERN{_LAUF}GEHEIM"
NORMAL = f"NORMAL{_LAUF}SICHTBAR"


# ---------------------------------------------------------------------------
# Der Helfer
# ---------------------------------------------------------------------------

def test_helfer_leer_ergibt_nichts():
    assert interne_notiz(None, "Aus Verkaufsanfrage VA-1") is None
    assert interne_notiz("   ", "Aus Verkaufsanfrage VA-1") is None
    assert interne_notiz("", "Aus Angebot") is None


def test_helfer_leer_mit_vermerk_bleibt_der_vermerk():
    """An der Bestellung aus der Einkaufsanfrage stand schon immer einer."""
    assert interne_notiz(None, "Aus Einkaufsanfrage EA-1", vermerk_ohne_text=True) \
        == "Aus Einkaufsanfrage EA-1"


def test_helfer_einfacher_text_bekommt_die_herkunft():
    assert interne_notiz("Kunde zahlt spaet", "Aus Verkaufsanfrage VA-1") \
        == "Aus Verkaufsanfrage VA-1: Kunde zahlt spaet"
    assert interne_notiz("  zwei\nZeilen ", "Aus Angebot") == "Aus Angebot: zwei\nZeilen"
    assert interne_notiz("Text", "Aus Einkaufsanfrage EA-1", vermerk_ohne_text=True) \
        == "Aus Einkaufsanfrage EA-1: Text"


def test_helfer_packt_nicht_doppelt_ein():
    schon = "Aus Verkaufsanfrage VA-1: Kunde zahlt spaet"
    assert hat_herkunft(schon)
    assert interne_notiz(schon, "Aus Einkaufsanfrage EA-1") == schon
    assert interne_notiz(schon, "Aus Angebot") == schon
    # Wo ohnehin ein Vermerk steht, bleibt er als eigene Zeile davor.
    assert interne_notiz(schon, "Aus Einkaufsanfrage EA-1", vermerk_ohne_text=True) \
        == f"Aus Einkaufsanfrage EA-1\n{schon}"


def test_helfer_haengt_an_ein_vorhandenes_ziel_an():
    assert interne_notiz("neu", "Aus Angebot", ziel="eigener Text") \
        == "eigener Text\nAus Angebot: neu"
    # Dasselbe nicht zweimal, leere Quelle laesst das Ziel stehen.
    assert interne_notiz("neu", "Aus Angebot", ziel="eigener Text\nAus Angebot: neu") \
        == "eigener Text\nAus Angebot: neu"
    assert interne_notiz(None, "Aus Angebot", ziel="eigener Text") == "eigener Text"


def test_sammelnotiz():
    quellen = [{"quote_number": "ANG-1", "internal_notes": "a"},
               {"quote_number": "ANG-2", "internal_notes": None},
               {"quote_number": "ANG-3", "internal_notes": "c"}]
    assert sammelnotiz(quellen, "internal_notes", "quote_number") == "[ANG-1] a\n[ANG-3] c"
    assert sammelnotiz(quellen, "notes", "quote_number") is None


# ---------------------------------------------------------------------------
# Hilfen fuer die API-Tests
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    d = Testdaten(sitzung(), "TEST_IntNotiz")
    yield d
    d.aufraeumen()


def _ok(r):
    assert r.status_code in (200, 201), f"{r.request.method} {r.url}: {r.status_code} {r.text[:300]}"
    return r.json()


def _pdf_text(daten, pfad: str) -> str:
    r = daten.s.get(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF"), pfad
    PyPDF2 = pytest.importorskip("PyPDF2")
    text = " ".join(s.extract_text() or "" for s in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    return re.sub(r"\s+", "", text)


def _vorschau(daten, pfad: str, **rumpf) -> str:
    """Die Mail-Vorschau - verschickt nichts (CLAUDE.md 5.9)."""
    return _ok(daten.s.post(f"{BASE_URL}{pfad}", json={"language": "de", **rumpf},
                            timeout=TIMEOUT))["html"]


def _lieferant_und_position(daten, **felder):
    lieferant = daten.lieferant()
    position = daten.position(daten.artikel(), supplier_id=lieferant["id"],
                              supplier_name=lieferant["name"], **felder)
    return lieferant, position


# ---------------------------------------------------------------------------
# Anlegen, Aendern, Lesen
# ---------------------------------------------------------------------------

@api
def test_verkaufsanfrage_speichert_und_behaelt_die_interne_notiz(daten):
    va = daten.verkaufsanfrage(notes="fuer alle", internal_notes="nur fuer uns")
    assert va["internal_notes"] == "nur fuer uns"
    assert daten.lesen(f"/api/sales-inquiries/{va['id']}")["internal_notes"] == "nur fuer uns"

    # Das Formular schickt den ganzen Rumpf samt Feld.
    rumpf = {"customer_id": va["customer_id"], "items": va["items"], "notes": "fuer alle",
             "internal_notes": "geaendert"}
    assert _ok(daten.s.put(f"{BASE_URL}/api/sales-inquiries/{va['id']}", json=rumpf,
                           timeout=TIMEOUT))["internal_notes"] == "geaendert"

    # Ein Aufrufer ohne das Feld loescht es nicht.
    rumpf.pop("internal_notes")
    rumpf["notes"] = "neu fuer alle"
    antwort = _ok(daten.s.put(f"{BASE_URL}/api/sales-inquiries/{va['id']}", json=rumpf,
                              timeout=TIMEOUT))
    assert antwort["internal_notes"] == "geaendert"
    assert antwort["notes"] == "neu fuer alle"

    # Leeren geht ausdruecklich.
    rumpf["internal_notes"] = None
    assert _ok(daten.s.put(f"{BASE_URL}/api/sales-inquiries/{va['id']}", json=rumpf,
                           timeout=TIMEOUT))["internal_notes"] is None

    liste = _ok(daten.s.get(f"{BASE_URL}/api/sales-inquiries",
                            params={"q": va["inquiry_number"]}, timeout=TIMEOUT))
    assert any(a["id"] == va["id"] for a in liste)


@api
def test_einkaufsanfrage_speichert_und_teilrumpf_behaelt_sie(daten):
    ea = daten.einkaufsanfrage(notes="an Lieferanten", internal_notes="intern EA")
    assert ea["internal_notes"] == "intern EA"
    pfad = f"{BASE_URL}/api/purchase-inquiries/{ea['id']}"

    # Die Detailseite schickt nur items/notes/status, der Ordner-Klick nur folder_id.
    _ok(daten.s.put(pfad, json={"notes": "neu an Lieferanten", "status": "pending"},
                    timeout=TIMEOUT))
    _ok(daten.s.put(pfad, json={"folder_id": None}, timeout=TIMEOUT))
    gelesen = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")
    assert gelesen["internal_notes"] == "intern EA"
    assert gelesen["notes"] == "neu an Lieferanten"

    _ok(daten.s.put(pfad, json={"internal_notes": "geaendert"}, timeout=TIMEOUT))
    assert daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["internal_notes"] == "geaendert"


# ---------------------------------------------------------------------------
# Die ganze Kette
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def kette(daten):
    """Verkaufsanfrage (intern + normal) -> Einkaufsanfrage -> Angebot ->
    Freigabe -> Bestellung -> „Bestellt" -> AB."""
    s = daten.s
    lieferant, position = _lieferant_und_position(daten, quantity=10000)
    va = daten.verkaufsanfrage(positionen=[position], notes=NORMAL, internal_notes=INTERN)

    ea_id = _ok(s.post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-purchase",
                       timeout=TIMEOUT))["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    ea = daten.lesen(f"/api/purchase-inquiries/{ea_id}")
    ea["items"][0].update(purchase_price_per_1000=70.0, delivery_time_min=3, delivery_time_max=4)
    _ok(s.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": ea["items"]},
              timeout=TIMEOUT))

    quote_id = _ok(s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/convert-to-quote",
                          timeout=TIMEOUT))["quote_id"]
    daten.merken(f"/api/sales-quotes/{quote_id}")
    daten.freigeben(quote_id)
    bestellung = daten.bestellen(quote_id)
    _ok(s.put(f"{BASE_URL}/api/purchase-orders/{bestellung['id']}", json={"status": "ordered"},
              timeout=TIMEOUT))
    abs_ = _ok(s.get(f"{BASE_URL}/api/order-confirmations",
                     params={"purchase_order_id": bestellung["id"]}, timeout=TIMEOUT))
    ab = next(a for a in abs_ if a.get("purchase_order_id") == bestellung["id"])
    daten.merken(f"/api/order-confirmations/{ab['id']}")
    return {
        "lieferant": lieferant,
        "va": daten.lesen(f"/api/sales-inquiries/{va['id']}"),
        "ea": daten.lesen(f"/api/purchase-inquiries/{ea_id}"),
        "angebot": daten.lesen(f"/api/sales-quotes/{quote_id}"),
        "bestellung": daten.lesen(f"/api/purchase-orders/{bestellung['id']}"),
        "ab": daten.lesen(f"/api/order-confirmations/{ab['id']}"),
    }


@api
def test_kette_traegt_die_interne_notiz_intern_weiter(kette):
    va_nr = kette["va"]["inquiry_number"]
    erwartet = f"Aus Verkaufsanfrage {va_nr}: {INTERN}"
    assert kette["va"]["internal_notes"] == INTERN
    for name in ("ea", "angebot", "bestellung", "ab"):
        beleg = kette[name]
        intern = beleg.get("internal_notes") or ""
        assert intern == erwartet, f"{name}: {intern!r}"
        assert intern.count(INTERN) == 1, f"{name}: doppelt"
        assert intern.count("Aus ") == 1, f"{name}: doppelt eingepackt: {intern!r}"
        assert INTERN not in (beleg.get("notes") or ""), f"{name}: interne Notiz in notes"


@api
def test_kette_traegt_die_normale_notiz_wie_bisher(kette):
    for name in ("va", "ea", "angebot", "bestellung", "ab"):
        assert kette[name].get("notes") == NORMAL, name


@api
def test_mail_der_einkaufsanfrage_zeigt_nur_die_normale(daten, kette):
    ea = kette["ea"]
    for html in (
        _vorschau(daten, f"/api/purchase-inquiries/{ea['id']}/email-preview",
                  filter_supplier_id=kette["lieferant"]["id"]),
        _ok(daten.s.get(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/email-preview",
                        timeout=TIMEOUT))["html"],
    ):
        assert NORMAL in html, "Gegenprobe: die normale Notiz steht in der Lieferantenmail"
        assert INTERN not in html


@api
def test_angebot_pdf_und_mail_ohne_die_interne(daten, kette):
    qid = kette["angebot"]["id"]
    text = _pdf_text(daten, f"/api/sales-quotes/{qid}/pdf")
    assert NORMAL in text, "Gegenprobe: Bemerkungen auf dem Angebots-PDF"
    assert INTERN not in text
    assert INTERN not in _vorschau(daten, f"/api/sales-quotes/{qid}/email-preview")


@api
def test_ab_pdf_und_mail_ohne_die_interne(daten, kette):
    ab_id = kette["ab"]["id"]
    text = _pdf_text(daten, f"/api/order-confirmations/{ab_id}/pdf")
    assert NORMAL in text, "Gegenprobe: Bemerkungen auf dem AB-PDF"
    assert INTERN not in text
    assert INTERN not in _vorschau(daten, f"/api/order-confirmations/{ab_id}/email-preview")


@api
def test_bestellung_pdf_und_mail_ohne_die_interne(daten, kette):
    oid = kette["bestellung"]["id"]
    text = _pdf_text(daten, f"/api/purchase-orders/{oid}/pdf")
    assert NORMAL in text, "Gegenprobe: Bemerkungen auf dem Bestell-PDF"
    assert INTERN not in text
    html = _vorschau(daten, f"/api/purchase-orders/{oid}/email-preview")
    assert NORMAL in html, "Gegenprobe: Notiz in der Bestell-Mail"
    assert INTERN not in html


@api
def test_auskunft_ohne_die_interne(daten, kette):
    kunde_id = kette["va"]["customer_id"]
    kunde = daten.s.get(f"{BASE_URL}/api/customers/{kunde_id}/export", timeout=TIMEOUT)
    assert kunde.status_code == 200, kunde.text[:300]
    assert NORMAL in kunde.text, "Gegenprobe: die Belege stehen in der Auskunft"
    assert INTERN not in kunde.text
    lieferant = daten.s.get(f"{BASE_URL}/api/suppliers/{kette['lieferant']['id']}/export",
                            timeout=TIMEOUT)
    assert lieferant.status_code == 200, lieferant.text[:300]
    assert kette["bestellung"]["order_number"] in lieferant.text, "Gegenprobe: Bestellung drin"
    assert INTERN not in lieferant.text


# ---------------------------------------------------------------------------
# Einkaufsanfrage -> Angebot / Bestellung direkt
# ---------------------------------------------------------------------------

@api
def test_einkaufsanfrage_zum_angebot_direkt(daten):
    _, position = _lieferant_und_position(daten, quantity=10000, purchase_price_per_1000=70.0,
                                          delivery_time_min=3, delivery_time_max=4)
    ea = daten.einkaufsanfrage(positionen=[position], internal_notes="EA intern")
    qid = _ok(daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/convert-to-quote",
                           timeout=TIMEOUT))["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")
    angebot = daten.lesen(f"/api/sales-quotes/{qid}")
    assert angebot["internal_notes"] == f"Aus Einkaufsanfrage {ea['inquiry_number']}: EA intern"


@api
def test_verkaufsanfrage_zum_angebot_direkt(daten):
    va = daten.verkaufsanfrage(internal_notes="VA intern", notes="VA normal")
    qid = _ok(daten.s.post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-quote",
                           timeout=TIMEOUT))["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")
    angebot = daten.lesen(f"/api/sales-quotes/{qid}")
    assert angebot["internal_notes"] == f"Aus Verkaufsanfrage {va['inquiry_number']}: VA intern"
    assert angebot["notes"] == "VA normal"


def _lager(daten):
    return _ok(daten.s.get(f"{BASE_URL}/api/customers/internal-warehouse", timeout=TIMEOUT))


@api
@pytest.mark.parametrize("intern, erwartet", [
    (None, "{ea}"),
    ("eigener Text", "{ea}: eigener Text"),
    ("Aus Verkaufsanfrage VA-X: frueher", "{ea}\nAus Verkaufsanfrage VA-X: frueher"),
])
def test_einkaufsanfrage_zur_bestellung(daten, intern, erwartet):
    """Der Herkunftsvermerk stand schon immer da; der Text kommt dazu."""
    _, position = _lieferant_und_position(daten, quantity=10000, purchase_price_per_1000=70.0)
    ea = daten.einkaufsanfrage(kunde=_lager(daten), positionen=[position],
                               internal_notes=intern, notes="an Lieferanten")
    antwort = _ok(daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/convert-to-order",
                               timeout=TIMEOUT))
    daten.merken(f"/api/purchase-orders/{antwort['order_id']}")
    bestellung = daten.lesen(f"/api/purchase-orders/{antwort['order_id']}")
    assert bestellung["internal_notes"] == erwartet.format(
        ea=f"Aus Einkaufsanfrage {ea['inquiry_number']}")
    assert bestellung["notes"] == "an Lieferanten"


# ---------------------------------------------------------------------------
# Sammelbelege
# ---------------------------------------------------------------------------

@api
def test_sammelangebot_fuehrt_die_internen_notizen_zusammen(daten):
    kunde = daten.kunde()
    a = daten.angebot(kunde=kunde, notes="A normal", internal_notes="A intern")
    b = daten.angebot(kunde=kunde, notes=None, internal_notes="B intern")
    c = daten.angebot(kunde=kunde, notes="C normal", internal_notes=None)
    antwort = _ok(daten.s.post(f"{BASE_URL}/api/sales-quotes/combine", timeout=TIMEOUT,
                               json={"quote_ids": [a["id"], b["id"], c["id"]]}))
    daten.merken(f"/api/sales-quotes/{antwort['id']}")
    sammel = daten.lesen(f"/api/sales-quotes/{antwort['id']}")
    assert sammel["internal_notes"] == (f"[{a['quote_number']}] A intern\n"
                                        f"[{b['quote_number']}] B intern")
    assert sammel["notes"] == (f"[{a['quote_number']}] A normal\n"
                               f"[{c['quote_number']}] C normal")


@api
def test_sammelbestellung_fuehrt_die_internen_notizen_zusammen(daten):
    lieferant = daten.lieferant()
    bestellungen = []
    for intern in ("eins", None, "drei"):
        position = daten.position(daten.artikel(), purchase_price_per_1000=80.0,
                                  supplier_id=lieferant["id"], supplier_name=lieferant["name"])
        angebot = daten.angebot(positionen=[position], internal_notes=intern)
        daten.freigeben(angebot["id"])
        bestellungen.append(daten.bestellen(angebot["id"]))
    antwort = _ok(daten.s.post(f"{BASE_URL}/api/purchase-orders/combine", timeout=TIMEOUT,
                               json={"order_ids": [b["id"] for b in bestellungen]}))
    daten.merken(f"/api/purchase-orders/{antwort['id']}")
    sammel = daten.lesen(f"/api/purchase-orders/{antwort['id']}")
    eins, _, drei = bestellungen
    assert sammel["internal_notes"] == (f"[{eins['order_number']}] Aus Angebot: eins\n"
                                        f"[{drei['order_number']}] Aus Angebot: drei")


# ---------------------------------------------------------------------------
# Pseudonymisieren
# ---------------------------------------------------------------------------

@api
def test_pseudonymisieren_nimmt_die_interne_notiz_der_anfragen_mit(daten):
    from pymongo import MongoClient

    if not os.environ.get("MONGO_URL"):
        pytest.skip("MONGO_URL fehlt")
    kunde = daten.kunde()
    va = daten.verkaufsanfrage(kunde=kunde, notes=NORMAL, internal_notes=INTERN)
    ea = daten.einkaufsanfrage(kunde=kunde, notes=NORMAL, internal_notes=INTERN)
    r = daten.s.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
    try:
        db = client[os.environ.get("DB_NAME", "business_central")]
        for sammlung, beleg in (("sales_inquiries", va), ("purchase_inquiries", ea)):
            nachher = db[sammlung].find_one({"id": beleg["id"]})
            assert nachher is not None, f"{sammlung}: der Beleg bleibt stehen"
            assert "internal_notes" not in nachher, sammlung
            assert nachher.get("notes") == NORMAL, f"{sammlung}: der Belegtext bleibt"
    finally:
        client.close()


# ---------------------------------------------------------------------------
# Bestellung: interne Notizen speichern, KW-Vermerk intern
# ---------------------------------------------------------------------------

@api
def test_bestellung_speichert_interne_notizen(daten):
    position = _lieferant_und_position(daten, purchase_price_per_1000=80.0)[1]
    angebot = daten.angebot(positionen=[position])
    daten.freigeben(angebot["id"])
    bestellung = daten.bestellen(angebot["id"])
    pfad = f"{BASE_URL}/api/purchase-orders/{bestellung['id']}"

    # So speichert die Detailseite (`saveOrder`).
    _ok(daten.s.put(pfad, timeout=TIMEOUT, json={
        "status": bestellung["status"], "notes": NORMAL, "internal_notes": INTERN,
        "items": bestellung["items"], "payment_terms": bestellung.get("payment_terms")}))
    gelesen = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
    assert gelesen["internal_notes"] == INTERN
    assert gelesen["notes"] == NORMAL

    # Ein Speichern ohne das Feld laesst es stehen, leeren geht.
    _ok(daten.s.put(pfad, json={"notes": NORMAL}, timeout=TIMEOUT))
    assert daten.lesen(f"/api/purchase-orders/{bestellung['id']}")["internal_notes"] == INTERN

    text = _pdf_text(daten, f"/api/purchase-orders/{bestellung['id']}/pdf")
    assert NORMAL in text and INTERN not in text
    html = _vorschau(daten, f"/api/purchase-orders/{bestellung['id']}/email-preview")
    assert NORMAL in html and INTERN not in html

    _ok(daten.s.put(pfad, json={"internal_notes": ""}, timeout=TIMEOUT))
    assert not daten.lesen(f"/api/purchase-orders/{bestellung['id']}")["internal_notes"]


@api
def test_kw_verschiebung_schreibt_in_die_internen_notizen(daten):
    position = _lieferant_und_position(daten, purchase_price_per_1000=80.0)[1]
    vorgang = daten.bestellt(positionen=[position])
    bestellung = vorgang["bestellung"]
    oid = bestellung["id"]
    _ok(daten.s.put(f"{BASE_URL}/api/purchase-orders/{oid}", timeout=TIMEOUT,
                    json={"notes": NORMAL, "internal_notes": "schon da"}))

    grund = f"Lieferant{_LAUF}Verzug"
    antwort = _ok(daten.s.put(f"{BASE_URL}/api/warehouse/incoming/shift-item", timeout=TIMEOUT,
                              json={"order_id": oid, "new_week": 50, "new_year": 2030,
                                    "reason": grund}))
    assert "Verschoben von KW" in antwort["message"]

    nachher = daten.lesen(f"/api/purchase-orders/{oid}")
    assert nachher["notes"] == NORMAL, "die gedruckte Notiz bleibt unberuehrt"
    zeilen = nachher["internal_notes"].split("\n")
    assert zeilen[0] == "schon da", "angehaengt, nicht ueberschrieben"
    assert re.fullmatch(r"\[\d{2}\.\d{2}\.\d{4}\] Verschoben von KW \S+ nach KW 50/2030 - " + grund,
                        zeilen[1]), zeilen

    text = _pdf_text(daten, f"/api/purchase-orders/{oid}/pdf")
    assert NORMAL in text, "Gegenprobe: Bemerkungen auf dem Bestell-PDF"
    assert "Verschoben" not in text and grund not in text
    html = _vorschau(daten, f"/api/purchase-orders/{oid}/email-preview")
    assert NORMAL in html and grund not in html

    # Intern weiter zu finden: Produktionsplan liefert die internen Notizen,
    # die Suche findet den Vermerk.
    plan = _ok(daten.s.get(f"{BASE_URL}/api/production-plan", timeout=TIMEOUT,
                           params={"week": 50, "year": 2030}))
    eintrag = next(e for e in plan if e["purchase_order_id"] == oid)
    assert grund in (eintrag.get("internal_notes") or "")
    treffer = _ok(daten.s.get(f"{BASE_URL}/api/production-plan/search", timeout=TIMEOUT,
                              params={"q": grund}))
    assert any(e["purchase_order_id"] == oid for e in treffer)
