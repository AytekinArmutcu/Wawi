"""
IDs aus einem dict-Rumpf sind Text, kein Suchausdruck (AUDIT.md #26).

Ueber 30 Endpunkte nehmen ihren Rumpf als rohes ``dict``. Eine ID daraus ging
ungeprueft in die Query::

    order = await db.purchase_orders.find_one({"id": data["order_id"]})

MongoDB nimmt dort nicht nur eine Zeichenkette, sondern auch einen
**Operator**: ``{"order_id": {"$gt": ""}}`` trifft die erste beliebige
Bestellung.

Der unmittelbare Schaden ist ueberschaubar - Beleg-IDs sind im System ohnehin
lesbar. Die **Wirkung** ist es nicht: an diesen Stellen haengen Ist-Mengen, das
Verschieben von Lieferwochen und das Anlegen von Nachbestellungen. Und ein
spaeterer Filter nach Zustaendigkeit waere so umgehbar - der Operator sucht
sich sein Dokument, bevor die Bedingung greift.

Unit-Test fuer den Helfer, Integrationstest fuer die Endpunkte, dazu ein
Sucher ueber alle Routen.
"""
import ast
import os
import re
import sys
from pathlib import Path

import pytest
import requests
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers.ids import MAX_ID_LAENGE, MAX_IDS, as_id, as_ids, optional_id  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
TIMEOUT = 30


# ---------------------------------------------------------------------------
# Der Helfer
# ---------------------------------------------------------------------------

def test_normale_id_kommt_durch():
    assert as_id("6f8c1e2a-1111-2222-3333-444455556666") == "6f8c1e2a-1111-2222-3333-444455556666"
    assert as_id("  art-abc123  ") == "art-abc123"


def test_nicht_uuid_bleibt_erlaubt():
    """Nicht alle IDs im System sind UUIDs - Altbestand, Tests und die
    zusammengesetzten Eintrags-IDs des Produktionsplans sehen anders aus."""
    assert as_id("po-1::sup-2::12-2026") == "po-1::sup-2::12-2026"


@pytest.mark.parametrize("boese", [
    {"$gt": ""},
    {"$ne": None},
    {"$regex": ".*"},
    ["a", "b"],
    42,
    None,
    "",
    "   ",
    "x" * (MAX_ID_LAENGE + 1),
])
def test_operatoren_und_unsinn_werden_abgewiesen(boese):
    with pytest.raises(HTTPException) as exc:
        as_id(boese, "order_id")
    assert exc.value.status_code == 422
    assert "order_id" in exc.value.detail


def test_id_listen():
    """AUDIT.md #75: Listen aus dem Rumpf gehen in ein `$in`."""
    assert as_ids(None) == []
    assert as_ids([" a ", "b"]) == ["a", "b"]
    for boese in ({"$ne": None}, "a", [{"$gt": ""}], ["a", 1], ["x"] * (MAX_IDS + 1)):
        with pytest.raises(HTTPException) as exc:
            as_ids(boese, "packing_item_ids")
        assert exc.value.status_code == 422


def test_optionale_id_darf_fehlen():
    assert optional_id(None) is None
    assert optional_id("") is None
    assert optional_id("abc") == "abc"
    with pytest.raises(HTTPException):
        optional_id({"$gt": ""})


# ---------------------------------------------------------------------------
# Keine Stelle uebersehen
# ---------------------------------------------------------------------------

def _route_handler(quelle: str) -> set:
    """Namen der Funktionen, die direkt an einem `@router.`-Dekorator haengen."""
    namen = set()
    baum = ast.parse(quelle)
    for knoten in ast.walk(baum):
        if not isinstance(knoten, (ast.AsyncFunctionDef, ast.FunctionDef)):
            continue
        for deko in knoten.decorator_list:
            text = ast.dump(deko)
            if "'router'" in text or '"router"' in text:
                namen.add(knoten.name)
    return namen


#: Datenbankaufrufe, deren erstes Argument ein Filter ist.
DB_METHODEN = {"find_one", "find", "update_one", "update_many", "delete_one", "delete_many",
               "find_one_and_update", "find_one_and_delete", "count_documents", "replace_one",
               "distinct"}
