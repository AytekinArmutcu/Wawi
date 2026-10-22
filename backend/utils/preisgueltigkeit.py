"""Preisgueltigkeit des Angebots (CLAUDE.md 5.5i).

Ein Angebot gilt `TAGE` Tage ab dem Angebotsdatum, solange am Angebot kein
eigenes ``valid_until`` steht. Bis 2026-10-21 waren es 30 Tage, gerechnet ab
dem **Abruf** des PDFs (``datetime.now() + 30``): jedes erneute Oeffnen
verschob die Gueltigkeit. Jetzt zaehlt das Angebotsdatum, das PDF aendert sich
beim erneuten Oeffnen nicht.

Keine Anlage schreibt ``valid_until`` (weder das Formular noch eine
Konvertierung), die Frist ist also ueberall diese eine Vorgabe. Ein am
Angebot gesetztes ``valid_until`` (``PUT /sales-quotes/{id}``) geht vor.
"""
from __future__ import annotations

from datetime import datetime, timedelta

#: Tage, die ein Angebot ohne eigenes ``valid_until`` gilt (Entscheidung des
#: Betreibers, 2026-10-21; vorher 30).
TAGE = 10


def _datum(wert) -> datetime | None:
    if isinstance(wert, datetime):
        return wert
    if isinstance(wert, str) and wert.strip():
        try:
            return datetime.fromisoformat(wert.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def gueltig_bis(valid_until, angebotsdatum: datetime) -> datetime:
    """Bis wann das Angebot gilt: ``valid_until``, sonst Angebotsdatum + `TAGE`.

    Ein unlesbares ``valid_until`` (Text an der Datumsstelle) zaehlt wie
    keines - das PDF entsteht trotzdem.
    """
    eigenes = _datum(valid_until)
    if eigenes is not None:
        return eigenes
    return angebotsdatum + timedelta(days=TAGE)


def gueltigkeit_tage(bis: datetime, angebotsdatum: datetime) -> int:
    """Ganze Kalendertage vom Angebotsdatum bis ``bis``, nie negativ."""
    return max((bis.date() - angebotsdatum.date()).days, 0)
