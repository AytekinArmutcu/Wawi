"""
Die Glocke im Kopf (seit 2026-12-03): ``GET /dashboard/glocke`` liefert die
dringenden Aufgaben aus den Dashboards je Bereich (`dashboard_bereiche.GLOCKE`).

* **ohne Datenbank** - die Liste der Schlüssel gegen ``BEREICHE``, Rechte,
  Nullen, Summe, „nur meine“ nur im Verkauf und eine Zahl, die wirft;
* **gegen die API** - Rechte mit Mitarbeitern (nie 403), dieselben Zahlen wie
  das Dashboard, „nur meine“ im Verkauf.
"""
import asyncio
import logging
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from _testdaten import Testdaten, sitzung  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
PASSWORT = "Glocke-Test-" + uuid.uuid4().hex[:10]
TIMEOUT = 120

#: Mit dem Nutzer abgestimmt (Variante B) - genau diese Schlüssel.
ABGESTIMMT = {
    "verkauf": ("angebote_nachfassen", "freigegeben_ohne_ab", "lagerware_nicht_ausgelagert"),
    "einkauf": ("freigegeben_nicht_bestellt", "lieferungen_ueberfaellig", "bestellentwuerfe",
                "lagerware_unter_mindestbestand"),
    "buchhaltung": ("versendet_nicht_berechnet", "ueberfaellige_rechnungen",
                    "eingangsrechnungen_faellig"),
    "lager": ("erfasst_nicht_an_logistik", "bereit_zur_abholung"),
}
ALLE_SCHLUESSEL = {s for liste in ABGESTIMMT.values() for s in liste}


def _modul():
    from services import dashboard_bereiche
    return dashboard_bereiche


# ===========================================================================
# Ohne Datenbank
# ===========================================================================

def test_die_abgestimmten_schluessel():
    m = _modul()
    assert m.GLOCKE == ABGESTIMMT
    for name, schluessel in m.GLOCKE.items():
        eintraege = m.glocken_eintraege(name)
        assert tuple(e.schluessel for e in eintraege) == schluessel
        for e in eintraege:
            assert e in m.BEREICHE[name].zu_erledigen, "dieselbe Zeile wie im Dashboard"


def test_route_ohne_403():
    import inspect

    from routes import dashboard

    quelle = inspect.getsource(dashboard.get_dashboard_glocke)
    assert "HTTPException" not in quelle and "403" not in quelle.replace("Nie 403", "")


def _attrappe(monkeypatch, gerufen: list):
    """Kleine Tabelle: je Bereich zwei bis drei Einträge mit festen Zahlen."""
    m = _modul()

    def zahl(schluessel, anzahl, betrag=None):
        async def rechnen(k):
            gerufen.append((schluessel, k.nur_meine))
            return {"anzahl": anzahl, "betrag": betrag, "hinweis": f"h-{schluessel}"}
        return rechnen

    async def kaputt(_k):
        raise RuntimeError("Datenbank kurz weg")

    E = m.Eintrag
    tabelle = {
        "verkauf": m.Bereich(rechte=("can_view_sales",), zu_erledigen=(
            E("v_eins", "V eins", ("can_view_sales",), zahl("v_eins", 2, 10.004)),
            E("v_null", "V null", ("can_view_sales",), zahl("v_null", 0)),
            E("v_nicht_in_glocke", "V", ("can_view_sales",), zahl("v_nicht_in_glocke", 9)),
        )),
        "einkauf": m.Bereich(rechte=("can_view_purchase",), zu_erledigen=(
            E("e_kaputt", "E kaputt", ("can_view_purchase",), kaputt),
            E("e_drei", "E drei", ("can_view_purchase",), zahl("e_drei", 3)),
        )),
        "buchhaltung": m.Bereich(rechte=("can_view_accounting",), zu_erledigen=(
            E("b_null", "B null", ("can_view_accounting",), zahl("b_null", 0)),
        )),
        "lager": m.Bereich(rechte=("can_view_stock", "can_view_logistics"), zu_erledigen=(
            E("l_lager", "L lager", ("can_view_stock",), zahl("l_lager", 1)),
            E("l_logistik", "L logistik", ("can_view_logistics",), zahl("l_logistik", 4)),
        )),
    }
    for name, bereich_ in tabelle.items():
        monkeypatch.setitem(m.BEREICHE, name, bereich_)
    monkeypatch.setattr(m, "GLOCKE", {
        "verkauf": ("v_null", "v_eins"),
        "einkauf": ("e_drei", "e_kaputt"),
        "buchhaltung": ("b_null",),
        "lager": ("l_logistik", "l_lager"),
    })
    return m


