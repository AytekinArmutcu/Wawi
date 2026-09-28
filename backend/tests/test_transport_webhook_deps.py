"""
Regressionstests für den Transportrechner-Endpunkt.

Hintergrund: `routes/logistics.py::calculate_transport_webhook` importierte `httpx`
innerhalb der Funktion, das Paket stand aber weder in `requirements.txt` noch im
Image. Die App startete deshalb normal und erst der Klick auf „Berechnen" lief in
einen `ModuleNotFoundError` → HTTP 500. Der bestehende Test in
`test_transport_features.py` prüfte nur `status_code != 404` und ging deshalb durch.

Diese Tests kommen bewusst **ohne Aufruf von Make.com** aus – ein echter Aufruf
würde dort ein Szenario starten und eine Operation verbrauchen.
"""
import importlib.util
import os
from pathlib import Path

import pytest
import requests

BACKEND_DIR = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


# ---------------------------------------------------------------------------
# Abhängigkeit
# ---------------------------------------------------------------------------

def test_httpx_is_importable():
    """Der eigentliche Fehler: httpx fehlte in der Laufzeitumgebung."""
    import httpx  # noqa: F401  – der Import IST der Test
    assert hasattr(httpx, "AsyncClient")


def test_httpx_is_pinned_in_requirements():
    """Der Code importiert httpx – dann muss es auch deklariert sein.

    Genau diese Lücke war die Ursache: `import httpx` im Code, kein Eintrag in
    requirements.txt, also fehlte das Paket im gebauten Image.
    """
    requirements = (BACKEND_DIR / "requirements.txt").read_text(encoding="utf-8")
    declared = {
        line.split("==")[0].strip().lower()
        for line in requirements.splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert "httpx" in declared, "httpx wird im Code importiert, fehlt aber in requirements.txt"
    assert "httpcore" in declared, "httpcore (Abhängigkeit von httpx) fehlt im Freeze"


# ---------------------------------------------------------------------------
# Webhook-URL
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def helpers():
    """`routes/helpers/logistics.py` direkt laden.

    Der normale Paket-Import würde über `routes/__init__.py` alle Router ziehen
    (inkl. weasyprint) und JWT_SECRET verlangen – für zwei reine Funktionen zu viel.
    """
    path = BACKEND_DIR / "routes" / "helpers" / "logistics.py"
    spec = importlib.util.spec_from_file_location("wawi_logistics_helpers", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Eine Vorgabe-URL gibt es seit 2026-09-09 nicht mehr (AUDIT.md #9): ohne
# Variable - auch mit leerer - meldet der Endpunkt 503. Das prueft
# test_webhook_secrets.py; hier bleibt nur, dass die Variable gelesen wird.

def test_webhook_url_honours_env_override(helpers, monkeypatch):
    monkeypatch.setenv("MAKE_TRANSPORT_WEBHOOK_URL", "https://example.invalid/hook")
    assert helpers.get_transport_webhook_url() == "https://example.invalid/hook"


# ---------------------------------------------------------------------------
# Endpunkt
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")
def test_webhook_endpoint_requires_auth():
    """Endpunkt ist erreichbar und abgesichert – ohne Make.com zu behelligen."""
    r = requests.post(
        f"{BASE_URL}/api/transport-calculations/webhook",
        json={"plz": "50", "gewicht_kombinationen": []},
        timeout=15,
    )
    assert r.status_code in (401, 403), (
        f"Erwartet 401/403 ohne Token, war {r.status_code}: {r.text[:200]}"
    )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
