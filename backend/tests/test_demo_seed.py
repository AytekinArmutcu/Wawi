"""
Demodaten (`services/demo_seed`, `scripts/seed_demo.py`).

Geprueft wird in zwei Teilen:

* **ohne Datenbank**: Rueckdatierung (`verschoben`, Feldpfade, `tag`/`nach`),
  die Sperre gegen Aussenwirkung, Demo-Adressen und Rechte der Zugaenge, und
  ein Sucher: kein `send_email`, kein `send-email` ausserhalb der Sperrliste.
* **gegen eine eigene, leere Datenbank** auf der erreichbaren MongoDB (Muster
  `test_lifespan.py`; nie die Datenbank des laufenden Backends, sie wird am
  Ende geloescht). Das Skript und `seed_demo` laufen in eigenen Prozessen:
  Abbruch ohne/zu kurzem Passwort und bei nicht leerer Datenbank (nichts
  geschrieben), ein voller Lauf mit Attrappen fuer Mailversand und Netzwerk,
  Mengen, Adressen, kein Passwort im Klartext, Rueckdatierung, Anmeldung und
  Rechte der Demo-Zugaenge, der Beispielvorgang samt PDFs, ein zweiter Lauf
  bricht ab, und der Weg ohne Passwort (DB-Reset) deaktiviert die Zugaenge.
* **die Vorgaenge (Teil 2)** auf demselben Lauf: jede Sammlung der Kette
  gefuellt, die verlangten Status je Belegart, jede Stufe des Vorgangsstands,
  alle Listen lesbar, Dashboard und Lagerbestand (ok/low/empty, Zulauf,
  geplant), Brutto aus einer Quelle, je Belegart ein PDF (nur mit
  WeasyPrint, also im Container), Rechnungen als E-Rechnung, Nummern steigen
  mit dem Datum, nichts liegt nach dem Laufdatum, Mahnlauf in der
  Vergangenheit. Die Transportautomatik von ``convert-to-quote`` laeuft mit
  Attrappe - der Harnisch setzt eine Webhook-Adresse, ein echter Aufruf
  landete im abgefangenen Netzwerk.
"""
import ast
import copy
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
PAKET = BACKEND / "services" / "demo_seed"

os.environ.setdefault("JWT_SECRET", "d" * 40)

from services.demo_seed import motor as motor_modul  # noqa: E402
from services.demo_seed import stammdaten  # noqa: E402
from services.demo_seed.motor import (KOPFDATEN, Motor, SeedFehler, ist_demo_adresse,  # noqa: E402
                                      verschoben)

#: Testwerte fuer die Wegwerf-Datenbank - keine echten Zugangsdaten.
DEMO_PASSWORT = "Demo-Passwort-2026!"
ADMIN_PASSWORT = "Admin-Passwort-2026!"
ADMIN_EMAIL = "demo-admin@example.com"
#: Festes Laufdatum fuer die Tests ohne Datenbank (Rueckdatierung, `tag`/`nach`).
LAUFDATUM = datetime(2026, 11, 10, 12, 0, tzinfo=timezone.utc)
#: Laufdatum der Laeufe gegen die Datenbank: jetzt, wie im Betrieb (Reset und
#: Skript laufen immer mit dem echten Zeitpunkt). Die Endpunkte vergleichen mit
#: der echten Uhr - die geplante Auslagerung muss in der Zukunft liegen, der
#: Mahnlauf nimmt Rechnungen, die vor *jetzt* faellig sind. Mit einem festen
#: Datum in der Vergangenheit scheiterte der volle Lauf ab dem Tag danach.
LAUF = datetime.now(timezone.utc).replace(second=0, microsecond=0)


# ---------------------------------------------------------------------------
# Ohne Datenbank
# ---------------------------------------------------------------------------

def test_verschoben_behaelt_den_datentyp():
    delta = timedelta(days=-40, hours=-2)
    zeit = datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc)
    assert verschoben(zeit, delta, -40) == datetime(2026, 10, 1, 7, 0, tzinfo=timezone.utc)
    # Ohne Zeitzone (so liefert MongoDB) gilt UTC.
    assert verschoben(datetime(2026, 11, 10, 9, 0), delta, -40).tzinfo == timezone.utc
    assert verschoben("2026-11-10T09:00:00Z", delta, -40) == "2026-10-01T07:00:00Z"
    assert verschoben("2026-11-10T09:00:00+00:00", delta, -40) == "2026-10-01T07:00:00+00:00"
    assert verschoben("2026-11-10T09:00:00", delta, -40) == "2026-10-01T07:00:00"
    # Ein reines Datum wandert um ganze Kalendertage.
    assert verschoben("2026-11-24", delta, -40) == "2026-10-15"
    for unveraendert in (None, "", "kein Datum", 42):
        assert verschoben(unveraendert, delta, -40) == unveraendert


def test_feldpfade():
    doc = {"a": 1, "payments": [{"date": "x"}, {"date": "y"}], "k": {"l": [{"m": 1}]}}
    treffer = lambda pfad: [b[s] for b, s in motor_modul._treffer(doc, pfad)]  # noqa: E731
    assert treffer("a") == [1]
    assert treffer("payments[].date") == ["x", "y"]
    assert treffer("payments[-1].date") == ["y"]
    assert treffer("k.l[0].m") == [1]
    assert treffer("fehlt") == [] and treffer("payments[5].date") == []
    with pytest.raises(SeedFehler):
        list(motor_modul._treffer(doc, "a b"))


def test_termine_der_bestellung():
    """Automatische Termine nach der Regel aus 5.5f neu, von Hand gesetzte
    um ganze Wochen - Montag bleibt Montag."""
    from utils.liefertermine import als_speicherdatum

    positionen = [{"delivery_time_max": 1, "supplier_delivery_time_max": 3}]
    bestellt = datetime(2026, 9, 2, 7, 30, tzinfo=timezone.utc)   # Mi 09:30 deutsch
    auto = {"items": positionen, "shipping_date_auto": True, "delivery_date_auto": True,
            "shipping_date": als_speicherdatum(date(2026, 12, 7))}
    termine = motor_modul._termine_der_bestellung(auto, bestellt, timedelta(days=-69))
    # Mittwoch -> Montag der Folgewoche (07.09.) + 4 Wochen.
    assert termine["shipping_date"].date() == date(2026, 10, 5)
    assert termine["delivery_date"].date() == date(2026, 10, 16)
    assert (termine["delivery_week"], termine["delivery_year"]) == (41, 2026)

    von_hand = {"items": positionen, "shipping_date_auto": False, "delivery_date_auto": False,
                "shipping_date": als_speicherdatum(date(2026, 12, 7)),
                "delivery_date": als_speicherdatum(date(2026, 12, 18))}
    termine = motor_modul._termine_der_bestellung(von_hand, bestellt, timedelta(days=-69, hours=3))
    assert termine["shipping_date"].date() == date(2026, 9, 28)        # 10 Wochen frueher
    assert termine["shipping_date"].date().weekday() == 0
    assert termine["delivery_date"].date() == date(2026, 10, 9)
    assert termine["delivery_week"] == 40


def test_tag_und_nach_rechnen_in_deutscher_zeit():
    m = Motor(None, admin_id="x", laufdatum=LAUFDATUM)
    # Di 10.11.2026 - 75 Tage = Do 27.08.2026, 10:00 Sommerzeit = 08:00 UTC.
    assert m.tag(-75) == datetime(2026, 8, 27, 8, 0, tzinfo=timezone.utc)
    # Winterzeit: 10:00 = 09:00 UTC.
    assert m.tag(-1) == datetime(2026, 11, 9, 9, 0, tzinfo=timezone.utc)
    # Sonntag 08.11. faellt auf Freitag 06.11.
    assert m.tag(-2).date() == date(2026, 11, 6)
    assert m.tag(-2, werktag=False).date() == date(2026, 11, 8)
    # `nach` geht vorwaerts: Freitag + 1 Werktag = Montag.
    freitag = m.tag(-4)
    assert freitag.date() == date(2026, 11, 6)
    assert m.nach(freitag, werktage=1, stunde=14) == datetime(2026, 11, 9, 13, 0, tzinfo=timezone.utc)
    # Derselbe Lauf, dieselben Daten.
    assert Motor(None, admin_id="y", laufdatum=LAUFDATUM).tag(-75) == m.tag(-75)


@pytest.mark.parametrize("pfad", [
    "/api/sales-quotes/abc/send-email",
    "/api/invoices/abc/send-email",
    "/api/warehouse/incoming/send-deviation-email",
    "/api/transport-calculations/webhook",
    "/api/price-calculations/webhook",
    "/api/auth/login",
])
def test_aussenwirkung_ist_gesperrt(pfad):
    """Gesperrt **vor** jedem Aufruf - hier gibt es weder Client noch Zugang."""
    import asyncio

    m = Motor(None, admin_id="x")
    with pytest.raises(SeedFehler, match="gesperrt"):
        asyncio.run(m.post(pfad, json={}))


