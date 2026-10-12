"""
Die Artikelnummer lässt sich im Produktstamm ändern - frei, aber nie doppelt.

`PUT /articles/{id}/variants/{variant_id}/number` (seit 2026-10-07):
  * frei wählbar (seit 2026-10-12): Buchstaben, Zeichen, Leerzeichen, bis
    40 Zeichen; leer, zu lang oder mit Steuerzeichen gibt 422,
  * eine Nummer, die ein anderer Artikel trägt - auch in anderer Groß- und
    Kleinschreibung - gibt 409 und ändert nichts,
  * offene Angebote übernehmen die neue Nummer, ein freigegebenes behält die
    alte (so wurde es dem Kunden bestätigt),
  * das Produktformular (`PUT /articles`) und `add-variant` kommen an der
    Prüfung nicht vorbei.

**Es wird nie `send-email` aufgerufen.**
"""
import secrets

import pytest
import requests

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        s = sitzung()
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    d = Testdaten(s, "TEST_Artikelnummer")
    yield d
    d.aufraeumen()


def _freie_nummer():
    return "9" + "".join(str(secrets.randbelow(10)) for _ in range(6))


def _umbenennen(daten, produkt_id, variant_id, nummer):
    return daten.s.put(
        f"{BASE_URL}/api/articles/{produkt_id}/variants/{variant_id}/number",
        json={"article_number_7": nummer}, timeout=TIMEOUT)


def _variante(daten, produkt_id):
    varianten = daten.lesen(f"/api/articles/{produkt_id}")["variants"]
    assert len(varianten) == 1
    return varianten[0]


def test_nummer_aendern_zieht_offene_angebote_nach(daten):
    produkt = daten.artikel()
    kunde = daten.kunde()
    offen = daten.angebot(kunde=kunde, positionen=[daten.position(produkt)])
    bestaetigt = daten.angebot(kunde=kunde, positionen=[daten.position(produkt)])
    daten.freigeben(bestaetigt["id"])
    variante = _variante(daten, produkt["id"])
    alt = variante["article_number_7"]
    neu = _freie_nummer()

    r = _umbenennen(daten, produkt["id"], variante["id"], neu)
    assert r.status_code == 200, r.text
    assert r.json()["vorher"] == alt
    assert r.json()["nachgezogen"]["sales_quotes"] == 1

    nachher = _variante(daten, produkt["id"])
    assert nachher["article_number_7"] == neu
    # Der automatisch vergebene Name ist die Nummer und geht mit.
    assert nachher["name"] == neu
    assert daten.lesen(f"/api/sales-quotes/{offen['id']}")["items"][0]["variant_number"] == neu
    assert daten.lesen(f"/api/sales-quotes/{bestaetigt['id']}")["items"][0]["variant_number"] == alt


def test_vergebene_nummer_gibt_409(daten):
    erstes = daten.artikel()
    zweites = daten.artikel()
    daten.angebot(positionen=[daten.position(erstes), daten.position(zweites, position_number=2)])
    a = _variante(daten, erstes["id"])
    b = _variante(daten, zweites["id"])

    r = _umbenennen(daten, zweites["id"], b["id"], a["article_number_7"])
    assert r.status_code == 409, r.text
    assert erstes["name"] in r.json()["detail"]
    assert _variante(daten, zweites["id"])["article_number_7"] == b["article_number_7"]


@pytest.mark.parametrize("nummer", ["", " ", "x" * 41, "a\tb", "a\nb", "a\u200bb", None, 12.5,
                                    ["1234567"], True])
def test_ungueltige_nummer_gibt_422(daten, nummer):
    produkt = daten.artikel()
    daten.angebot(positionen=[daten.position(produkt)])
    v = _variante(daten, produkt["id"])
    assert _umbenennen(daten, produkt["id"], v["id"], nummer).status_code == 422
    assert _variante(daten, produkt["id"])["article_number_7"] == v["article_number_7"]


def _textnummer(vorne="Ab-"):
    return f"{vorne}{secrets.token_hex(4)}"


@pytest.mark.parametrize("muster", ["{}", "Folie {} rot", "ÄÖ/{}.µ#1", "{}" + "z" * 29])
def test_frei_waehlbar(daten, muster):
    produkt = daten.artikel()
    daten.angebot(positionen=[daten.position(produkt)])
    v = _variante(daten, produkt["id"])
    neu = muster.format(_textnummer())
    assert len(neu) <= 40
    r = _umbenennen(daten, produkt["id"], v["id"], f"  {neu} ")
    assert r.status_code == 200, r.text
    assert _variante(daten, produkt["id"])["article_number_7"] == neu      # aussen bereinigt


def test_doppelt_auch_in_anderer_schreibweise(daten):
    erstes = daten.artikel()
    zweites = daten.artikel()
    daten.angebot(positionen=[daten.position(erstes), daten.position(zweites, position_number=2)])
    a = _variante(daten, erstes["id"])
    b = _variante(daten, zweites["id"])
    nummer = _textnummer("Kd-")
    assert _umbenennen(daten, erstes["id"], a["id"], nummer).status_code == 200

    r = _umbenennen(daten, zweites["id"], b["id"], nummer.upper())
    assert r.status_code == 409, r.text
    assert erstes["name"] in r.json()["detail"] and nummer in r.json()["detail"]
    assert _variante(daten, zweites["id"])["article_number_7"] == b["article_number_7"]

    # Die eigene Nummer nur anders schreiben ist kein Konflikt.
    assert _umbenennen(daten, erstes["id"], a["id"], nummer.upper()).status_code == 200
    assert _variante(daten, erstes["id"])["article_number_7"] == nummer.upper()