#: Was einen Rumpfwert zu einem harmlosen Wert macht.
PRUEFER = {"as_id", "optional_id", "as_ids", "str", "int", "float", "bool", "len"}


class _Fluss:
    """Welche Namen eines Endpunkts tragen einen ungeprueften Rumpfwert?

    Ausgangspunkt sind die Parameter mit Annotation ``dict``/``list``. Ein Name
    traegt einen Rumpfwert, wenn ihm zuletzt vor der betrachteten Zeile ein
    ``param.get(...)``/``param[...]`` zugewiesen wurde (auch ueber einen solchen
    Namen weiter, auch als Schleifenvariable). Eine spaetere Zuweisung ueber
    ``as_id(...)`` & Co. bereinigt ihn. Verzweigungen werden nicht verfolgt -
    massgeblich ist die letzte Zuweisung davor im Quelltext.
    """

    def __init__(self, funktion):
        self.params = {a.arg for a in funktion.args.args + funktion.args.kwonlyargs
                       if isinstance(a.annotation, ast.Name) and a.annotation.id in ("dict", "list")}
        self.zuweisungen = {}
        knoten = sorted((n for n in ast.walk(funktion)
                         if isinstance(n, (ast.Assign, ast.AnnAssign, ast.For, ast.AsyncFor))),
                        key=lambda n: n.lineno)
        for n in knoten:
            if isinstance(n, (ast.For, ast.AsyncFor)):
                if isinstance(n.target, ast.Name):
                    roh = self.roh(n.iter, n.lineno) or self._quelle(n.iter, n.lineno)
                    self.zuweisungen.setdefault(n.target.id, []).append((n.lineno, roh))
                continue
            if isinstance(n, ast.Assign):
                ziel = n.targets[0] if len(n.targets) == 1 else None
            else:
                ziel = n.target
            if isinstance(ziel, ast.Name) and n.value is not None:
                self.zuweisungen.setdefault(ziel.id, []).append((n.lineno, self.roh(n.value, n.lineno)))

    def _stand(self, name, zeile):
        vorher = [roh for z, roh in self.zuweisungen.get(name, []) if z < zeile]
        return vorher[-1] if vorher else name in self.params

    def _quelle(self, ausdruck, zeile):
        return isinstance(ausdruck, ast.Name) and self._stand(ausdruck.id, zeile)

    def roh(self, e, zeile) -> bool:
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id in PRUEFER:
            return False
        if isinstance(e, ast.Subscript):
            return self._quelle(e.value, zeile) or self.roh(e.value, zeile)
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr == "get":
            return self._quelle(e.func.value, zeile) or self.roh(e.func.value, zeile)
        if isinstance(e, ast.BoolOp):
            return any(self.roh(x, zeile) for x in e.values)
        if isinstance(e, ast.Name):
            return e.id not in self.params and self._stand(e.id, zeile)
        return False


def _ungepruefte_filter(quelle: str, dateiname: str = "<quelle>") -> list:
    """Rumpfwerte, die ohne Pruefer im Filter einer Datenbankabfrage landen."""
    funde = []
    handler = _route_handler(quelle)
    for funktion in ast.walk(ast.parse(quelle)):
        if not isinstance(funktion, (ast.AsyncFunctionDef, ast.FunctionDef)):
            continue
        if funktion.name not in handler:
            continue
        fluss = _Fluss(funktion)
        if not fluss.params:
            continue
        for aufruf in ast.walk(funktion):
            if not (isinstance(aufruf, ast.Call) and isinstance(aufruf.func, ast.Attribute)
                    and aufruf.func.attr in DB_METHODEN and aufruf.args
                    and isinstance(aufruf.args[0], ast.Dict)):
                continue

            def besuch(e, zeile=aufruf.lineno):
                if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id in PRUEFER:
                    return
                if fluss.roh(e, zeile):
                    funde.append(f"{dateiname}:{zeile} ({funktion.name}): {ast.unparse(e)}")
                    return
                for kind in ast.iter_child_nodes(e):
                    besuch(kind)

            for wert in aufruf.args[0].values:
                besuch(wert)
    return funde


