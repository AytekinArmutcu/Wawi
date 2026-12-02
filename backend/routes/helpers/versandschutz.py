"""
Bremse und Wiederholungsschutz fuer den Mailversand (AUDIT.md #94).

Die sechs Versender kannten weder eine Ratenbegrenzung noch einen Blick auf
einen gerade erfolgten Versand. Ein Mitarbeiter konnte dieselbe Rechnung
hundertfach an den Kunden schicken - ein Doppelklick genuegte fuer zwei -,
das Kontingent bei Resend liess sich aufbrauchen, bis echte Versaende mit 502
scheiterten. Und jeder Aufruf renderte zuerst das PDF, bei Rechnungen samt
ZUGFeRD-XML, **bevor** sich herausstellte, dass gar kein Schluessel
eingerichtet ist: ein billiger Weg, den einzigen Arbeitsprozess zu
beschaeftigen.

:class:`Versandschutz` haengt als Abhaengigkeit an jedem Versender und wird
**nach** der Empfaengerpruefung und **vor** dem Rendern gerufen:

1. **Eingerichtet?** Ohne ``RESEND_API_KEY`` gleich 503 - dieselbe Meldung wie
   in ``mail_result`` nach dem Versuch, nur ohne PDF davor. Ausnahme (seit
   2026-12-01): der Nutzer versendet ueber sein eigenes Postfach (SMTP,
   CLAUDE.md 5.9a). Die Bremse je Nutzer gilt fuer beide Wege.
2. **Bremse je Nutzer:** ``MAIL_MAX_PER_USER`` Versandvorgaenge (Vorgabe 30) in
   ``MAIL_WINDOW_SECONDS`` (Vorgabe 600), darueber 429 mit ``Retry-After``.
   Gezaehlt wird jeder Vorgang, der bis zum Rendern kommt, auch ein
   gescheiterter - das Kontingent bei Resend zaehlt ebenso.
   30 statt der 20 aus dem Audit: eine Einkaufsanfrage geht je Lieferant als
   eigener Aufruf raus, und zehn Lieferanten sind kein Missbrauch.
3. **Laeuft gerade:** derselbe Beleg an dieselben Adressen, waehrend der
   erste Aufruf noch rendert oder sendet - 409. Das faengt den Doppelklick,
   den das Protokoll nicht sehen kann, weil es erst **nach** dem Versand
   geschrieben wird.
4. **Gerade eben verschickt:** steht zu diesem Beleg und einer dieser Adressen
   ein Protokolleintrag aus den letzten ``WIEDERHOLUNG_SEKUNDEN`` (60), kommt
   409 mit der Zeit bis zum naechsten Versuch. Ein bewusstes zweites Mal geht
   danach ganz normal.

**Grenze wie beim Login** (``rate_limit.py``): die Zaehler und die laufenden
Vorgaenge leben im Prozess; `--workers 1` im Dockerfile ist Voraussetzung.
"""
from __future__ import annotations

import math
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional

from fastapi import HTTPException

from .rate_limit import SlidingWindowLimiter, _aus_umgebung

MAIL_MAX_JE_NUTZER = _aus_umgebung("MAIL_MAX_PER_USER", 30)
MAIL_FENSTER_SEKUNDEN = _aus_umgebung("MAIL_WINDOW_SECONDS", 10 * 60)

#: So lange nach einem Versand an dieselbe Adresse gilt ein zweiter als
#: Versehen.
WIEDERHOLUNG_SEKUNDEN = 60

#: Ein laufender Vorgang, der nach dieser Zeit noch eingetragen ist, gilt als
#: verwaist (etwa ein haengender Prozess) und sperrt nicht laenger.
LAUF_VERFALL_SEKUNDEN = 5 * 60

mail_limiter = SlidingWindowLimiter(MAIL_MAX_JE_NUTZER, MAIL_FENSTER_SEKUNDEN)

#: Schluessel laufender Versandvorgaenge -> Startzeit (monotonic).
_laufend: Dict[str, float] = {}


def _schluessel(belegart: str, beleg_id: str, empfaenger: Iterable[str]) -> str:
    adressen = sorted({str(a).strip().lower() for a in empfaenger if a})
    return f"{belegart}|{beleg_id}|{','.join(adressen)}"


def _mail_eingerichtet() -> bool:
    from services import email_service
    return bool(email_service.api_key)