def test_jeder_mailversender_ist_gesperrt():
    """Sucher: jeder Endpunkt unter `routes/`, der `send_email` ruft oder
    einen Webhook anspricht, steht in der Sperrliste oder laeuft mit
    Attrappe (`ENTSCHAERFT`) - auch ein kuenftiger."""
    import asyncio

    gefunden = []
    for datei in (BACKEND / "routes").glob("*.py"):
        quelle = datei.read_text(encoding="utf-8")
        teile = re.split(r'^@router\.\w+\("([^"]+)"', quelle, flags=re.M)
        for pfad, rumpf in zip(teile[1::2], teile[2::2]):
            if "send_email(" in rumpf or "webhook_url" in rumpf:
                gefunden.append("/api" + pfad.replace("{", "").replace("}", ""))
    assert len(gefunden) >= 7, gefunden
    m = Motor(None, admin_id="x")
    entschaerft = [p for p in gefunden if any(e[0].search(p) for e in motor_modul.ENTSCHAERFT)]
    assert entschaerft == ["/api/purchase-inquiries/inquiry_id/convert-to-quote"], entschaerft
    for pfad in gefunden:
        if pfad in entschaerft:
            continue
        with pytest.raises(SeedFehler, match="gesperrt"):
            asyncio.run(m.post(pfad, json={}))


def test_convert_to_quote_laeuft_mit_attrappe():
    """Waehrend des Aufrufs steht in `routes.purchase` die Attrappe statt der
    Transportkalkulation ueber Make, danach wieder die echte Funktion -
    auch wenn der Aufruf scheitert."""
    import asyncio

    import routes.purchase as purchase

    echt = purchase._auto_calculate_transport
    gesehen = []

    class Antwort:
        status_code = 200
        content = b"{}"

        def json(self):
            return {}

    class Client:
        def __init__(self, fehler=False):
            self.fehler = fehler

        async def request(self, methode, pfad, **kw):
            gesehen.append(purchase._auto_calculate_transport)
            if self.fehler:
                raise RuntimeError("Abbruch")
            return Antwort()

    m = Motor(None, admin_id="x")
    m.stamm.merken("nutzer", "admin", {"id": "x"})
    m._tokens["x"] = "token"
    m._client = Client()
    asyncio.run(m.post("/api/purchase-inquiries/abc/convert-to-quote"))
    asyncio.run(m.post("/api/purchase-inquiries/abc"))
    m._client = Client(fehler=True)
    with pytest.raises(RuntimeError):
        asyncio.run(m.post("/api/purchase-inquiries/abc/convert-to-quote"))
    assert gesehen[0] is motor_modul._keine_transportkalkulation
    assert gesehen[1] is echt and gesehen[2] is motor_modul._keine_transportkalkulation
    assert purchase._auto_calculate_transport is echt
    assert asyncio.run(motor_modul._keine_transportkalkulation(None, {"id": "q"})) is None


def test_transportpreise_in_der_form_von_make():
    """`transport_preise` liefert, was `TransportResultCard` liest: Paket-
    dienste als Text je Paket, Spediteure je Land, Paletten nur in DE."""
    de = motor_modul.transport_preise(180, "de")
    assert de["dpd_1paket"] == "6,90" and set(de["pm_logitics"]) >= {"de", "2xeuropalette"}
    nl = motor_modul.transport_preise(180, "nl")
    assert set(nl["raben"]) == {"nl"} and "pm_logitics" not in nl
    assert motor_modul._preis_aus_text(nl["raben"]["nl"]) > motor_modul._preis_aus_text(de["raben"]["de"])


# Wie die Oberflaeche: Preiszeilen der Einkaufsanfrage und Freigabe (Spiegel
# ueber Node aus den echten Dateien, CLAUDE.md 5.4). Der Server erzeugt keine
# Preiszeilen - die Demo baut sie wie die Maske, und dieser Vergleich haelt
# beide aneinander.

_ERZEUGEN = "components/shared/preiszeilenErzeugen.js"
_FREIGABE = "components/sales/quote/freigabeAuswahl.js"

_HEADER = {"article_id": "a1", "article_name": "Headerbeutel", "material": "ldpe",
           "material_thickness": 40, "material_look": "transparent", "print_sides": "one_sided",
           "color_count": "2", "print_motif": "logo", "quantity": 10000,
           "staffed_prices": [{"quantity": 10000, "price_per_1000": None},
                              {"quantity": 25000, "price_per_1000": None},
                              {"quantity": 50000, "price_per_1000": None}],
           "material_alternatives": [{"material": "opp", "material_thickness": 35,
                                      "material_look": "transparent"}],
           "print_alternatives": [{"print_sides": "one_sided", "color_count": "1", "print_motif": "logo"}]}

_POSITIONEN = [
    _HEADER,
    # nur Staffeln
    {"material": "paper", "material_thickness": 60, "quantity": 10000,
     "staffed_prices": [{"quantity": 10000}, {"quantity": 25000}, {"quantity": 0}, {"quantity": "25000"}]},
    # nur Alternativen, ohne Menge
    {"material": "ldpe", "material_thickness": "40", "print_sides": "two_sided", "color_count": 2,
     "material_alternatives": [{"material": "hdpe", "material_thickness": 30}],
     "print_alternatives": [{"print_sides": "none"}]},
    # Optik-Alternative und Verbund
    {"material": "pet", "material_thickness": 12, "material_look": "matt",
     "compound_materials": [{"material": "pe", "thickness": 60}], "quantity": 20000,
     "material_alternatives": [{"material": "pet", "material_thickness": 12, "material_look": "glaenzend",
                                "compound_materials": [{"material": "pe", "thickness": 60}]}]},
    # eine Kombination, eine Menge: keine Zeilen
    {"material": "ldpe", "material_thickness": 50, "quantity": 5000},
    {},
]


def test_preiszeilen_wie_die_maske():
    from _node import js_aufrufen

    from services.demo_seed.bausteine import preiszeilen_der_position

    js = js_aufrufen(_ERZEUGEN, "preiszeilenDerPosition", [[p, []] for p in _POSITIONEN])
    py = [json.loads(json.dumps(preiszeilen_der_position(p))) for p in _POSITIONEN]
    assert py == js
    assert len(py[0]) == 12 and sum(z["is_base"] for z in py[0]) == 1
    assert py[0][0]["label"] == "ldpe 40 µ – one_sided / 2 / Motiv: logo – 10.000 Stk"
    assert py[4] == [] and py[5] == []


def test_beschriftung_wie_property_resolver():
    """`beschriftung` loest wie `utils/propertyResolver.createPropertyResolver`."""
    from services.demo_seed.bausteine import beschriftung, preiszeilen_der_position

    aufloesen = beschriftung({"material_types": [{"value": "ldpe", "label": "LDPE"},
                                                 {"value": "opp", "label": "OPP"}],
                              "color_count_options": [{"value": "2", "label": "2 Farben"}]})
    assert aufloesen("ldpe", "material") == "LDPE" and aufloesen("pvc", "material") == "pvc"
    assert aufloesen("one_sided", "print_sides") == "1-seitig"   # Altwert ohne Einstellung
    assert aufloesen("none", "print_sides") == "none" and aufloesen(None, "material") is None
    zeilen = preiszeilen_der_position(_HEADER, aufloesen)
    assert zeilen[0]["label"] == "LDPE 40 µ – 1-seitig / 2 Farben / Motiv: logo – 10.000 Stk"
    assert beschriftung(None)("one_sided", "print_sides") == "1-seitig"


_FREIGABEN = [
    ({"quantity": 10000, "material": "ldpe", "material_thickness": 50, "color_count": "2",
      "staffed_prices": [{"quantity": 10000}, {"quantity": 25000}],
      "template_values": {"buendelung": {"primary": "100er", "alternatives": ["500er"]}, "kerbe": True}},
     {"menge": None, "materialAlt": -1, "druckAlt": -1}),
    ({"quantity": 10000, "selected_quantity": 25000, "material": "paper", "material_thickness": 60},
     {"menge": 10000, "materialAlt": -1, "druckAlt": -1}),
    # Alternative gewaehlt
    (_HEADER, {"menge": 25000, "materialAlt": 0, "druckAlt": 0}),
    # schon gesichertes Angebot bleibt
    ({**_HEADER, "material": "opp", "offered_spec": {"material": "ldpe", "material_thickness": 40}},
     {"menge": None, "materialAlt": -1, "druckAlt": -1}),
    # Altzeilen: kein offered_spec
    ({**_HEADER, "variants": [{"material": "ldpe", "material_thickness": 40, "quantity": 10000}]},
     {"menge": None, "materialAlt": -1, "druckAlt": -1}),
    # Freigabe vor Schritt D mit Alternative: kein offered_spec
    ({**_HEADER, "selected_quantity": 10000, "selected_material_alt": 0},
     {"menge": None, "materialAlt": 0, "druckAlt": -1}),
]


def test_freigabe_wie_der_dialog():
    from _node import js_aufrufen

    from services.demo_seed.bausteine import freigabe_position

    js = js_aufrufen(_FREIGABE, "freigabePosition", [[p, a] for p, a in _FREIGABEN])
    py = [json.loads(json.dumps(freigabe_position(p, menge=a["menge"], material_alt=a["materialAlt"],
                                                  druck_alt=a["druckAlt"]))) for p, a in _FREIGABEN]
    assert py == js
    assert py[0]["offered_spec"]["material"] == "ldpe" and py[0]["template_values"]["buendelung"] == "100er"
    assert py[2]["material"] == "opp" and py[2]["color_count"] == "1"
    assert "offered_spec" not in py[4] and "offered_spec" not in py[5]


def test_demo_adressen():
    for gut in ("a@example.com", "s.krueger@muster-folien.example", "x@sub.example.com"):
        assert ist_demo_adresse(gut), gut
    for schlecht in ("a@example.de", "a@gmail.com", "a@exampleXcom", "kein", "a@example.com.evil.de"):
        assert not ist_demo_adresse(schlecht), schlecht


