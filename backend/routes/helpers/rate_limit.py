"""
Ratenbegrenzung fuer den Login (AUDIT.md #23).

Der Anmeldeendpunkt hatte keinerlei Bremse: weder ein Limit, noch eine Sperre
nach Fehlversuchen, noch eine Passwortregel. Wer eine Mitarbeiteradresse
kannte, konnte Passwoerter unbegrenzt durchprobieren.

**Bewusst ohne Zusatzbibliothek.** `slowapi` waere der uebliche Griff, bringt
aber `limits` und eine optionale Redis-Anbindung mit. Hier laeuft genau ein
uvicorn-Prozess (`--workers 1` im Dockerfile, `--reload` in der Entwicklung),
es geht um einen einzigen Endpunkt, und ein Zaehler im Speicher reicht dafuer
vollstaendig - er laesst sich ausserdem ohne laufende Infrastruktur testen.

**Grenze:** Die Zaehler leben im Prozess. Ein Neustart setzt sie zurueck, und
bei mehreren Workern haette jeder seine eigenen. Wer den Dienst je auf
mehrere Prozesse zieht, braucht einen gemeinsamen Speicher (Redis) - sonst
vervielfacht sich das Limit mit der Anzahl der Worker.
"""
from __future__ import annotations

import os
import threading
import time
from collections import deque
from typing import Callable, Deque, Dict, Optional


