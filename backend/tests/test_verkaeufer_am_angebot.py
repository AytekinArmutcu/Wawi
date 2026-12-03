"""
Verkaeufer am Angebot und an der AB (seit 2026-11-26, CLAUDE.md 5.11).

Bis dahin stand als „Bearbeiter" auf dem Angebots-PDF und als Kuerzel in der
Spalte „Vertreter" der Anleger (`created_by`). Bei „Einkaufsanfrage ->
Angebot" ist das der Einkaeufer, der umwandelt - nicht der Verkaeufer, der
die Anfrage des Kunden aufgenommen hat. Heute gibt es ``seller_id``:

* Verkaeufer ist, wer die Verkaufsanfrage angelegt hat; ohne sie, wer das
  Angebot anlegt; beim Duplizieren und „Als Kopie neu bestellen" der
  Kopierende; im Sammelangebot der gemeinsame Verkaeufer der Quellen, sonst
  der Zusammenfuehrende; die AB uebernimmt den des Angebots.
* Bestand ohne Feld liest den Verkaeufer nach derselben Regel; die Listen
  tun das in festen Zugriffen, nicht je Beleg.
* Das Angebots-PDF nennt den Verkaeufer als Bearbeiter.

Zwei eigene Zugaenge: V (Verkauf) legt die Verkaufsanfrage an, E (Einkauf)
wandelt um. Beide werden am Ende pseudonymisiert (das Loeschen eines
Mitarbeiters, CLAUDE.md 5.12a).
"""
import asyncio
import io
import os
import re
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from routes.helpers import verkaeufer as vk  # noqa: E402
from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402

api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt - braucht laufendes Backend")

_LAUF = uuid.uuid4().hex[:6].upper()
PASSWORT = "Verkaeufer-Test-2026!"
RECHTE = {f"can_{a}_{m}": True
          for a in ("view", "create", "edit", "delete")
          for m in ("sales", "purchase", "master_data")}


# ---------------------------------------------------------------------------
# Der Batch-Helfer: feste Zahl von Zugriffen, egal wie viele Belege
# ---------------------------------------------------------------------------

class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def __aiter__(self):
        self._it = iter(self._docs)
        return self

    async def __anext__(self):
        try:
            return next(self._it)
        except StopIteration:
            raise StopAsyncIteration

    async def to_list(self, _n):
        return list(self._docs)


class _Sammlung:
    def __init__(self, docs, zaehler, name):
        self.docs, self.zaehler, self.name = docs, zaehler, name

    def find(self, filter_, _projektion=None):
        self.zaehler[self.name] = self.zaehler.get(self.name, 0) + 1
        ids = set(filter_["id"]["$in"])
        return _Cursor(d for d in self.docs if d["id"] in ids)


class _Db:
    def __init__(self, **sammlungen):
        self.zaehler = {}
        for name, docs in sammlungen.items():
            setattr(self, name, _Sammlung(docs, self.zaehler, name))


def _fake_db():
    return _Db(
        sales_inquiries=[{"id": f"va{i}", "created_by": f"v{i}"} for i in range(50)],
        purchase_inquiries=[{"id": f"ea{i}", "sales_inquiry_id": f"va{i}"} for i in range(50)]
        + [{"id": "ea-ohne", "sales_inquiry_id": None}],
        sales_quotes=[],
    )


def test_wirksamer_verkaeufer_in_festen_zugriffen():
    angebote = (
        [{"id": f"a{i}", "inquiry_id": f"va{i}", "created_by": "e"} for i in range(20)]
        + [{"id": f"b{i}", "purchase_inquiry_id": f"ea{i}", "created_by": "e"} for i in range(20, 40)]
        + [{"id": "c", "seller_id": "gesetzt", "inquiry_id": "va1", "created_by": "e"},
           {"id": "d", "created_by": "anleger"},
           {"id": "f", "purchase_inquiry_id": "ea-ohne", "created_by": "umwandler"},
           {"id": "g", "inquiry_id": "va-weg", "created_by": "anleger2"}]
    )
    db = _fake_db()
    ergebnis = asyncio.run(vk.wirksame_verkaeufer(db, angebote))
    assert db.zaehler == {"purchase_inquiries": 1, "sales_inquiries": 1}
    assert ergebnis["a3"] == "v3" and ergebnis["b25"] == "v25"
    assert ergebnis["c"] == "gesetzt"          # das Feld geht vor
    assert ergebnis["d"] == "anleger"          # ohne Anfrage der Anleger
    assert ergebnis["f"] == "umwandler"        # EA ohne Verkaufsanfrage
    assert ergebnis["g"] == "anleger2"         # Anfrage nicht mehr da


