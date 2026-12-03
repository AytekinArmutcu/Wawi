"""
Vorgangsstand und Statusfolge beim Bestellen (2026-10-12, Stufen seit 2026-12-01).

Drei Dinge stehen hier auf dem Pruefstand:

* **Der Vorgangsstand** (`routes/helpers/vorgang.vorgangsstand`): wie weit ein
  Vorgang ist, berechnet aus allen Belegen der Projektnummer - als reine
  Funktion, gegen eine echte MongoDB (`vorgangsstaende`) und ueber
  `GET /api/vorgaenge`.
* **Das Angebot wird erst beim echten Bestellen "Bestellt"**, nicht schon beim
  Anlegen des Bestellentwurfs. Die Sperren fuer Freigabe und neue Positionen
  fragen dafuer die Bestellungen statt des Status.
* **Eine AB zu einer bestellten Bestellung ist "Bestaetigt"** - auch eine
  uebernommene und die der Schnellanlage.
"""
import asyncio
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import vorgang  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Der Vorgangsstand als reine Funktion
# ---------------------------------------------------------------------------

def _stand(**belege):
    return vorgang.vorgangsstand(belege)


@pytest.mark.parametrize("belege,stufe", [
    ({}, None),
    ({"verkaufsanfragen": [1]}, "angefragt"),
    # Jede Einkaufsanfrage zaehlt, auch ein Entwurf (seit 2026-12-01) - nur
    # eine stornierte nicht.
    ({"einkaufsanfragen": [{"status": "pending"}]}, "im_einkauf"),
    ({"einkaufsanfragen": [{"status": "draft"}]}, "im_einkauf"),
    ({"verkaufsanfragen": [1], "einkaufsanfragen": [{"status": "sent"}]}, "im_einkauf"),
    ({"einkaufsanfragen": [{"status": "quoted"}]}, "im_einkauf"),
    ({"einkaufsanfragen": [{"status": "ordered"}, {"status": "pending"}]}, "im_einkauf"),
    ({"verkaufsanfragen": [1], "einkaufsanfragen": [{"status": "cancelled"}]}, "angefragt"),
    ({"einkaufsanfragen": [{"status": "cancelled"}]}, "angefragt"),
    # Jedes aktive Angebot, egal wie weit es selbst ist.
    ({"angebote": [{"status": "draft"}]}, "im_angebot"),
    ({"angebote": [{"status": "draft"}], "einkaufsanfragen": [{"status": "quoted"}]},
     "im_angebot"),
    ({"angebote": [{"status": "sent"}]}, "im_angebot"),
    ({"angebote": [{"status": "draft"}, {"status": "sent"}]}, "im_angebot"),
    ({"angebote": [{"status": "approved", "approved": True}]}, "im_angebot"),
    # Eine AB ohne Bestellung (Lagerware) steht auf der Stufe des Angebots.
    ({"angebote": [{"status": "draft"}], "abs": [1]}, "im_angebot"),
    ({"abs": [1]}, "im_angebot"),
    # Schon ein Bestellentwurf ist "In Bestellung" (seit 2026-12-01).
    ({"angebote": [{"status": "approved", "approved": True}], "bestellungen": ["draft"]},
     "in_bestellung"),
    ({"bestellungen": ["pending"]}, "in_bestellung"),
    # Eine stornierte Bestellung zaehlt nicht.
    ({"angebote": [{"status": "approved", "approved": True}], "bestellungen": ["cancelled"]},
     "im_angebot"),
    ({"bestellungen": ["cancelled"], "einkaufsanfragen": [{"status": "sent"}]}, "im_einkauf"),
    ({"bestellungen": ["draft", "ordered"]}, "in_bestellung"),
    ({"bestellungen": ["delivered"]}, "in_bestellung"),
    ({"bestellungen": ["ordered"], "positionen": ["versendet", "offen"]}, "teilgeliefert"),
    ({"bestellungen": ["ordered"], "positionen": ["versendet", "versendet"]}, "geliefert"),
    ({"rechnungen": [{"status": "sent"}]}, "berechnet"),
    ({"rechnungen": [{"status": "paid"}, {"status": "sent"}]}, "berechnet"),
    ({"rechnungen": [{"status": "paid"}, {"status": "paid"}]}, "bezahlt"),
    ({"rechnungen": [{"status": "paid"}, {"status": "overdue"}]}, "ueberfaellig"),
    # Entwurf und Storno zaehlen nicht als berechnet.
    ({"positionen": ["versendet"], "rechnungen": [{"status": "draft"}]}, "geliefert"),
    ({"positionen": ["versendet"],
      "rechnungen": [{"status": "storniert"}, {"status": "sent", "is_storno": True}]}, "geliefert"),
    ({"angebote": [{"status": "rejected"}]}, "abgelehnt"),
    # Sind alle Angebote raus, zaehlt der Einkauf daneben nicht.
    ({"angebote": [{"status": "rejected"}], "einkaufsanfragen": [{"status": "sent"}]},
     "abgelehnt"),
    ({"angebote": [{"status": "merged", "merged_into": "ANG-9"}]}, "zusammengefuehrt"),
    # Ein abgelehntes neben einem offenen: der Vorgang laeuft weiter.
    ({"angebote": [{"status": "rejected"}, {"status": "sent"}]}, "im_angebot"),
])
def test_die_hoechste_erreichte_stufe(belege, stufe):
    assert _stand(**belege) == stufe


