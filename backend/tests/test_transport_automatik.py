"""
Automatische Transportkalkulation nach "Einkaufsanfrage -> Angebot".

``routes/purchase._auto_calculate_transport`` schickt seit 2026-10-07 dieselben
Kombinationen und Felder an den Make-Webhook wie der Transport-Dialog
(``services/transport_kombinationen``). Vorher:
- das Gewicht war 1.000-fach zu klein (``weight_per_1000`` als Gramm gelesen),
- je Position nur eine Menge,
- Labels "Pos. 1" / "Alle Positionen", die der Dialog nie wiederfand,
- kein ``warenwert_eur``,
- Kombinationen ab der Frei-Haus-Grenze gingen gar nicht an Make (bis
  2026-10-12); der Dialog schickt sie mit, seitdem auch die Automatik.

Datenbank und HTTP sind Attrappen - **Make wird nie aufgerufen**.
"""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

KUNDE = {"id": "k1", "billing_address": {"postal_code": "45127", "country": "Deutschland"}}
ARTIKEL = {"id": "art-folie", "variants": [{"id": "v-folie", "weight_per_1000": 2}]}


class _Sammlung:
    def __init__(self, docs=()):
        self.docs = list(docs)
        self.updates = []

    async def find_one(self, filt=None, projektion=None):
        for d in self.docs:
            if not filt or all(d.get(k) == v for k, v in filt.items()):
                return dict(d)
        return None

    async def update_one(self, filt, update):
        self.updates.append((filt, update))


class _Db:
    def __init__(self, kunde=KUNDE):
        self.customers = _Sammlung([kunde])
        self.business_rules = _Sammlung([{"parcel_shipping": {"free_shipping_threshold": 900}}])
        self.articles = _Sammlung([ARTIKEL])
        self.sales_quotes = _Sammlung()


class _Antwort:
    status_code = 200

    def __init__(self, payload):
        self._daten = [{"titel": k["label"], "preise": []} for k in payload["gewicht_kombinationen"]]

    def json(self):
        return self._daten


class _Http:
    """Steht fuer httpx.AsyncClient; merkt sich jeden Aufruf."""
    aufrufe = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json=None):
        _Http.aufrufe.append((url, json))
        return _Antwort(json)


def _angebot():
    return {"id": "q1", "customer_id": "k1", "items": [
        {"position_number": 1, "article_name": "Headerbeutel", "weight_per_1000": 5.5,
         "quantity": 10000, "price_per_1000": 18,
         "staffed_prices": [{"quantity": 10000}, {"quantity": 20000}]},
        # ohne Gewicht: kommt aus der Variante im Produktstamm (2 kg je 1.000)
        {"position_number": 2, "article_name": "Folie", "article_id": "art-folie",
         "variant_id": "v-folie",
         "variants": [{"quantity": 5000, "selected_vk_per_1000": 100},
                      {"quantity": 8000, "selected_vk_per_1000": 150}]},
    ]}


def _lauf(db, quote):
    import httpx
    from routes import purchase

    alt_client, alt_url = httpx.AsyncClient, purchase.get_transport_webhook_url
    httpx.AsyncClient = _Http
    purchase.get_transport_webhook_url = lambda: "https://make.invalid/transport"
    _Http.aufrufe = []
    try:
        asyncio.run(purchase._auto_calculate_transport(db, quote))
    finally:
        httpx.AsyncClient, purchase.get_transport_webhook_url = alt_client, alt_url
    return _Http.aufrufe


def test_payload_wie_im_dialog():
    from services.transport_kombinationen import kombinationen

    db = _Db()
    aufrufe = _lauf(db, _angebot())
    assert len(aufrufe) == 1
    url, payload = aufrufe[0]
    assert url == "https://make.invalid/transport"
    assert payload["plz"] == "45"
    gesendet = payload["gewicht_kombinationen"]
    assert gesendet[0] == {"label": "Alle: Pos. 1 (10.000) + Pos. 2 (5.000)", "positionen": [1, 2],
                           "gewicht_kg": "65,00", "warenwert_eur": "680,00"}
    assert {"label": "Pos. 1 – Headerbeutel (20.000 Stk)", "positionen": [1],
            "gewicht_kg": "110,00", "warenwert_eur": "360,00"} in gesendet

    # genau die Kombinationen des Dialogs, in seiner Reihenfolge - auch frei Haus
    mit_gewicht = [dict(i) for i in _angebot()["items"]]
    mit_gewicht[1]["weight_per_1000"] = 2
    erwartet = kombinationen(mit_gewicht)
    assert [k["label"] for k in gesendet] == [c["label"] for c in erwartet]
    assert len(gesendet) == 8
    assert {"label": "Pos. 2 – Folie (8.000 Stk)", "positionen": [2],
            "gewicht_kg": "16,00", "warenwert_eur": "1200,00"} in gesendet      # ueber 900 EUR


def test_gespeichert_werden_alle_kombinationen_und_die_ergebnisse():
    db = _Db()
    _lauf(db, _angebot())
    (filt, update), = db.sales_quotes.updates
    assert filt == {"id": "q1"}
    daten = update["$set"]["transport_calculation_data"]
    assert len(daten["combinations"]) == 8          # auch die frei-Haus-Kombinationen
    assert daten["combinations"][0]["isAll"] is True
    titel = {r["titel"] for r in daten["results"]}
    # Der Dialog ordnet Ergebnisse ueber titel == label zu - das muss passen.
    assert titel == {c["label"] for c in daten["combinations"]}            # alle haben Ergebnisse
    assert daten["plz"] == "45" and daten["country"] == "de" and daten["auto_calculated"] is True


def test_ohne_plz_kein_aufruf():
    db = _Db(kunde={"id": "k1", "billing_address": {"postal_code": ""}})
    assert _lauf(db, _angebot()) == []
    assert db.sales_quotes.updates == []


def test_alles_frei_haus_geht_trotzdem_an_make():
    """Auch wenn jede Kombination ueber der Grenze liegt: Make rechnet, die
    Anzeige markiert frei Haus - wie im Dialog."""
    db = _Db()
    db.business_rules = _Sammlung([{"parcel_shipping": {"free_shipping_threshold": 100}}])
    aufrufe = _lauf(db, _angebot())
    assert len(aufrufe) == 1 and len(aufrufe[0][1]["gewicht_kombinationen"]) == 8
    daten = db.sales_quotes.updates[0][1]["$set"]["transport_calculation_data"]
    assert len(daten["combinations"]) == 8 and len(daten["results"]) == 8