def test_ab_verkaeufer_in_festen_zugriffen():
    db = _fake_db()
    db.sales_quotes.docs = [{"id": f"q{i}", "inquiry_id": f"va{i}", "created_by": "e"} for i in range(30)]
    abs_ = ([{"id": f"ab{i}", "sales_quote_id": f"q{i}", "created_by": "e"} for i in range(30)]
            + [{"id": "x", "seller_id": "fest", "sales_quote_id": "q1"},
               {"id": "y", "created_by": "ohne-angebot"}])
    ergebnis = asyncio.run(vk.wirksame_ab_verkaeufer(db, abs_))
    assert db.zaehler == {"sales_quotes": 1, "sales_inquiries": 1}
    assert ergebnis["ab7"] == "v7" and ergebnis["x"] == "fest" and ergebnis["y"] == "ohne-angebot"


def test_ohne_offene_belege_kein_zugriff():
    db = _fake_db()
    asyncio.run(vk.wirksame_verkaeufer(db, [{"id": "a", "seller_id": "s"}]))
    assert db.zaehler == {}


# ---------------------------------------------------------------------------
# Hilfen fuer die API-Tests
# ---------------------------------------------------------------------------

def _ok(r):
    assert r.status_code in (200, 201), f"{r.request.method} {r.url}: {r.status_code} {r.text[:300]}"
    return r.json()


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    d = Testdaten(sitzung(), "TEST_Verkaeufer")
    yield d
    d.aufraeumen()


def _zugang(daten, vorname, nachname, rechte=RECHTE):
    email = f"{vorname.lower()}-{uuid.uuid4().hex[:6]}@verkaeufer-test.example.com"
    nutzer = _ok(daten.s.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": vorname, "last_name": nachname, "permissions": rechte}))
    daten.merken(f"/api/users/{nutzer['id']}")
    s = requests.Session()
    login = _ok(s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PASSWORT},
                       timeout=TIMEOUT))
    s.headers["Authorization"] = f"Bearer {login['access_token']}"
    return {"id": nutzer["id"], "email": email, "name": f"{vorname} {nachname}", "s": s}


@pytest.fixture(scope="module")
def leute(daten):
    """Zuerst angelegt, also zuletzt abgeraeumt: erst die Belege, dann die Zugaenge."""
    v = _zugang(daten, "Vera", f"Verkauf{_LAUF}")
    e = _zugang(daten, "Emil", f"Einkauf{_LAUF}")
    login = _ok(requests.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}))
    admin_id = login["user"]["id"]
    return {"V": v, "E": e, "admin": admin_id}


def _lieferant_und_position(daten, **felder):
    lieferant = daten.lieferant()
    position = daten.position(daten.artikel(), supplier_id=lieferant["id"],
                              supplier_name=lieferant["name"], **felder)
    return lieferant, position


def _va_als(daten, wer, kunde, position):
    va = _ok(wer["s"].post(f"{BASE_URL}/api/sales-inquiries", timeout=TIMEOUT,
                           json={"customer_id": kunde["id"], "items": [position]}))
    daten.merken(f"/api/sales-inquiries/{va['id']}")
    return va


def _quote(daten, qid):
    return daten.lesen(f"/api/sales-quotes/{qid}")


def _roh(sammlung, beleg_id):
    from pymongo import MongoClient
    if not os.environ.get("MONGO_URL"):
        pytest.skip("MONGO_URL fehlt")
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
    return client, client[os.environ.get("DB_NAME", "business_central")][sammlung]


def _pdf_text(daten, pfad):
    r = daten.s.get(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
    assert r.status_code == 200 and r.content.startswith(b"%PDF"), r.text[:300]
    PyPDF2 = pytest.importorskip("PyPDF2")
    text = " ".join(s.extract_text() or "" for s in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    return re.sub(r"\s+", "", text)


@pytest.fixture(scope="module")
def ea_angebot(daten, leute):
    """V legt die Verkaufsanfrage an und gibt sie in den Einkauf; E pflegt
    die Einkaufsanfrage und wandelt sie in ein Angebot."""
    v, e = leute["V"], leute["E"]
    kunde = daten.kunde()
    _, position = _lieferant_und_position(daten, quantity=10000)
    va = _va_als(daten, v, kunde, position)
    ea_id = _ok(v["s"].post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-purchase",
                            timeout=TIMEOUT))["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    ea = _ok(e["s"].get(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", timeout=TIMEOUT))
    ea["items"][0].update(purchase_price_per_1000=70.0, sales_price_per_1000=100.0,
                          delivery_time_min=3, delivery_time_max=4)
    _ok(e["s"].put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": ea["items"]},
                   timeout=TIMEOUT))
    qid = _ok(e["s"].post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/convert-to-quote",
                          timeout=TIMEOUT))["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")
    return {"kunde": kunde, "va": va, "quote_id": qid}


