"""
Boxen je Lieferung im Produktionsplan, auf der Pickliste und im Pickliste-PDF
(2026-10-21, CLAUDE.md 5.5 „Boxen je Lieferung“, 7 „Pickliste-PDF“).

Eine Lieferung (`POST /production-plan/{id}/items/{i}/deliveries`) nimmt
``boxes: [{count, per_box}]``; mit Box-Zeilen ist die Menge ihre Summe. Die
Pickliste (`GET /packing-items`) und das PDF leiten die Boxen beim Lesen aus
der Bestellposition ab, nur fuer die urspruengliche Picklisten-Position.

Teil 1 ohne API: Pruefung und Schreibweise (`utils/boxen`), die Zuordnung
(`logistics_service.boxen_der_positionen` gegen eine Attrappe der Datenbank),
die Vorlage. Teil 2 gegen die laufende API (CLAUDE.md 8), Daten ueber
`_testdaten`.
"""
import asyncio
import io
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from utils.boxen import (  # noqa: E402
    MAX_ZEILEN, BoxenFehler, box_zeile_text, boxen_anzahl, boxen_anzahl_text,
    boxen_der_lieferungen, boxen_pruefen, boxen_summe, boxen_text,
)

ZWEI_ZEILEN = [{"count": 10, "per_box": 1000}, {"count": 1, "per_box": 300}]


# ---------------------------------------------------------------------------
# Teil 1a: Pruefung und Schreibweise
# ---------------------------------------------------------------------------

def test_zwei_zeilen_ergeben_10300_stueck_in_11_boxen():
    zeilen = boxen_pruefen(ZWEI_ZEILEN)
    assert zeilen == ZWEI_ZEILEN
    assert boxen_summe(zeilen) == 10300
    assert boxen_anzahl(zeilen) == 11
    assert boxen_text(zeilen) == "10 × 1.000, 1 × 300"
    assert boxen_anzahl_text(11) == "11 Boxen"
    assert boxen_anzahl_text(1) == "1 Box"
    assert boxen_anzahl_text(0) == ""


@pytest.mark.parametrize("leer", [None, []])
def test_keine_boxen(leer):
    assert boxen_pruefen(leer) == []
    assert boxen_summe(leer) == 0 and boxen_text(leer) == ""


def test_ziffern_als_text_gelten_und_fremde_schluessel_fallen_weg():
    assert boxen_pruefen([{"count": "2", "per_box": " 500 ", "_uid": "x"}]) == [
        {"count": 2, "per_box": 500}]
    assert boxen_pruefen([{"count": 3.0, "per_box": 100}]) == [{"count": 3, "per_box": 100}]


@pytest.mark.parametrize("zeile,feld", [
    ({"count": 0, "per_box": 1000}, "count"),
    ({"count": -1, "per_box": 1000}, "count"),
    ({"count": 1.5, "per_box": 1000}, "count"),
    ({"count": True, "per_box": 1000}, "count"),
    ({"count": "zehn", "per_box": 1000}, "count"),
    ({"count": "", "per_box": 1000}, "count"),
    ({"per_box": 1000}, "count"),
    ({"count": 1, "per_box": None}, "per_box"),
    ({"count": 1, "per_box": 1_000_001}, "per_box"),
])
def test_ungueltige_zeile_nennt_ihren_pfad(zeile, feld):
    with pytest.raises(BoxenFehler) as fehler:
        boxen_pruefen([{"count": 1, "per_box": 1}, zeile])
    assert fehler.value.loc == ("boxes", 1, feld)


@pytest.mark.parametrize("wert,loc", [
    ("10x1000", ("boxes",)),
    ({"count": 1, "per_box": 1}, ("boxes",)),
    ([{"count": 1, "per_box": 1}] * (MAX_ZEILEN + 1), ("boxes",)),
    (["10 × 1000"], ("boxes", 0)),
])
def test_ungueltige_liste(wert, loc):
    with pytest.raises(BoxenFehler) as fehler:
        boxen_pruefen(wert)
    assert fehler.value.loc == loc