def _strings(wert):
    if isinstance(wert, str):
        yield wert
    elif isinstance(wert, dict):
        for v in wert.values():
            yield from _strings(v)
    elif isinstance(wert, (list, tuple)):
        for v in wert:
            yield from _strings(v)


def test_stammdaten_nur_mit_demo_adressen():
    quellen = [stammdaten.FIRMA, stammdaten.ZUGAENGE, stammdaten.VERTRETER,
               stammdaten.LIEFERANTEN, stammdaten.KUNDEN]
    adressen = [s for s in _strings(quellen) if re.fullmatch(r"[^@\s]+@[^@\s]+", s)]
    assert len(adressen) > 40
    assert [a for a in adressen if not ist_demo_adresse(a)] == []


def test_rechte_der_zugaenge():
    rechte = {z["schluessel"]: z["rechte"] for z in stammdaten.ZUGAENGE}
    assert set(rechte) == {"verkauf", "einkauf", "lager", "buchhaltung"}
    assert rechte["verkauf"]["can_create_sales"] and not rechte["verkauf"]["can_edit_purchase"]
    assert rechte["einkauf"]["can_edit_purchase"] and not rechte["einkauf"]["can_create_sales"]
    assert rechte["lager"]["can_edit_stock"] and rechte["lager"]["can_create_logistics"]
    assert rechte["buchhaltung"]["can_create_accounting"] and rechte["buchhaltung"]["can_edit_commissions"]
    for r in rechte.values():
        assert not r["can_edit_settings"] and not r["can_view_settings"]
    with pytest.raises(SeedFehler):
        stammdaten.rechte(gibtsnicht="v")


def test_sucher_kein_mailversand_in_den_demodaten():
    """Kein Aufruf von `send_email`, kein Pfad mit `send-email` - ausser in
    der Sperrliste `AUSSENWIRKUNG` selbst."""
    for datei in PAKET.glob("*.py"):
        baum = ast.parse(datei.read_text(encoding="utf-8"))
        for knoten in ast.walk(baum):
            if isinstance(knoten, ast.Attribute):
                assert knoten.attr != "send_email", f"{datei.name}: send_email"
            if isinstance(knoten, ast.Name):
                assert knoten.id != "send_email", f"{datei.name}: send_email"
        quelle = datei.read_text(encoding="utf-8")
        for zeile in quelle.splitlines():
            if "send-email" in zeile:
                assert datei.name == "motor.py" and ("re.compile" in zeile or zeile.lstrip().startswith(("*", "#"))
                                                     or "``" in zeile), f"{datei.name}: {zeile.strip()}"


def test_kopfdaten_nennen_nur_sammlungen_die_es_gibt():
    """Jede Sammlung der Rueckdatierung kommt im Code vor - ein Tippfehler
    datierte sonst still nichts."""
    benutzt = set()
    for ordner in ("routes", "services"):
        for datei in (BACKEND / ordner).rglob("*.py"):
            benutzt |= set(re.findall(r"\bdb\.([a-z_]+)\.", datei.read_text(encoding="utf-8")))
    assert set(KOPFDATEN) - benutzt == set()


# ---------------------------------------------------------------------------
# Gegen eine eigene, leere Datenbank
# ---------------------------------------------------------------------------

_HARNISCH = r"""
import asyncio, json, os, sys
from datetime import datetime

aufrufe = {"send_email": 0, "netz": []}

import importlib
# `services` exportiert die Instanz unter demselben Namen wie das Modul.
es = importlib.import_module("services.email_service")
async def _keine_mail(*a, **k):
    aufrufe["send_email"] += 1
    raise RuntimeError("send_email in den Demodaten")
es.EmailService.send_email = _keine_mail

import httpx
_echt = httpx.AsyncHTTPTransport.handle_async_request
async def _kein_netz(self, request):
    aufrufe["netz"].append(str(request.url))
    raise RuntimeError("Netzwerk in den Demodaten")
httpx.AsyncHTTPTransport.handle_async_request = _kein_netz

from motor.motor_asyncio import AsyncIOMotorClient
from services.demo_seed import DemoAbbruch, baue_app, seed_demo

LISTEN = ["/api/sales-inquiries", "/api/purchase-inquiries", "/api/sales-quotes",
          "/api/order-confirmations", "/api/purchase-orders", "/api/production-plan",
          "/api/packing-items", "/api/packing-items?for_packlist=true", "/api/registered-freight",
          "/api/delivery-notes", "/api/invoices", "/api/credit-notes", "/api/dunning-runs",
          "/api/dunning-processes", "/api/dunning-processes/overdue-invoices", "/api/commissions",
          "/api/commission-partners", "/api/incoming-invoices", "/api/samples", "/api/stock-articles",
          "/api/internal-warehouse-stock", "/api/warehouse/incoming/items",
          "/api/warehouse/packing/items", "/api/warehouse/outgoing/items", "/api/customers",
          "/api/suppliers", "/api/articles", "/api/decorated-articles", "/api/sales-folders",
          "/api/quote-folders", "/api/order-folders", "/api/dashboard", "/api/dashboard/bereiche",
          "/api/dashboard/bereich/ueberblick", "/api/dashboard/bereich/verkauf",
          "/api/dashboard/bereich/einkauf", "/api/dashboard/bereich/buchhaltung",
          "/api/dashboard/bereich/lager"]


async def bestand(db, c, mit_pdf):
    # Was nach dem Lauf auf den Seiten steht - als Admin, ueber die API.
    from routes.helpers.auth import create_access_token, token_version
    from routes.helpers.betraege import invoice_gross

    admin = await db.users.find_one({"role": "admin"})
    h = {"Authorization": "Bearer " + create_access_token({"sub": admin["id"]}, version=token_version(admin))}
    aus = {"listen": {}}
    for pfad in LISTEN:
        r = await c.get(pfad, headers=h)
        aus["listen"][pfad] = [r.status_code, r.headers.get("x-unreadable-count")]
    projekte = set()
    for sammlung in ("sales_inquiries", "purchase_inquiries", "sales_quotes", "purchase_orders"):
        projekte |= set(await db[sammlung].distinct("project_number"))
    r = await c.get("/api/vorgaenge", headers=h,
                    params={"projekte": ",".join(sorted(p for p in projekte if p))})
    aus["vorgaenge"] = r.json()["vorgaenge"]
    aus["dashboard"] = (await c.get("/api/dashboard", headers=h)).json()
    aus["lager"] = (await c.get("/api/internal-warehouse-stock", headers=h)).json()
    aus["brutto"] = []
    for rechnung in (await c.get("/api/invoices", headers=h)).json():
        doc = await db.invoices.find_one({"id": rechnung["id"]}, {"_id": 0})
        aus["brutto"].append([rechnung["invoice_number"], rechnung["gross_total"],
                              round(await invoice_gross(db, doc), 2)])
    if not mit_pdf:
        aus["pdf"] = None
        return aus
    sprache = {s["id"]: s.get("language") for s in await db.suppliers.find().to_list(None)}
    ziele = {}
    for po in await db.purchase_orders.find({"status": {"$in": ["ordered", "delivered"]}}).to_list(None):
        ziele.setdefault("bestellung_" + str(sprache.get(po["supplier_id"])),
                         f"/api/purchase-orders/{po['id']}/pdf")
    for q in await db.sales_quotes.find({"status": {"$in": ["sent", "approved"]}}).to_list(None):
        k = await db.customers.find_one({"id": q["customer_id"]})
        ziele.setdefault("angebot_" + (k.get("language") or "de"), f"/api/sales-quotes/{q['id']}/pdf")
    ab = await db.order_confirmations.find_one()
    ziele["ab"] = f"/api/order-confirmations/{ab['id']}/pdf"
    blatt = await db.running_sheets.find_one()
    ziele["laufzettel"] = f"/api/running-sheets/{blatt['id']}/pdf"
    ziele["pickliste"] = "/api/packing-items/pdf/export"
    for d in await db.invoices.find().to_list(None):
        art = "storno_" if d.get("is_storno") else "rechnung_"
        ziele[art + d["invoice_number"]] = f"/api/invoices/{d['id']}/pdf"
    for d in await db.credit_notes.find().to_list(None):
        ziele["gutschrift_" + d["credit_note_number"]] = f"/api/credit-notes/{d['id']}/pdf"
    for d in await db.dunning_runs.find().to_list(None):
        ziele["mahnlauf_" + d["id"]] = f"/api/dunning-runs/{d['id']}/pdf"
    for d in await db.delivery_notes.find().to_list(None):
        art = "lieferschein_anonym_" if d.get("is_anonymous") else "lieferschein_"
        ziele[art + d["delivery_note_number"]] = f"/api/delivery-notes/{d['id']}/pdf"
    aus["pdf"] = {}
    for name, pfad in ziele.items():
        r = await c.get(pfad, headers=h)
        text = ""
        try:
            import io
            from PyPDF2 import PdfReader
            text = " ".join(seite.extract_text() or "" for seite in PdfReader(io.BytesIO(r.content)).pages)
        except Exception:  # noqa: BLE001 - Text ist nur ein Zusatz
            pass
        aus["pdf"][name] = [r.status_code, r.headers.get("content-type", ""), r.content[:5].decode("latin-1"),
                            r.headers.get("x-einvoice-status"), text[:4000]]
    return aus


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    passwort = os.environ.get("DEMO_PASSWORD") or None
    zeilen = []
    aus = {}
    try:
        aus["ergebnis"] = await seed_demo(
            db, passwort=passwort, ausgabe=zeilen.append,
            laufdatum=datetime.fromisoformat(os.environ["LAUFDATUM"]))
    except DemoAbbruch as abbruch:
        aus["abbruch"] = abbruch.gruende
    aus["ausgabe"] = zeilen
    if "ergebnis" in aus and passwort:
        app = baue_app()
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        tokens, aus["login"] = {}, {}
        for email in aus["ergebnis"]["zugaenge"]:
            r = await c.post("/api/auth/login", json={"email": email, "password": passwort})
            aus["login"][email] = r.status_code
            if r.status_code == 200:
                tokens[email.split("@")[0]] = r.json()["access_token"]
        h = lambda wer: {"Authorization": "Bearer " + tokens[wer]}
        v = aus["ergebnis"]["vorgaenge"]["beispiel"]
        proben = {
            "lager_legt_angebot_an": ("POST", "/api/sales-quotes", "j.petersen", {}),
            "verkauf_aendert_bestellung": ("PUT", f"/api/purchase-orders/{v['bestellung']}", "s.krueger", {}),
            "buchhaltung_liest_regeln": ("GET", "/api/settings/business-rules", "c.brandt", None),
            "verkauf_liest_angebote": ("GET", "/api/sales-quotes", "s.krueger", None),
            "einkauf_liest_bestellungen": ("GET", "/api/purchase-orders", "m.demir", None),
            "buchhaltung_liest_vertreter": ("GET", "/api/commission-partners", "c.brandt", None),
        }
        aus["rechte"] = {}
        for name, (methode, pfad, wer, rumpf) in proben.items():
            r = await c.request(methode, pfad, headers=h(wer), json=rumpf)
            aus["rechte"][name] = r.status_code
        try:
            import weasyprint  # noqa: F401
            pdfs = {"angebot": (f"/api/sales-quotes/{v['angebot']}/pdf", "s.krueger"),
                    "bestellung": (f"/api/purchase-orders/{v['bestellung']}/pdf", "m.demir"),
                    "ab": (f"/api/order-confirmations/{v['ab']}/pdf", "s.krueger")}
            aus["pdf"] = {}
            for name, (pfad, wer) in pdfs.items():
                r = await c.get(pfad, headers=h(wer))
                aus["pdf"][name] = [r.status_code, r.headers.get("content-type", ""), r.content[:5].decode("latin-1")]
        except (ImportError, OSError):
            aus["pdf"] = None
        aus["bestand"] = await bestand(db, c, aus["pdf"] is not None)
        await c.aclose()
    aus["aufrufe"] = aufrufe
    print("ERGEBNIS " + json.dumps(aus, default=str))

asyncio.run(main())
"""


