"""
Login-Sperre gegen Durchprobieren (AUDIT.md #23).

Reiner Unit-Test ohne Datenbank und ohne laufende API: die Uhr wird injiziert,
es wird nichts geschlafen. Wie alle Unit-Tests hier braucht er `JWT_SECRET`
im Environment, weil der Import die App nachzieht (CLAUDE.md 8).
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers.rate_limit import (  # noqa: E402
    LOGIN_MAX_FAILURES_ACCOUNT,
    LOGIN_MAX_FAILURES_ACCOUNT_GLOBAL,
    LOGIN_MAX_FAILURES_IP,
    LOGIN_WINDOW_SECONDS,
    SlidingWindowLimiter,
    client_ip,
)


class FakeClock:
    """Steuerbare Uhr - ersetzt time.monotonic in den Tests."""

    def __init__(self, start: float = 1000.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def limiter(clock):
    return SlidingWindowLimiter(max_events=3, window_seconds=60, clock=clock)


def test_frei_solange_unter_der_grenze(limiter):
    for _ in range(2):
        limiter.record_failure("a")
    assert limiter.retry_after("a") is None


def test_sperrt_beim_erreichen_der_grenze(limiter):
    for _ in range(3):
        limiter.record_failure("a")
    wait = limiter.retry_after("a")
    assert wait is not None
    assert wait == pytest.approx(60)


def test_schluessel_sind_getrennt(limiter):
    for _ in range(3):
        limiter.record_failure("a")
    assert limiter.retry_after("a") is not None
    assert limiter.retry_after("b") is None


def test_fenster_gleitet(limiter, clock):
    """Faellt der aelteste Versuch aus dem Fenster, ist wieder einer frei."""
    for _ in range(3):
        limiter.record_failure("a")
    clock.advance(59)
    assert limiter.retry_after("a") is not None, "innerhalb des Fensters noch gesperrt"
    clock.advance(2)
    assert limiter.retry_after("a") is None, "nach dem Fenster wieder frei"


def test_wartezeit_schrumpft(limiter, clock):
    for _ in range(3):
        limiter.record_failure("a")
    clock.advance(20)
    assert limiter.retry_after("a") == pytest.approx(40)


def test_erfolg_raeumt_den_zaehler(limiter):
    for _ in range(3):
        limiter.record_failure("a")
    assert limiter.retry_after("a") is not None
    limiter.reset("a")
    assert limiter.retry_after("a") is None


def test_gestaffelte_versuche_sperren_nicht(limiter, clock):
    """Wer alle 30 s einmal danebengreift, laeuft nie in die Sperre."""
    for _ in range(20):
        assert limiter.retry_after("a") is None
        limiter.record_failure("a")
        clock.advance(30)


def test_speicher_waechst_nicht_unbegrenzt(clock):
    lim = SlidingWindowLimiter(max_events=1, window_seconds=10, clock=clock)
    for i in range(50):
        lim.record_failure(f"key-{i}")
    clock.advance(11)          # alle Eintraege abgelaufen
    lim.record_failure("neu")  # loest das Aufraeumen aus
    assert len(lim._events) == 1, "abgelaufene Schluessel muessen verschwinden"


def test_grenzwerte_sind_gesetzt():
    assert LOGIN_MAX_FAILURES_ACCOUNT == 10
    assert LOGIN_WINDOW_SECONDS == 15 * 60


def test_ip_grenze_ist_grosszuegiger_als_kontogrenze():
    """Hinter einer IP sitzt ein ganzes Buero (NAT).

    Mit gleichen Werten sperrten zehn Vertipper quer durch die Belegschaft
    **alle** Mitarbeiter aus - auch die mit richtigem Passwort, denn geraeumt
    wird der Zaehler erst bei einer erfolgreichen Anmeldung, und die laesst die
    Sperre nicht mehr durch. Im Integrationslauf liefen so 305 Anfragen in
    ein 429.
    """
    assert LOGIN_MAX_FAILURES_IP > LOGIN_MAX_FAILURES_ACCOUNT


def test_max_events_muss_sinnvoll_sein():
    with pytest.raises(ValueError):
        SlidingWindowLimiter(max_events=0, window_seconds=60)


# ---------------------------------------------------------------------------
# Herkunfts-IP
# ---------------------------------------------------------------------------

class FakeRequest:
    def __init__(self, host=None, forwarded=None):
        self.client = type("C", (), {"host": host})() if host else None
        self.headers = {"x-forwarded-for": forwarded} if forwarded else {}


def test_ip_aus_der_verbindung():
    assert client_ip(FakeRequest(host="203.0.113.7")) == "203.0.113.7"


def test_forwarded_header_zaehlt_nicht_ohne_freigabe(monkeypatch):
    """AUDIT.md #98: wer das Backend direkt erreicht, verschaffte sich mit
    einem erfundenen Header je Anfrage einen frischen Zaehler. Hinter Caddy
    setzt uvicorn `request.client` selbst (`--proxy-headers`)."""
    monkeypatch.delenv("TRUST_FORWARDED_FOR", raising=False)
    req = FakeRequest(host="172.18.0.5", forwarded="203.0.113.7, 172.18.0.5")
    assert client_ip(req) == "172.18.0.5"


def test_forwarded_header_mit_freigabe(monkeypatch):
    """Fuer einen Proxy vor einem uvicorn ohne `--proxy-headers`."""
    monkeypatch.setenv("TRUST_FORWARDED_FOR", "1")
    req = FakeRequest(host="172.18.0.5", forwarded="203.0.113.7, 172.18.0.5")
    assert client_ip(req) == "203.0.113.7"


def test_ip_ohne_alles():
    assert client_ip(FakeRequest()) == "unbekannt"


# ---------------------------------------------------------------------------
# Der Endpunkt selbst
#
# Die Sperre greift **vor** dem Datenbankzugriff. Der 429-Fall laesst sich
# deshalb ohne MongoDB pruefen - genau das ist hier der Punkt: ein Angreifer
# soll gar nicht erst bis zur Datenbank durchkommen.
# ---------------------------------------------------------------------------

@pytest.fixture
def app_client():
    from starlette.testclient import TestClient

    from routes.helpers.rate_limit import (
        login_account_global_limiter, login_account_limiter, login_ip_limiter)
    from server import app

    alle = (login_ip_limiter, login_account_limiter, login_account_global_limiter)
    for lim in alle:
        lim.clear()
    # Ohne with-Block: kein Startup-Event, also keine DB-Verbindung noetig.
    # Ohne Datenbank endet eine Anfrage, die an allen Sperren vorbeikommt, in
    # einem Fehler - `raise_server_exceptions=False` macht daraus eine 500,
    # die sich von einem 429 unterscheiden laesst.
    yield (TestClient(app, raise_server_exceptions=False), login_ip_limiter,
           login_account_limiter, login_account_global_limiter)
    for lim in alle:
        lim.clear()


def test_endpunkt_sperrt_nach_zu_vielen_versuchen_je_ip(app_client):
    client, ip_limiter, _, _ = app_client
    for _ in range(LOGIN_MAX_FAILURES_IP):
        ip_limiter.record_failure("testclient")

    r = client.post("/api/auth/login", json={"email": "chef@firma.de", "password": "x"})

    assert r.status_code == 429
    assert r.headers.get("retry-after"), "Retry-After fehlt"
    assert int(r.headers["retry-after"]) > 0


def test_endpunkt_sperrt_das_konto_fuer_die_ratende_herkunft(app_client):
    """Die eigentliche Sperre: zehn Fehlversuche von **dieser** Herkunft."""
    client, _, account_limiter, _ = app_client
    for _ in range(LOGIN_MAX_FAILURES_ACCOUNT):
        account_limiter.record_failure("chef@firma.de|testclient")

    r = client.post("/api/auth/login", json={"email": "Chef@Firma.DE", "password": "x"})

    assert r.status_code == 429, "Gross-/Kleinschreibung darf die Sperre nicht umgehen"


def test_raten_von_anderswo_sperrt_den_nutzer_nicht_aus(app_client):
    """AUDIT.md #82: zehn falsche Passwoerter von einer fremden Adresse
    sperrten das Konto fuer alle - ein Aussperr-Werkzeug ohne Zugangsdaten."""
    client, _, account_limiter, _ = app_client
    for _ in range(LOGIN_MAX_FAILURES_ACCOUNT):
        account_limiter.record_failure("chef@firma.de|203.0.113.66")

    r = client.post("/api/auth/login", json={"email": "chef@firma.de", "password": "x"})

    assert r.status_code != 429, r.text


def test_endpunkt_sperrt_verteiltes_raten_je_konto(app_client):
    """Verteiltes Raten laeuft an IP- und Paar-Zaehlern vorbei - dafuer gibt es
    die hohe Grenze je Konto allein."""
    client, _, _, global_limiter = app_client
    for _ in range(LOGIN_MAX_FAILURES_ACCOUNT_GLOBAL):
        global_limiter.record_failure("chef@firma.de")

    r = client.post("/api/auth/login", json={"email": "Chef@Firma.DE", "password": "x"})

    assert r.status_code == 429


def test_die_kontogrenze_ist_deutlich_hoeher_als_die_paargrenze():
    """Sonst waere sie wieder das Aussperr-Werkzeug aus AUDIT.md #82."""
    assert LOGIN_MAX_FAILURES_ACCOUNT_GLOBAL >= 5 * LOGIN_MAX_FAILURES_ACCOUNT


def test_reset_prefix_trifft_nur_das_konto(clock):
    lim = SlidingWindowLimiter(max_events=1, window_seconds=60, clock=clock)
    for key in ("chef@firma.de|1.1.1.1", "chef@firma.de|2.2.2.2", "chefin@firma.de|1.1.1.1"):
        lim.record_failure(key)
    lim.reset_prefix("chef@firma.de|")
    assert lim.retry_after("chef@firma.de|1.1.1.1") is None
    assert lim.retry_after("chef@firma.de|2.2.2.2") is None
    assert lim.retry_after("chefin@firma.de|1.1.1.1") is not None