def test_hoechstens_zwanzig_zeilen_gehen():
    assert len(boxen_pruefen([{"count": 1, "per_box": 1}] * MAX_ZEILEN)) == MAX_ZEILEN


def test_alle_lieferungen_zusammen_gleiche_groessen_addiert():
    lieferungen = [
        {"quantity": 5300, "boxes": [{"count": 5, "per_box": 1000}, {"count": 1, "per_box": 300}]},
        {"quantity": 500},  # ohne Boxen
        {"quantity": 5000, "boxes": [{"count": 5, "per_box": 1000}]},
        {"quantity": 1, "boxes": [{"count": "x", "per_box": 1}, "kaputt"]},  # unlesbar
        "keine Lieferung",
    ]
    assert boxen_der_lieferungen(lieferungen) == ZWEI_ZEILEN
    assert boxen_der_lieferungen(None) == []
    assert box_zeile_text({"count": 1, "per_box": 12500}) == "1 × 12.500"


# ---------------------------------------------------------------------------
# Teil 1b: nur die urspruengliche Position traegt die Boxen
# ---------------------------------------------------------------------------

class _Cursor:
    def __init__(self, docs):
        self._docs = docs

    def __aiter__(self):
        async def gen():
            for d in self._docs:
                yield d
        return gen()

    async def to_list(self, _laenge):
        return list(self._docs)


class _Sammlung:
    def __init__(self, docs):
        self.docs = docs
        self.aufrufe = 0

    def find(self, _filter, _projektion=None):
        self.aufrufe += 1
        return _Cursor(self.docs)


class _Db:
    def __init__(self, bestellungen, positionen):
        self.purchase_orders = _Sammlung(bestellungen)
        self.packing_items = _Sammlung(positionen)


def _boxen(db, items):
    from services.logistics_service import boxen_der_positionen
    return asyncio.run(boxen_der_positionen(db, items))


def test_die_aelteste_position_je_bestellposition_traegt_die_boxen():
    bestellung = {"id": "b1", "items": [
        {"position_number": 1, "deliveries": [{"boxes": ZWEI_ZEILEN}]},
        {"position_number": 2, "deliveries": [{"quantity": 100}]},
        {"deliveries": [{"boxes": [{"count": 2, "per_box": 50}]}]},  # ohne Nummer: Stelle + 1
    ]}
    # Das Original aus dem Wareneingang mit Text-Datum (Altbestand), die
    # Teilbestellung juenger mit datetime - String vor Date darf nicht gewinnen.
    original = {"id": "orig", "purchase_order_id": "b1", "position_number": 1,
                "created_at": "2026-10-01T08:00:00+00:00"}
    kopie = {"id": "kopie", "purchase_order_id": "b1", "position_number": 1,
             "created_at": datetime(2026, 10, 2, tzinfo=timezone.utc)}
    ohne_boxen = {"id": "p2", "purchase_order_id": "b1", "position_number": 2,
                  "created_at": datetime(2026, 10, 1, tzinfo=timezone.utc)}
    dritte = {"id": "p3", "purchase_order_id": "b1", "position_number": 3,
              "created_at": datetime(2026, 10, 1, tzinfo=timezone.utc)}
    lager = {"id": "lager", "created_at": datetime(2026, 9, 1, tzinfo=timezone.utc)}
    db = _Db([bestellung], [kopie, original, ohne_boxen, dritte])

    ergebnis = _boxen(db, [kopie, original, ohne_boxen, dritte, lager])
    assert ergebnis["orig"] == {"boxes": ZWEI_ZEILEN, "box_count": 11}
    assert ergebnis["kopie"] == {"boxes": [], "box_count": 0}
    assert ergebnis["p2"] == {"boxes": [], "box_count": 0}
    assert ergebnis["p3"] == {"boxes": [{"count": 2, "per_box": 50}], "box_count": 2}
    assert ergebnis["lager"] == {"boxes": [], "box_count": 0}
    # Ein Zugriff je Sammlung, nicht einer je Position.
    assert db.purchase_orders.aufrufe == 1 and db.packing_items.aufrufe == 1


