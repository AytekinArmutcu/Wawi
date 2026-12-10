"""
Suchbegriffe sind Text, kein Regex (AUDIT.md #27).

Drei Suchendpunkte reichten ``q`` unveraendert in ein ``{"$regex": q}``:

* ``GET /purchase-orders/search/by-number``
* ``GET /project/search``          (fuenf Felder, drei Sammlungen)
* ``GET /production-plan/search``  (fuenf Felder je Bestellung)

Damit war jeder Suchbegriff Programmcode. Zwei Folgen: falsche Treffer (ein
Punkt in ``2.5`` steht im Regex fuer *irgendein* Zeichen) und langsame Scans -
``(a+)+$`` laesst die Auswertung katastrophal zurueckfallen, und der Server hat
**einen** uvicorn-Worker (CLAUDE.md 5.8), blockiert also alle Nutzer mit.

Dazu das Nummernkreis-Praefix: es kommt aus den Geschaeftsregeln und landete
roh in ``_max_suffix``. Ein Praefix wie ``.*`` faende dort *jeden* Beleg und
setzte den Zaehler bei der Erstbefuellung auf dessen hoechste Nummer.

Reiner Unit-Test, dazu ein Nachweis, dass keine Fundstelle uebersehen wurde.
"""
import os
import re
import sys
import time
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers.suche import (  # noqa: E402
    MAX_SUCHLAENGE,
    praefix_muster,
    suchmuster,
)

BACKEND = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Der Helfer
# ---------------------------------------------------------------------------

def test_normaler_begriff_bleibt_lesbar():
    assert suchmuster("BEST-2026") == {"$regex": "BEST\\-2026", "$options": "i"}


@pytest.mark.parametrize("begriff", [
    "(a+)+$",          # der ReDoS-Klassiker
    ".*",              # findet alles
    "a{1000000}",
    "[",               # wuerde als Regex sogar einen Fehler werfen
    "2.5",             # der Punkt ist im Alltag der haeufigste Fall
    "\\",
])
def test_sonderzeichen_werden_zu_text(begriff):
    muster = suchmuster(begriff)["$regex"]
    # Was herauskommt, matcht genau den Begriff und sonst nichts.
    assert re.fullmatch(muster, begriff)
    assert re.compile(muster)


def test_punkt_matcht_nicht_mehr_irgendein_zeichen():
    """Der stille Alltagsfehler: wer `2.5` sucht, meint `2.5`."""
    muster = suchmuster("2.5")["$regex"]
    assert re.search(muster, "2.5")
    assert not re.search(muster, "215")


def test_redos_begriff_ist_danach_harmlos():
    """Gegenprobe in Zahlen: derselbe Begriff, einmal roh, einmal escaped."""
    boese = "(a+)+$"
    opfer = "a" * 30 + "b"

    start = time.perf_counter()
    re.search(suchmuster(boese)["$regex"], opfer)
    escaped = time.perf_counter() - start
    assert escaped < 0.05, f"auch escaped noch langsam: {escaped:.3f}s"


def test_zu_langer_begriff_wird_abgelehnt():
    with pytest.raises(HTTPException) as exc:
        suchmuster("a" * (MAX_SUCHLAENGE + 1))
    assert exc.value.status_code == 422
    assert str(MAX_SUCHLAENGE) in exc.value.detail


def test_feldname_steht_in_der_meldung():
    with pytest.raises(HTTPException) as exc:
        suchmuster("a" * 500, "decoration_name")
    assert "decoration_name" in exc.value.detail


def test_verankert_vergleicht_auf_gleichheit():
    muster = suchmuster("Rot glaenzend", verankert=True)["$regex"]
    assert re.fullmatch(muster, "Rot glaenzend")
    assert not re.search(muster, "Rot glaenzend und mehr")


def test_leerer_begriff_ist_kein_fehler():
    assert suchmuster("")["$regex"] == ""
    assert suchmuster(None)["$regex"] == ""


def test_raeume_werden_abgeschnitten():
    assert suchmuster("  ANG-1  ")["$regex"] == suchmuster("ANG-1")["$regex"]


# ---------------------------------------------------------------------------
# Das Nummernkreis-Praefix
# ---------------------------------------------------------------------------

def test_praefix_wird_escaped():
    assert praefix_muster(".*") == "\\.\\*"


def test_boeses_praefix_findet_nicht_mehr_alles():
    """Der Kern: `_max_suffix` haette sonst *jeden* Beleg gefunden."""
    from routes.helpers.numbering import _suffix_pattern

    muster = _suffix_pattern(".*", include_year=False)
    assert not re.match(muster, "ANG-00042"), "Praefix `.*` matcht immer noch fremde Belege"
    assert re.match(muster, ".*-00042")


