"""
Welche Preiszeile gilt (seit 2026-11-27, CLAUDE.md 5.4).

Preiszeilen sind die ``variants`` einer Angebots-, AB- oder Anfrageposition:
je Material und Menge eine Zeile mit EK, Lieferant, Lieferzeit und VK
(``selected_vk_per_1000``). Bis 2026-11-27 entschieden neun Stellen nach
sechs verschiedenen Regeln, welche davon gilt. Nach der Freigabe einer
Material-Alternative rechneten Angebots- und AB-Summe deshalb mit der ersten
Zeile der Menge (dem Hauptmaterial), und bei gleichem Material mit anderer
Staerke (LDPE 50 -> LDPE 30) gingen auch Rechnung und Bestellung - Lieferant
und EK - an die Zeile des Hauptmaterials.

Hier steht die Regel **einmal**; gespiegelt in
``frontend/src/utils/preiszeilen.js`` (ohne Importe, die Spiegeltests laden
die Datei direkt), geprueft von ``tests/test_preiszeilen_gespiegelt.py``.

``material_schluessel(quelle)``
    Material (klein, getrimmt) + Staerke als Zahl (Text nur, wenn es keine
    Zahl ist; leer/0 = keine) + Verbund in Reihenfolge (je Material und
    Staerke, nur Eintraege mit beidem). Die **Optik gehoert nicht dazu**.
    Dieselbe Regel, nach der das Angebots-PDF Zeilen eines Materials
    zusammenfasst (frueher ``pdf_service._material_schluessel``).

``gewaehlte_zeile(position)``
    1. **Ohne Freigabe** (``selected_quantity`` leer oder keine Zahl): die
       Basiszeile (``is_base``), sonst die erste.
    2. **Mit Freigabe**: unter den Zeilen mit ``quantity == selected_quantity``
       (Mengen als Zahl verglichen, ``20000``, ``20000.0`` und ``"20000"``
       sind dieselbe) in dieser Reihenfolge:

       a. die Zeilen, deren ``material_schluessel`` dem der Position gleicht
          (mit Staerke und Verbund) - die Freigabe (``ApprovalModal``)
          schreibt die gewaehlte Alternative in die Hauptfelder der Position,
          die Position traegt danach also die gewaehlte Spezifikation;
       b. gibt es keine, die mit gleichem Materialnamen (frueheres
          Verhalten, z. B. Altzeilen ohne Staerke);
       c. sonst alle Zeilen dieser Menge.

       Innerhalb der ersten nicht leeren Stufe zaehlen Zeilen mit passendem
       Druck vor den uebrigen. Passend heisst: jedes Druckfeld der Zeile
       (``print_sides``, ``color_count``), das gesetzt ist, gleicht dem der
       Position (als Text). Eine Zeile **ohne** Druckfelder gilt als „fuer
       jeden Druck“ und damit als passend. Heute tragen die Zeilen keinen
       Druck - die Stufe wirkt erst, wenn ein spaeterer Schritt ihn
       schreibt. Bei Gleichstand die erste (mehrere Lieferanten je Material
       und Menge sind moeglich, dort bleibt es bei der ersten).
    3. Keine Zeile mit der freigegebenen Menge: ``None``.

Anknuepfungspunkte fuer spaeter: ein gespeicherter Zeilenschluessel aus der
Freigabe gehoert als Regel **vor** 2a (eine Zeile mit genau diesem Schluessel
gewinnt); ein Preis je Druck braucht nur die Druckfelder an den Zeilen, die
Rangfolge in 2 bleibt.

Keine Datenbank, keine Importe aus ``routes/``.
"""
from __future__ import annotations

import math
import re

#: Eine Dezimalzahl als Text - dieselbe Lesart wie ``utils.pricing.stueckzahl``.
_DEZIMALZAHL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")

#: Die Druckfelder einer Zeile, die die Auswahl kennt.
DRUCKFELDER = ("print_sides", "color_count")


