"""
Laengen- und Tiefengrenze fuer jeden JSON-Rumpf (AUDIT.md #92).

Kein Feld hatte eine Laengengrenze. Unterhalb der 16 MB eines
MongoDB-Dokuments wurde alles gespeichert - eine 12 MB grosse Notiz, beliebig
tief verschachtelte Template-Werte -, und die Uebersichten und das PDF zogen
es danach im einzigen Arbeitsprozess mit.

`utils/strenges_json` parst jeden JSON-Rumpf ohnehin einmal (#77) und lehnt
jetzt zusaetzlich ab: Texte ueber `MAX_TEXT` Zeichen und Verschachtelung
ueber `MAX_TIEFE` Ebenen. Dateien als Base64 (`DATEI_FELDER`) haben eigene
Grenzen und sind ausgenommen.

Die Pruefung sitzt in der Middleware, nicht an den Modellen: viele
Schreib-Endpunkte nehmen ein freies `dict`, an dem ein `max_length` nie
ankaeme. Der API-Test zeigt das an einem solchen Endpunkt.
"""
import json
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

from utils.strenges_json import (  # noqa: E402
    DATEI_FELDER, MAX_TEXT, MAX_TIEFE, rumpf_fehler,
)

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}


def _rumpf(daten) -> bytes:
    return json.dumps(daten).encode("utf-8")


def _verschachtelt(tiefe: int) -> dict:
    wurzel = knoten = {}
    for _ in range(tiefe):
        knoten["k"] = {}
        knoten = knoten["k"]
    return wurzel


def test_grenzen_liegen_wo_sie_sollen():
    assert MAX_TEXT == 20_000
    assert MAX_TIEFE >= 16, "Belege mit Template-Werten brauchen gut zehn Ebenen"
    assert DATEI_FELDER == {"file_data", "data", "logo_data", "content"}


def test_genau_an_der_grenze_geht_es_durch():
    assert rumpf_fehler(_rumpf({"notes": "x" * MAX_TEXT})) is None
    assert rumpf_fehler(_rumpf(_verschachtelt(MAX_TIEFE - 1))) is None


def test_ein_zeichen_mehr_nennt_das_feld():
    fehler = rumpf_fehler(_rumpf({"items": [{"notes": "x" * (MAX_TEXT + 1)}]}))
    assert fehler and "items.0.notes" in fehler and "20.001" in fehler and "20.000" in fehler


def test_auch_ein_text_in_einer_liste_zaehlt():
    assert rumpf_fehler(_rumpf({"tags": ["a", "x" * (MAX_TEXT + 1)]}))
    assert rumpf_fehler(_rumpf("x" * (MAX_TEXT + 1)))


def test_zu_tief_wird_abgelehnt():
    assert "verschachtelt" in rumpf_fehler(_rumpf(_verschachtelt(MAX_TIEFE + 5)))
    # So tief, dass Pythons Parser selbst aufgibt: auch das ist ein 422, kein 500.
    assert "verschachtelt" in rumpf_fehler(b"[" * 100_000 + b"]" * 100_000)


@pytest.mark.parametrize("feld", sorted(DATEI_FELDER))
def test_dateien_als_base64_sind_ausgenommen(feld):
    assert rumpf_fehler(_rumpf({"anhang": {feld: "QUFB" * 20_000}})) is None


def test_die_ausnahme_gilt_nur_fuer_text():
    """Unter einem Dateischluessel darf kein Objekt die Pruefung umgehen."""
    assert rumpf_fehler(_rumpf({"data": {"notes": "x" * (MAX_TEXT + 1)}}))


def test_nan_wird_weiter_abgelehnt():
    assert "NaN" in rumpf_fehler(b'{"quantity": NaN}')


def test_kaputtes_json_meldet_fastapi_selbst():
    assert rumpf_fehler(b'{"a": 1') is None


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=30)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    yield s
    s.close()


@braucht_api
def test_ein_modell_endpunkt_lehnt_ab(session):
    r = session.post(f"{BASE_URL}/api/sales-inquiries", timeout=30, json={
        "customer_id": "egal", "items": [], "notes": "x" * (MAX_TEXT + 1)})
    assert r.status_code == 422, r.text
    assert "notes" in r.json()["detail"]


@braucht_api
def test_ein_dict_endpunkt_lehnt_ab(session):
    """`split-off` nimmt ein freies dict - ein `max_length` im Modell gaebe es
    hier nicht. Die Absage kommt, bevor der Endpunkt die Position sucht."""
    r = session.post(f"{BASE_URL}/api/packing-items/split-off", timeout=30, json={
        "packing_item_id": "gibt-es-nicht-" + uuid.uuid4().hex[:6], "quantity": 1,
        "target": "lager", "note": "x" * (MAX_TEXT + 1)})
    assert r.status_code == 422, r.text
    assert "note" in r.json()["detail"]


@braucht_api
def test_an_der_grenze_geht_es_weiter_bis_zum_endpunkt(session):
    r = session.post(f"{BASE_URL}/api/packing-items/split-off", timeout=30, json={
        "packing_item_id": "gibt-es-nicht-" + uuid.uuid4().hex[:6], "quantity": 1,
        "target": "lager", "note": "x" * MAX_TEXT})
    assert r.status_code == 404, r.text