def test_kein_ungeprueftes_id_feld_mehr_in_einer_route():
    """Der Sucher aus #26 erkannte nur `find_one({"id": data.get(...`. Wanderte
    der Wert vorher in eine Variable, war er blind - an zehn Stellen, darunter
    `update_many` ueber **alle** Frachtgruppen (AUDIT.md #75). Dieser verfolgt
    den Wert durch Zuweisungen und Schleifen.

    Nur **Endpunkte** mit einem `dict`-Rumpf: Hilfsfunktionen, die ein bereits
    geladenes Dokument bekommen, sind nicht gemeint.
    """
    offen = []
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        offen += _ungepruefte_filter(datei.read_text(encoding="utf-8"), datei.name)
    assert not offen, "ungeprueftes ID-Feld:\n  " + "\n  ".join(offen)


LUECKEN = '''
@router.post("/a")
async def ueber_variable(data: dict):
    group_id = data.get("group_id")
    await db.x.update_many({"group_id": group_id}, {"$set": {}})

@router.post("/b")
async def ueber_schleife(data: dict):
    for oid in data.get("ids", []):
        await db.x.find_one({"id": oid})

@router.post("/c")
async def ueber_element(data: dict):
    for entry in data["items"]:
        await db.x.find_one({"id": entry["order_id"]})

@router.post("/d")
async def in_der_liste(data: dict):
    ids = data.get("ids") or []
    await db.x.find({"id": {"$in": ids}})

@router.post("/e")
async def geprueft(data: dict):
    group_id = as_id(data.get("group_id"))
    ids = as_ids(data.get("ids"))
    await db.x.update_many({"group_id": group_id, "id": {"$in": ids}}, {"$set": {}})
    for oid in ids:
        await db.x.find_one({"id": oid})
'''


def test_der_sucher_sieht_die_umwege():
    """Selbsttest: vier Luecken, eine geprueft. Findet er sie nicht, prueft der
    Test oben nichts mehr."""
    funde = _ungepruefte_filter(LUECKEN)
    namen = {f.split("(")[1].split(")")[0] for f in funde}
    assert namen == {"ueber_variable", "ueber_schleife", "ueber_element", "in_der_liste"}, funde


def test_der_sucher_findet_ueberhaupt_etwas():
    """Absicherung gegen einen Sucher, der aus Versehen nichts mehr prueft."""
    quelle = (BACKEND / "routes" / "warehouse.py").read_text(encoding="utf-8")
    assert quelle.count("as_id(") >= 5
    assert _route_handler(quelle), "keine Route-Handler erkannt"


# ---------------------------------------------------------------------------
# Die Endpunkte
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
    })
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


OPERATOR = {"$gt": ""}


@braucht_api
def test_wareneingang_nimmt_keinen_operator(session):
    """Der Kern: sonst haette die Ist-Menge die erste beliebige Bestellung
    getroffen."""
    r = session.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                    json={"items": [{"order_id": OPERATOR, "item_index": 0,
                                     "delivered_quantity": 999}]})
    assert r.status_code == 422, r.text


@braucht_api
def test_an_die_logistik_nimmt_keinen_operator(session):
    r = session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics",
                     timeout=TIMEOUT, json={"items": [{"order_id": OPERATOR, "item_index": 0}]})
    assert r.status_code == 422, r.text


@braucht_api
def test_nachbestellung_nimmt_keinen_operator(session):
    r = session.post(f"{BASE_URL}/api/warehouse/incoming/reorder", timeout=TIMEOUT,
                     json={"order_id": OPERATOR, "item_index": 0, "quantity": 100,
                           "target_week": 12, "target_year": 2026})
    assert r.status_code == 422, r.text


@braucht_api
def test_kw_verschieben_nimmt_keinen_operator(session):
    r = session.put(f"{BASE_URL}/api/warehouse/incoming/shift-item", timeout=TIMEOUT,
                    json={"order_id": OPERATOR, "item_index": 0,
                          "new_week": 12, "new_year": 2026})
    assert r.status_code == 422, f"Operator kam durch: {r.text}"


