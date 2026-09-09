"""
Dateinamen aus Belegnummern (AUDIT.md #28).

Der Dateiname eines erzeugten PDFs entsteht aus der Belegnummer
(``quote_{quote_number}.pdf``) und die aus dem Nummernkreis-Praefix der
Geschaeftsregeln. Bis 2026-09-09 durfte das **jeder angemeldete Mitarbeiter**
setzen (AUDIT.md #11), und ein Praefix wie ``../../app/routes/x`` schrieb das
PDF damit ausserhalb des Zielordners - unter ``/app`` gehoert alles
``appuser``, der Prozess darf dort also schreiben.

Codeausfuehrung folgt daraus nicht (uvicorn laedt ohne Reload keine neuen
Dateien), wohl aber das Ueberschreiben fremder Dateien.

Die Pruefung beim Speichern ist mit #11 da. Hier steht die **zweite** Sperre,
fuer Altbestand und fuer jeden kuenftigen Aufrufer mit einem Namen aus anderer
Quelle. Reiner Unit-Test, kein WeasyPrint noetig.
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from services.pdf_security import sicherer_ausgabepfad, sicherer_dateiname  # noqa: E402


@pytest.mark.parametrize("name, erwartet", [
    ("Angebot_ANG-2026-00001.pdf", "Angebot_ANG-2026-00001.pdf"),
    ("Rechnung_AR-2026-00042.pdf", "Rechnung_AR-2026-00042.pdf"),
])
def test_normale_namen_bleiben_unveraendert(name, erwartet):
    assert sicherer_dateiname(name) == erwartet


@pytest.mark.parametrize("boese", [
    "../../app/routes/x.pdf",
    r"..\..\windows\system32\x.pdf",
    "/etc/passwd",
    "quote_../../../x.pdf",
    "....//x.pdf",
    "..",
    ".",
    ".versteckt",
])
def test_pfadbestandteile_verschwinden(boese):
    sauber = sicherer_dateiname(boese)
    assert "/" not in sauber and "\\" not in sauber
    assert not sauber.startswith(".")


def test_leerer_name_bekommt_einen_ersatz():
    assert sicherer_dateiname("") == "dokument.pdf"
    assert sicherer_dateiname("...") == "dokument.pdf"
    assert sicherer_dateiname(None) == "dokument.pdf"


def test_zielpfad_bleibt_im_ordner(tmp_path):
    ziel = sicherer_ausgabepfad(str(tmp_path), "Angebot_ANG-2026-00001.pdf")
    assert ziel.parent == tmp_path.resolve()
    assert ziel.name == "Angebot_ANG-2026-00001.pdf"


@pytest.mark.parametrize("boese", [
    "../../app/routes/x.pdf",
    "quote_../../../etc/x.pdf",
    "/etc/passwd",
])
def test_ausbruch_landet_trotzdem_im_ordner(tmp_path, boese):
    """Der Kern: was auch immer hereinkommt, es bleibt im Zielordner."""
    ziel = sicherer_ausgabepfad(str(tmp_path), boese)
    assert ziel.parent == tmp_path.resolve(), f"{boese} -> {ziel}"


def test_praefix_aus_dem_befund(tmp_path):
    """Genau das Beispiel aus AUDIT.md #28."""
    nummer = "../../app/routes/x-2026-00001"
    ziel = sicherer_ausgabepfad(str(tmp_path), f"quote_{nummer}.pdf")
    assert ziel.parent == tmp_path.resolve()
    assert "routes" not in str(ziel.parent)


def test_generate_pdf_benutzt_den_helfer():
    """Sonst waere die Sperre da, aber nicht im Weg."""
    import inspect

    from services.pdf_service import PDFService

    quelle = inspect.getsource(PDFService.generate_pdf)
    assert "sicherer_ausgabepfad(" in quelle
    assert "Path(output_dir) / filename" not in quelle