def test_ohne_buchhaltungsrecht_endet_der_stand_vor_der_rechnung():
    belege = {"positionen": ["versendet"], "rechnungen": [{"status": "paid"}]}
    assert vorgang.vorgangsstand(belege, mit_buchhaltung=False) == "geliefert"
    assert set(vorgang.NUR_BUCHHALTUNG) == {"berechnet", "ueberfaellig", "bezahlt"}


def test_jede_stufe_hat_einen_text():
    rueckgaben = set(re.findall(r'return "(\w+)"',
                                (BACKEND / "routes/helpers/vorgang.py").read_text(encoding="utf-8")))
    assert rueckgaben <= set(vorgang.STUFEN), rueckgaben - set(vorgang.STUFEN)


#: Belegstatus, deren Wort und Farbe allein `shared/belegStatus.js` festlegt.
_STATUS = ("draft|pending|sent|approved|ordered|confirmed|quoted|paid|overdue|delivered|"
           "completed|merged|cancelled|rejected|storniert|accepted|converted|in_purchase")
#: Drei Formen einer eigenen Zuordnung: `draft: 'bg-…'` bzw. `draft: 'Entwurf'`,
#: `status === 'draft' ? 'bg-…'` und `case 'draft': return 'bg-…'`.
_EIGENE_ZUORDNUNG = re.compile(
    rf"\b({_STATUS})['\"]?\s*:\s*['\"](bg-|badge-|[A-ZÄÖÜ][a-zäöüß])"
    rf"|===\s*['\"]({_STATUS})['\"]\s*\?\s*['\"](bg-|[A-ZÄÖÜ])"
    rf"|case\s*['\"]({_STATUS})['\"]\s*:\s*return\s*['\"](bg-|[A-ZÄÖÜ])")
#: Bewusst ausgenommen, mit Grund.
_AUSNAHMEN = {
    # Provisionen haben einen eigenen Statussatz - `paid` heisst dort "Ausgezahlt".
    "commissions/CommissionsListTab.jsx",
    # Knopfbeschriftung ("Bestellen" / "Als Entwurf"), keine Statusanzeige.
    "purchase/QuickPurchaseOrderModal.jsx",
}


def test_kein_bildschirm_legt_statusfarben_selbst_fest():
    """Vorher an ueber einem Dutzend Stellen - und jede sah anders aus (2026-10-12)."""
    komponenten = BACKEND.parent / "frontend/src/components"
    treffer = []
    for datei in sorted([*komponenten.rglob("*.js"), *komponenten.rglob("*.jsx")]):
        name = datei.relative_to(komponenten).as_posix()
        if name == "shared/belegStatus.js" or name in _AUSNAHMEN or name.endswith(".test.js"):
            continue
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if _EIGENE_ZUORDNUNG.search(zeile):
                treffer.append(f"{name}:{nr}: {zeile.strip()[:90]}")
    assert not treffer, "Statuswort oder -farbe ausserhalb von belegStatus.js:\n  " + "\n  ".join(treffer)


def test_der_farbsucher_sieht_alle_drei_formen():
    for alt in ("    draft: 'bg-gray-100 text-gray-800',",
                "  pending: 'Ausstehend', ordered: 'Bestellt',",
                "quote.status === 'approved' ? 'bg-green-100 text-green-800' :",
                "      case 'ordered': return 'bg-blue-100 text-blue-800';",
                "draft: 'badge-info'"):
        assert _EIGENE_ZUORDNUNG.search(alt), alt
    assert not _EIGENE_ZUORDNUNG.search("<option value=\"pending\">Offen</option>")