# ---------------------------------------------------------------------------
# Die Wege zum Angebot
# ---------------------------------------------------------------------------

@api
def test_verkaufsanfrage_zum_angebot_durch_v(daten, leute):
    v = leute["V"]
    va = _va_als(daten, v, daten.kunde(), daten.position(daten.artikel()))
    qid = _ok(v["s"].post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-quote",
                          timeout=TIMEOUT))["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")
    angebot = _quote(daten, qid)
    assert (angebot["seller_id"], angebot["created_by"]) == (v["id"], v["id"])
    assert angebot["seller_name"] == v["name"]


@api
def test_umwandeln_durch_den_einkauf_verkaeufer_bleibt_v(daten, leute, ea_angebot):
    angebot = _quote(daten, ea_angebot["quote_id"])
    assert angebot["seller_id"] == leute["V"]["id"]
    assert angebot["created_by"] == leute["E"]["id"]
    assert angebot["seller_name"] == leute["V"]["name"]


@api
def test_pdf_nennt_den_verkaeufer(daten, leute, ea_angebot):
    text = _pdf_text(daten, f"/api/sales-quotes/{ea_angebot['quote_id']}/pdf")
    v, e = leute["V"], leute["E"]
    assert f"Bearbeiter:{v['name'].replace(' ', '')}" in text, text[:800]
    assert v["email"] in text
    assert text.count(v["name"].replace(" ", "")) >= 2, "Kopf und Unterschrift"
    assert e["name"].replace(" ", "") not in text and e["email"] not in text


@api
def test_direktanlage(daten, leute):
    v, e = leute["V"], leute["E"]
    kunde = daten.kunde()
    ohne = _ok(e["s"].post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "items": [daten.position(daten.artikel())]}))
    daten.merken(f"/api/sales-quotes/{ohne['id']}")
    assert _quote(daten, ohne["id"])["seller_id"] == e["id"]

    mit = _ok(e["s"].post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "seller_id": v["id"],
        "items": [daten.position(daten.artikel())]}))
    daten.merken(f"/api/sales-quotes/{mit['id']}")
    angebot = _quote(daten, mit["id"])
    assert (angebot["seller_id"], angebot["created_by"]) == (v["id"], e["id"])

    for falsch in ("gibt-es-nicht", {"$ne": None}):
        r = e["s"].post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
            "customer_id": kunde["id"], "seller_id": falsch,
            "items": [daten.position(daten.artikel())]})
        assert r.status_code == 422, r.text


@api
def test_duplizieren_durch_e_macht_e_zum_verkaeufer(daten, leute, ea_angebot):
    """Das Formular schickt die Kopie mit dem angemeldeten Nutzer als
    Verkaeufer; ohne Angabe gilt ohnehin der Kopierende."""
    e = leute["E"]
    original = _quote(daten, ea_angebot["quote_id"])
    for rumpf_zusatz in ({}, {"seller_id": e["id"]}):
        kopie = _ok(e["s"].post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
            "customer_id": original["customer_id"], "copied_from_quote_id": original["id"],
            "items": [{k: v for k, v in p.items() if k not in ("id", "variants")}
                      for p in original["items"]], **rumpf_zusatz}))
        daten.merken(f"/api/sales-quotes/{kopie['id']}")
        assert _quote(daten, kopie["id"])["seller_id"] == e["id"]


@api
def test_kopie_fuer_neue_bestellung_durch_e(daten, leute):
    v, e = leute["V"], leute["E"]
    va = _va_als(daten, v, daten.kunde(), _lieferant_und_position(
        daten, purchase_price_per_1000=80.0)[1])
    qid = _ok(v["s"].post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-quote",
                          timeout=TIMEOUT))["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")
    daten.freigeben(qid)
    daten.bestellen(qid)
    kopie = _ok(e["s"].post(f"{BASE_URL}/api/sales-quotes/{qid}/copy-for-new-order", timeout=TIMEOUT))
    daten.merken(f"/api/sales-quotes/{kopie['id']}")
    assert _quote(daten, kopie["id"])["seller_id"] == e["id"]
    assert _quote(daten, qid)["seller_id"] == v["id"], "das Original bleibt"