def _glocke(m, *, ist_admin=False, rechte=(), nur_meine=False):
    return asyncio.run(m.glocke(None, nutzer_id="u1", ist_admin=ist_admin,
                                darf=lambda r: ist_admin or r in rechte, nur_meine=nur_meine))


def test_rechte_nullen_summe_und_fehler(monkeypatch, caplog):
    gerufen = []
    m = _attrappe(monkeypatch, gerufen)
    with caplog.at_level(logging.WARNING):
        antwort = _glocke(m, ist_admin=True, nur_meine=True)

    assert [b["bereich"] for b in antwort["bereiche"]] == ["verkauf", "einkauf", "lager"], \
        "Reihenfolge wie die Reiter, Buchhaltung ohne Aufgabe fehlt"
    verkauf, einkauf, lager = antwort["bereiche"]
    assert verkauf["eintraege"] == [{"schluessel": "v_eins", "titel": "V eins", "anzahl": 2,
                                     "betrag": 10.0, "hinweis": "h-v_eins"}]
    assert [z["schluessel"] for z in einkauf["eintraege"]] == ["e_drei"], "kaputt fehlt"
    assert [z["schluessel"] for z in lager["eintraege"]] == ["l_logistik", "l_lager"], \
        "Reihenfolge aus GLOCKE"
    assert antwort["anzahl"] == 2 + 3 + 4 + 1
    assert antwort["nur_meine"] is True
    assert "v_nicht_in_glocke" not in {s for s, _ in gerufen}, "nur Schlüssel der Glocke"
    assert "e_kaputt" in caplog.text and "RuntimeError" in caplog.text

    # „Nur meine“ wirkt nur im Verkauf.
    wirkung = dict(gerufen)
    assert wirkung["v_eins"] is True and wirkung["e_drei"] is False
    assert wirkung["l_lager"] is False


def test_ohne_recht_leer(monkeypatch):
    m = _attrappe(monkeypatch, [])
    antwort = _glocke(m)
    assert antwort["bereiche"] == [] and antwort["anzahl"] == 0
    assert antwort["nur_meine"] is False and antwort["stand"]


def test_nur_erlaubte_bereiche_und_zeilen(monkeypatch):
    gerufen = []
    m = _attrappe(monkeypatch, gerufen)
    antwort = _glocke(m, rechte=("can_view_sales",))
    assert [b["bereich"] for b in antwort["bereiche"]] == ["verkauf"]
    assert antwort["anzahl"] == 2
    assert {s for s, _ in gerufen} == {"v_eins", "v_null"}, "nichts anderes wird gerechnet"

    antwort = _glocke(m, rechte=("can_view_logistics",))
    assert antwort["bereiche"] == [{"bereich": "lager", "eintraege": [
        {"schluessel": "l_logistik", "titel": "L logistik", "anzahl": 4, "betrag": None,
         "hinweis": "h-l_logistik"}]}], "Lagerzeile braucht can_view_stock"


# ===========================================================================
# Gegen die API
# ===========================================================================

@pytest.fixture(scope="module")
def admin():
    s = sitzung()
    angelegt = []
    yield s, angelegt
    for nutzer_id in angelegt:
        s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=30)


def _mitarbeiter(admin, rechte: dict):
    s, angelegt = admin
    email = f"glocke-{uuid.uuid4().hex[:8]}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": "Glocke", "last_name": "Test", "permissions": rechte,
    }, timeout=30)
    assert r.status_code in (200, 201), r.text
    angelegt.append(r.json()["id"])
    m = requests.Session()
    r = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PASSWORT},
               timeout=30)
    assert r.status_code == 200, r.text
    m.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return m


def _glocke_api(s, **params) -> dict:
    r = s.get(f"{BASE_URL}/api/dashboard/glocke", params=params, timeout=TIMEOUT)
    assert r.status_code == 200, f"{r.status_code} {r.text[:300]}"
    antwort = r.json()
    assert set(antwort) == {"stand", "nur_meine", "anzahl", "bereiche"}
    return antwort


def _zeilen(antwort) -> dict:
    return {z["schluessel"]: z for b in antwort["bereiche"] for z in b["eintraege"]}