class SlidingWindowLimiter:
    """Zaehlt Ereignisse je Schluessel in einem gleitenden Zeitfenster.

    Gezaehlt werden **nur Fehlversuche**. Eine erfolgreiche Anmeldung raeumt
    den Schluessel ab (`reset`), damit der normale Betrieb nie in die Sperre
    laeuft.

    `clock` ist injizierbar, damit Tests nicht warten muessen. Voreinstellung
    ist `time.monotonic` - keine Wanduhr, sonst wuerde eine Zeitumstellung
    oder ein NTP-Sprung die Sperre aufheben oder verlaengern.
    """

    #: Schutz gegen unbegrenztes Wachstum: mehr verschiedene Schluessel als
    #: hier haelt der Speicher nicht. Beim Ueberschreiten fliegen die
    #: laengst abgelaufenen Eintraege raus (siehe `_prune`).
    MAX_KEYS = 10_000

    def __init__(self, max_events: int, window_seconds: float,
                 clock: Callable[[], float] = time.monotonic) -> None:
        if max_events < 1:
            raise ValueError("max_events muss mindestens 1 sein")
        self.max_events = max_events
        self.window_seconds = window_seconds
        self._clock = clock
        self._events: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    # -- intern ---------------------------------------------------------
    def _drop_expired(self, bucket: Deque[float], now: float) -> None:
        limit = now - self.window_seconds
        while bucket and bucket[0] <= limit:
            bucket.popleft()

    def _prune(self, now: float) -> None:
        """Abgelaufene Schluessel vergessen.

        Wichtig: es genuegt **nicht**, nur leere Eimer zu entfernen. Ein Eimer
        wird erst geleert, wenn genau sein Schluessel wieder angefasst wird -
        eine IP, die einmal danebengriff und nie wiederkam, bliebe sonst fuer
        immer im Speicher. Deshalb faellt hier alles raus, dessen **juengster**
        Eintrag aus dem Fenster gelaufen ist.

        Der Durchlauf ist O(Anzahl Schluessel), laeuft aber nur bei einem
        Fehlversuch - und genau die sind ja begrenzt.
        """
        limit = now - self.window_seconds
        for key in [k for k, b in self._events.items() if not b or b[-1] <= limit]:
            del self._events[key]
        # Notbremse, falls sehr viele verschiedene Schluessel gleichzeitig
        # aktiv sind: die mit dem aeltesten letzten Versuch fliegen zuerst.
        if len(self._events) > self.MAX_KEYS:
            for key in sorted(self._events, key=lambda k: self._events[k][-1])[
                : len(self._events) - self.MAX_KEYS
            ]:
                del self._events[key]

    # -- oeffentlich ----------------------------------------------------
    def retry_after(self, key: str) -> Optional[float]:
        """Sekunden bis zur naechsten erlaubten Anfrage, sonst ``None``.

        ``None`` heisst: der Schluessel ist frei. Ein Wert heisst: gesperrt,
        und zwar so lange, bis der aelteste Fehlversuch aus dem Fenster
        gefallen ist.
        """
        now = self._clock()
        with self._lock:
            bucket = self._events.get(key)
            if bucket is None:
                return None
            self._drop_expired(bucket, now)
            if len(bucket) < self.max_events:
                return None
            return max(0.0, bucket[0] + self.window_seconds - now)

    def record_failure(self, key: str) -> None:
        now = self._clock()
        with self._lock:
            bucket = self._events.setdefault(key, deque())
            self._drop_expired(bucket, now)
            bucket.append(now)
            self._prune(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def reset_prefix(self, prefix: str) -> None:
        """Alle Schluessel mit diesem Anfang vergessen - etwa jedes Paar aus
        einem Konto und beliebiger Herkunft (``"chef@firma.de|"``)."""
        with self._lock:
            for key in [k for k in self._events if k.startswith(prefix)]:
                del self._events[key]

    def clear(self) -> None:
        """Alles vergessen - nur fuer Tests."""
        with self._lock:
            self._events.clear()


def _aus_umgebung(name: str, vorgabe: int) -> int:
    """Grenzwert aus der Umgebung, sonst die Vorgabe."""
    roh = os.environ.get(name)
    if not roh:
        return vorgabe
    try:
        wert = int(roh)
    except ValueError:
        return vorgabe
    return wert if wert > 0 else vorgabe


#: **Je Konto und Herkunft** ist die eigentliche Verteidigung: zehn
#: Fehlversuche in 15 Minuten. Nicht strenger, weil es keinen Weg gibt, ein
#: Passwort selbst zuruecksetzen zu lassen - wer sich aussperrt, wartet die
#: Sperre ab oder braucht einen Admin (`POST /users/{id}/set-password`, der
#: die Sperre seit AUDIT.md #82 auch raeumt).
#:
#: **Das Paar, nicht das Konto allein** (AUDIT.md #82). Bis 2026-09-24 hing
#: die Sperre nur an der E-Mail-Adresse: zehn falsche Passwoerter von
#: irgendwoher sperrten das Konto fuer alle. Wer die Adresse des Admins kannte
#: - sie steht in jeder Mail -, hielt ihn mit einem Skript dauerhaft draussen,
#: auf dem oeffentlichen Server ohne jedes Zugangsdatum. Jetzt sperrt das
#: Raten nur die Herkunft, von der geraten wird.
LOGIN_MAX_FAILURES_ACCOUNT = _aus_umgebung("LOGIN_MAX_FAILURES_ACCOUNT", 10)

#: **Je Konto allein**, deutlich hoeher: faengt nur noch verteiltes Raten von
#: vielen Adressen, an dem die beiden anderen Zaehler vorbeilaufen. Wer das
#: Konto hierueber aussperren will, braucht mindestens zehn Herkuenfte - und
#: der Admin-Reset raeumt die Sperre.
LOGIN_MAX_FAILURES_ACCOUNT_GLOBAL = _aus_umgebung("LOGIN_MAX_FAILURES_ACCOUNT_GLOBAL", 100)

#: **Je IP** deutlich grosszuegiger, und das ist kein Nachlassen, sondern eine
#: Korrektur: hinter einer Adresse sitzt in aller Regel ein ganzes Buero (NAT).
#: Mit demselben Wert wie beim Konto sperrten zehn Vertipper quer durch die
#: Belegschaft **alle** Mitarbeiter aus - auch die, die ihr Passwort richtig
#: eingeben, denn der Zaehler wird erst bei einer erfolgreichen Anmeldung
#: geraeumt, und genau die laesst die Sperre nicht mehr durch. Aufgefallen im
#: Integrationslauf: 305 Anfragen liefen in ein 429, nachdem einige Tests
#: absichtlich falsche Passwoerter geschickt hatten.
#:
#: Die IP-Grenze ist damit nur noch der Auffangschutz gegen einen Angreifer,
#: der viele Konten durchprobiert - gegen das Raten an *einem* Konto greift
#: vorher die Kontogrenze.
LOGIN_MAX_FAILURES_IP = _aus_umgebung("LOGIN_MAX_FAILURES_IP", 50)

LOGIN_WINDOW_SECONDS = _aus_umgebung("LOGIN_FAILURE_WINDOW_SECONDS", 15 * 60)

#: Alter Name, damit bestehende Importe nicht brechen.
LOGIN_MAX_FAILURES = LOGIN_MAX_FAILURES_ACCOUNT

login_ip_limiter = SlidingWindowLimiter(LOGIN_MAX_FAILURES_IP, LOGIN_WINDOW_SECONDS)
login_account_limiter = SlidingWindowLimiter(LOGIN_MAX_FAILURES_ACCOUNT, LOGIN_WINDOW_SECONDS)
login_account_global_limiter = SlidingWindowLimiter(
    LOGIN_MAX_FAILURES_ACCOUNT_GLOBAL, LOGIN_WINDOW_SECONDS)


def konto_herkunft(account: str, ip: str) -> str:
    """Schluessel des Konto-Zaehlers: Konto **und** Herkunft (AUDIT.md #82)."""
    return f"{account}|{ip}"


def login_sperren_aufheben(account: str) -> None:
    """Alle Anmeldesperren eines Kontos raeumen - fuer den Admin-Reset.

    Vorher half `set-password` gegen eine Sperre nicht: geraeumt wurde nur
    bei einer erfolgreichen Anmeldung, und genau die liess die Sperre nicht zu.
    """
    login_account_limiter.reset_prefix(konto_herkunft(account, ""))
    login_account_global_limiter.reset(account)

#: **Passwortwechsel** (AUDIT.md #81), je Nutzer-ID. `change-password` prueft
#: das aktuelle Passwort und war der zweite Weg, es zu raten - ungebremst. Wer
#: ein Sitzungstoken hatte, riet es durch, setzte ein eigenes und machte aus
#: einem 24-Stunden-Zugriff einen dauerhaften.
#:
#: **Ein eigener Zaehler, nicht der des Logins.** Sonst sperrte jemand mit
#: einem gestohlenen Token den echten Nutzer aus der Anmeldung aus - genau das
#: Aussperr-Werkzeug aus AUDIT.md #82. So bleibt nur der Passwortwechsel
#: gesperrt; anmelden kann sich der Nutzer weiter. Grenze und Fenster wie beim
#: Konto.
password_change_limiter = SlidingWindowLimiter(LOGIN_MAX_FAILURES_ACCOUNT, LOGIN_WINDOW_SECONDS)

#: **Testmail ueber das eigene Postfach** (``POST /auth/smtp/test``, seit
#: 2026-12-01), je Nutzer-ID: 5 Versuche in 10 Minuten. Jeder Versuch meldet
#: sich am fremden Mailserver an - ungebremst liesse sich darueber ein
#: Passwort durchprobieren oder das Postfach sperren. Gezaehlt wird jeder
#: Versuch, auch ein gelungener.
SMTP_TEST_MAX = 5
SMTP_TEST_FENSTER_SEKUNDEN = 10 * 60
smtp_test_limiter = SlidingWindowLimiter(SMTP_TEST_MAX, SMTP_TEST_FENSTER_SEKUNDEN)


def _vertraue_forwarded() -> bool:
    return (os.environ.get("TRUST_FORWARDED_FOR") or "").strip().lower() in ("1", "true", "ja", "yes")


def client_ip(request) -> str:
    """Herkunfts-IP der Anfrage.

    Hinter Caddy steht in ``request.client`` die IP des Proxys - ohne
    Korrektur teilten sich alle Nutzer einen Zaehler und ein einziger
    Angreifer sperrte damit das ganze Haus aus. uvicorn setzt ``request.client``
    aus ``X-Forwarded-For``, sobald es mit ``--proxy-headers`` und passendem
    ``--forwarded-allow-ips`` laeuft (siehe backend/Dockerfile). Das ist der
    vorgesehene Weg, auf dem der Header zaehlt.

    Den Header selbst liest diese Funktion nur, wenn ``TRUST_FORWARDED_FOR``
    gesetzt ist - fuer einen Betrieb hinter einem Proxy **ohne** diese
    Schalter. Vorher las sie ihn immer und vor ``request.client`` (AUDIT.md
    #98): wer das Backend direkt erreichte, schickte je Anfrage eine neue
    Adresse mit und bekam je Anfrage einen frischen Zaehler.
    """
    if _vertraue_forwarded() and request is not None:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            first = forwarded.split(",")[0].strip()
            if first:
                return first
    client = getattr(request, "client", None)
    return getattr(client, "host", None) or "unbekannt"