def _zahl(wert) -> float | None:
    """Zahl oder Text mit einer Dezimalzahl als ``float``; Wahrheitswert,
    anderer Text, nicht endlich oder sonst etwas: ``None``."""
    if isinstance(wert, bool):
        return None
    if isinstance(wert, (int, float)):
        zahl = float(wert)
    elif isinstance(wert, str) and _DEZIMALZAHL.fullmatch(wert.strip()):
        zahl = float(wert.strip())
    else:
        return None
    return zahl if math.isfinite(zahl) else None


def _dicke(wert):
    """Eine Staerke fuer den Materialschluessel: Zahl, sonst Text, leer/0 -> None."""
    zahl = _zahl(wert)
    if zahl is not None:
        return zahl or None
    if wert is None:
        return None
    return str(wert).strip() or None


def _name(wert) -> str:
    return str(wert or "").strip().lower()


def material_schluessel(quelle: dict) -> tuple:
    """Material + Staerke + Verbund - der Schluessel, unter dem Zeilen
    desselben Materials zusammengehoeren (wie ``variantenLabel`` in
    `purchase/inquiry/VariantsTable.js`; die Optik gehoert nicht dazu)."""
    quelle = quelle if isinstance(quelle, dict) else {}
    verbund = tuple(
        (_name(v.get("material")), _dicke(v.get("thickness")))
        for v in quelle.get("compound_materials") or []
        if isinstance(v, dict) and v.get("material") and v.get("thickness"))
    return (_name(quelle.get("material")), _dicke(quelle.get("material_thickness")), verbund)


def menge(wert) -> int | None:
    """Eine Menge als ganze Zahl (abgeschnitten); unlesbar: ``None``.
    ``0`` bleibt ``0`` - eine Zeile „ohne Menge“ ist keine Zeile der Menge 20.000."""
    zahl = _zahl(wert)
    return None if zahl is None else int(zahl)


def zeilen(position: dict) -> list:
    """Die Preiszeilen einer Position (nur Objekte), in ihrer Reihenfolge."""
    if not isinstance(position, dict):
        return []
    return [v for v in position.get("variants") or [] if isinstance(v, dict)]


def basiszeile(varianten: list) -> dict | None:
    """Die Basiszeile (``is_base``), sonst die erste; ``None`` ohne Zeilen."""
    varianten = [v for v in varianten or [] if isinstance(v, dict)]
    if not varianten:
        return None
    return next((v for v in varianten if v.get("is_base")), varianten[0])


def freigegebene_menge(position: dict) -> int | None:
    """``selected_quantity`` als Menge - ``None``, wenn nicht freigegeben
    (leer) oder keine Zahl."""
    if not isinstance(position, dict):
        return None
    roh = position.get("selected_quantity")
    if roh is None or roh == "":
        return None
    return menge(roh)


def _druck_text(wert):
    if wert is None:
        return None
    text = str(wert).strip()
    return text or None


def druck_passt(zeile: dict, position: dict) -> bool:
    """Passt der Druck der Zeile zur Position? Eine Zeile ohne Druckfelder
    passt immer („fuer jeden Druck“); sonst muss jedes gesetzte Feld dem der
    Position gleichen."""
    for feld in DRUCKFELDER:
        wert = _druck_text(zeile.get(feld))
        if wert is not None and wert != _druck_text(position.get(feld)):
            return False
    return True


def _beste(kandidaten: list, position: dict) -> dict:
    """Unter Kandidaten derselben Stufe: die erste mit passendem Druck,
    sonst die erste."""
    return next((v for v in kandidaten if druck_passt(v, position)), kandidaten[0])


def gewaehlte_zeile(position: dict) -> dict | None:
    """Die geltende Preiszeile der Position - Regel im Modul-Docstring."""
    varianten = zeilen(position)
    if not varianten:
        return None
    ziel = freigegebene_menge(position)
    if ziel is None:
        return basiszeile(varianten)

    passend = [v for v in varianten if menge(v.get("quantity")) == ziel]
    if not passend:
        return None

    schluessel = material_schluessel(position)
    stufe = [v for v in passend if material_schluessel(v) == schluessel]
    if not stufe:
        name = _name(position.get("material"))
        stufe = [v for v in passend if name and _name(v.get("material")) == name]
    if not stufe:
        stufe = passend
    return _beste(stufe, position)
