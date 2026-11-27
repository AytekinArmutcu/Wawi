"""
Freigabe Material x Druck x Menge bis zur Rechnung (Preis je Kombination,
Schritt D, CLAUDE.md 5.1/5.4).

Ein Angebot mit Material-Alternative (HDPE 30), Optik-Alternative (LDPE 50
matt), Druck-Alternative (andere Farbanzahl) und zwei Mengen; je Zeile eigener
VK, EK und Lieferant; LDPE matt x Druck-Alternative ist nicht angeboten. Die
Zeilen baut die Oberflaeche (`shared/preiszeilenErzeugen.preiszeilenDerPosition`,
ueber Node aus der echten Datei), die Freigabe die echte Funktion des Dialogs
(`sales/quote/freigabeAuswahl.freigabePosition`), dann `PUT` und `approve`
wie `ApprovalModal`.

Freigegeben wird **HDPE 30 x Druck-Alternative x 20.000** (VK 85, EK 55,
Lieferant B). Klischee: Grundbetrag 100 x Faktor der **gewaehlten**
Farbanzahl (3) - die Faktoren legt der Test selbst an (eigene Farbanzahlen
in den Produkteinstellungen, danach zurueckgebaut).

* Angebot: Summe 20.000 x 85 / 1.000 + 100 x 3 = 2.000; `offered_spec`,
  Hauptfelder, `selected_*`; ein zweiter `PUT` aendert `offered_spec` nicht.
* AB: Summe 2.000, Position 1.700, gewaehlte Spezifikation, kein `offered_spec`.
* Rechnungs-Vorbelegung aus der AB: 85 / 1.700.
* Bestellung: Lieferant B, EK 55, HDPE 30 mit der Druck-Alternative.
* Angebots-PDF nach der Freigabe: beide Drucke, alle Materialien; AB-PDF:
  nur die gewaehlte Spezifikation.
* 409 fuer eine nicht angebotene Kombination (Meldung aus `approve`) und fuer
  eine Zelle ohne VK; erneute Freigabe vom Original; die Kopie fuer eine neue
  Bestellung startet vom Angebotenen.

Laeuft vom Host (Node und API). Kein `send-email`, kein Make-Webhook.
"""
import copy
import io
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _node import js_aufrufen  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ERZEUGEN = "components/shared/preiszeilenErzeugen.js"
FREIGABE = "components/sales/quote/freigabeAuswahl.js"

#: Eigene Farbanzahlen mit Klischee-Faktor (Hauptdruck 1, Alternative 3).
FARBE_HAUPT = "tfk_d_" + uuid.uuid4().hex[:6]
FARBE_ALT = "tfk_d_" + uuid.uuid4().hex[:6]
FAKTOR = {FARBE_HAUPT: 1, FARBE_ALT: 3}
KLISCHEE = 100.0

#: VK je (Material, Optik, Farbanzahl) und Menge; EK = VK - 30.
VK = {
    ("ldpe", "transparent", FARBE_HAUPT): (100.0, 90.0),
    ("ldpe", "transparent", FARBE_ALT): (120.0, 110.0),
    ("hdpe", None, FARBE_HAUPT): (80.0, 70.0),
    ("hdpe", None, FARBE_ALT): (95.0, 85.0),
    ("ldpe", "matt", FARBE_HAUPT): (105.0, 95.0),
    ("ldpe", "matt", FARBE_ALT): None,              # nicht angeboten
}
MENGEN = (10000, 20000)
ANGEBOTEN = {"material": "ldpe", "material_thickness": 50, "material_look": "transparent",
             "compound_materials": [], "print_sides": "one_sided", "color_count": FARBE_HAUPT,
             "print_motif": None}


def _post(daten, pfad, rumpf=None):
    from _testdaten import TIMEOUT
    return daten.s.post(f"{BASE_URL}{pfad}", json=rumpf, timeout=TIMEOUT)