def _mongo_url():
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    url = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
    try:
        MongoClient(url, serverSelectionTimeoutMS=3000).admin.command("ping")
    except PyMongoError as exc:
        pytest.skip(f"Keine MongoDB erreichbar: {exc}")
    return url


def _env(url, db_name, **extra):
    env = {**os.environ, "MONGO_URL": url, "DB_NAME": db_name,
           "JWT_SECRET": os.environ.get("JWT_SECRET") or "d" * 40, "RESEND_API_KEY": "",
           "MAKE_TRANSPORT_WEBHOOK_URL": "", "MAKE_PRICECALC_WEBHOOK_URL": "",
           "LAUFDATUM": LAUF.isoformat(), "PYTHONIOENCODING": "utf-8"}
    env.pop("DEMO_PASSWORD", None)
    env.update(extra)
    return env


def _lauf(args, env, timeout=300):
    return subprocess.run([sys.executable, *args], cwd=BACKEND, env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=timeout)


def _admin_anlegen(url, db_name):
    lauf = _lauf(["-m", "scripts.create_admin", "--email", ADMIN_EMAIL],
                 _env(url, db_name, ADMIN_PASSWORD=ADMIN_PASSWORT))
    assert lauf.returncode == 0, lauf.stderr[-2000:]


def _harnisch(url, db_name, **env):
    # Eine Webhook-Adresse, damit ein echter Aufruf der Transportautomatik
    # bis ins (abgefangene) Netzwerk kaeme - ohne sie bricht er vorher ab.
    env.setdefault("MAKE_TRANSPORT_WEBHOOK_URL", "https://hook.make.invalid/transport")
    env.setdefault("MAKE_PRICECALC_WEBHOOK_URL", "https://hook.make.invalid/preis")
    lauf = _lauf(["-c", _HARNISCH], _env(url, db_name, **env))
    assert lauf.returncode == 0, (lauf.stdout[-2000:], lauf.stderr[-4000:])
    zeile = next(z for z in lauf.stdout.splitlines() if z.startswith("ERGEBNIS "))
    return json.loads(zeile[len("ERGEBNIS "):]), lauf.stdout + lauf.stderr


def _bestand(db) -> dict:
    """Jede Sammlung mit Anzahl - der Vergleich vorher/nachher."""
    return {name: db[name].count_documents({}) for name in sorted(db.list_collection_names())}


@pytest.fixture(scope="module")
def mongo():
    from pymongo import MongoClient

    url = _mongo_url()
    client = MongoClient(url)
    namen = []

    def neue_db():
        name = "wawi_demo_seed_" + uuid.uuid4().hex[:8]
        namen.append(name)
        return name, client[name]

    yield url, neue_db
    for name in namen:
        client.drop_database(name)
    client.close()


@pytest.fixture(scope="module")
def geseedet(mongo):
    """Ein voller Lauf mit Passwort, in-process mit Attrappen."""
    url, neue_db = mongo
    name, db = neue_db()
    _admin_anlegen(url, name)
    aus, text = _harnisch(url, name, DEMO_PASSWORD=DEMO_PASSWORT)
    assert "ergebnis" in aus, aus
    return url, name, db, aus, text


def test_skript_ohne_passwort_bricht_ab(mongo):
    url, neue_db = mongo
    name, db = neue_db()
    _admin_anlegen(url, name)
    vorher = _bestand(db)
    ohne = _lauf(["-m", "scripts.seed_demo", "--apply"], _env(url, name))
    assert ohne.returncode == 2, ohne.stdout + ohne.stderr
    assert "DEMO_PASSWORD ist nicht gesetzt" in ohne.stderr
    kurz = _lauf(["-m", "scripts.seed_demo", "--apply"], _env(url, name, DEMO_PASSWORD="zu-kurz"))
    assert kurz.returncode == 2, kurz.stdout + kurz.stderr
    assert "zu-kurz" not in kurz.stdout + kurz.stderr
    assert _bestand(db) == vorher
    # Der Probelauf zeigt den Plan und schreibt ebenfalls nichts.
    probe = _lauf(["-m", "scripts.seed_demo"], _env(url, name, DEMO_PASSWORD=DEMO_PASSWORT))
    assert probe.returncode == 0, probe.stdout + probe.stderr
    assert "Probelauf" in probe.stdout and "Nordwind Feinkost GmbH" in probe.stdout
    assert DEMO_PASSWORT not in probe.stdout
    assert _bestand(db) == vorher


def test_nicht_leere_datenbank_bleibt_unberuehrt(mongo):
    url, neue_db = mongo
    name, db = neue_db()
    _admin_anlegen(url, name)
    db.suppliers.insert_one({"id": "l1", "supplier_number": "L-00001", "name": "Echter Lieferant"})
    vorher = _bestand(db)
    lauf = _lauf(["-m", "scripts.seed_demo", "--apply"], _env(url, name, DEMO_PASSWORD=DEMO_PASSWORT))
    assert lauf.returncode == 1, lauf.stdout + lauf.stderr
    assert "nicht leer" in lauf.stderr and "1 Lieferanten" in lauf.stderr
    assert _bestand(db) == vorher
    assert "demo_seed" not in db.list_collection_names()


def test_ohne_admin_bricht_ab(mongo):
    url, neue_db = mongo
    name, db = neue_db()
    lauf = _lauf(["-m", "scripts.seed_demo", "--apply"], _env(url, name, DEMO_PASSWORD=DEMO_PASSWORT))
    assert lauf.returncode == 1 and "create_admin" in lauf.stderr, lauf.stderr
    assert _bestand(db) == {}


def test_mengen_der_stammdaten(geseedet):
    _, _, db, aus, _ = geseedet
    assert db.customers.count_documents({"is_internal_warehouse": {"$ne": True}}) == 12
    assert db.customers.count_documents({"is_internal_warehouse": True}) == 1
    assert db.customers.count_documents({"customer_type": "interessent"}) == 1
    assert db.customers.count_documents({"is_active": False}) == 1
    assert db.customers.count_documents({"is_vat_free": True}) == 4
    assert db.customers.count_documents({"sales_representative": {"$nin": [None, ""]}}) == 3
    assert db.suppliers.count_documents({}) == 6
    assert db.suppliers.count_documents({"is_vat_free": True}) == 1
    assert {s["language"] for s in db.suppliers.find()} == {"de", "tr", "en"}
    assert db.commission_partners.count_documents({}) == 2
    assert db.articles.count_documents({}) == 8
    assert db.product_templates.count_documents({"is_active": True}) == 8
    assert db.product_templates.count_documents({"version": 2}) == 4
    assert db.product_template_versions.count_documents({}) == 12
    # Jedes Produkt hat genau ein aktives Template (1:1, CLAUDE.md 5.1).
    gebunden = [t["article_id"] for t in db.product_templates.find({"is_active": True})]
    assert sorted(gebunden) == sorted(a["id"] for a in db.articles.find())
    assert db.stock_articles.count_documents({"is_active": True}) == 3
    assert db.users.count_documents({"role": "employee", "is_active": True}) == 4
    # Kundennummern aus dem Zaehler, keine Luecke.
    nummern = sorted(c["customer_number"] for c in db.customers.find({"customer_type": "kunde",
                                                                      "is_internal_warehouse": {"$ne": True}}))
    assert nummern == [f"K-{i:05d}" for i in range(1, 12)]
    marke = db.demo_seed.find_one({"id": "demo_seed"})
    assert marke["status"] == "fertig" and marke["zugaenge_aktiv"] is True
    assert aus["ergebnis"]["mengen"]["kunden"] == 12
    firma = db.company_settings.find_one()
    assert firma["company_name"] == "Muster Folien" and firma["iban"] and firma["vat_id"]


