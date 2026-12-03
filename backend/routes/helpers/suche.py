"""
Suchbegriffe fuer Mongo-Regex aufbereiten (AUDIT.md #27).

Drei Suchendpunkte reichten den Parameter ``q`` unveraendert in ein
``{"$regex": q}``:

* ``GET /purchase-orders/search/by-number``
* ``GET /project/search``  (fuenf Felder, drei Sammlungen)
* ``GET /production-plan/search`` (fuenf Felder)

Ein Suchbegriff ist damit **Programmcode**, kein Text. Zwei Folgen:

1. **Falsche Treffer.** Wer nach ``BEST-2026-00001`` sucht, sucht nach genau
   dieser Nummer - der Punkt in einer Eingabe wie ``2.5`` steht im Regex aber
   fuer *irgendein* Zeichen. Das faellt im Alltag kaum auf und ist trotzdem
   jedes Mal falsch.
2. **Langsame Scans.** ``(a+)+$`` laesst die Regex-Auswertung ueber jedem
   Dokument katastrophal zurueckfallen (ReDoS). Der Server hat **einen**
   uvicorn-Worker (CLAUDE.md 5.8), eine solche Anfrage blockiert also alle
   anderen Nutzer mit.

Ausserdem faengt der Helfer die zweite Haelfte ab: einen unsinnig langen
Suchbegriff. Auch ein *escapter* Regex ueber 5 Felder x 100 Dokumente kostet,
wenn er 50 kB lang ist.

``sales.py:2783`` machte es schon richtig (``re.escape`` inline); die Stelle
benutzt jetzt denselben Helfer.
"""
from __future__ import annotations

import re
import unicodedata

from fastapi import HTTPException

#: Laenger sucht niemand ernsthaft - und laenger kostet nur.
MAX_SUCHLAENGE = 100


def sortierschluessel(text) -> str:
    """Deutsch sortieren, ohne `locale` vorauszusetzen.

    Gross-/Kleinschreibung zaehlt nicht (`casefold`, dabei wird „ß“ zu „ss“),
    ein Umlaut oder Akzent steht bei seinem Grundbuchstaben: „Äpfel“ bei A,
    „Élan“ bei E. Das ist die Regel des Telefonbuchs (DIN 5007-1), nicht die
    der Duden-Variante 2 (ä = ae) - fuer eine Auswahlliste ist die erste die
    erwartete. Kunden- und Produktauswahl sortieren damit (seit 2026-11-24;
    stand vorher in `helpers/kunden`, dort weiter importierbar).
    """
    zerlegt = unicodedata.normalize("NFKD", str(text or "").casefold())
    return "".join(z for z in zerlegt if not unicodedata.combining(z)).strip()


def suchmuster(q: str, feld: str = "q", verankert: bool = False) -> dict:
    """Aus einem Suchbegriff ein Mongo-Regex-Kriterium machen.

    ``verankert=True`` liefert ``^begriff$`` fuer einen Vergleich auf
    Gleichheit ohne Ruecksicht auf Gross- und Kleinschreibung.
    """
    begriff = (q or "").strip()
    if len(begriff) > MAX_SUCHLAENGE:
        raise HTTPException(
            status_code=422,
            detail=f"{feld}: hoechstens {MAX_SUCHLAENGE} Zeichen",
        )
    muster = re.escape(begriff)
    if verankert:
        muster = f"^{muster}$"
    return {"$regex": muster, "$options": "i"}


def praefix_muster(praefix: str) -> str:
    """Ein Belegnummern-Praefix als Regex-Anfang.

    Das Praefix kommt aus den Geschaeftsregeln. Seit AUDIT.md #11 ist es beim
    Speichern auf ``^[A-Z][A-Z0-9]{0,5}$`` geprueft - hier steht die zweite
    Sperre, damit Altbestand mit einem Praefix wie ``.*`` die Zaehler-
    Erstbefuellung nicht kippt (``_max_suffix`` faende sonst *jeden* Beleg und
    setzte den Zaehler auf dessen hoechste Nummer).
    """
    return re.escape(praefix or "")