def test_sonderzeichen_sind_kein_suchmuster(daten):
    """Die Doppelpruefung sucht per Regex; ein Punkt in der Nummer darf nicht
    "beliebiges Zeichen" heissen."""
    erstes = daten.artikel()
    zweites = daten.artikel()
    daten.angebot(positionen=[daten.position(erstes), daten.position(zweites, position_number=2)])
    a = _variante(daten, erstes["id"])
    b = _variante(daten, zweites["id"])
    kern = secrets.token_hex(3)
    assert _umbenennen(daten, erstes["id"], a["id"], f"R{kern}.+").status_code == 200
    assert _umbenennen(daten, zweites["id"], b["id"], f"R{kern}xx").status_code == 200
    assert _umbenennen(daten, zweites["id"], b["id"], f"r{kern}.+").status_code == 409


def test_produktformular_aendert_die_nummer_nicht(daten):
    produkt = daten.artikel()
    daten.angebot(positionen=[daten.position(produkt)])
    gelesen = daten.lesen(f"/api/articles/{produkt['id']}")
    alt = gelesen["variants"][0]["article_number_7"]
    gelesen["variants"][0]["article_number_7"] = _freie_nummer()
    r = daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}", json=gelesen, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _variante(daten, produkt["id"])["article_number_7"] == alt


def test_neuer_artikel_mit_vergebener_nummer(daten):
    erstes = daten.artikel()
    daten.angebot(positionen=[daten.position(erstes)])
    belegt = _variante(daten, erstes["id"])["article_number_7"]
    zweites = daten.artikel()

    r = daten.s.post(f"{BASE_URL}/api/articles/{zweites['id']}/add-variant",
                     json={"article_number_7": belegt, "width": 333, "length": 444},
                     timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    r = daten.s.post(f"{BASE_URL}/api/articles/{zweites['id']}/add-variant",
                     json={"article_number_7": belegt.lower() + " ", "width": 333, "length": 444},
                     timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    r = daten.s.post(f"{BASE_URL}/api/articles/{zweites['id']}/add-variant",
                     json={"article_number_7": "a\tb", "width": 333, "length": 444},
                     timeout=TIMEOUT)
    assert r.status_code == 422, r.text
    assert (daten.lesen(f"/api/articles/{zweites['id']}").get("variants") or []) == []

    frei = _textnummer("Neu-")
    r = daten.s.post(f"{BASE_URL}/api/articles/{zweites['id']}/add-variant",
                     json={"article_number_7": frei, "width": 333, "length": 444},
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _variante(daten, zweites["id"])["article_number_7"] == frei


def test_unbekannter_artikel(daten):
    produkt = daten.artikel()
    assert _umbenennen(daten, produkt["id"], "gibt-es-nicht", _freie_nummer()).status_code == 404
    assert _umbenennen(daten, "gibt-es-nicht", "x", _freie_nummer()).status_code == 404


# ---------------------------------------------------------------------------
# Ohne API: Regel und Oberflaeche
# ---------------------------------------------------------------------------

def test_regel_ohne_datenbank():
    import os
    import sys
    from pathlib import Path

    from fastapi import HTTPException

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("JWT_SECRET", "test-secret")
    from routes.helpers.artikelnummer import MAX_LAENGE, pruefe_format, schluessel

    assert pruefe_format(" AB-100/x ") == "AB-100/x"
    assert pruefe_format("Folie 50µ rot") == "Folie 50µ rot"
    assert pruefe_format(1234567) == "1234567"
    assert pruefe_format("z" * MAX_LAENGE) == "z" * MAX_LAENGE
    for falsch in ("", "   ", "z" * (MAX_LAENGE + 1), "a\tb", "a\u2028b", "a\u200bb", None, 1.5, True):
        with pytest.raises(HTTPException):
            pruefe_format(falsch)
    assert schluessel(" AB-100 ") == schluessel("ab-100")


def test_oberflaeche_ohne_sieben_ziffern():
    """Das Eingabefeld begrenzt auf dieselbe Laenge wie der Server und kennt
    die alte 7-Ziffern-Regel nicht mehr."""
    import re
    from pathlib import Path

    quelle = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "components"
              / "article-detail" / "ArticleVariantsTab.js").read_text(encoding="utf-8")
    assert not re.search(r"\d\{7\}|maxLength=\{7\}|inputMode=\"numeric\"", quelle)
    assert "const MAX_LAENGE = 40;" in quelle and "maxLength={MAX_LAENGE}" in quelle
    server = (Path(__file__).resolve().parents[1] / "routes" / "helpers"
              / "artikelnummer.py").read_text(encoding="utf-8")
    assert "MAX_LAENGE = 40" in server