def _pruefe_form(antwort):
    summe = 0
    for b in antwort["bereiche"]:
        assert b["eintraege"], f"{b['bereich']}: leerer Bereich gehört nicht in die Antwort"
        for z in b["eintraege"]:
            assert set(z) == {"schluessel", "titel", "anzahl", "betrag", "hinweis"}
            assert z["schluessel"] in ABGESTIMMT[b["bereich"]]
            assert isinstance(z["anzahl"], int) and z["anzahl"] > 0
            summe += z["anzahl"]
    assert antwort["anzahl"] == summe


@pytest.fixture
def daten():
    d = Testdaten(sitzung(), "TEST_Glocke")
    yield d
    d.aufraeumen()


def _freigegebenes_angebot(d):
    lieferant = d.lieferant()
    position = d.position(d.artikel(), purchase_price_per_1000=80.0,
                          supplier_id=lieferant["id"], supplier_name=lieferant["name"])
    angebot = d.angebot(positionen=[position])
    d.freigeben(angebot["id"])
    return angebot


@braucht_api
def test_ohne_jedes_recht_leer_nicht_403(admin):
    m = _mitarbeiter(admin, {})
    for nur_meine in ("true", "false"):
        antwort = _glocke_api(m, nur_meine=nur_meine)
        assert antwort["bereiche"] == [] and antwort["anzahl"] == 0


@braucht_api
def test_nur_verkauf_sieht_nur_verkauf_und_nur_meine(admin, daten):
    _freigegebenes_angebot(daten)  # Verkauf: freigegeben ohne AB, Einkauf: nicht bestellt
    verkaeuferin = _mitarbeiter(admin, {"can_view_sales": True})

    alle = _glocke_api(verkaeuferin, nur_meine="false")
    _pruefe_form(alle)
    assert alle["nur_meine"] is False
    assert [b["bereich"] for b in alle["bereiche"]] == ["verkauf"]
    assert alle["anzahl"] >= 1 and "freigegeben_ohne_ab" in _zeilen(alle)

    meine = _glocke_api(verkaeuferin, nur_meine="true")
    _pruefe_form(meine)
    assert meine["nur_meine"] is True
    assert meine["bereiche"] == [] and meine["anzahl"] == 0, "das Angebot gehört dem Admin"

    s, _ = admin
    beim_admin = _glocke_api(s, nur_meine="true")
    assert "freigegeben_ohne_ab" in _zeilen(beim_admin), "der Admin hat es angelegt"
    assert "freigegeben_nicht_bestellt" in _zeilen(beim_admin), \
        "„nur meine“ wirkt nicht im Einkauf"


@braucht_api
def test_dieselben_zahlen_wie_das_dashboard(admin, daten):
    _freigegebenes_angebot(daten)
    s, _ = admin
    for nur_meine in ("true", "false"):
        antwort = _glocke_api(s, nur_meine=nur_meine)
        _pruefe_form(antwort)
        reihenfolge = [b["bereich"] for b in antwort["bereiche"]]
        assert reihenfolge == [n for n in ("verkauf", "einkauf", "buchhaltung", "lager")
                               if n in reihenfolge]
        zeilen = _zeilen(antwort)
        assert set(zeilen) <= ALLE_SCHLUESSEL
        for name, schluessel in ABGESTIMMT.items():
            params = {"nur_meine": nur_meine} if name == "verkauf" else {}
            r = s.get(f"{BASE_URL}/api/dashboard/bereich/{name}", params=params, timeout=TIMEOUT)
            assert r.status_code == 200, r.text
            dashboard = {z["schluessel"]: z for z in r.json()["zu_erledigen"]}
            for key in schluessel:
                if dashboard[key]["anzahl"] > 0:
                    assert zeilen[key] == dashboard[key], key
                else:
                    assert key not in zeilen, f"{key}: Null gehört nicht in die Glocke"


@braucht_api
def test_lager_mitarbeiter(admin):
    lager = _mitarbeiter(admin, {"can_view_stock": True})
    antwort = _glocke_api(lager)
    _pruefe_form(antwort)
    assert {b["bereich"] for b in antwort["bereiche"]} <= {"lager"}
    logistik = _mitarbeiter(admin, {"can_view_logistics": True})
    antwort = _glocke_api(logistik)
    assert antwort["bereiche"] == [], "beide Lager-Aufgaben brauchen can_view_stock"
