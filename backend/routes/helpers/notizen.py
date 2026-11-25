"""Interne Notizen laufen intern weiter (seit 2026-11-25, CLAUDE.md 5.1d).

Jeder Beleg der Kette hat zwei Kopf-Notizen:

* ``notes`` - geht nach aussen. Die Einkaufsanfrage druckt sie in die Mail an
  jeden angeschriebenen Lieferanten, Angebot und AB drucken sie fuer den
  Kunden als „Bemerkungen", die Bestellung fuer den Lieferanten.
* ``internal_notes`` - nur intern, steht in keiner Mail und auf keinem Beleg.

Bei jeder Umwandlung (Verkaufsanfrage -> Einkaufsanfrage -> Angebot ->
Bestellung -> AB) landet der interne Text der Quelle im ``internal_notes`` des
Ziels, mit Herkunft davor. Die Regel steht hier einmal:

* leerer Text ergibt nichts - ausser ``vermerk_ohne_text``: dort steht schon
  immer ein reiner Herkunftsvermerk („Aus Einkaufsanfrage EA-…" an der
  Bestellung), der bleibt;
* ein Text ohne Herkunft bekommt sie: ``"Aus Verkaufsanfrage VA-1: Text"``;
* ein Text, der schon mit einer Herkunft beginnt (aus einem frueheren
  Schritt), wird **nicht** ein zweites Mal eingepackt - sonst stuende an der
  AB „Aus Angebot: Aus Einkaufsanfrage EA-1: Aus Verkaufsanfrage VA-1: …";
* hat das Ziel schon eigenen Text, wird angehaengt (neue Zeile), nie
  ueberschrieben; steht derselbe Text schon da, nicht doppelt.

Sammelangebot und Sammelbestellung fuehren die Notizen ihrer Quellen als
``"[NR] Text"`` zusammen (:func:`sammelnotiz`), ``notes`` wie
``internal_notes``.
"""
from __future__ import annotations

import re
from typing import Iterable

#: Woran ein Text erkennt, dass er seine Herkunft schon traegt. Die Vorsaetze
#: schreibt nur diese Datei (und die alten Fassungen "Aus Angebot: …" und
#: "Aus Einkaufsanfrage EA-…", die genauso aussahen).
HERKUNFT = re.compile(r"^Aus (Verkaufsanfrage|Einkaufsanfrage|Angebot|Bestellung)\b")


def _text(wert) -> str:
    return wert.strip() if isinstance(wert, str) else ""


def hat_herkunft(text) -> bool:
    """Beginnt der Text schon mit einem Herkunftsvermerk?"""
    return bool(HERKUNFT.match(_text(text)))


def interne_notiz(quelle, herkunft: str, ziel=None, *,
                  vermerk_ohne_text: bool = False) -> str | None:
    """Das ``internal_notes`` des Ziels nach der Uebernahme aus der Quelle.

    ``quelle`` ist der interne Text der Quelle, ``herkunft`` der Vorsatz
    („Aus Verkaufsanfrage VA-2026-00001"), ``ziel`` der interne Text, den das
    Ziel schon hat. Beispiele::

        interne_notiz("Kunde zahlt spaet", "Aus Verkaufsanfrage VA-1")
        -> "Aus Verkaufsanfrage VA-1: Kunde zahlt spaet"
        interne_notiz("Aus Verkaufsanfrage VA-1: X", "Aus Einkaufsanfrage EA-1")
        -> "Aus Verkaufsanfrage VA-1: X"
    """
    text = _text(quelle)
    herkunft = _text(herkunft)
    if not text:
        neu = herkunft if vermerk_ohne_text else ""
    elif hat_herkunft(text):
        # Die erste Herkunft gilt. Wo ohnehin immer ein Vermerk steht, bleibt
        # er als eigene Zeile davor.
        neu = f"{herkunft}\n{text}" if vermerk_ohne_text and herkunft else text
    else:
        neu = f"{herkunft}: {text}" if herkunft else text

    bisher = _text(ziel)
    if not neu:
        return bisher or None
    if not bisher:
        return neu
    if neu in bisher:
        return bisher
    return f"{bisher}\n{neu}"


def sammelnotiz(quellen: Iterable[dict], feld: str, nummernfeld: str) -> str | None:
    """Die Notizen mehrerer Quellen als ``"[NR] Text"`` je Zeile, nur Quellen
    mit Text. ``None``, wenn keine etwas traegt - wie bisher bei ``notes``."""
    teile = [f"[{q.get(nummernfeld)}] {q[feld]}" for q in quellen if q.get(feld)]
    return "\n".join(teile) if teile else None