def test_nichts_geht_nach_aussen(geseedet):
    _, _, _, aus, _ = geseedet
    assert aus["aufrufe"] == {"send_email": 0, "netz": []}


def test_nur_demo_adressen_in_der_datenbank(geseedet):
    _, _, db, _, _ = geseedet
    fremd = set()
    for name in db.list_collection_names():
        for doc in db[name].find({}, {"_id": 0}):
            for s in _strings(doc):
                for adresse in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", s):
                    if not ist_demo_adresse(adresse):
                        fremd.add((name, adresse))
    assert fremd == set()


def test_kein_passwort_im_klartext(geseedet):
    _, _, db, aus, text = geseedet
    assert DEMO_PASSWORT not in text
    assert DEMO_PASSWORT not in json.dumps(aus["ergebnis"], default=str)
    for name in db.list_collection_names():
        for doc in db[name].find({}, {"_id": 0}):
            assert DEMO_PASSWORT not in json.dumps(doc, default=str), name


def test_demo_zugaenge_melden_sich_an_und_haben_ihre_rechte(geseedet):
    _, _, db, aus, _ = geseedet
    assert set(aus["login"].values()) == {200}, aus["login"]
    assert aus["rechte"] == {
        "lager_legt_angebot_an": 403, "verkauf_aendert_bestellung": 403,
        "buchhaltung_liest_regeln": 403, "verkauf_liest_angebote": 200,
        "einkauf_liest_bestellungen": 200, "buchhaltung_liest_vertreter": 200,
    }
    krueger = db.users.find_one({"email": "s.krueger@muster-folien.example"})
    assert krueger["salutation"] == "frau" and krueger["phone"] and krueger["job_title"]
    assert "Sabine Krüger" in krueger["email_signature"]


def test_rueckdatierung(geseedet):
    from utils.liefertermine import deutsche_zeit

    _, _, db, _, _ = geseedet
    m = Motor(None, admin_id="x", laufdatum=LAUF)
    start = m.tag(-84)
    angebot = db.sales_quotes.find_one()
    assert isinstance(angebot["created_at"], datetime)
    assert angebot["created_at"].replace(tzinfo=timezone.utc) == start
    assert angebot["sent_at"].replace(tzinfo=timezone.utc) == m.nach(start, werktage=1, stunde=9,
                                                                     minute=15)
    freigabe = m.nach(start, werktage=3, stunde=11)
    assert angebot["approved_at"].replace(tzinfo=timezone.utc) == freigabe

    bestellung = db.purchase_orders.find_one()
    bestellt = m.nach(freigabe, werktage=1, stunde=9, minute=30)
    assert bestellung["created_at"].replace(tzinfo=timezone.utc) == m.nach(freigabe, stunde=14)
    # Termine mit der Regel aus 5.5f neu gerechnet: Versand ein Montag,
    # Liefertermin Freitag der Folgewoche, KW des Versanddatums.
    versand = bestellung["shipping_date"].date()
    assert versand.weekday() == 0 and versand > bestellt.date()
    assert bestellung["delivery_date"].date() == versand + timedelta(days=11)
    assert (bestellung["delivery_week"], bestellung["delivery_year"]) == \
        (versand.isocalendar()[1], versand.isocalendar()[0])
    ab = db.order_confirmations.find_one()
    assert ab["created_at"].replace(tzinfo=timezone.utc) == bestellt
    for eintrag in db.sent_emails.find():
        assert eintrag["sent_at"] < LAUF.replace(tzinfo=None)
    # Stammsaetze liegen vor den Vorgaengen, in der Reihenfolge der Nummern.
    kunden = sorted(db.customers.find({"customer_type": "kunde", "is_internal_warehouse": {"$ne": True}}),
                    key=lambda c: c["customer_number"])
    daten = [c["created_at"] for c in kunden]
    assert daten == sorted(daten) and daten[-1] < start.replace(tzinfo=None)
    assert all(deutsche_zeit(d).weekday() < 5 for d in daten)
    # Jedes created_at der Demo ist ein Datum, kein Text (CLAUDE.md 5.10).
    for name in ("sales_quotes", "purchase_orders", "order_confirmations", "customers",
                 "suppliers", "articles", "stock_articles", "product_templates"):
        for doc in db[name].find({}, {"created_at": 1}):
            assert isinstance(doc["created_at"], datetime), name


def test_beispielvorgang_vollstaendig(geseedet):
    _, _, db, aus, _ = geseedet
    jahr = deutsche_jahr()
    angebot = db.sales_quotes.find_one()
    bestellung = db.purchase_orders.find_one()
    ab = db.order_confirmations.find_one()
    assert angebot["quote_number"] == f"ANG-{jahr}-00001" and angebot["status"] == "ordered"
    assert angebot["approved"] is True
    # Inzwischen geliefert (Teil 2: Wareneingang bis Rechnung).
    assert bestellung["order_number"] == f"BEST-{jahr}-00001" and bestellung["status"] == "delivered"
    assert bestellung["sales_quote_id"] == angebot["id"]
    assert ab["confirmation_number"] == f"AB-{jahr}-00001" and ab["status"] == "confirmed"
    assert ab["purchase_order_id"] == bestellung["id"]
    # Betraege aus der Logik des Betriebs: AB aus dem Angebot, Bestellung mit EK.
    # Das Klischee der Bestellung ist der Einkauf (CLAUDE.md 5.4): das Angebot
    # kennt ihn nicht, der Einkauf traegt ihn vor "Bestellt" nach (75 statt
    # der 95 des Kunden, zwei Farben).
    assert ab["total_amount"] == angebot["total_amount"]
    assert angebot["items"][0]["cliche_costs"] == 95.0
    assert bestellung["items"][0]["cliche_costs"] == 75.0
    assert not bestellung["items"][0].get("cliche_ek_pruefen")
    assert bestellung["total_amount"] == pytest.approx(20000 / 1000 * 41.0 + 2 * 75.0)
    # Artikel ueber _auto_link_articles, mit Nummer.
    position = angebot["items"][0]
    assert position["variant_id"] and position["variant_number"]
    flachbeutel = db.articles.find_one({"name": "Flachbeutel"})
    assert position["variant_id"] in {v["id"] for v in flachbeutel["variants"]}
    # Bearbeiter sind die Demo-Zugaenge.
    nutzer = {u["id"]: u["email"] for u in db.users.find()}
    assert nutzer[angebot["created_by"]] == "s.krueger@muster-folien.example"
    assert nutzer[ab["created_by"]] == "m.demir@muster-folien.example"
    # Versand protokolliert, an Stammadressen.
    protokoll = {e["document_type"]: e for e in db.sent_emails.find(
        {"document_id": {"$in": [angebot["id"], bestellung["id"]]}})}
    assert protokoll["sales_quote"]["recipient"] == "k.albers@nordwind-feinkost.example"
    assert protokoll["purchase_order"]["herkunft"] == "stamm"
    if aus["pdf"] is not None:
        for name, (status, typ, kopf) in aus["pdf"].items():
            assert (status, typ, kopf) == (200, "application/pdf", "%PDF-"), name


def deutsche_jahr() -> int:
    from utils.liefertermine import deutsche_zeit
    return deutsche_zeit(datetime.now(timezone.utc)).year


def test_zweiter_lauf_bricht_ab(geseedet):
    url, name, db, _, _ = geseedet
    vorher = _bestand(db)
    aus, _ = _harnisch(url, name, DEMO_PASSWORD=DEMO_PASSWORT)
    assert "abbruch" in aus and any("nicht leer" in g for g in aus["abbruch"]), aus
    lauf = _lauf(["-m", "scripts.seed_demo", "--apply"], _env(url, name, DEMO_PASSWORD=DEMO_PASSWORT))
    assert lauf.returncode == 1, lauf.stdout + lauf.stderr
    assert _bestand(db) == vorher


def test_weg_ohne_passwort_deaktiviert_die_zugaenge(mongo):
    """Der Weg des DB-Resets: kein Passwort, die Zugaenge entstehen mit einem
    unbekannten und sind danach deaktiviert - die Belege tragen sie trotzdem."""
    url, neue_db = mongo
    name, db = neue_db()
    _admin_anlegen(url, name)
    aus, _ = _harnisch(url, name)
    assert "ergebnis" in aus, aus
    assert set(aus["ergebnis"]["zugaenge"].values()) == {False}
    assert db.users.count_documents({"role": "employee", "is_active": False}) == 4
    assert db.users.count_documents({"role": "employee", "is_active": True}) == 0
    assert db.demo_seed.find_one()["zugaenge_aktiv"] is False
    angebot = db.sales_quotes.find_one()
    assert db.users.find_one({"id": angebot["created_by"]})["email"] == "s.krueger@muster-folien.example"


