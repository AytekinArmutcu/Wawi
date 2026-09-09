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


def test_ip_aus_forwarded_header_hat_vorrang():
    """Hinter Caddy steht in request.client der Proxy - sonst haetten alle
    Nutzer denselben Zaehler und ein Angreifer sperrte das ganze Haus aus."""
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

    from routes.helpers.rate_limit import login_account_limiter, login_ip_limiter
    from server import app

    login_ip_limiter.clear()
    login_account_limiter.clear()
    # Ohne with-Block: kein Startup-Event, also keine DB-Verbindung noetig.
    yield TestClient(app), login_ip_limiter, login_account_limiter
    login_ip_limiter.clear()
    login_account_limiter.clear()


def test_endpunkt_sperrt_nach_zu_vielen_versuchen_je_ip(app_client):
    client, ip_limiter, _ = app_client
    for _ in range(LOGIN_MAX_FAILURES_IP):
        ip_limiter.record_failure("testclient")

    r = client.post("/api/auth/login", json={"email": "chef@firma.de", "password": "x"})

    assert r.status_code == 429
    assert r.headers.get("retry-after"), "Retry-After fehlt"
    assert int(r.headers["retry-after"]) > 0


def test_endpunkt_sperrt_nach_zu_vielen_versuchen_je_konto(app_client):
    """Verteiltes Raten auf ein Konto laeuft an den IP-Zaehlern vorbei."""
    client, _, account_limiter = app_client
    for _ in range(LOGIN_MAX_FAILURES_ACCOUNT):
        account_limiter.record_failure("chef@firma.de")

    r = client.post("/api/auth/login", json={"email": "Chef@Firma.DE", "password": "x"})

    assert r.status_code == 429, "Gross-/Kleinschreibung darf die Sperre nicht umgehen"
