"""
Erzeugte PDFs bleiben nicht liegen (AUDIT.md #34).

Jede Beleg-PDF-Erzeugung schreibt nach ``/tmp/...`` und lieferte die Datei
ueber ``inline_pdf`` aus - **ohne sie danach zu entfernen**. Ein Rechnungs-PDF
traegt Namen und Anschrift des Kunden; die Dateien sammelten sich unbegrenzt
an, tauchten in keiner Loeschkaskade auf und standen in keinem
Backup-Konzept.

Dazu die zweite Haelfte: ``/tmp/einvoices`` lag im **persistenten** Volume
`pdf_temp` - dort ueberlebten Rechnungs-PDFs jeden Neustart. Geschrieben hat
dorthin nur ``build_zugferd_pdf``, eine Funktion **ohne einen einzigen
Aufrufer**; der Download baut das PDF laengst im Speicher
(``build_zugferd_pdf_bytes``).

Reiner Unit-Test.
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

WURZEL = Path(__file__).resolve().parents[2]


def test_inline_pdf_haengt_das_aufraeumen_an(tmp_path):
    from routes.helpers.responses import inline_pdf

    datei = tmp_path / "Angebot_ANG-2026-00001.pdf"
    datei.write_bytes(b"%PDF-1.4 test")

    antwort = inline_pdf(str(datei), "Angebot_ANG-2026-00001.pdf")
    assert antwort.background is not None, "kein Aufraeumen angehaengt"


def test_aufraeumen_entfernt_die_datei(tmp_path):
    from routes.helpers.responses import _wegraeumen

    datei = tmp_path / "beleg.pdf"
    datei.write_bytes(b"%PDF-1.4")
    _wegraeumen(str(datei))
    assert not datei.exists()


def test_aufraeumen_stolpert_nicht_ueber_fehlende_dateien(tmp_path):
    """Es darf nie die Antwort kippen."""
    from routes.helpers.responses import _wegraeumen

    _wegraeumen(str(tmp_path / "gibt-es-nicht.pdf"))
    _wegraeumen(str(tmp_path))          # ein Ordner - OSError, wird geschluckt


def test_der_dateiname_bleibt_im_header(tmp_path):
    """Das Aufraeumen darf den Vorschlag beim Speichern nicht kosten."""
    from routes.helpers.responses import inline_pdf

    datei = tmp_path / "x.pdf"
    datei.write_bytes(b"%PDF-1.4")
    antwort = inline_pdf(str(datei), "Rechnung_AR-2026-00001.pdf")
    disposition = antwort.headers["content-disposition"]
    assert disposition.startswith("inline;")
    assert "Rechnung_AR-2026-00001.pdf" in disposition


def test_keine_datei_variante_der_erechnung_mehr():
    """Sie schrieb als einzige nach `/tmp/einvoices` und hatte keinen Aufrufer."""
    from einvoice_generator import EInvoiceGenerator

    assert not hasattr(EInvoiceGenerator, "build_zugferd_pdf"), (
        "die Datei-Variante ist zurueck - dann braucht es auch wieder eine "
        "Aufraeumstrategie")
    assert hasattr(EInvoiceGenerator, "build_zugferd_pdf_bytes")


def test_persistentes_pdf_volume_ist_weg():
    compose = (WURZEL / "docker-compose.server.yml").read_text(encoding="utf-8")
    zeilen = [z for z in compose.splitlines()
              if "pdf_temp" in z and not z.strip().startswith("#")]
    assert not zeilen, f"pdf_temp noch aktiv: {zeilen}"


def test_hinweis_zum_altbestand_steht_drin():
    """Das Volume bleibt beim Betreiber liegen, bis er es entfernt."""
    compose = (WURZEL / "docker-compose.server.yml").read_text(encoding="utf-8")
    assert "docker volume rm wawi_pdf_temp" in compose


def test_die_datei_ist_nach_dem_ausliefern_wirklich_weg(tmp_path):
    """Der eigentliche Nachweis - mit einer echten Antwort, ohne WeasyPrint.

    Die Beleg-Routen selbst lassen sich hier nicht durchspielen: sie erzeugen
    das PDF mit WeasyPrint, und das braucht ein passendes Pango, das auf einem
    Entwicklungsrechner unter Windows fehlt. Der Mechanismus ist derselbe.
    """
    from fastapi import FastAPI
    from starlette.testclient import TestClient

    from routes.helpers.responses import inline_pdf

    datei = tmp_path / "Angebot_ANG-2026-00001.pdf"
    datei.write_bytes(b"%PDF-1.4 Inhalt")

    app = FastAPI()

    @app.get("/pdf")
    def hole_pdf():
        return inline_pdf(str(datei), "Angebot_ANG-2026-00001.pdf")

    with TestClient(app) as client:
        antwort = client.get("/pdf")

    assert antwort.status_code == 200
    assert antwort.content == b"%PDF-1.4 Inhalt", "der Inhalt kam nicht heil an"
    assert antwort.headers["content-type"] == "application/pdf"
    assert not datei.exists(), "die Datei liegt nach dem Ausliefern immer noch da"