def test_skript_legt_die_demodaten_an(mongo):
    """Der Weg ueber die Kommandozeile bis zum Ende, mit seiner Ausgabe."""
    url, neue_db = mongo
    name, db = neue_db()
    _admin_anlegen(url, name)
    lauf = _lauf(["-m", "scripts.seed_demo", "--apply"], _env(url, name, DEMO_PASSWORD=DEMO_PASSWORT))
    assert lauf.returncode == 0, lauf.stdout[-3000:] + lauf.stderr[-3000:]
    assert "Fertig:" in lauf.stdout and "kunden: 12" in lauf.stdout
    assert DEMO_PASSWORT not in lauf.stdout + lauf.stderr
    assert db.demo_seed.find_one()["status"] == "fertig"


# ---------------------------------------------------------------------------
# Teil 2: die Vorgaenge
# ---------------------------------------------------------------------------

#: Sammlungen der Kette, die nach dem Lauf nicht leer sein duerfen.
KETTE = ("sales_inquiries", "purchase_inquiries", "sales_quotes", "order_confirmations",
         "purchase_orders", "running_sheets", "decorated_articles", "customer_files", "packing_items",
         "registered_freight", "delivery_notes", "invoices", "credit_notes", "dunning_processes",
         "dunning_runs", "commissions", "incoming_invoices", "sample_articles", "sample_movements",
         "sent_emails", "customer_history", "sales_folders", "quote_folders", "order_folders")

#: Status, die je Belegart mindestens einmal vorkommen muessen.
STATUS = {
    "sales_inquiries": {"draft", "in_purchase"},
    "purchase_inquiries": {"sent", "quoted"},
    "sales_quotes": {"draft", "sent", "approved", "ordered", "rejected", "merged"},
    "order_confirmations": {"confirmed", "sent"},
    "purchase_orders": {"draft", "ordered", "delivered", "merged"},
    "packing_items": {"offen", "in_verpackung", "fertig", "versendet"},
    "invoices": {"draft", "sent", "paid", "overdue", "storniert"},
    "commissions": {"calculated", "paid"},
}


def test_kette_vollstaendig(geseedet):
    _, _, db, aus, _ = geseedet
    leer = [s for s in KETTE if db[s].count_documents({}) == 0]
    assert leer == []
    assert len(aus["ergebnis"]["vorgaenge"]) >= 25


def test_statusverteilung(geseedet):
    _, _, db, _, _ = geseedet
    fehlt = {s: sorted(soll - set(db[s].distinct("status"))) for s, soll in STATUS.items()}
    assert {s: f for s, f in fehlt.items() if f} == {}
    assert set(db.credit_notes.distinct("settlement_status")) >= {"offen", "verrechnet"}
    assert set(db.registered_freight.distinct("outgoing_status")) >= {"ready", "picked_up"}
    assert db.delivery_notes.count_documents({"is_anonymous": True}) >= 1
    assert set(db.dunning_runs.distinct("level")) >= {"zahlungserinnerung", "first_reminder"}
    assert db.incoming_invoices.count_documents({"is_paid": True}) >= 1
    assert db.incoming_invoices.count_documents({"is_paid": False}) >= 1
    # Teilbezahlt, Skonto, Storno, Vorkasse mit Schlussrechnung.
    assert db.invoices.count_documents({"status": "sent", "paid_amount": {"$gt": 0}}) >= 1
    assert db.invoices.count_documents({"payments.skonto_applied": True}) >= 1
    assert db.invoices.count_documents({"is_storno": True}) == 1
    assert db.invoices.count_documents({"is_vorkasse": True, "vorkasse_invoice_id": {"$ne": None}}) == 1
    assert db.invoices.count_documents({"is_final_invoice": True}) == 1
    # Angebote: Kopie, Transportkalkulation (Paket, Spediteur mit Palette, frei Haus),
    # Sammelangebot, Varianten aus der Einkaufsanfrage.
    assert db.sales_quotes.count_documents({"copied_from_quote_id": {"$ne": None}}) == 1
    assert db.sales_quotes.count_documents({"merged_from.1": {"$exists": True}}) == 1
    auswahl = [next(iter(q["transport_calculation_data"].get("combo_selections", {}).values()), {})
               for q in db.sales_quotes.find({"transport_calculation_data": {"$ne": None}})]
    assert len(auswahl) >= 3
    assert any(a.get("baseProvider") == "dpd_1paket" or a.get("baseProvider") == "ups_1paket" for a in auswahl)
    assert any(a.get("palType") == "euro" for a in auswahl)
    ea_angebot = db.sales_quotes.find_one({"purchase_inquiry_id": {"$ne": None}})
    # Preis je Kombination (CLAUDE.md 5.4): 2 Materialien x 2 Drucke x 3
    # Staffeln, volle Identitaet; OPP 1-farbig kam ohne Preis und ist nicht
    # angeboten, die uebrigen tragen EK, Lieferant und VK.
    varianten = ea_angebot["items"][0]["variants"]
    angeboten = [v for v in varianten if v.get("is_offered") is not False]
    assert len(varianten) == 12 and len(angeboten) == 9
    assert all(v.get("key_version") == 2 for v in varianten)
    assert all(v.get("selected_vk_per_1000") and v.get("purchase_price_per_1000") and v.get("supplier_id")
               for v in angeboten)
    assert {(v["material"], v["color_count"]) for v in varianten if v not in angeboten} == {("opp", "1")}
    assert {v["material"] for v in varianten} == {"ldpe", "opp"}
    assert sum(1 for v in varianten if v.get("is_base")) == 1
    # Bestellte Bestellungen tragen den Klischee-Einkauf (der Einkauf traegt
    # ihn vor "Bestellt" ein); nur ein Entwurf darf "Klischee EK pruefen" zeigen.
    assert db.purchase_orders.count_documents({"status": "ordered", "items.cliche_ek_pruefen": True}) == 0
    # Positionen: Template-Alternative, Schmueckung, Kunden-Artikelnummer, Notiz, RPT.
    items = [i for q in db.sales_quotes.find() for i in q["items"]]
    assert any(isinstance(i.get("template_values", {}).get("buendelung"), dict) for i in items)
    assert any(i.get("decorations") for i in items)
    assert any(i.get("customer_article_number") for i in items)
    assert any(i.get("notes") and i.get("rpt_infos") for i in items)
    # Lager und Einkauf.
    assert db.purchase_orders.count_documents({"source": "reorder_from_incoming"}) == 1
    assert db.purchase_orders.count_documents({"source": "quick_create_from_production_plan"}) == 2
    assert db.purchase_orders.count_documents({"items.deliveries.boxes": {"$exists": True}}) >= 3
    assert db.sample_articles.count_documents({}) >= 3
    assert db.packing_items.count_documents({"pallet_group_id": {"$nin": [None, ""]}}) >= 2
    assert db.packing_items.count_documents({"origin_customer_id": {"$nin": [None, ""]}}) >= 1
    assert db.running_sheets.count_documents({"neutral_labels": True}) >= 1


def test_vorgangsstand_zeigt_jede_stufe(geseedet):
    from routes.helpers.vorgang import STUFEN

    _, _, _, aus, _ = geseedet
    gezeigt = set(aus["bestand"]["vorgaenge"].values())
    assert set(STUFEN) - gezeigt == set()


def test_listen_lesbar(geseedet):
    _, _, _, aus, _ = geseedet
    schlecht = {p: w for p, w in aus["bestand"]["listen"].items() if w != [200, None]}
    assert schlecht == {}


def test_dashboard_und_lager(geseedet):
    _, _, _, aus, _ = geseedet
    dash = aus["bestand"]["dashboard"]
    for kennzahl in ("total_customers", "total_suppliers", "total_articles", "total_invoices",
                     "pending_invoices", "overdue_invoices", "total_credit_notes",
                     "warehouse_stock_quantity", "critical_stock_articles"):
        assert dash.get(kennzahl), kennzahl
    # "Provisionen" zaehlt den laufenden Monat (`dashboard._provisionen_des_monats`)
    # - eine Provision entsteht im Monat des Laufdatums.
    if datetime.now(timezone.utc).strftime("%Y-%m") == LAUF.strftime("%Y-%m"):
        assert dash.get("total_commissions", 0) > 0
    lager = aus["bestand"]["lager"]
    stufen = {z.get("stock_level") for z in lager["items"]}
    assert stufen >= {"ok", "low", "empty", "unmanaged"}
    assert sum(z.get("zulauf_menge") or 0 for z in lager["items"]) > 0
    assert len(lager.get("planned") or []) == 1
    assert any(z.get("origin_customer") for z in lager["items"])


def test_rechnungsbrutto_aus_einer_quelle(geseedet):
    _, _, _, aus, _ = geseedet
    abweichend = [r for r in aus["bestand"]["brutto"] if round(r[1], 2) != r[2]]
    assert abweichend == []
    # Der Storno hebt die Rechnung ganz auf (Klischee und Fracht, §5.6e).
    brutto = {nr: b for nr, b, _ in aus["bestand"]["brutto"]}
    storno = [b for nr, b in brutto.items() if nr.startswith("SR-")]
    assert len(storno) == 1 and storno[0] < 0 and -storno[0] in brutto.values()