def test_angezeigte_kopie_bekommt_nichts_wenn_das_original_ausgeblendet_ist():
    """Die Pickliste blendet ein Original ohne offene Menge aus; seine Boxen
    wandern nicht auf die Kopie - sonst zaehlten sie doppelt."""
    bestellung = {"id": "b1", "items": [{"position_number": 1, "deliveries": [{"boxes": ZWEI_ZEILEN}]}]}
    original = {"id": "orig", "purchase_order_id": "b1", "position_number": 1,
                "created_at": datetime(2026, 10, 1, tzinfo=timezone.utc)}
    kopie = {"id": "kopie", "purchase_order_id": "b1", "position_number": 1,
             "created_at": datetime(2026, 10, 2, tzinfo=timezone.utc)}
    ergebnis = _boxen(_Db([bestellung], [original, kopie]), [kopie])
    assert ergebnis == {"kopie": {"boxes": [], "box_count": 0}}


def test_ohne_bestellung_kein_zugriff():
    db = _Db([], [])
    assert _boxen(db, [{"id": "x"}]) == {"x": {"boxes": [], "box_count": 0}}
    assert db.purchase_orders.aufrufe == 0


# ---------------------------------------------------------------------------
# Teil 1c: Vorlage
# ---------------------------------------------------------------------------

def _service():
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info({"company_name": "Eigene Firma", "street": "Weg 1", "postal_code": "11111",
                        "city": "Ort", "iban": "DE00 1111", "managing_director": "Chefin"})
    return s


def _position(pid, **felder):
    pi = {"id": pid, "customer_number": "K-2026-00001", "customer_name": "Kunde & Söhne",
          "order_number": "BEST-2026-00001", "variant_number": "1234567",
          "article_name": "Flachbeutel", "delivery_week_customer": 43,
          "quantity_production": 10300, "quantity_packed": 9000, "pack_type": "palette",
          "status": "offen"}
    pi.update(felder)
    return pi


BESTELLPOSITION = {
    "width": 100, "length": 250.0, "material": "ldpe", "material_thickness": 50.0,
    "print_sides": "one_sided", "color_count": "2", "print_motif": "Logo",
    "material_look": "matt", "weight_per_1000": 2.5,
    "compound_materials": [{"material": "pet", "thickness": 12}],
    "bottom_fold": 40, "template_id": "t1", "template_values": {"x": "y"},
    "decorations": {"material": "SCHMUCK"},
}


