"""
Jeder feste API-Pfad im Frontend hat eine Route im Backend (2026-10-12).

Anlass: Die Detailseite der Einkaufsanfrage fragte bei jedem Aufruf
`/product-settings/processing-options` und `/packaging-options` ab. Beide
Endpunkte sind mit der Ausmistung der Produkteigenschaften im Februar 2026
entfallen (memory/prd/2026-02.md, Eintrag 63); der Aufruf blieb stehen. Er fiel
nicht auf, weil die Seite den 404 abfing und das leere Ergebnis an ein Formular
reichte, das es nie las - nur zwei rote Zeilen in der Browser-Konsole.

Geprueft wird jeder Aufruf `apiClient.<methode>('/pfad…')` mit festem Pfad
(Platzhalter `${…}` zaehlen als ein Segment, eine angehaengte Abfrage wird
abgeschnitten). Pfade aus Variablen sieht der Sucher nicht - er faengt die
haeufige Form, nicht jede.
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from _routen import api_routen  # noqa: E402

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"

#: `apiClient.get('/pfad')` bzw. mit Template-Literal. Die Gruppe endet am
#: ersten Anfuehrungszeichen - bei verschachtelten Template-Literalen also zu
#: frueh, deshalb schneidet `_normalisiert` alles ab dem ersten `${` ab, das
#: nicht ein ganzes Segment ist.
AUFRUF = re.compile(r"apiClient\.(get|post|put|patch|delete)\(\s*(['`])(/[^'`]*)\2?")


def _normalisiert(pfad: str) -> str:
    """`/a/${id}/b${qs}?x=1` -> `/a/X/b`."""
    pfad = re.sub(r"(?<!/)\$\{.*$", "", pfad)        # angehaengte Abfrage
    pfad = re.sub(r"\$\{[^}]*\}", "X", pfad)          # ganzes Segment
    return pfad.split("?")[0]


def _routen():
    from server import app

    tabelle = []
    for route in api_routen(app):
        pfad = getattr(route, "path", "") or ""
        if not pfad.startswith("/api/"):
            continue
        muster = re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", pfad[len("/api"):]) + "$")
        tabelle.append(({m.upper() for m in (route.methods or ())}, muster))
    return tabelle


def _aufrufe():
    for datei in sorted([*FRONTEND.rglob("*.js"), *FRONTEND.rglob("*.jsx")]):
        if ".test." in datei.name:
            continue
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            for m in AUFRUF.finditer(zeile):
                yield (f"{datei.relative_to(FRONTEND).as_posix()}:{nr}",
                       m.group(1).upper(), m.group(3))


def _unbekannt(tabelle, methode, pfad):
    ziel = _normalisiert(pfad)
    return not any(methode in methoden and muster.match(ziel) for methoden, muster in tabelle)


#: Der gemeinsame Ordner-Baustein (2026-12-02) setzt den ersten Abschnitt aus
#: der Ordnerart zusammen (`/${pfad}/zuordnung`). Solche Aufrufe werden fuer
#: jede Ordnerart aus `shared/ordner/ordnerArten.js` einzeln geprueft.
ORDNERARTEN = FRONTEND / "components" / "shared" / "ordner" / "ordnerArten.js"
ORDNERPFAD = "/${pfad}"


def _ordnerpfade():
    return re.findall(r"^\s*'([a-z-]+-folders)':", ORDNERARTEN.read_text(encoding="utf-8"), re.M)


def _ausgeschrieben(pfad: str):
    if not pfad.startswith(ORDNERPFAD):
        return [pfad]
    return ["/" + art + pfad[len(ORDNERPFAD):] for art in _ordnerpfade()]


def test_jeder_feste_pfad_hat_eine_route():
    tabelle = _routen()
    tot = [f"{ort}  {methode} {ziel}" for ort, methode, pfad in _aufrufe()
           for ziel in _ausgeschrieben(pfad)
           if _unbekannt(tabelle, methode, ziel)]
    assert not tot, "Aufrufe ohne Route im Backend:\n  " + "\n  ".join(tot)


def test_der_sucher_findet_ueberhaupt_etwas():
    """Ein Sucher, der nichts mehr findet, waere still gruen."""
    assert len(list(_aufrufe())) >= 200


def test_der_sucher_sieht_den_alten_fall():
    tabelle = _routen()
    assert _unbekannt(tabelle, "GET", "/product-settings/processing-options")
    assert not _unbekannt(tabelle, "GET", "/product-settings")
    assert not _unbekannt(tabelle, "GET", "/sales-quotes/${quote.id}")
    # Angehaengte Abfrage, auch als verschachteltes Template-Literal.
    assert _normalisiert("/customers/${customerId}/files${qs ? ") == "/customers/X/files"
    assert _normalisiert("/vorgaenge?projekte=${p}") == "/vorgaenge"


def test_die_ordnerarten_werden_gefunden():
    """Ohne die fuenf Ordnerarten pruefte der Ordner-Baustein nichts."""
    assert sorted(_ordnerpfade()) == sorted([
        "sales-folders", "quote-folders", "confirmation-folders",
        "purchase-folders", "order-folders"])
    assert any(p.startswith(ORDNERPFAD) for _, _, p in _aufrufe())
