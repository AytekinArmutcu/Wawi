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
"""
import ast
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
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
LAUFDATUM = datetime(2026, 11, 10, 12, 0, tzinfo=timezone.utc)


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
    "/api/purchase-inquiries/abc/convert-to-quote",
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
    einen Webhook anspricht, steht in der Sperrliste - auch ein kuenftiger."""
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
    for pfad in gefunden:
        with pytest.raises(SeedFehler, match="gesperrt"):
            asyncio.run(m.post(pfad, json={}))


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
           "LAUFDATUM": LAUFDATUM.isoformat(), "PYTHONIOENCODING": "utf-8"}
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
    m = Motor(None, admin_id="x", laufdatum=LAUFDATUM)
    start = m.tag(-75)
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
        assert eintrag["sent_at"] < LAUFDATUM.replace(tzinfo=None)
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
    assert bestellung["order_number"] == f"BEST-{jahr}-00001" and bestellung["status"] == "ordered"
    assert bestellung["sales_quote_id"] == angebot["id"]
    assert ab["confirmation_number"] == f"AB-{jahr}-00001" and ab["status"] == "confirmed"
    assert ab["purchase_order_id"] == bestellung["id"]
    # Betraege aus der Logik des Betriebs: AB aus dem Angebot, Bestellung mit EK.
    assert ab["total_amount"] == angebot["total_amount"]
    assert bestellung["total_amount"] == pytest.approx(20000 / 1000 * 41.0 + 2 * 95.0)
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
    protokoll = {e["document_type"]: e for e in db.sent_emails.find()}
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
