"""
bcrypt blockiert den Arbeitsprozess nicht mehr (AUDIT.md #99).

`verify_password`/`hash_password` liefen direkt im async-Endpunkt. bcrypt
rechnet absichtlich rund 250 ms; in der Zeit stand die Ereignisschleife des
einzigen uvicorn-Prozesses - jede Anmeldung hielt **alle** Nutzer an.

Ein Sucher ueber alle `async def` unter `routes/` und ein Messtest gegen die
laufende API: waehrend mehrere Anmeldungen rechnen, muss `/health` sofort
antworten.
"""
import ast
import os
import threading
import time
from pathlib import Path

import pytest
import requests

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
SYNCHRON = {"verify_password", "hash_password"}


def test_kein_async_endpunkt_ruft_bcrypt_direkt():
    funde = []
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        baum = ast.parse(datei.read_text(encoding="utf-8"))
        for funktion in ast.walk(baum):
            if not isinstance(funktion, ast.AsyncFunctionDef):
                continue
            for knoten in ast.walk(funktion):
                if (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name)
                        and knoten.func.id in SYNCHRON):
                    funde.append(f"{datei.name}:{knoten.lineno} {funktion.name} -> {knoten.func.id}")
    assert not funde, "bcrypt in der Ereignisschleife:\n  " + "\n  ".join(funde)


def test_der_sucher_sieht_das_muster():
    baum = ast.parse("async def f():\n    return verify_password('a', 'b')\n")
    aufrufe = [k.func.id for k in ast.walk(baum) if isinstance(k, ast.Call)]
    assert "verify_password" in aufrufe


@pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
def test_health_antwortet_waehrend_anmeldungen_rechnen():
    """Zehn gleichzeitige (erfolgreiche - sie zaehlen nicht in die Sperre)
    Anmeldungen; dazwischen `/health`. Blockiert bcrypt die Schleife, wartet
    `/health` auf alle zehn (gemessen 1,3 bis 1,5 s; mit Fix 0,0 s)."""
    zugang = {"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
              "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}
    requests.get(f"{BASE_URL}/health", timeout=10)  # Verbindung aufwaermen

    def anmelden():
        requests.post(f"{BASE_URL}/api/auth/login", json=zugang, timeout=60)

    faeden = [threading.Thread(target=anmelden) for _ in range(10)]
    for f in faeden:
        f.start()
    time.sleep(0.15)  # die Anmeldungen sind unterwegs
    start = time.perf_counter()
    antwort = requests.get(f"{BASE_URL}/health", timeout=30)
    dauer = time.perf_counter() - start
    for f in faeden:
        f.join()
    assert antwort.status_code == 200
    assert dauer < 0.5, f"/health brauchte {dauer:.2f} s, waehrend Anmeldungen rechneten"
