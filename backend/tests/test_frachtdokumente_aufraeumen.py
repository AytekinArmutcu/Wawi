"""
Frachtdokumente gehen mit der Fracht, und Dateien kommen nur aus der Ablage
(AUDIT.md #84, #110).

#84: `DELETE /registered-freight/{id}` loeschte nur den Datensatz; die
hochgeladenen Papiere blieben ohne Verweis im Upload-Volume liegen.

#110: Auslieferung und Loeschen nahmen `file_path` aus der Datenbank, ohne ihn
gegen den Ablageordner zu pruefen - ein Import, der den Pfad setzt, waere ein
Lese- und Loeschweg auf beliebige Dateien gewesen.

Unit-Teil, ein Lauf des Aufraeumskripts auf einer Wegwerf-Datenbank und ein
Integrationsteil gegen die laufende API (nur, wenn die API auf demselben
Rechner laeuft - sonst sieht der Test ihre Dateien nicht).
"""
import ast
import asyncio
import io
import os
import sys
import time
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from utils.uploads import datei_entfernen, pfad_im_verzeichnis  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


# ---------------------------------------------------------------------------
# Der Pfadwaechter (#110)
# ---------------------------------------------------------------------------

def test_pfad_in_der_ablage(tmp_path):
    datei = tmp_path / "a.pdf"
    datei.write_bytes(PDF)
    assert pfad_im_verzeichnis(str(datei), str(tmp_path)) == os.path.realpath(datei)


@pytest.mark.parametrize("pfad", [
    "../ausserhalb.txt", "unter/../../ausserhalb.txt", None, "", 42,
])
def test_pfad_ausserhalb_der_ablage(tmp_path, pfad):
    ablage = tmp_path / "ablage"
    ablage.mkdir()
    if isinstance(pfad, str) and pfad:
        pfad = str(ablage / pfad)
    assert pfad_im_verzeichnis(pfad, str(ablage)) is None


def test_fremder_absoluter_pfad(tmp_path):
    ablage = tmp_path / "ablage"
    ablage.mkdir()
    fremd = tmp_path / "geheim.txt"
    fremd.write_text("x")
    assert pfad_im_verzeichnis(str(fremd), str(ablage)) is None
    assert pfad_im_verzeichnis(str(ablage), str(ablage)) is None, "der Ordner selbst ist keine Datei"


def test_symbolischer_link_fuehrt_nicht_hinaus(tmp_path):
    ablage = tmp_path / "ablage"
    ablage.mkdir()
    fremd = tmp_path / "geheim.txt"
    fremd.write_text("x")
    link = ablage / "harmlos.pdf"
    try:
        link.symlink_to(fremd)
    except (OSError, NotImplementedError):
        pytest.skip("symbolische Links hier nicht erlaubt")
    assert pfad_im_verzeichnis(str(link), str(ablage)) is None


def test_loeschen_nur_in_der_ablage(tmp_path):
    ablage = tmp_path / "ablage"
    ablage.mkdir()
    fremd = tmp_path / "bleibt.txt"
    fremd.write_text("x")
    drin = ablage / "weg.pdf"
    drin.write_bytes(PDF)
    assert datei_entfernen(str(fremd), str(ablage)) is False
    assert fremd.exists()
    assert datei_entfernen(str(drin), str(ablage)) is True
    assert not drin.exists()


def _funktionen_mit(quelle: str, name: str):
    """Funktionen, die `name(...)` bzw. `x.name(...)` aufrufen."""
    for knoten in ast.walk(ast.parse(quelle)):
        if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
            aufrufe = {
                (a.func.attr if isinstance(a.func, ast.Attribute) else getattr(a.func, "id", None))
                for a in ast.walk(knoten) if isinstance(a, ast.Call)
            }
            if name in aufrufe:
                yield knoten.name, aufrufe