@api
def test_sammelangebot(daten, leute):
    v, e = leute["V"], leute["E"]
    kunde = daten.kunde()
    quellen = []
    for _ in range(2):
        va = _va_als(daten, v, kunde, daten.position(daten.artikel()))
        qid = _ok(v["s"].post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-quote",
                              timeout=TIMEOUT))["quote_id"]
        daten.merken(f"/api/sales-quotes/{qid}")
        quellen.append(qid)
    gleich = _ok(e["s"].post(f"{BASE_URL}/api/sales-quotes/combine", timeout=TIMEOUT,
                             json={"quote_ids": quellen}))
    sid = gleich.get("id") or gleich.get("quote_id")
    daten.merken(f"/api/sales-quotes/{sid}")
    assert _quote(daten, sid)["seller_id"] == v["id"], "gemeinsamer Verkaeufer"

    eigen = _ok(e["s"].post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "items": [daten.position(daten.artikel())]}))
    daten.merken(f"/api/sales-quotes/{eigen['id']}")
    va = _va_als(daten, v, kunde, daten.position(daten.artikel()))
    von_v = _ok(v["s"].post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-quote",
                            timeout=TIMEOUT))["quote_id"]
    daten.merken(f"/api/sales-quotes/{von_v}")
    gemischt = _ok(daten.s.post(f"{BASE_URL}/api/sales-quotes/combine", timeout=TIMEOUT,
                                json={"quote_ids": [eigen["id"], von_v]}))
    sid = gemischt.get("id") or gemischt.get("quote_id")
    daten.merken(f"/api/sales-quotes/{sid}")
    assert _quote(daten, sid)["seller_id"] == leute["admin"], "der Zusammenfuehrende"


# ---------------------------------------------------------------------------
# AB
# ---------------------------------------------------------------------------

@api
def test_ab_aus_dem_angebot_uebernimmt_v(daten, leute):
    v, e = leute["V"], leute["E"]
    va = _va_als(daten, v, daten.kunde(), daten.position(daten.artikel()))
    qid = _ok(v["s"].post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-quote",
                          timeout=TIMEOUT))["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")
    ab_id = _ok(e["s"].post(f"{BASE_URL}/api/sales-quotes/{qid}/convert-to-confirmation",
                            timeout=TIMEOUT))["confirmation_id"]
    daten.merken(f"/api/order-confirmations/{ab_id}")
    ab = daten.lesen(f"/api/order-confirmations/{ab_id}")
    assert (ab["seller_id"], ab["seller_name"], ab["created_by"]) == (v["id"], v["name"], e["id"])


@api
def test_ab_ueber_bestellt_uebernimmt_v(daten, leute, ea_angebot):
    kette = daten.bestellt(angebot=_quote(daten, ea_angebot["quote_id"]))
    ab = daten.lesen(f"/api/order-confirmations/{kette['ab']['id']}")
    assert ab["seller_id"] == leute["V"]["id"]
    liste = _ok(daten.s.get(f"{BASE_URL}/api/order-confirmations",
                            params={"q": ab["confirmation_number"]}, timeout=TIMEOUT))
    assert [(a["id"], a["seller_id"], a["seller_name"]) for a in liste] \
        == [(ab["id"], leute["V"]["id"], leute["V"]["name"])]


# ---------------------------------------------------------------------------
# Bestand ohne Feld
# ---------------------------------------------------------------------------

@api
def test_altbestand_ohne_feld_liest_den_verkaeufer(daten, leute):
    v, e = leute["V"], leute["E"]
    _, position = _lieferant_und_position(daten, quantity=10000)
    va = _va_als(daten, v, daten.kunde(), position)
    ea_id = _ok(v["s"].post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-purchase",
                            timeout=TIMEOUT))["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    ea = daten.lesen(f"/api/purchase-inquiries/{ea_id}")
    ea["items"][0].update(purchase_price_per_1000=70.0, delivery_time_min=3, delivery_time_max=4)
    _ok(daten.s.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": ea["items"]},
                    timeout=TIMEOUT))
    qid = _ok(e["s"].post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/convert-to-quote",
                          timeout=TIMEOUT))["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")
    ab_id = _ok(e["s"].post(f"{BASE_URL}/api/sales-quotes/{qid}/convert-to-confirmation",
                            timeout=TIMEOUT))["confirmation_id"]
    daten.merken(f"/api/order-confirmations/{ab_id}")

    client, angebote = _roh("sales_quotes", qid)
    try:
        abs_ = client[os.environ.get("DB_NAME", "business_central")]["order_confirmations"]
        # Wie vor 2026-11-26: kein Feld, und auch kein `inquiry_id` - nur der
        # Weg ueber die Einkaufsanfrage bleibt.
        angebote.update_one({"id": qid}, {"$unset": {"seller_id": "", "inquiry_id": ""}})
        abs_.update_one({"id": ab_id}, {"$unset": {"seller_id": ""}})

        angebot = _quote(daten, qid)
        assert angebot["seller_id"] == v["id"] and angebot["seller_name"] == v["name"]
        nummer = angebot["quote_number"]
        liste = _ok(daten.s.get(f"{BASE_URL}/api/sales-quotes", params={"q": nummer}, timeout=TIMEOUT))
        assert [(a["seller_id"], a["seller_name"]) for a in liste] == [(v["id"], v["name"])]
        ab = daten.lesen(f"/api/order-confirmations/{ab_id}")
        assert ab["seller_id"] == v["id"]

        # Lesen schreibt nichts; Speichern eines anderen Feldes auch nicht.
        _ok(daten.s.put(f"{BASE_URL}/api/sales-quotes/{qid}",
                        json={**angebot, "notes": "nur Notiz"}, timeout=TIMEOUT))
        assert "seller_id" not in angebote.find_one({"id": qid})
        assert "seller_id" not in abs_.find_one({"id": ab_id})
    finally:
        client.close()