def test_die_oberflaeche_kennt_jede_stufe():
    """`shared/belegStatus.js` faerbt die Stufen - fehlt eine, steht sie grau da."""
    quelle = (BACKEND.parent / "frontend/src/components/shared/belegStatus.js").read_text(
        encoding="utf-8")
    block = quelle.split("export const VORGANG")[1].split("};")[0]
    fehlt = [s for s in vorgang.STUFEN if not re.search(rf"\b{s}\s*:", block)]
    assert not fehlt, fehlt


# ---------------------------------------------------------------------------
# Der Sucher: wer setzt das Angebot auf "Bestellt"?
# ---------------------------------------------------------------------------

def _ohne_kommentare(text: str) -> str:
    return "\n".join(z for z in text.splitlines() if not z.lstrip().startswith("#"))


def test_nur_der_helfer_setzt_das_angebot_auf_bestellt():
    """Vorher setzte `convert-to-purchase-order` es schon beim Bestellentwurf."""
    muster = re.compile(r'sales_quotes\.update_(?:one|many)\([^)]*"status":\s*"ordered"', re.S)
    treffer = []
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        if datei.name == "vorgang.py":
            continue
        if muster.search(_ohne_kommentare(datei.read_text(encoding="utf-8"))):
            treffer.append(datei.name)
    assert not treffer, treffer


def test_bestellt_nimmt_angebot_und_ab_mit():
    """Seit 2026-11-26 (eine AB je Angebot) bestaetigt `_abs_bei_bestellt` die
    AB - der Endpunkt ruft ihn; vorher stand `ab_bestaetigen(` im Endpunkt."""
    quelle = (BACKEND / "routes/purchase.py").read_text(encoding="utf-8")
    rumpf = quelle.split("async def update_purchase_order")[1].split("\n@router")[0]
    for aufruf in ("angebot_bestellt(", "angebote_der_bestellung(", "_abs_bei_bestellt("):
        assert aufruf in rumpf, aufruf
    helfer = quelle.split("async def _abs_bei_bestellt")[1].split("\nasync def ")[0]
    assert "ab_bestaetigen(" in helfer


def test_freigabe_und_neue_position_fragen_die_bestellungen():
    quelle = (BACKEND / "routes/sales.py").read_text(encoding="utf-8")
    for funktion in ("async def approve_sales_quote", "async def add_sales_quote_item"):
        rumpf = quelle.split(funktion)[1].split("\n@router")[0]
        assert "hat_bestellung(" in rumpf, funktion


# ---------------------------------------------------------------------------
# Gegen eine echte MongoDB
# ---------------------------------------------------------------------------