def test_jede_belegart_rendert(geseedet):
    _, _, _, aus, _ = geseedet
    pdf = aus["bestand"]["pdf"]
    if pdf is None:
        pytest.skip("WeasyPrint nicht verfuegbar (nur im Container)")
    arten = {name.split("_")[0] for name in pdf}
    assert arten >= {"angebot", "ab", "bestellung", "laufzettel", "pickliste", "rechnung", "storno",
                     "gutschrift", "mahnlauf", "lieferschein"}
    assert {"angebot_de", "angebot_en", "bestellung_de", "bestellung_tr", "bestellung_en"} <= set(pdf)
    assert any(n.startswith("lieferschein_anonym_") for n in pdf)
    for name, (status, typ, kopf, erechnung, _) in pdf.items():
        assert (status, typ, kopf) == (200, "application/pdf", "%PDF-"), name
        if name.startswith(("rechnung_", "storno_")):
            assert erechnung == "zugferd", name
    if pdf["bestellung_tr"][4]:   # Text nur mit PyPDF2
        assert "SİPARİŞ" in pdf["bestellung_tr"][4] or "SIPARIS" in pdf["bestellung_tr"][4].upper()
        assert "PURCHASE ORDER" in pdf["bestellung_en"][4]


def test_nummern_steigen_mit_dem_datum(geseedet):
    _, _, db, _, _ = geseedet
    for sammlung, feld, muster in (("sales_quotes", "quote_number", r"^ANG-\d{4}-\d+$"),
                                   ("purchase_orders", "order_number", r"^BEST-\d{4}-\d+$"),
                                   ("order_confirmations", "confirmation_number", r"^AB-\d{4}-\d+$"),
                                   ("invoices", "invoice_number", r"^AR-\d{4}-\d+$"),
                                   ("sales_inquiries", "inquiry_number", r"^VA-\d{4}-\d+$")):
        belege = sorted((d[feld], d["created_at"]) for d in db[sammlung].find({feld: {"$regex": muster}}))
        daten = [d for _, d in belege]
        assert all(isinstance(d, datetime) for d in daten), sammlung
        assert daten == sorted(daten), sammlung


#: Felder, die nach dem Laufdatum liegen duerfen: Termine und Fristen.
ZUKUNFT = {"shipping_date", "delivery_date", "due_date", "skonto_deadline", "payment_deadline",
           "valid_until", "scheduled_send_at", "period_end", "zugferd_generated_at"}
#: Felder, die einen **Kalendertag** tragen und keinen Zeitpunkt: der deutsche
#: Tag, gespeichert um 00:00 UTC (`utils/liefertermine.als_speicherdatum`; der
#: Mahnlauf, CLAUDE.md 5.6c). Zwischen 0 und 1 Uhr deutscher Zeit (im Sommer
#: bis 2 Uhr) liegt der heutige Tag so, als Zeitpunkt gelesen, *nach* jetzt.
#: Verglichen wird deshalb der Tag, nicht der Zeitpunkt.
KALENDERTAGE = {"run_date"}


def _nach_dem_lauf(sammlung, dokument, lauf) -> set:
    """Pfade der Zeitstempel in ``dokument``, die nach ``lauf`` liegen.

    Termine und Fristen (`ZUKUNFT`) zaehlen nicht. Ein Kalendertag
    (`KALENDERTAGE`) liegt erst danach, wenn er nach dem deutschen Tag des
    Laufs liegt; alles andere ist ein Zeitpunkt (ohne Zeitzone: UTC, so
    liefert MongoDB ihn).
    """
    from utils.liefertermine import deutsche_zeit

    grenze = lauf.astimezone(timezone.utc).replace(tzinfo=None)
    heute = deutsche_zeit(lauf).date()
    zu_spaet = set()

    def pruefe(pfad, wert):
        if isinstance(wert, dict):
            for k, w in wert.items():
                pruefe(k if pfad == "" else f"{pfad}.{k}", w)
            return
        if isinstance(wert, list):
            for w in wert:
                pruefe(pfad + "[]", w)
            return
        feld = pfad.split(".")[-1].split("[")[0]
        if feld in ZUKUNFT:
            return
        zeit = wert
        if isinstance(wert, str) and len(wert) >= 19 and wert[4] == "-" and "T" in wert:
            try:
                zeit = datetime.fromisoformat(wert.replace("Z", "+00:00"))
            except ValueError:
                return
        if not isinstance(zeit, datetime):
            return
        if zeit.tzinfo:
            zeit = zeit.astimezone(timezone.utc).replace(tzinfo=None)
        if zeit.date() > heute if feld in KALENDERTAGE else zeit > grenze:
            zu_spaet.add(f"{sammlung}.{pfad}")

    pruefe("", dokument)
    return zu_spaet


def test_alles_rueckdatiert(geseedet):
    """Kein Zeitstempel eines Belegs liegt nach dem Laufdatum - ausser
    Terminen und Fristen (`ZUKUNFT`). Stammsaetze, Zugaenge und Einstellungen
    zaehlen nicht (der Abschluss schreibt sie heute)."""
    _, _, db, _, _ = geseedet
    zu_spaet = set()
    for sammlung in KETTE:
        for doc in db[sammlung].find({}, {"_id": 0}):
            zu_spaet |= _nach_dem_lauf(sammlung, doc, LAUF)
    # Der PDF-Abruf im Harnisch setzt den Lieferschein auf "gedruckt" - heute.
    assert zu_spaet - {"delivery_notes.updated_at", "delivery_notes.printed_at"} == set()


def _tag(wert):
    """Kalendertag (deutsche Zeit) eines gespeicherten Datums (datetime oder Text)."""
    from utils.liefertermine import deutsche_zeit

    if isinstance(wert, str):
        wert = datetime.fromisoformat(wert.replace("Z", "+00:00"))
    return deutsche_zeit(wert if wert.tzinfo else wert.replace(tzinfo=timezone.utc)).date()


def test_faelligkeit_nicht_vor_dem_belegdatum(geseedet):
    """Jede Rechnung (auch Storno und Schlussrechnung) ist nicht vor ihrem
    Belegdatum faellig, die Skontofrist liegt dazwischen; jede Gutschrift
    liegt nicht vor ihrer Rechnung."""
    _, _, db, _, _ = geseedet
    falsch = []
    for r in db.invoices.find():
        beleg, faellig = _tag(r["invoice_date"]), _tag(r["due_date"])
        if faellig < beleg:
            falsch.append((r["invoice_number"], str(beleg), str(faellig)))
        if r.get("skonto_deadline") and not beleg <= _tag(r["skonto_deadline"]) <= faellig:
            falsch.append((r["invoice_number"], "skonto", r["skonto_deadline"]))
    for g in db.credit_notes.find():
        rechnung = db.invoices.find_one({"id": g["original_invoice_id"]})
        if _tag(g["credit_date"]) < _tag(rechnung["invoice_date"]):
            falsch.append((g["credit_note_number"], "vor der Rechnung"))
    assert falsch == []
    assert db.invoices.count_documents({"is_storno": True}) == 1


def _mahnlauf_passt(lauf, mahnung, rechnung):
    """Lauf und Mahnung meinen denselben Tag, und "Tage offen" zaehlt bis zu ihm.

    ``run_date`` ist ein Kalendertag (`KALENDERTAGE`), ``dunning_date`` und
    das Rechnungsdatum sind Zeitpunkte - ihr Tag ist der deutsche (`_tag`),
    wie der Mahnlauf ihn rechnet. Der UTC-Tag weicht in der Stunde nach
    Mitternacht davon ab.
    """
    lauftag = lauf["run_date"].date()
    assert mahnung["days_overdue"] == (lauftag - _tag(rechnung["invoice_date"])).days
    assert _tag(mahnung["dunning_date"]) == lauftag


def test_mahnlauf_vor_drei_wochen_rechnet_ab_seinem_tag(geseedet):
    """Der zurueckliegende Lauf zeigt die Tage offen an seinem Laufdatum."""
    _, _, db, _, _ = geseedet
    laeufe = sorted(db.dunning_runs.find(), key=lambda r: r["run_date"])
    assert len(laeufe) == 3 and laeufe[0]["run_date"] < laeufe[-1]["run_date"]
    for lauf in laeufe:
        for mahnung in db.dunning_processes.find({"dunning_run_id": lauf["id"]}):
            _mahnlauf_passt(lauf, mahnung, db.invoices.find_one({"id": mahnung["invoice_id"]}))


# ---------------------------------------------------------------------------
# Mahnlaeufe in der Stunde nach Mitternacht (ohne Datenbank, feste Uhr)
# ---------------------------------------------------------------------------
#
# Der volle Lauf oben nimmt die echte Uhr; ob er die Stunde nach Mitternacht
# trifft, haengt davon ab, wann die Suite laeuft. Hier steht die Uhr fest.

def _wie_mongo(wert):
    """Eine Kopie, wie MongoDB sie zurueckgibt: Zeitpunkte in UTC ohne Zeitzone."""
    if isinstance(wert, datetime):
        return wert.astimezone(timezone.utc).replace(tzinfo=None) if wert.tzinfo else wert
    if isinstance(wert, dict):
        return {k: _wie_mongo(w) for k, w in wert.items()}
    if isinstance(wert, list):
        return [_wie_mongo(w) for w in wert]
    return copy.deepcopy(wert)