async def _smtp_eingerichtet(db, current_user) -> bool:
    """Versendet dieser Nutzer ueber sein eigenes Postfach (CLAUDE.md 5.9a)?

    Dann braucht er kein ``RESEND_API_KEY`` - das 503 traefe ihn zu Unrecht.
    Ohne Schluessel ``SMTP_SECRET_KEY`` fragt `zugang_des_nutzers` die
    Datenbank gar nicht erst."""
    from .postfach import zugang_des_nutzers
    zugang, _ = await zugang_des_nutzers(db, str(getattr(current_user, "id", "") or ""))
    return zugang is not None


class Versandschutz:
    """Je Anfrage eine Instanz; gibt ihren laufenden Vorgang beim Abbau frei."""

    def __init__(self) -> None:
        self._eigene: List[str] = []

    async def pruefen(self, db, current_user, *, belegart: str, beleg_id: str,
                      empfaenger, protokoll_belegart: Optional[str] = None,
                      beleg: str = "Der Beleg") -> None:
        """Alle vier Pruefungen, in dieser Reihenfolge.

        ``protokoll_belegart`` ist die Belegart im Versandprotokoll, falls sie
        vom Schluessel abweicht; ``""`` schaltet die Pruefung auf einen
        gerade erfolgten Versand ab (Abweichungs-Mail: zwei Positionen
        derselben Bestellung gehen legitim kurz nacheinander an denselben
        Kunden, und das Protokoll kennt die Position nicht).
        """
        adressen = [str(a).strip() for a in ([empfaenger] if isinstance(empfaenger, str)
                                             else (empfaenger or [])) if a]

        if not _mail_eingerichtet() and not await _smtp_eingerichtet(db, current_user):
            raise HTTPException(
                status_code=503,
                detail=("E-Mail-Versand ist nicht eingerichtet (RESEND_API_KEY fehlt). "
                        f"{beleg} wurde nicht verschickt."),
            )

        nutzer = str(getattr(current_user, "id", "") or "")
        warte = mail_limiter.retry_after(nutzer)
        if warte is not None:
            sekunden = max(1, math.ceil(warte))
            raise HTTPException(
                status_code=429,
                detail=(f"Zu viele Mails in kurzer Zeit - hoechstens {MAIL_MAX_JE_NUTZER} in "
                        f"{MAIL_FENSTER_SEKUNDEN // 60} Minuten. Naechster Versand in "
                        f"{sekunden} Sekunden moeglich."),
                headers={"Retry-After": str(sekunden)},
            )

        schluessel = _schluessel(belegart, beleg_id, adressen)
        jetzt = time.monotonic()
        seit = _laufend.get(schluessel)
        if seit is not None and jetzt - seit < LAUF_VERFALL_SEKUNDEN:
            raise HTTPException(
                status_code=409,
                detail=f"{beleg} wird gerade an diese Adresse verschickt.",
            )
        _laufend[schluessel] = jetzt
        self._eigene.append(schluessel)

        art = belegart if protokoll_belegart is None else protokoll_belegart
        if art:
            grenze = datetime.now(timezone.utc) - timedelta(seconds=WIEDERHOLUNG_SEKUNDEN)
            varianten = sorted({a for a in adressen} | {a.lower() for a in adressen})
            frueher = await db.sent_emails.find_one(
                {"document_type": art, "document_id": beleg_id,
                 "recipient": {"$in": varianten}, "sent_at": {"$gte": grenze}},
                {"_id": 0, "recipient": 1, "sent_at": 1},
                sort=[("sent_at", -1)],
            )
            if frueher:
                gesendet = frueher["sent_at"]
                if gesendet.tzinfo is None:
                    gesendet = gesendet.replace(tzinfo=timezone.utc)
                vor = max(0, int((datetime.now(timezone.utc) - gesendet).total_seconds()))
                raise HTTPException(
                    status_code=409,
                    detail=(f"{beleg} ging vor {vor} Sekunden bereits an "
                            f"{frueher['recipient']}. Ein zweiter Versand ist in "
                            f"{max(1, WIEDERHOLUNG_SEKUNDEN - vor)} Sekunden moeglich."),
                )

        mail_limiter.record_failure(nutzer)

    def freigeben(self) -> None:
        for schluessel in self._eigene:
            _laufend.pop(schluessel, None)
        self._eigene.clear()


async def versandschutz():
    """FastAPI-Abhaengigkeit: ``schutz: Versandschutz = Depends(versandschutz)``.

    Als Abhaengigkeit mit ``yield``, damit der laufende Vorgang auch dann
    freigegeben wird, wenn der Versender mit einer Ausnahme abbricht.
    """
    schutz = Versandschutz()
    try:
        yield schutz
    finally:
        schutz.freigeben()