@braucht_api
def test_unbekannte_id_bleibt_404(session):
    """Der Waechter darf den Normalfall nicht in ein 422 drehen."""
    r = session.post(f"{BASE_URL}/api/warehouse/incoming/reorder", timeout=TIMEOUT,
                     json={"order_id": "gibt-es-nicht", "item_index": 0, "quantity": 100,
                           "target_week": 12, "target_year": 2026})
    assert r.status_code == 404, r.text


# ---------------------------------------------------------------------------
# Die Stellen aus AUDIT.md #75
# ---------------------------------------------------------------------------

NE = {"$ne": None}

STELLEN = [
    ("post", "/api/packing-items/ungroup-freight", {"freight_group_id": NE}),
    ("post", "/api/packing-items/toggle-urgent-group", {"freight_group_id": NE, "is_urgent": True}),
    ("post", "/api/packing-items/toggle-anonymous-group", {"freight_group_id": NE, "is_anonymous": True}),
    ("post", "/api/warehouse/packing/ungroup-pallet", {"pallet_group_id": NE}),
    ("put", "/api/warehouse/packing/update", {"items": [{"packing_item_id": NE, "quantity_packed": 1}]}),
    ("put", "/api/warehouse/outgoing/update-status", {"freight_id": NE, "new_status": "picked_up"}),
    ("post", "/api/purchase-orders/quick-create",
     {"customer_id": NE, "supplier_id": NE, "items": [{"article_name": "x"}]}),
    ("post", "/api/purchase-orders/combine", {"order_ids": NE}),
    ("post", "/api/sales-quotes/combine", {"quote_ids": [NE, NE]}),
    ("post", "/api/packing-items/send-to-warehouse", {"packing_item_ids": NE}),
    ("post", "/api/warehouse/packing/group-pallet", {"item_ids": [NE, NE]}),
]


@braucht_api
@pytest.mark.parametrize("methode,pfad,rumpf", STELLEN, ids=[s[1] for s in STELLEN])
def test_operator_im_rumpf_ist_ein_422(session, methode, pfad, rumpf):
    """Vorher: `{"$ne": null}` traf **alle** Gruppen bzw. den erstbesten Beleg."""
    r = getattr(session, methode)(f"{BASE_URL}{pfad}", json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 422, f"{pfad}: {r.status_code} {r.text[:200]}"


@braucht_api
def test_verrechnung_nimmt_keinen_operator(session):
    """Vorher verrechnete `{"$ne": null}` die Gutschrift mit der erstbesten
    Rechnung. Braucht eine echte Gutschrift - sonst endet der Aufruf schon an
    ihrer Suche mit 404."""
    marke = f"TEST_ID75_{os.urandom(4).hex()}"
    rechnung = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": "", "notes": marke,
        "items": [{"article_name": "TEST_ID", "quantity": 1000, "price_per_1000": 10,
                   "total_price": 10, "tax_rate": 19.0}]})
    assert rechnung.status_code in (200, 201), rechnung.text
    gs = session.post(f"{BASE_URL}/api/credit-notes", timeout=TIMEOUT, json={
        "original_invoice_id": rechnung.json()["id"], "reason": "complaint",
        "items": [{"article_name": "TEST_ID", "quantity": 1000, "price_per_1000": 10,
                   "total_price": 10, "tax_rate": 19.0}]})
    assert gs.status_code in (200, 201), gs.text
    try:
        r = session.put(f"{BASE_URL}/api/credit-notes/{gs.json()['id']}/settle", timeout=TIMEOUT,
                        json={"settlement_type": "verrechnung", "invoice_id": NE})
        assert r.status_code == 422, r.text
    finally:
        _aufraeumen(marke)


def _aufraeumen(marke):
    """Rechnung mit Gutschrift ist ueber die API nicht loeschbar (CLAUDE.md
    5.6a) - direkt ueber die Datenbank, nur ueber die Marke."""
    try:
        from pymongo import MongoClient
        client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        ids = [r["id"] for r in db.invoices.find({"notes": marke}, {"id": 1})]
        db.credit_notes.delete_many({"original_invoice_id": {"$in": ids}})
        db.invoices.delete_many({"id": {"$in": ids}})
        client.close()
    except Exception:        # pragma: no cover - Aufraeumen darf den Lauf nicht kippen
        pass