class _Sammlung:
    """Eine Sammlung im Speicher - nur, was `Motor.datieren` und
    `buchhaltung.mahnlauf` benutzen: lesen und ``$set`` ueber die ``id``."""

    def __init__(self):
        self.docs = {}

    def einfuegen(self, dokument):
        self.docs[dokument["id"]] = _wie_mongo(dokument)

    async def find_one(self, filter_, projektion=None):
        return _wie_mongo(self.docs.get(filter_["id"]))

    async def update_one(self, filter_, update):
        self.docs[filter_["id"]].update(_wie_mongo(update["$set"]))


class _Speicher:
    """``db.<sammlung>`` und ``db[<sammlung>]`` wie bei Motor."""

    def __init__(self):
        self.sammlungen = {}

    def __getitem__(self, name):
        return self.sammlungen.setdefault(name, _Sammlung())

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return self[name]


def _mahnlaeufe_um(lauf):
    """Die drei Mahnlaeufe der Demo mit dem Laufdatum ``lauf``.

    Echt sind der Zeitplan (`buchhaltung.mahnlaeufe`), der Baustein
    (`buchhaltung.mahnlauf`) und `Motor.datieren`. Nur der Endpunkt ist eine
    Attrappe: sie stempelt, was ``POST /dunning-runs`` zum Zeitpunkt ``lauf``
    stempelt (CLAUDE.md 5.6c) - ``run_date`` und Frist als deutscher
    Kalendertag um 00:00 UTC, ``dunning_date`` und ``created_at`` als
    Zeitpunkt, "Tage offen" bis zum deutschen Tag.
    """
    import asyncio

    from services.demo_seed import buchhaltung
    from utils.liefertermine import als_speicherdatum, deutsche_zeit

    db = _Speicher()
    m = Motor(db, admin_id="x", laufdatum=lauf, ausgabe=lambda zeile: None)
    rechnungen = {"pfotenglueck": ["r-pf"], "sonnenkorn": ["r-so1", "r-so2"]}
    for kunde, ids in rechnungen.items():
        m.stamm.merken("kunden", kunde, {"id": kunde})
        for nummer, rechnung_id in enumerate(ids):
            belegdatum = m.tag(-50 - nummer)
            db.invoices.einfuegen({"id": rechnung_id, "customer_id": kunde,
                                   "invoice_date": belegdatum, "updated_at": belegdatum})
    laeufe = []

    async def post(pfad, *, als, json):
        assert (pfad, als) == ("/api/dunning-runs", "buchhaltung")
        lauftag = deutsche_zeit(lauf).date()
        frist = als_speicherdatum(lauftag + timedelta(days=6))
        lauf_id = f"lauf-{len(laeufe) + 1}"
        laeufe.append(lauf_id)
        mahnungen = []
        for rechnung_id in rechnungen[json["customer_id"]]:
            belegtag = deutsche_zeit(db.invoices.docs[rechnung_id]["invoice_date"]).date()
            mahnungen.append(f"{lauf_id}-{rechnung_id}")
            db.dunning_processes.einfuegen({
                "id": mahnungen[-1], "dunning_run_id": lauf_id, "invoice_id": rechnung_id,
                "dunning_date": lauf, "created_at": lauf, "payment_deadline": frist,
                "days_overdue": (lauftag - belegtag).days})
            db.invoices.docs[rechnung_id]["updated_at"] = _wie_mongo(lauf)
        db.dunning_runs.einfuegen({"id": lauf_id, "customer_id": json["customer_id"],
                                   "dunning_ids": mahnungen, "run_date": als_speicherdatum(lauftag),
                                   "payment_deadline": frist, "created_at": lauf})
        return {"id": lauf_id}

    m.post = post
    buchhaltung.mahnlaeufe(m, {})
    assert asyncio.run(m.zeitplan_ausfuehren()) == 3
    return db


def _utc(jahr, monat, tag, stunde, minute):
    return datetime(jahr, monat, tag, stunde, minute, tzinfo=timezone.utc)


@pytest.mark.parametrize("lauf", [
    _utc(2026, 12, 9, 23, 37),   # Do 10.12., 0:37 Uhr (Winter) - der rote CI-Lauf vom 9.12.2026
    _utc(2026, 12, 9, 23, 20),   # 0:20 Uhr: ein Lauf von "heute" um 23:50 am Vortag, einer um 0:05
    _utc(2026, 12, 9, 23, 5),    # 0:05 Uhr: beide Laeufe von "heute" liegen am Vortag
    _utc(2026, 12, 9, 23, 59),   # 0:59 Uhr: letzte Minute, in der UTC noch den Vortag zeigt
    _utc(2026, 7, 8, 22, 37),    # Do 9.7., 0:37 Uhr (Sommer, UTC+2)
    _utc(2026, 7, 8, 23, 37),    # Do 9.7., 1:37 Uhr (Sommer) - UTC zeigt noch den 8.
    _utc(2026, 12, 31, 23, 37),  # Fr 1.1.2027, 0:37 Uhr - Jahreswechsel
    _utc(2026, 12, 12, 23, 37),  # So 13.12., 0:37 Uhr - "heute frueh" faellt auf den Freitag
    _utc(2026, 12, 10, 0, 5),    # 1:05 Uhr: UTC und deutsche Zeit zeigen denselben Tag
    _utc(2026, 12, 9, 12, 0),    # mittags
])
def test_mahnlaeufe_zu_jeder_uhrzeit_stimmig(lauf):
    """Die Pruefungen des vollen Laufs (`test_alles_rueckdatiert`,
    `test_mahnlauf_vor_drei_wochen_rechnet_ab_seinem_tag`) mit fester Uhr -
    vor allem in der Stunde nach Mitternacht deutscher Zeit, in der der
    UTC-Tag noch der Vortag ist."""
    db = _mahnlaeufe_um(lauf)
    laeufe = sorted(db.dunning_runs.docs.values(), key=lambda r: r["run_date"])
    assert len(laeufe) == 3 and laeufe[0]["run_date"] < laeufe[-1]["run_date"]
    assert len(db.dunning_processes.docs) == 4
    for sammlung in ("dunning_runs", "dunning_processes", "invoices"):
        for doc in db[sammlung].docs.values():
            assert _nach_dem_lauf(sammlung, doc, lauf) == set(), (sammlung, doc)
    for eintrag in laeufe:
        # Ein Kalendertag bleibt auch nach dem Rueckdatieren einer (00:00 UTC).
        assert eintrag["run_date"].time() == time(0) and eintrag["payment_deadline"].time() == time(0)
        assert eintrag["payment_deadline"] - eintrag["run_date"] == timedelta(days=6)
        assert _tag(eintrag["created_at"]) == eintrag["run_date"].date()
        for mahnung_id in eintrag["dunning_ids"]:
            mahnung = db.dunning_processes.docs[mahnung_id]
            _mahnlauf_passt(eintrag, mahnung, db.invoices.docs[mahnung["invoice_id"]])
            assert mahnung["payment_deadline"] == eintrag["payment_deadline"]


def test_roter_lauf_vom_9_dezember_nachgestellt():
    """Am 9.12.2026 lief die Suite um 23:37 UTC, also am 10.12. um 0:37 Uhr
    deutscher Zeit. Der Mahnlauf von "heute" traegt dann den 10.12. als
    Kalendertag (00:00 UTC): als Zeitpunkt gelesen 23 Minuten *nach* dem
    Lauf, und der UTC-Tag der Mahnung ist noch der 9. Daran scheiterten die
    beiden Pruefungen, solange sie Zeitpunkt und UTC-Tag verglichen."""
    lauf = _utc(2026, 12, 9, 23, 37)
    db = _mahnlaeufe_um(lauf)
    heute = [r for r in db.dunning_runs.docs.values() if r["run_date"] == datetime(2026, 12, 10)]
    assert len(heute) == 2
    for eintrag in heute:
        assert eintrag["run_date"] > lauf.replace(tzinfo=None)
        assert _nach_dem_lauf("dunning_runs", eintrag, lauf) == set()
        for mahnung_id in eintrag["dunning_ids"]:
            mahnung = db.dunning_processes.docs[mahnung_id]
            assert mahnung["dunning_date"].date() == date(2026, 12, 9)
            assert _tag(mahnung["dunning_date"]) == date(2026, 12, 10)

    # Gegenprobe: was wirklich nach dem Lauf liegt, faellt weiter auf.
    assert _nach_dem_lauf("dunning_runs", {"run_date": datetime(2026, 12, 11)}, lauf) == {
        "dunning_runs.run_date"}
    assert _nach_dem_lauf("dunning_runs", {"run_date": datetime(2026, 12, 10),
                                           "created_at": datetime(2026, 12, 9, 23, 38)}, lauf) == {
        "dunning_runs.created_at"}
    assert _nach_dem_lauf("invoices", {"payments": [{"date": "2026-12-09T23:38:00Z"}],
                                       "sent_at": "2026-12-10T00:38:00+01:00",
                                       "due_date": datetime(2027, 1, 8)}, lauf) == {
        "invoices.payments[].date", "invoices.sent_at"}
    eintrag, mahnung = heute[0], db.dunning_processes.docs[heute[0]["dunning_ids"][0]]
    rechnung = db.invoices.docs[mahnung["invoice_id"]]
    with pytest.raises(AssertionError):
        _mahnlauf_passt(eintrag, {**mahnung, "dunning_date": datetime(2026, 12, 9, 22, 59)}, rechnung)
    with pytest.raises(AssertionError):
        _mahnlauf_passt(eintrag, {**mahnung, "days_overdue": mahnung["days_overdue"] + 1}, rechnung)