def _mit_db(ablauf):
    """`ablauf(db)` in einer eigenen Wegwerf-Datenbank, die danach verschwindet."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_vorgang_" + uuid.uuid4().hex[:8]

    async def rahmen():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover
                pytest.skip(f"Keine MongoDB erreichbar: {exc}")
            try:
                return await ablauf(client[name])
            finally:
                await client.drop_database(name)
        finally:
            client.close()

    return asyncio.run(rahmen())


def test_angebot_wird_nur_aus_freigegeben_bestellt():
    async def ablauf(db):
        await db.sales_quotes.insert_many([
            {"id": "q-frei", "status": "approved"}, {"id": "q-merged", "status": "merged"},
            {"id": "q-entwurf", "status": "draft"}])
        for q in ("q-frei", "q-merged", "q-entwurf", None):
            await vorgang.angebot_bestellt(db, q)
        return {d["id"]: d["status"] async for d in db.sales_quotes.find({}, {"_id": 0})}

    assert _mit_db(ablauf) == {"q-frei": "ordered", "q-merged": "merged", "q-entwurf": "draft"}


def test_ab_wird_bestaetigt_aber_nie_aus_storniert():
    async def ablauf(db):
        await db.order_confirmations.insert_many(
            [{"id": s, "status": s} for s in ("draft", "pending", "sent", "confirmed", "cancelled")])
        for s in ("draft", "pending", "sent", "confirmed", "cancelled"):
            await vorgang.ab_bestaetigen(db, s)
        return {d["id"]: d["status"] async for d in db.order_confirmations.find({}, {"_id": 0})}

    assert _mit_db(ablauf) == {"draft": "confirmed", "pending": "confirmed", "sent": "confirmed",
                               "confirmed": "confirmed", "cancelled": "cancelled"}


def test_bestellung_und_sammelbestellung():
    async def ablauf(db):
        await db.purchase_orders.insert_many([
            {"id": "p1", "order_number": "BEST-1", "sales_quote_id": "q1", "status": "draft"},
            {"id": "p2", "order_number": "BEST-2", "sales_quote_id": "q2", "status": "merged",
             "merged_into": "BEST-9"},
            {"id": "p3", "order_number": "BEST-3", "sales_quote_id": "q3", "status": "merged",
             "merged_into": "BEST-9"},
            {"id": "p9", "order_number": "BEST-9", "sales_quote_id": "q2", "status": "ordered",
             "merged_from": ["BEST-2", "BEST-3"]},
            {"id": "p4", "order_number": "BEST-4", "sales_quote_id": "q4", "status": "cancelled"},
        ])
        sammel = await db.purchase_orders.find_one({"id": "p9"}, {"_id": 0})
        return (
            {q: await vorgang.hat_bestellung(db, q) for q in ("q1", "q2", "q4", "q5")},
            {q: await vorgang.angebot_ist_bestellt(db, q) for q in ("q1", "q2", "q3", "q4")},
            await vorgang.angebote_der_bestellung(db, sammel),
        )

    hat, ist, hinter = _mit_db(ablauf)
    # Schon ein Entwurf sperrt die Freigabe; eine stornierte nicht.
    assert hat == {"q1": True, "q2": True, "q4": False, "q5": False}
    # Bestellt ist nur, was beim Lieferanten liegt - auch ueber die Sammelbestellung.
    assert ist == {"q1": False, "q2": True, "q3": True, "q4": False}
    assert sorted(hinter) == ["q2", "q3"]


def test_vorgangsstaende_aus_der_datenbank():
    async def ablauf(db):
        await db.customers.insert_one({"id": "lager", "is_internal_warehouse": True})
        await db.sales_inquiries.insert_one({"id": "va", "project_number": "P-ANFRAGE"})
        await db.sales_inquiries.insert_one({"id": "va-storno", "project_number": "P-STORNO"})
        await db.purchase_inquiries.insert_many([
            {"id": "ea-neu", "project_number": "P-ANFRAGE", "status": "pending"},
            {"id": "ea-raus", "project_number": "P-EINKAUF", "status": "sent"},
            {"id": "ea-alt", "project_number": "P-ENTWURF", "status": "quoted"},
            {"id": "ea-storno", "project_number": "P-STORNO", "status": "cancelled"},
        ])
        await db.sales_quotes.insert_many([
            {"id": "q-frei", "project_number": "P-FREI", "status": "approved", "approved": True},
            {"id": "q-lief", "project_number": "P-LIEF", "status": "ordered", "approved": True},
            {"id": "q-geld", "project_number": "P-GELD", "status": "ordered", "approved": True},
            {"id": "q-sammel", "project_number": "P-SAMMEL", "status": "approved", "approved": True},
            {"id": "q-entwurf", "project_number": "P-ENTWURF", "status": "draft"},
            {"id": "q-ab", "project_number": "P-AB", "status": "approved", "approved": True},
            {"id": "q-po-storno", "project_number": "P-PO-STORNO", "status": "approved",
             "approved": True},
        ])
        await db.purchase_orders.insert_many([
            {"id": "po-frei", "project_number": "P-FREI", "order_number": "BEST-1", "status": "draft"},
            {"id": "po-lief", "project_number": "P-LIEF", "order_number": "BEST-2", "status": "delivered"},
            {"id": "po-geld", "project_number": "P-GELD", "order_number": "BEST-3", "status": "ordered"},
            # In eine Sammelbestellung eines **anderen** Projekts aufgegangen.
            {"id": "po-quelle", "project_number": "P-SAMMEL", "order_number": "BEST-4",
             "status": "merged", "merged_into": "BEST-5"},
            {"id": "po-ziel", "project_number": "P-ANDERS", "order_number": "BEST-5",
             "status": "ordered"},
            {"id": "po-storno", "project_number": "P-PO-STORNO", "order_number": "BEST-6",
             "status": "cancelled"},
        ])
        await db.order_confirmations.insert_many([
            {"id": "ab-lief", "project_number": "P-LIEF"},
            {"id": "ab-geld", "project_number": "P-GELD"},
            # Eine AB ohne Bestellung (aus dem Angebot, Lagerware).
            {"id": "ab-ohne", "project_number": "P-AB"},
        ])
        await db.packing_items.insert_many([
            {"id": "w1", "order_confirmation_id": "ab-lief", "status": "versendet",
             "customer_id": "k", "quantity_production": 0},
            {"id": "w2", "purchase_order_id": "po-lief", "status": "offen",
             "customer_id": "k", "quantity_production": 500},
            # Zaehlen nicht: Lagerware und die leere Huelle eines Splits.
            {"id": "w3", "purchase_order_id": "po-geld", "status": "offen",
             "customer_id": "lager", "quantity_production": 900},
            {"id": "w4", "purchase_order_id": "po-geld", "status": "offen",
             "customer_id": "k", "quantity_production": 0},
            {"id": "w5", "order_confirmation_id": "ab-geld", "status": "versendet",
             "customer_id": "k", "quantity_production": 0},
        ])
        await db.invoices.insert_many([
            {"id": "r1", "order_confirmation_id": "ab-geld", "status": "paid"},
            {"id": "r2", "sales_quote_id": "q-geld", "status": "sent", "is_storno": True},
        ])
        projekte = ["P-ANFRAGE", "P-EINKAUF", "P-ENTWURF", "P-FREI", "P-LIEF", "P-GELD", "P-SAMMEL",
                    "P-STORNO", "P-AB", "P-PO-STORNO", "P-LEER", ""]
        return (await vorgang.vorgangsstaende(db, projekte),
                await vorgang.vorgangsstaende(db, projekte, mit_buchhaltung=False))

    voll, ohne = _mit_db(ablauf)
    assert voll == {"P-ANFRAGE": "im_einkauf", "P-EINKAUF": "im_einkauf",
                    "P-ENTWURF": "im_angebot", "P-FREI": "in_bestellung", "P-LIEF": "teilgeliefert",
                    "P-GELD": "bezahlt", "P-SAMMEL": "in_bestellung", "P-STORNO": "angefragt",
                    "P-AB": "im_angebot", "P-PO-STORNO": "im_angebot"}
    assert ohne["P-GELD"] == "geliefert"


def test_reparatur_angebot_und_ab():
    from scripts.repair_bestellstatus import reparieren

    async def ablauf(db):
        await db.sales_quotes.insert_many([
            {"id": "q-zu-frueh", "quote_number": "ANG-1", "status": "ordered"},
            {"id": "q-echt", "quote_number": "ANG-2", "status": "ordered"},
            {"id": "q-schatten", "quote_number": "ANG-3", "status": "approved"},
            {"id": "q-offen", "quote_number": "ANG-4", "status": "approved"},
        ])
        await db.purchase_orders.insert_many([
            {"id": "po-1", "sales_quote_id": "q-zu-frueh", "status": "draft"},
            {"id": "po-2", "sales_quote_id": "q-echt", "status": "ordered"},
            {"id": "po-3", "sales_quote_id": "q-schatten", "status": "ordered"},
            {"id": "po-4", "sales_quote_id": "q-offen", "status": "draft"},
        ])
        await db.order_confirmations.insert_many([
            {"id": "ab-1", "confirmation_number": "AB-1", "purchase_order_id": "po-2", "status": "draft"},
            {"id": "ab-2", "confirmation_number": "AB-2", "purchase_order_id": "po-3", "status": "pending"},
            {"id": "ab-3", "confirmation_number": "AB-3", "purchase_order_id": "po-1", "status": "draft"},
            {"id": "ab-4", "confirmation_number": "AB-4", "purchase_order_id": "po-2", "status": "cancelled"},
            {"id": "ab-5", "confirmation_number": "AB-5", "status": "draft"},
        ])
        probe = await reparieren(db, ausgabe=lambda *_: None)
        nach_probe = {d["id"]: d["status"] async for d in db.sales_quotes.find({}, {"_id": 0})}
        echt = await reparieren(db, anwenden=True, ausgabe=lambda *_: None)
        zweiter = await reparieren(db, anwenden=True, ausgabe=lambda *_: None)
        angebote = {d["id"]: d["status"] async for d in db.sales_quotes.find({}, {"_id": 0})}
        abs_ = {d["id"]: d["status"] async for d in db.order_confirmations.find({}, {"_id": 0})}
        return probe, nach_probe, echt, zweiter, angebote, abs_

    probe, nach_probe, echt, zweiter, angebote, abs_ = _mit_db(ablauf)
    assert nach_probe["q-zu-frueh"] == "ordered", "der Probelauf hat geschrieben"
    assert probe == echt
    assert angebote == {"q-zu-frueh": "approved", "q-echt": "ordered",
                        "q-schatten": "ordered", "q-offen": "approved"}
    assert abs_ == {"ab-1": "confirmed", "ab-2": "confirmed", "ab-3": "draft",
                    "ab-4": "cancelled", "ab-5": "draft"}
    assert zweiter == {"angebote": [], "abs": []}


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    from _testdaten import Testdaten, sitzung

    d = Testdaten(sitzung(), "TEST_Vorgang")
    yield d
    d.aufraeumen()


def _vorgaenge(daten, *projekte):
    from _testdaten import BASE_URL, TIMEOUT

    r = daten.s.get(f"{BASE_URL}/api/vorgaenge", params={"projekte": ",".join(projekte)},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()["vorgaenge"]


def _mit_lieferant(daten):
    lieferant = daten.lieferant()
    return [daten.position(daten.artikel(), purchase_price_per_1000=80.0,
                           supplier_id=lieferant["id"], supplier_name=lieferant["name"])]


def test_angebot_wird_erst_beim_bestellen_bestellt(daten):
    from _testdaten import BASE_URL, TIMEOUT

    angebot = daten.angebot(positionen=_mit_lieferant(daten))
    projekt = angebot["project_number"]
    # Direkt angelegt: der Vorgang steht beim Angebot (das selbst Entwurf ist).
    assert _vorgaenge(daten, projekt) == {projekt: "im_angebot"}

    daten.freigeben(angebot["id"])
    assert _vorgaenge(daten, projekt) == {projekt: "im_angebot"}
    bestellung = daten.bestellen(angebot["id"])
    # Ein Bestellentwurf laesst das Angebot "Freigegeben" - der Vorgang ist aber
    # schon "In Bestellung" (seit 2026-12-01).
    assert daten.lesen(f"/api/sales-quotes/{angebot['id']}")["status"] == "approved"
    assert _vorgaenge(daten, projekt) == {projekt: "in_bestellung"}

    # ...sperrt aber Freigabe und neue Positionen wie bisher.
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/approve", timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/items",
                     json=_mit_lieferant(daten)[0], timeout=TIMEOUT)
    assert r.status_code == 409, r.text

    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{bestellung['id']}",
                    json={"status": "ordered"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert daten.lesen(f"/api/sales-quotes/{angebot['id']}")["status"] == "ordered"
    assert _vorgaenge(daten, projekt) == {projekt: "in_bestellung"}


def test_uebernommene_ab_wird_bestaetigt(daten):
    from _testdaten import BASE_URL, TIMEOUT

    angebot = daten.angebot(positionen=_mit_lieferant(daten))
    daten.freigeben(angebot["id"])
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/convert-to-confirmation",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ab_id = r.json().get("id") or r.json().get("confirmation_id")
    daten.merken(f"/api/order-confirmations/{ab_id}")
    assert daten.lesen(f"/api/order-confirmations/{ab_id}")["status"] == "draft"

    bestellung = daten.bestellen(angebot["id"])
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{bestellung['id']}",
                    json={"status": "ordered"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ab = daten.lesen(f"/api/order-confirmations/{ab_id}")
    assert ab["purchase_order_id"] == bestellung["id"]
    assert ab["status"] == "confirmed"


def test_geliefert_nach_der_fracht(daten):
    kette = daten.lieferkette()
    projekt = kette["angebot"]["project_number"]
    assert kette["ab"]["status"] == "confirmed"
    assert _vorgaenge(daten, projekt) == {projekt: "geliefert"}


def test_vorgaenge_begrenzt_und_ohne_unbekannte(daten):
    from _testdaten import BASE_URL, TIMEOUT

    assert _vorgaenge(daten, "PRJ-GIBT-ES-NICHT") == {}
    r = daten.s.get(f"{BASE_URL}/api/vorgaenge",
                    params={"projekte": ",".join(f"P{i}" for i in range(501))}, timeout=TIMEOUT)
    assert r.status_code == 422, r.text