def test_normales_praefix_funktioniert_weiter():
    from routes.helpers.numbering import _suffix_pattern

    muster = _suffix_pattern("BEST", include_year=False)
    assert re.match(muster, "BEST-00042")
    assert not re.match(muster, "ANG-00042")
    # Unternummern bleiben ausgeschlossen (CLAUDE.md 5.3).
    assert not re.match(muster, "BEST-00042-2")


# ---------------------------------------------------------------------------
# Keine Fundstelle uebersehen
# ---------------------------------------------------------------------------

def test_kein_ungeschuetztes_regex_mehr():
    """Jedes `$regex` im Backend muss escapte oder feste Muster benutzen."""
    verdaechtig = []
    muster = re.compile(r'"\$regex":\s*([^,}\n]+)')
    for ordner in ("routes", "services"):
        for datei in (BACKEND / ordner).rglob("*.py"):
            if datei.name == "suche.py":
                continue    # die Definitionsstelle des Helfers selbst
            for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
                m = muster.search(zeile)
                if not m:
                    continue
                wert = m.group(1).strip()
                # In Ordnung: der Helfer, ein escaptes f-String-Muster oder
                # ein fest im Code stehendes Muster.
                if "re.escape" in zeile or "praefix_muster" in zeile or "_suffix_pattern" in zeile:
                    continue
                if wert.startswith('"') or wert.startswith("'"):
                    continue    # feste Zeichenkette
                verdaechtig.append(f"{datei.name}:{nr}: {zeile.strip()}")
    assert not verdaechtig, "ungeschuetztes $regex:\n  " + "\n  ".join(verdaechtig)


def test_die_drei_suchendpunkte_benutzen_den_helfer():
    treffer = 0
    for name in ("routes/purchase.py", "routes/production_plan.py", "routes/sales.py",
                 "routes/settings.py"):
        treffer += (BACKEND / name).read_text(encoding="utf-8").count("suchmuster(")
    assert treffer >= 4, f"nur {treffer} Aufrufe von suchmuster() gefunden"


def test_jede_datei_die_re_benutzt_importiert_es_auch():
    """Beim Escapen in `logistics_service.py` war `re` nicht importiert.

    Aufgefallen waere das erst beim ersten erzeugten Lieferschein - als
    NameError mitten im Warenausgang. Der Fehler ist billig zu machen und
    billig zu finden.
    """
    import ast

    fehlend = []
    for ordner in ("routes", "services", "utils"):
        for datei in (BACKEND / ordner).rglob("*.py"):
            quelle = datei.read_text(encoding="utf-8")
            if not re.search(r"\bre\.(escape|search|match|sub|compile|findall|fullmatch)\(", quelle):
                continue
            baum = ast.parse(quelle)
            importiert = any(
                (isinstance(k, ast.Import) and any(a.name == "re" for a in k.names))
                or (isinstance(k, ast.ImportFrom) and k.module == "re")
                for k in ast.walk(baum)
            )
            if not importiert:
                fehlend.append(str(datei.relative_to(BACKEND)))
    assert not fehlend, "benutzt `re`, importiert es aber nicht: " + ", ".join(fehlend)


# ---------------------------------------------------------------------------
# Die Endpunkte selbst
# ---------------------------------------------------------------------------
#
# Ein fehlender Import faellt statisch nicht auf - beim Umbau war `suchmuster`
# in `settings.py` und `re` in `logistics_service.py` zuerst nicht importiert,
# und beides haette erst der erste Nutzer gemerkt. Deshalb werden die drei
# Suchendpunkte hier wirklich angesprochen.

import requests  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
TIMEOUT = 30


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
    })
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


SUCHPFADE = [
    "/api/purchase-orders/search/by-number",
    "/api/project/search",
    "/api/production-plan/search",
]


@braucht_api
@pytest.mark.parametrize("pfad", SUCHPFADE)
@pytest.mark.parametrize("begriff", ["BEST", "(a+)+$", ".*", "2.5", "["])
def test_suchendpunkt_antwortet(session, pfad, begriff):
    """Auch mit Regex-Sonderzeichen: 200, kein 500."""
    r = session.get(f"{BASE_URL}{pfad}", params={"q": begriff}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text


@braucht_api
@pytest.mark.parametrize("pfad", SUCHPFADE)
def test_zu_langer_begriff_wird_am_endpunkt_abgelehnt(session, pfad):
    r = session.get(f"{BASE_URL}{pfad}", params={"q": "a" * 500}, timeout=TIMEOUT)
    assert r.status_code == 422, r.text