# ---------------------------------------------------------------------------
# Aendern, Rechte, Auskunft
# ---------------------------------------------------------------------------

@api
def test_aendern_gueltig_unbekannt_deaktiviert(daten, leute):
    v, e = leute["V"], leute["E"]
    angebot = daten.angebot()
    pfad = f"{BASE_URL}/api/sales-quotes/{angebot['id']}"
    _ok(daten.s.put(pfad, json={"seller_id": v["id"]}, timeout=TIMEOUT))
    gelesen = _quote(daten, angebot["id"])
    assert (gelesen["seller_id"], gelesen["seller_name"]) == (v["id"], v["name"])
    # `seller_name` ist nur Anzeige - ein mitgeschickter Name aendert nichts.
    _ok(daten.s.put(pfad, json={"seller_name": "Erfunden"}, timeout=TIMEOUT))
    assert _quote(daten, angebot["id"])["seller_name"] == v["name"]

    for falsch in ("gibt-es-nicht", {"$ne": None}, ""):
        r = daten.s.put(pfad, json={"seller_id": falsch}, timeout=TIMEOUT)
        assert r.status_code == 422, (falsch, r.text)

    weg = _zugang(daten, "Dora", f"Deaktiviert{_LAUF}")
    _ok(daten.s.put(f"{BASE_URL}/api/users/{weg['id']}", json={"is_active": False}, timeout=TIMEOUT))
    r = daten.s.put(pfad, json={"seller_id": weg["id"]}, timeout=TIMEOUT)
    assert r.status_code == 422, r.text
    assert _quote(daten, angebot["id"])["seller_id"] == v["id"]

    # Steht der Verkaeufer schon, laesst ein deaktivierter das Speichern
    # anderer Felder zu: der unveraenderte Wert wird nicht geprueft.
    _ok(daten.s.put(pfad, json={"seller_id": e["id"]}, timeout=TIMEOUT))
    _ok(daten.s.put(f"{BASE_URL}/api/users/{e['id']}", json={"is_active": False}, timeout=TIMEOUT))
    try:
        stand = _quote(daten, angebot["id"])
        _ok(daten.s.put(pfad, json={**stand, "notes": "weiter speicherbar"}, timeout=TIMEOUT))
    finally:
        _ok(daten.s.put(f"{BASE_URL}/api/users/{e['id']}", json={"is_active": True}, timeout=TIMEOUT))


@api
def test_rechte(daten, leute):
    nur_lesen = _zugang(daten, "Lea", f"Lesen{_LAUF}", rechte={"can_view_sales": True})
    angebot = daten.angebot()
    r = nur_lesen["s"].put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}",
                           json={"seller_id": leute["V"]["id"]}, timeout=TIMEOUT)
    assert r.status_code == 403, r.text
    # Wer bearbeiten darf, darf ihn aendern.
    _ok(leute["E"]["s"].put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}",
                            json={"seller_id": leute["V"]["id"]}, timeout=TIMEOUT))


@api
def test_auskunft_nennt_das_verkaufte_angebot(daten, leute, ea_angebot):
    nummer = _quote(daten, ea_angebot["quote_id"])["quote_number"]
    r = daten.s.get(f"{BASE_URL}/api/users/{leute['V']['id']}/export", timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    assert nummer in r.text, "V hat das Angebot nicht angelegt, aber verkauft"