def _klartext(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_vorlage_spalten_boxen_beschreibung_und_summen():
    pis = [_position("a"), _position("b", quantity_production=700, customer_name="Zweiter"),
           _position("c", quantity_production=1, article_name="Lagerware", width=80, length=90,
                     variant_number=None)]
    kontext = {
        "bestellpositionen": {"a": BESTELLPOSITION, "b": BESTELLPOSITION},
        "boxen": {"a": {"boxes": ZWEI_ZEILEN, "box_count": 11},
                  "b": {"boxes": [], "box_count": 0}},
        "datum": datetime(2026, 10, 21),
    }
    service = _service()
    # Material aus den Produkteinstellungen wie auf AB und Lieferschein
    service.set_translation_data({"material_types": [{"value": "ldpe", "label": "LDPE"}]}, [])
    html = service.generate_picklist_html(pis, kontext)
    text = _klartext(html)
    assert "Pickliste – 21.10.2026" in text
    for kopf in ("Nr.", "Kd-Nr. / Kunde", "Bestellung", "Artikel", "KW", "Boxen", "Menge",
                 "Verpackt", "Packart", "Status"):
        assert f">{kopf}</th>" in html
    # Laufende Nummer ganz links, je gedruckter Zeile eine (Wunsch des Betreibers)
    assert html.count('<tr><td class="r">') == len(pis)
    assert '<tr><td class="r">1</td>' in html
    assert "size: A4 landscape" in html
    assert "<thead>" in html and "running(kopf)" in html
    # Keine Fusszeile (Wunsch des Betreibers): weder Running Element noch Bankdaten
    assert "running(fuss)" not in html
    assert "IBAN: DE00 1111" not in html and "Geschäftsführer: Chefin" not in html
    # Artikel: Nummer, Name, genau Masse / Material mit Staerke / Druck
    assert "1234567" in text and "Flachbeutel" in text
    assert "100 x 250 mm" in text
    assert "LDPE 50 µ" in text
    assert "1-seitig / 2 Farben / Motiv: Logo" in text
    for nicht in ("matt", "PET", "SCHMUCK", "kg/1000", "Bodenfalte"):
        assert nicht not in text, nicht
    assert "<b>" not in html  # keine Template-Werte (`<b>Feld:</b> Wert`)
    # Lagerware ohne Bestellposition: Masse der Picklisten-Position
    assert "80 x 90 mm" in text
    # Boxen je Zeile, darunter die Summe; leer ohne Boxen
    assert "10 × 1.000" in text and "1 × 300" in text and "11 Boxen" in text
    assert text.count("Boxen") == 3  # Kopf, "11 Boxen", "Boxen gesamt"
    # Menge, Verpackt, Packart, Status, KW
    assert "10.300" in text and "9.000" in text and "Palette" in text
    assert "Offen" in text and "KW 43" in text
    # Summenzeile
    assert "Boxen gesamt 11" in text
    assert "Gesamtmenge 11.001 Stück" in text
    assert "Kunde &amp; Söhne" in html


def test_vorlage_ohne_positionen():
    html = _service().generate_picklist_html([], {"datum": datetime(2026, 10, 21)})
    text = _klartext(html)
    assert "Keine Positionen in der Pickliste." in text
    assert "Boxen gesamt 0" in text and "Gesamtmenge 0 Stück" in text


# ---------------------------------------------------------------------------
# Teil 1d: Sucher
# ---------------------------------------------------------------------------

def test_route_nutzt_vorlage_kontext_und_inline():
    import inspect

    from routes.logistics import _pickliste_kontext, export_packing_list_pdf, get_packing_items

    route = inspect.getsource(export_packing_list_pdf)
    assert "generate_picklist_html" in route and "inline_pdf" in route
    assert "<tr>" not in route  # kein eigenes HTML mehr in der Route
    kontext = inspect.getsource(_pickliste_kontext)
    assert "lade_bestellpositionen" in kontext and "boxen_der_positionen" in kontext
    assert "boxen_der_positionen" in inspect.getsource(get_packing_items)


def test_alte_packing_list_vorlage_ist_weg():
    from services.pdf_service import PDFService
    assert not hasattr(PDFService, "generate_packing_list_html")


# ---------------------------------------------------------------------------
# Teil 2: gegen die laufende API
# ---------------------------------------------------------------------------

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402

MARKE = "TEST_Pickliste_Boxen"
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    d = Testdaten(sitzung(), MARKE)
    yield d
    d.aufraeumen()


def _bestellt(daten, menge=10300):
    lieferant = daten.lieferant()
    position = daten.position(daten.artikel(), quantity=menge, purchase_price_per_1000=80.0,
                              supplier_id=lieferant["id"], supplier_name=lieferant["name"],
                              print_motif="Logo")
    return daten.bestellt(positionen=[position])["bestellung"]


def _lieferungen(oid):
    return f"{BASE_URL}/api/production-plan/{oid}/items/0/deliveries"


def _bestellposition(daten, oid):
    return daten.lesen(f"/api/purchase-orders/{oid}")["items"][0]


@braucht_api
def test_lieferung_mit_box_zeilen(daten):
    oid = _bestellt(daten)["id"]
    r = daten.s.post(_lieferungen(oid), timeout=TIMEOUT, json={
        "delivered_date": "2026-10-19", "notes": "Container B", "boxes": ZWEI_ZEILEN})
    assert r.status_code == 200, r.text
    lieferung = r.json()["delivery"]
    assert lieferung["quantity"] == 10300 and lieferung["boxes"] == ZWEI_ZEILEN
    position = _bestellposition(daten, oid)
    assert position["delivered_quantity"] == 10300
    assert position["deliveries"][0]["boxes"] == ZWEI_ZEILEN

    # Passende Menge mitgeschickt: in Ordnung; abweichende: 422 mit Pfad
    r = daten.s.post(_lieferungen(oid), timeout=TIMEOUT, json={
        "delivered_date": "2026-10-20", "quantity": 2000, "boxes": [{"count": 2, "per_box": 1000}]})
    assert r.status_code == 200, r.text
    r = daten.s.post(_lieferungen(oid), timeout=TIMEOUT, json={
        "delivered_date": "2026-10-20", "quantity": 1999, "boxes": [{"count": 2, "per_box": 1000}]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"][0]["loc"] == ["quantity"]
    assert _bestellposition(daten, oid)["delivered_quantity"] == 12300


@braucht_api
@pytest.mark.parametrize("boxes,loc", [
    ([{"count": 0, "per_box": 1000}], ["boxes", 0, "count"]),
    ([{"count": 1, "per_box": 1000}, {"count": 2, "per_box": "viel"}], ["boxes", 1, "per_box"]),
    ([{"count": 1, "per_box": 1}] * 21, ["boxes"]),
    ("10 x 1000", ["boxes"]),
])
def test_ungueltige_box_zeilen_422(daten, boxes, loc):
    oid = _bestellt(daten)["id"]
    r = daten.s.post(_lieferungen(oid), timeout=TIMEOUT, json={
        "delivered_date": "2026-10-19", "boxes": boxes})
    assert r.status_code == 422, r.text
    assert r.json()["detail"][0]["loc"] == loc
    assert not _bestellposition(daten, oid).get("deliveries")


@braucht_api
def test_put_ersetzt_und_loescht_box_zeilen(daten):
    oid = _bestellt(daten)["id"]
    r = daten.s.post(_lieferungen(oid), timeout=TIMEOUT, json={
        "delivered_date": "2026-10-19", "boxes": ZWEI_ZEILEN})
    lid = r.json()["delivery"]["id"]

    r = daten.s.put(f"{_lieferungen(oid)}/{lid}", timeout=TIMEOUT, json={
        "boxes": [{"count": 4, "per_box": 2500}], "notes": "neu gezaehlt"})
    assert r.status_code == 200, r.text
    lieferung = r.json()["deliveries"][0]
    assert lieferung["boxes"] == [{"count": 4, "per_box": 2500}] and lieferung["quantity"] == 10000
    assert _bestellposition(daten, oid)["delivered_quantity"] == 10000

    # Nur eine Menge, die nicht zu den Boxen passt: 422
    r = daten.s.put(f"{_lieferungen(oid)}/{lid}", timeout=TIMEOUT, json={"quantity": 9000})
    assert r.status_code == 422, r.text
    assert r.json()["detail"][0]["loc"] == ["quantity"]

    # [] loescht die Boxen, die Menge bleibt; danach ist sie wieder frei
    r = daten.s.put(f"{_lieferungen(oid)}/{lid}", timeout=TIMEOUT, json={"boxes": []})
    assert r.status_code == 200, r.text
    lieferung = r.json()["deliveries"][0]
    assert "boxes" not in lieferung and lieferung["quantity"] == 10000
    r = daten.s.put(f"{_lieferungen(oid)}/{lid}", timeout=TIMEOUT, json={"quantity": 9000})
    assert r.status_code == 200, r.text
    assert _bestellposition(daten, oid)["delivered_quantity"] == 9000


@braucht_api
def test_lieferung_ohne_boxen_wie_bisher(daten):
    oid = _bestellt(daten)["id"]
    r = daten.s.post(_lieferungen(oid), timeout=TIMEOUT, json={
        "delivered_date": "2026-10-19", "quantity": 500})
    assert r.status_code == 200, r.text
    assert "boxes" not in r.json()["delivery"] and r.json()["delivery"]["quantity"] == 500
    r = daten.s.post(_lieferungen(oid), timeout=TIMEOUT, json={"delivered_date": "2026-10-19"})
    assert r.status_code == 400, r.text
    r = daten.s.post(_lieferungen(oid), timeout=TIMEOUT, json={
        "delivered_date": "2026-10-19", "quantity": 300, "boxes": []})
    assert r.status_code == 200, r.text
    assert _bestellposition(daten, oid)["delivered_quantity"] == 800


def _picklisten_position(daten, oid, **params):
    r = daten.s.get(f"{BASE_URL}/api/packing-items", timeout=TIMEOUT,
                    params={"limit": 500, **params})
    assert r.status_code == 200, r.text
    return [p for p in r.json() if p.get("purchase_order_id") == oid]


@braucht_api
def test_pickliste_und_pdf_zeigen_die_boxen(daten):
    bestellung = _bestellt(daten)
    oid = bestellung["id"]
    r = daten.s.post(_lieferungen(oid), timeout=TIMEOUT, json={
        "delivered_date": "2026-10-19", "boxes": ZWEI_ZEILEN})
    assert r.status_code == 200, r.text
    for r in (
        daten.s.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT, json={
            "items": [{"order_id": oid, "item_index": 0, "delivered_quantity": 10300}]}),
        daten.s.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                     json={"items": [{"order_id": oid, "item_index": 0}]}),
    ):
        assert r.status_code == 200, r.text

    (original,) = _picklisten_position(daten, oid, for_packlist="true")
    assert original["boxes"] == ZWEI_ZEILEN and original["box_count"] == 11

    # Teilbestellung abspalten: die Kopie bleibt ohne Boxen
    r = daten.s.post(f"{BASE_URL}/api/packing-items/split-off", timeout=TIMEOUT, json={
        "packing_item_id": original["id"], "quantity": 300, "target": "teilbestellung"})
    assert r.status_code == 200, r.text
    kopie_id = r.json()["new_item_id"]
    positionen = {p["id"]: p for p in _picklisten_position(daten, oid, for_packlist="true")}
    assert positionen[original["id"]]["box_count"] == 11
    assert positionen[kopie_id]["boxes"] == [] and positionen[kopie_id]["box_count"] == 0

    # Pickliste-PDF
    r = daten.s.get(f"{BASE_URL}/api/packing-items/pdf/export", timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"].startswith("inline")
    PyPDF2 = pytest.importorskip("PyPDF2")
    text = " ".join(s.extract_text() or "" for s in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    # Ohne Leerraum vergleichen: die Textextraktion setzt Leerzeichen nach der
    # Laufweite, nicht nach dem Satz (wie test_lieferschein_pdf).
    text = re.sub(r"\s+", "", text)
    for erwartet in ("Pickliste", bestellung["order_number"], "10×1.000", "1×300", "11Boxen",
                     "100x200mm", "1-seitig/2Farben/Motiv:Logo",
                     "Gesamtmenge", "Boxengesamt"):
        assert erwartet in text, erwartet
    # Ohne Produkteinstellungen steht der Materialschluessel (wie auf der AB).
    assert "pe50µ" in text.lower()

    # Summen wie die Liste: alle offenen, in Kommissionierung und fertigen
    # Positionen, Boxen nur an den Originalen - die Kopie zaehlt nicht doppelt.
    alle = [p for p in daten.s.get(f"{BASE_URL}/api/packing-items", timeout=TIMEOUT,
                                   params={"limit": 500}).json()
            if p.get("status") in ("offen", "in_verpackung", "fertig")]
    menge = sum(int(p.get("quantity_production") or 0) for p in alle)
    boxen = sum(int(p.get("box_count") or 0) for p in alle)
    assert f"Gesamtmenge{menge:,}Stück".replace(",", ".") in text
    boxen_text_pdf = f"{boxen:,}".replace(",", ".")
    assert re.search(rf"Boxengesamt{re.escape(boxen_text_pdf)}(?![\d.])", text), text[-200:]