def test_sucher_jede_auslieferung_geht_durch_den_waechter():
    """Jede Route, die eine Datei per `FileResponse` ausliefert, prueft den
    Pfad gegen die Ablage; geloescht wird nur ueber `datei_entfernen`."""
    auslieferungen, direkt_geloescht = [], []
    for datei in sorted((BACKEND / "routes").glob("*.py")):
        quelle = datei.read_text(encoding="utf-8")
        for name, aufrufe in _funktionen_mit(quelle, "FileResponse"):
            auslieferungen.append(name)
            assert "pfad_im_verzeichnis" in aufrufe, f"{datei.name}::{name} liefert ungeprueft aus"
        direkt_geloescht += [
            f"{datei.name}:{k.lineno}" for k in ast.walk(ast.parse(quelle))
            if isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute)
            and k.func.attr in ("remove", "unlink") and getattr(k.func.value, "id", None) == "os"
        ]
    assert len(auslieferungen) >= 2, f"Sucher findet die Auslieferungen nicht mehr: {auslieferungen}"
    assert not direkt_geloescht, f"os.remove ohne Waechter: {direkt_geloescht}"


# ---------------------------------------------------------------------------
# Das Aufraeumskript (Altbestand)
# ---------------------------------------------------------------------------

def test_aufraeumskript(tmp_path):
    from motor.motor_asyncio import AsyncIOMotorClient
    from scripts.cleanup_freight_docs import aufraeumen

    ablage = tmp_path / "freight_docs"
    ablage.mkdir()
    verwiesen, verwaist, frisch = (ablage / n for n in ("verwiesen.pdf", "verwaist.pdf", "frisch.pdf"))
    for f in (verwiesen, verwaist, frisch):
        f.write_bytes(PDF)
    alt = time.time() - 3 * 3600
    os.utime(verwiesen, (alt, alt))
    os.utime(verwaist, (alt, alt))
    db_name = "wawi_frachtdok_test_" + uuid.uuid4().hex[:8]

    async def ablauf():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover
                pytest.skip(f"Keine MongoDB erreichbar: {exc}")
            db = client[db_name]
            await db.registered_freight.insert_one(
                {"id": "f1", "documents": [{"id": "d1", "file_path": str(verwiesen)}]})
            probe = await aufraeumen(db, str(ablage), apply=False)
            echt = await aufraeumen(db, str(ablage), apply=True)
            nochmal = await aufraeumen(db, str(ablage), apply=True)
            return probe, echt, nochmal
        finally:
            await client.drop_database(db_name)
            client.close()

    probe, echt, nochmal = asyncio.run(ablauf())
    assert probe == {"verwaist": 1, "entfernt": 0}
    assert echt == {"verwaist": 1, "entfernt": 1}
    assert nochmal == {"verwaist": 0, "entfernt": 0}
    assert verwiesen.exists() and frisch.exists() and not verwaist.exists()


# ---------------------------------------------------------------------------
# Gegen die laufende API (#84)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def admin():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def test_fracht_loeschen_nimmt_die_dokumente_mit(admin):
    r = admin.post(f"{BASE_URL}/api/registered-freight", timeout=TIMEOUT, json={
        "carrier": "Raben", "customer_name": "TEST_Frachtdok", "delivery_address": "Teststr. 1",
        "delivery_city": "Berlin", "delivery_zip": "10115", "delivery_country": "Deutschland",
        "content_description": "Test", "pack_type": "palette", "weight_kg": 10,
        "skip_auto_delivery_note": True,
    })
    assert r.status_code == 200, r.text
    fracht_id = r.json()["id"]
    pfade = []
    for route, typ in (("upload-document", "palettenschein"), ("upload-delivery-note", "customer_delivery_note")):
        r = admin.post(f"{BASE_URL}/api/registered-freight/{fracht_id}/{route}", timeout=TIMEOUT,
                       files={"file": ("schein.pdf", io.BytesIO(PDF), "application/pdf")},
                       data={"doc_type": typ})
        assert r.status_code == 200, r.text
        pfade.append(r.json()["document"]["file_path"])
    if not all(os.path.exists(p) for p in pfade):
        admin.delete(f"{BASE_URL}/api/registered-freight/{fracht_id}", timeout=TIMEOUT)
        pytest.skip("Die API laeuft nicht auf diesem Rechner - ihre Dateien sind hier nicht sichtbar")

    r = admin.delete(f"{BASE_URL}/api/registered-freight/{fracht_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    uebrig = [os.path.basename(p) for p in pfade if os.path.exists(p)]
    assert not uebrig, f"Frachtdokumente blieben nach dem Loeschen liegen: {uebrig}"
    assert admin.delete(f"{BASE_URL}/api/registered-freight/{fracht_id}",
                        timeout=TIMEOUT).status_code == 404