def _put(daten, pfad, rumpf):
    from _testdaten import TIMEOUT
    return daten.s.put(f"{BASE_URL}{pfad}", json=rumpf, timeout=TIMEOUT)


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_FreigabeKombination")
    from _testdaten import TIMEOUT
    original = d.s.get(f"{BASE_URL}/api/product-settings", timeout=TIMEOUT).json()
    optionen = copy.deepcopy(original.get("color_count_options") or [])
    r = d.s.put(f"{BASE_URL}/api/product-settings", json={"color_count_options": optionen + [
        {"value": wert, "label": f"Test D {faktor}", "translations": {},
         "cliche_multiplier": faktor, "is_active": True} for wert, faktor in FAKTOR.items()]},
        timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    try:
        yield d
    finally:
        d.s.put(f"{BASE_URL}/api/product-settings",
                json={"color_count_options": original.get("color_count_options") or []}, timeout=TIMEOUT)
        d.aufraeumen()


def _position(daten, la, lb):
    """Position mit Zeilen wie die Oberflaeche (Node), VK/EK/Lieferant je Zeile."""
    pos = daten.position(
        daten.artikel(), **{k: v for k, v in ANGEBOTEN.items() if k != "print_motif"},
        quantity=10000, staffed_prices=[{"quantity": m} for m in MENGEN], price_per_1000=0,
        cliche_costs=KLISCHEE,
        material_alternatives=[{"material": "hdpe", "material_thickness": 30},
                               {"material": "ldpe", "material_thickness": 50, "material_look": "matt"}],
        print_alternatives=[{"print_sides": "one_sided", "color_count": FARBE_ALT}])
    zeilen = js_aufrufen(ERZEUGEN, "preiszeilenDerPosition", [[pos, []]])[0]
    assert len(zeilen) == 12 and all(z["key_version"] == 2 for z in zeilen)
    for z in zeilen:
        preise = VK[(z["material"], z.get("material_look"), z["color_count"])]
        lieferant = lb if z["material"] == "hdpe" else la
        if preise is None:
            z["is_offered"] = False
            continue
        vk = preise[MENGEN.index(z["quantity"])]
        z.update(selected_vk_per_1000=vk, purchase_price_per_1000=vk - 30,
                 supplier_id=lieferant["id"], supplier_name=lieferant["name"],
                 delivery_time_min=3, delivery_time_max=4)
    pos["variants"] = zeilen
    return pos


def _index(item, material, farbe, menge, optik=None):
    return next(i for i, z in enumerate(item["variants"])
                if z["material"] == material and z["color_count"] == farbe
                and z["quantity"] == menge and (optik is None or z.get("material_look") == optik))


def _freigeben(daten, qid, auswahl) -> "requests.Response":
    """Wie `ApprovalModal.saveApproval`: Position aus `freigabePosition`, PUT, approve."""
    item = daten.lesen(f"/api/sales-quotes/{qid}")["items"][0]
    neu = js_aufrufen(FREIGABE, "freigabePosition", [[item, auswahl(item)]])[0]
    r = _put(daten, f"/api/sales-quotes/{qid}", {"items": [neu]})
    assert r.status_code == 200, r.text[:300]
    return _post(daten, f"/api/sales-quotes/{qid}/approve")


def _pdf_text(daten, pfad) -> str:
    from PyPDF2 import PdfReader
    from _testdaten import TIMEOUT
    r = daten.s.get(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    text = "".join(seite.extract_text() or "" for seite in PdfReader(io.BytesIO(r.content)).pages)
    # Ohne Leerraum und klein: die Textextraktion trennt Woerter willkuerlich
    # („T est D 1“).
    return re.sub(r"\s+", "", text).lower()


@pytest.fixture(scope="module")
def kette(daten):
    la, lb = daten.lieferant(), daten.lieferant()
    angebot = daten.angebot(positionen=[_position(daten, la, lb)])
    qid = angebot["id"]
    entwurf = daten.lesen(f"/api/sales-quotes/{qid}")

    # 1. Freigabe HDPE 30 x Druck-Alternative x 20.000
    r = _freigeben(daten, qid, lambda it: {"zeilenIndex": _index(it, "hdpe", FARBE_ALT, 20000)})
    assert r.status_code == 200, r.text[:300]
    erste = daten.lesen(f"/api/sales-quotes/{qid}")

    # 2. offered_spec ist einmalig: anderes und fehlendes bleiben folgenlos
    for aenderung in ({"offered_spec": {"material": "pp"}}, {"offered_spec": None}):
        items = copy.deepcopy(erste["items"])
        items[0].update(aenderung)
        if aenderung["offered_spec"] is None:
            items[0].pop("offered_spec")
        assert _put(daten, f"/api/sales-quotes/{qid}", {"items": items}).status_code == 200
    nach_put = daten.lesen(f"/api/sales-quotes/{qid}")

    # 3. Erneute Freigabe: zurueck auf Entwurf, „Original“ (Basiszelle) ...
    assert _put(daten, f"/api/sales-quotes/{qid}", {"status": "draft"}).status_code == 200
    r = _freigeben(daten, qid, lambda it: {"zeilenIndex": _index(it, "ldpe", FARBE_HAUPT, 10000, "transparent")})
    assert r.status_code == 200, r.text[:300]
    original = daten.lesen(f"/api/sales-quotes/{qid}")
    # ... und wieder die Kombination fuer die Kette
    assert _put(daten, f"/api/sales-quotes/{qid}", {"status": "draft"}).status_code == 200
    r = _freigeben(daten, qid, lambda it: {"zeilenIndex": _index(it, "hdpe", FARBE_ALT, 20000)})
    assert r.status_code == 200, r.text[:300]
    angebot = daten.lesen(f"/api/sales-quotes/{qid}")

    ab = daten.auftragsbestaetigung(qid)
    vorbelegung = daten.lesen(f"/api/invoices/prefill-from-order-confirmation/{ab['id']}")
    angebots_pdf = _pdf_text(daten, f"/api/sales-quotes/{qid}/pdf")
    ab_pdf = _pdf_text(daten, f"/api/order-confirmations/{ab['id']}/pdf")
    bestellung = daten.bestellen(qid)
    r = _post(daten, f"/api/sales-quotes/{qid}/copy-for-new-order")
    assert r.status_code == 200, r.text[:300]
    daten.merken(f"/api/sales-quotes/{r.json()['id']}")
    kopie = daten.lesen(f"/api/sales-quotes/{r.json()['id']}")
    return {"la": la, "lb": lb, "entwurf": entwurf, "erste": erste, "nach_put": nach_put,
            "original": original, "angebot": angebot, "ab": ab, "vorbelegung": vorbelegung,
            "angebots_pdf": angebots_pdf, "ab_pdf": ab_pdf, "bestellung": bestellung, "kopie": kopie}


# ---------------------------------------------------------------------------
# Angebot
# ---------------------------------------------------------------------------

def test_entwurf_rechnet_mit_der_basiszeile(kette):
    # 10.000 x 100 / 1.000 + 100 x 1
    assert kette["entwurf"]["subtotal"] == pytest.approx(1100.0)


def test_angebotssumme_mit_klischee_der_gewaehlten_farbanzahl(kette):
    assert kette["erste"]["subtotal"] == pytest.approx(20000 * 85 / 1000 + KLISCHEE * 3)   # 2.000
    assert kette["angebot"]["subtotal"] == pytest.approx(2000.0)


def test_offered_spec_hauptfelder_und_auswahl(kette):
    item = kette["erste"]["items"][0]
    assert item["offered_spec"] == {**ANGEBOTEN, "material_thickness": 50.0}
    assert (item["material"], item["material_thickness"], item["material_look"], item["color_count"]) \
        == ("hdpe", 30, None, FARBE_ALT)
    assert (item["selected_quantity"], item["selected_material_alt"], item["selected_print_alt"],
            item["approved"]) == (20000, 0, 0, True)


def test_zweiter_put_aendert_offered_spec_nicht(kette):
    assert kette["nach_put"]["items"][0]["offered_spec"] == kette["erste"]["items"][0]["offered_spec"]


def test_erneute_freigabe_original_stellt_die_hauptfelder_her(kette):
    item = kette["original"]["items"][0]
    assert {k: item[k] for k in ("material", "material_thickness", "material_look", "color_count")} \
        == {"material": "ldpe", "material_thickness": 50, "material_look": "transparent",
            "color_count": FARBE_HAUPT}
    assert (item["selected_material_alt"], item["selected_print_alt"], item["selected_quantity"]) == (-1, -1, 10000)
    assert item["offered_spec"] == kette["erste"]["items"][0]["offered_spec"]
    assert kette["original"]["subtotal"] == pytest.approx(1100.0)


# ---------------------------------------------------------------------------
# AB, Rechnung, Bestellung
# ---------------------------------------------------------------------------

def test_ab_summe_position_und_spezifikation(kette):
    ab, pos = kette["ab"], kette["ab"]["items"][0]
    assert ab["subtotal"] == pytest.approx(2000.0)
    assert pos["quantity"] == 20000 and pos["total_price"] == pytest.approx(1700.0)
    assert (pos["material"], pos["material_thickness"], pos["color_count"]) == ("hdpe", 30, FARBE_ALT)
    assert "offered_spec" not in pos


def test_rechnungsvorbelegung(kette):
    pos = (kette["vorbelegung"].get("items") or [{}])[0]
    assert (pos.get("price_per_1000"), pos.get("total_price")) == (85.0, 1700.0)


def test_bestellung(kette):
    bp = kette["bestellung"]["items"][0]
    assert bp["supplier_id"] == kette["lb"]["id"]
    assert bp["purchase_price_per_1000"] == 55.0
    assert (bp["material"], bp["material_thickness"], bp["color_count"], bp["quantity"]) \
        == ("hdpe", 30, FARBE_ALT, 20000)
    assert "offered_spec" not in bp


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

def test_angebots_pdf_zeigt_weiter_alles_angebotene(kette):
    text = kette["angebots_pdf"]
    assert text.count("druck:") >= 2, text[:800]
    assert _farbe(text, FARBE_HAUPT, 1) and _farbe(text, FARBE_ALT, 3), text[:800]
    for material in ("ldpe50", "hdpe30"):
        assert material in text, text[text.find("druckeigen"):][:1500]
    assert "matt" in text


def _farbe(text, wert, faktor) -> bool:
    """Die Farbanzahl steht mit ihrer Beschriftung oder als Schluessel da."""
    return f"testd{faktor}" in text or wert.replace("_", "") in text.replace("_", "")


def test_ab_pdf_zeigt_die_gewaehlte_spezifikation(kette):
    text = kette["ab_pdf"]
    assert "hdpe30" in text and _farbe(text, FARBE_ALT, 3), text[text.find("pos"):][:1500]
    assert "ldpe" not in text and not _farbe(text, FARBE_HAUPT, 1), text[text.find("pos"):][:1500]


# ---------------------------------------------------------------------------
# Kopie
# ---------------------------------------------------------------------------

def test_kopie_startet_vom_angebotenen(kette):
    item = kette["kopie"]["items"][0]
    assert (item["material"], item["material_thickness"], item["material_look"], item["color_count"]) \
        == ("ldpe", 50, "transparent", FARBE_HAUPT)
    assert item.get("offered_spec") is None
    assert item.get("selected_quantity") is None and item.get("approved") is None
    assert (item.get("selected_material_alt"), item.get("selected_print_alt")) == (-1, -1)
    assert kette["kopie"]["status"] == "draft"
    assert len(item["variants"]) == 12


# ---------------------------------------------------------------------------
# 409
# ---------------------------------------------------------------------------

def test_nicht_angebotene_kombination_409(daten):
    la, lb = daten.lieferant(), daten.lieferant()
    qid = daten.angebot(positionen=[_position(daten, la, lb)])["id"]
    item = daten.lesen(f"/api/sales-quotes/{qid}")["items"][0]
    # Per API (der Dialog bietet sie nicht an): LDPE matt x Druck-Alternative x 20.000
    neu = js_aufrufen(FREIGABE, "freigabePosition", [[item, {"materialAlt": 1, "druckAlt": 0, "menge": 20000}]])[0]
    assert (neu["material_look"], neu["color_count"]) == ("matt", FARBE_ALT)
    assert _put(daten, f"/api/sales-quotes/{qid}", {"items": [neu]}).status_code == 200
    r = _post(daten, f"/api/sales-quotes/{qid}/approve")
    assert r.status_code == 409, r.text[:300]
    assert r.json()["detail"] == (
        f"Position 1: Für die gewählte Kombination (LDPE 50 µ, matt · Druck: one_sided / {FARBE_ALT} · "
        "20.000 Stk) gibt es keine angebotene Preiszeile mit Verkaufspreis.")
    assert daten.lesen(f"/api/sales-quotes/{qid}")["status"] == "draft"


def test_zelle_ohne_vk_409(daten):
    la, lb = daten.lieferant(), daten.lieferant()
    pos = _position(daten, la, lb)
    ziel = _index(pos, "hdpe", FARBE_HAUPT, 10000)
    pos["variants"][ziel]["selected_vk_per_1000"] = None
    qid = daten.angebot(positionen=[pos])["id"]
    r = _freigeben(daten, qid, lambda it: {"zeilenIndex": _index(it, "hdpe", FARBE_HAUPT, 10000)})
    assert r.status_code == 409, r.text[:300]
    assert "Position 1" in r.json()["detail"] and "Verkaufspreis" in r.json()["detail"]


def test_offered_spec_nur_mit_den_spezifikationsfeldern(daten):
    qid = daten.angebot()["id"]
    items = daten.lesen(f"/api/sales-quotes/{qid}")["items"]
    for falsch in ({"material": "pe", "preis": 1}, "pe", {"material_thickness": "dick"}):
        items[0]["offered_spec"] = falsch
        r = _put(daten, f"/api/sales-quotes/{qid}", {"items": items})
        assert r.status_code == 422, (falsch, r.text[:300])
    items[0]["offered_spec"] = {"material": "pe", "material_thickness": "50"}
    assert _put(daten, f"/api/sales-quotes/{qid}", {"items": items}).status_code == 200
    assert daten.lesen(f"/api/sales-quotes/{qid}")["items"][0]["offered_spec"] == \
        {"material": "pe", "material_thickness": 50.0}
