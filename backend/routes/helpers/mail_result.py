"""
Ein gescheiterter Mailversand ist ein Fehler, kein Erfolg (AUDIT.md #16).

`email_service.send_email` faengt jede Resend-Exception ab und gibt
``{"success": False, "error": ...}`` zurueck. Die fuenf Versand-Routen reichten
das unveraendert mit **HTTP 200** weiter, und **kein** Aufrufer im Frontend
prueft ``res.data.success``. Fehlte der Key oder griff ein Rate-Limit, sah der
Anwender „Versendet", das Fenster schloss sich - und der Beleg blieb im alten
Status.

Bei einer Rechnung ist das nicht nur ein Anzeigefehler: der Kunde hat sie nie
bekommen, waehrend im System der Versand als erfolgt gilt und die Zahlungs-
und Mahnfristen von einem Datum laufen, an dem nichts passiert ist.

Die Statuswahl trennt zwei Ursachen, weil sie verschiedene Leute betreffen:

* **503** - der Dienst ist gar nicht eingerichtet (`RESEND_API_KEY` fehlt).
  Das muss der Betreiber richten, ein zweiter Versuch hilft nicht. Gleiche
  Bedeutung wie beim fehlenden Make.com-Webhook (AUDIT.md #2).
* **502** - der Versand ist unterwegs gescheitert (Rate-Limit, abgelehnte
  Adresse, Ausfall). Ein spaeterer Versuch kann klappen.
"""
from __future__ import annotations

from fastapi import HTTPException


def assert_mail_versendet(result: dict, beleg: str = "Beleg") -> dict:
    """Den Rueckgabewert von ``send_email`` pruefen und durchreichen.

    Wird **vor** jeder Statusaenderung am Beleg aufgerufen: der Beleg gilt nur
    dann als versendet, wenn er es auch ist.
    """
    if result.get("success"):
        return result

    grund = result.get("error") or "unbekannter Fehler"
    if result.get("reason") == "not_configured":
        raise HTTPException(
            status_code=503,
            detail=("E-Mail-Versand ist nicht eingerichtet (RESEND_API_KEY fehlt). "
                    f"{beleg} wurde nicht verschickt."),
        )
    raise HTTPException(
        status_code=502,
        detail=f"{beleg} konnte nicht verschickt werden: {grund}",
    )
