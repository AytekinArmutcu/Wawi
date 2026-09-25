"""
Erzeugte PDFs bleiben nicht liegen (AUDIT.md #34) - und entstehen gar nicht
erst als Datei (AUDIT.md #103).

Jede Beleg-PDF-Erzeugung schrieb nach ``/tmp/...`` und lieferte die Datei
ueber ``inline_pdf`` aus - zuerst **ohne sie danach zu entfernen** (#34), dann
mit Aufraeumen nach dem Ausliefern. Geblieben waren zwei Luecken: der Name kam
allein aus der Belegnummer, und zwei gleichzeitige Abrufe desselben Belegs
schrieben dieselbe Datei (#103; der erste Leser bekam Bruchstuecke, das
Aufraeumen des einen loeschte dem anderen die Datei). Und brach der Client ab,
lief das Aufraeumen nicht. Seit #103 liefert ``inline_pdf`` die Bytes aus dem
Speicher; es gibt keine Datei mehr, die liegen bleiben koennte.

Dazu die zweite Haelfte aus #34: ``/tmp/einvoices`` lag im **persistenten**
Volume `pdf_temp` - dort ueberlebten Rechnungs-PDFs jeden Neustart.

Reiner Unit-Test.
"""
import ast
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]
WURZEL = BACKEND.parent


def test_der_dateiname_bleibt_im_header():
    """Der Vorschlag beim Speichern aus dem Viewer."""
    from routes.helpers.responses import inline_pdf

    antwort = inline_pdf(b"%PDF-1.4", "Rechnung_AR-2026-00001.pdf")
    disposition = antwort.headers["content-disposition"]
    assert disposition.startswith("inline;")
    assert "Rechnung_AR-2026-00001.pdf" in disposition


def test_umlaute_im_dateinamen():
    from routes.helpers.responses import inline_pdf

    antwort = inline_pdf(b"%PDF-1.4", "Auftragsbestätigung_AB-1.pdf")
    assert "filename*=UTF-8''Auftragsbest%C3%A4tigung_AB-1.pdf" in antwort.headers["content-disposition"]


def test_keine_route_schreibt_ein_beleg_pdf_in_eine_datei():
    """Sucher (AUDIT.md #103): weder `generate_pdf(` mit Ausgabeordner noch
    `write_pdf(<pfad>)` unter `routes/` und `services/`."""
    funde = []
    for ordner in ("routes", "services"):
        for datei in sorted((BACKEND / ordner).rglob("*.py")):
            baum = ast.parse(datei.read_text(encoding="utf-8"))
            for knoten in ast.walk(baum):
                if not (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Attribute)):
                    continue
                if knoten.func.attr == "generate_pdf":
                    funde.append(f"{datei.name}:{knoten.lineno} generate_pdf(")
                if knoten.func.attr == "write_pdf" and (knoten.args or any(
                        k.arg == "target" for k in knoten.keywords)):
                    funde.append(f"{datei.name}:{knoten.lineno} write_pdf(<ziel>)")
    assert not funde, "Beleg-PDF als Datei:\n  " + "\n  ".join(funde)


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


def test_gleichzeitige_abrufe_bekommen_je_ihr_ganzes_pdf():
    """Der eigentliche Nachweis mit echten Antworten, ohne WeasyPrint: acht
    gleichzeitige Abrufe desselben Belegs, jeder mit eigenem Inhalt."""
    from fastapi import FastAPI
    from starlette.testclient import TestClient

    from routes.helpers.responses import inline_pdf

    app = FastAPI()

    @app.get("/pdf/{nr}")
    def hole_pdf(nr: int):
        inhalt = b"%PDF-1.4 " + str(nr).encode() * 200_000
        return inline_pdf(inhalt, "Angebot_ANG-2026-00001.pdf")

    ergebnisse = {}
    with TestClient(app) as client:
        def abruf(nr):
            ergebnisse[nr] = client.get(f"/pdf/{nr}")
        faeden = [threading.Thread(target=abruf, args=(nr,)) for nr in range(8)]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join()

    for nr, antwort in ergebnisse.items():
        assert antwort.status_code == 200
        assert antwort.headers["content-type"] == "application/pdf"
        assert antwort.content == b"%PDF-1.4 " + str(nr).encode() * 200_000
