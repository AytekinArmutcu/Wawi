"""Kundenliste seitenweise: Namenssortierung und Suche am Server (2026-11-24).

`GET /customers` lieferte bis dahin hoechstens 2.000 Kunden, neueste zuerst,
und die Seite suchte im Browser. Mit ueber 2.200 Kunden aus dem Altsystem
fehlten die aeltesten. Jetzt blaettert die Kundenliste in Seiten zu 50, nach
Name A-Z (`sortierung=name`), und sucht am Server - auch in Ort, PLZ und den
Mailadressen (CLAUDE.md §5.10).

Alle Testkunden tragen ein gemeinsames Praefix; gesucht wird mit `q=<Praefix>`,
damit fremde Daten der Datenbank nicht stoeren.
"""
import uuid

import pytest

from tests._testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

API = f"{BASE_URL}/api"


@pytest.fixture
def daten():
    d = Testdaten(sitzung(), "TEST_Kundenliste")
    yield d
    d.aufraeumen()


def _praefix() -> str:
    return f"KL{uuid.uuid4().hex[:8]}"


def _anschrift(ort="Berlin", plz="10115"):
    return {"address_type": "billing", "street": "Teststr. 1",
            "postal_code": plz, "city": ort, "country": "DE"}


def _liste(d, **params):
    r = d.s.get(f"{API}/customers", params=params, timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    return r


def _ids(antwort):
    return [k["id"] for k in antwort.json()]


# ---------------------------------------------------------------------------
# Sortierung
# ---------------------------------------------------------------------------

def test_name_sortiert_deutsch_ohne_gross_klein_und_faellt_auf_die_person(daten):
    p = _praefix()
    # In Binaersortierung stuende "Ä" hinter "z" und "b" hinter "C"; leere
    # Firma (leer, nur Leerzeichen, None) faellt auf "Nachname Vorname".
    angelegt = {
        "zeller": daten.kunde(company=f"{p} zeller", billing_address=_anschrift()),
        "dorn": daten.kunde(company="", first_name="Erika", last_name=f"{p} Dorn"),
        "aermel": daten.kunde(company=f"{p} Ärmel GmbH"),
        "clausen": daten.kunde(company=f"{p} Clausen"),
        "esser": daten.kunde(company="   ", first_name="Max", last_name=f"{p} Esser"),
        "baecker": daten.kunde(company=f"{p} bäcker"),
        "fuchs": daten.kunde(company=None, first_name="Udo", last_name=f"{p} Fuchs"),
    }
    erwartet = [angelegt[k]["id"] for k in
                ("aermel", "baecker", "clausen", "dorn", "esser", "fuchs", "zeller")]
    assert _ids(_liste(daten, q=p, sortierung="name")) == erwartet


def test_vorgabe_bleibt_neueste_zuerst(daten):
    p = _praefix()
    erster = daten.kunde(company=f"{p} Anton")
    zweiter = daten.kunde(company=f"{p} Zora")
    dritter = daten.kunde(company=f"{p} Berta")
    erwartet = [dritter["id"], zweiter["id"], erster["id"]]
    assert _ids(_liste(daten, q=p)) == erwartet
    assert _ids(_liste(daten, q=p, sortierung="neueste")) == erwartet


def test_unbekannte_sortierung_ist_422(daten):
    r = daten.s.get(f"{API}/customers", params={"sortierung": "zufall"}, timeout=TIMEOUT)
    assert r.status_code == 422


def test_inaktiver_kunde_bleibt_in_der_namensliste(daten):
    p = _praefix()
    k = daten.kunde(company=f"{p} Ruhend")
    r = daten.s.put(f"{API}/customers/{k['id']}",
                    json={**{f: k[f] for f in ("company", "first_name", "last_name")},
                          "is_active": False}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    treffer = _liste(daten, q=p, sortierung="name").json()
    assert [t["id"] for t in treffer] == [k["id"]]
    assert treffer[0]["is_active"] is False


# ---------------------------------------------------------------------------
# Suche
# ---------------------------------------------------------------------------

def test_suche_findet_ort_und_plz_der_rechnungsanschrift(daten):
    p = _praefix()
    plz = f"9{uuid.uuid4().int % 10000:04d}"
    k = daten.kunde(company=f"{p} Ortskunde", billing_address=_anschrift(f"{p}stadt", plz))
    assert k["id"] in _ids(_liste(daten, q=f"{p}STADT"))
    assert k["id"] in _ids(_liste(daten, q=plz, sortierung="name", limit=500))
    assert _ids(_liste(daten, q=f"{plz} {p}stadt")) == [k["id"]]


def test_suche_findet_stammadressen_und_ansprechpartner(daten):
    p = _praefix().lower()
    ab = daten.kunde(email_order_confirmation=f"ab-{p}@kunde-test.example.com")
    rg = daten.kunde(email_invoices=f"rg-{p}@kunde-test.example.com")
    ap = daten.kunde(contacts=[{"first_name": "Erika", "last_name": "Muster",
                                "function": "buyer",
                                "email": f"einkauf-{p}@kunde-test.example.com"}])
    assert set(_ids(_liste(daten, q=f"ab-{p}"))) == {ab["id"]}
    assert set(_ids(_liste(daten, q=f"rg-{p}"))) == {rg["id"]}
    assert set(_ids(_liste(daten, q=f"einkauf-{p}"))) == {ap["id"]}


def test_suche_mit_zwei_woertern_verlangt_beide(daten):
    p = _praefix()
    dortmund = daten.kunde(company=f"{p}-Müller GmbH", billing_address=_anschrift(f"{p}-Dortmund"))
    daten.kunde(company=f"{p}-Müller KG", billing_address=_anschrift(f"{p}-Essen"))
    daten.kunde(company=f"{p}-Schmidt", billing_address=_anschrift(f"{p}-Dortmund"))
    assert _ids(_liste(daten, q=f"{p}-müller {p}-dortmund")) == [dortmund["id"]]
    assert _ids(_liste(daten, q=f"  {p}-DORTMUND   {p}-MÜLLER ")) == [dortmund["id"]]


@pytest.mark.parametrize("begriff", [".", "(", "a.b(", "[x", "*", "\\"])
def test_sonderzeichen_im_suchbegriff_sind_kein_fehler(daten, begriff):
    r = daten.s.get(f"{API}/customers", timeout=TIMEOUT,
                    params={"q": begriff, "sortierung": "name", "limit": 5})
    assert r.status_code == 200, r.text[:300]


def test_punkt_ist_ein_punkt_kein_platzhalter(daten):
    p = _praefix()
    mit = daten.kunde(company=f"{p} a.b")
    daten.kunde(company=f"{p} axb")
    assert _ids(_liste(daten, q=f"{p} a.b")) == [mit["id"]]


# ---------------------------------------------------------------------------
# Seiten
# ---------------------------------------------------------------------------

def test_seiten_ueberlappen_nicht_und_ergeben_zusammen_alle(daten):
    p = _praefix()
    alle = {daten.kunde(company=f"{p} Firma {i}")["id"] for i in range(5)}
    # Zwei mit gleichem Namen: die Reihenfolge muss trotzdem fest sein, sonst
    # stuende einer auf zwei Seiten und der andere auf keiner.
    alle |= {daten.kunde(company=f"{p} Gleich")["id"] for _ in range(2)}

    gesehen, kopf = [], []
    for skip in (0, 3, 6):
        r = _liste(daten, q=p, sortierung="name", skip=skip, limit=3)
        gesehen += _ids(r)
        kopf.append((r.headers.get("X-Total-Count"), r.headers.get("X-Truncated")))
    assert len(gesehen) == len(set(gesehen)) == 7
    assert set(gesehen) == alle
    # Die Kopfzeilen bleiben, wie sie sind: hinter einer Seite liegt noch
    # etwas -> X-Truncated. Den Hinweis "Liste gekappt" unterdrueckt die
    # Kundenliste im Browser selbst (`seitenweise` am Aufruf, apiClient.js).
    assert kopf == [("7", "true"), ("7", "true"), ("7", None)]


def test_negativer_skip_gilt_als_null(daten):
    p = _praefix()
    k = daten.kunde(company=f"{p} Einzig")
    r = _liste(daten, q=p, sortierung="name", skip=-5, limit=1)
    assert _ids(r) == [k["id"]]
    assert r.headers.get("X-Total-Count") == "1"
    assert r.headers.get("X-Truncated") is None
