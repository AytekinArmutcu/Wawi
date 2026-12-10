"""Boxen je Lieferung (CLAUDE.md 5.5, „Boxen je Lieferung“, und 7, „Pickliste-PDF“).

Eine Lieferung im Produktionsplan (`items[].deliveries[]` der Bestellung) kann
festhalten, wie die Ware ankommt: ``boxes: [{"count": 10, "per_box": 1000},
{"count": 1, "per_box": 300}]`` - zehn Boxen zu 1.000 Stück und eine zu 300.
Sind Box-Zeilen da, **ist die Menge der Lieferung ihre Summe** (10.300).

Reine Funktionen ohne Datenbank: die Pruefung fuer die Endpunkte des
Produktionsplans (`routes/production_plan.py`), die Zusammenfassung ueber alle
Lieferungen einer Position fuer Pickliste und Pickliste-PDF
(`services/logistics_service.boxen_der_positionen`) und die Schreibweise.
"""
from __future__ import annotations

#: Hoechstens so viele Box-Zeilen je Lieferung.
MAX_ZEILEN = 20

#: Obergrenze fuer Anzahl und Stueck je Box. Grosszuegig - sie haelt nur die
#: Summe weit unter dem, was MongoDB als Ganzzahl speichert (ein riesiger
#: Wert endete sonst in einem 500 beim Schreiben).
MAX_WERT = 1_000_000

#: Die beiden Felder einer Box-Zeile mit ihrem Wort fuer die Fehlermeldung.
FELDER = (("count", "Die Anzahl der Boxen"), ("per_box", "Die Stückzahl je Box"))


class BoxenFehler(ValueError):
    """Ungueltige Box-Zeilen; ``loc`` ist der Feldpfad im Rumpf."""

    def __init__(self, loc: tuple, msg: str):
        super().__init__(msg)
        self.loc = loc
        self.msg = msg


def _ganzzahl(wert, wort: str, loc: tuple) -> int:
    """Eine ganze Zahl von 1 bis `MAX_WERT`.

    Ziffern als Text ("10") gelten wie bei der Liefermenge der Gutschrift
    (`models/invoice.liefermenge`); eine Kommazahl mit Nachkommastellen, ein
    Wahrheitswert, leer oder sonstiger Text geben einen Fehler.
    """
    fehler = BoxenFehler(loc, f"{wort} ist eine ganze Zahl ab 1.")
    if isinstance(wert, bool) or wert is None:
        raise fehler
    if isinstance(wert, str):
        text = wert.strip()
        if not (text.isascii() and text.isdigit()):
            raise fehler
        wert = int(text)
    elif isinstance(wert, float):
        if not wert.is_integer():
            raise fehler
        wert = int(wert)
    elif not isinstance(wert, int):
        raise fehler
    if wert < 1:
        raise fehler
    if wert > MAX_WERT:
        raise BoxenFehler(loc, f"{wort} ist höchstens {MAX_WERT:,}.".replace(",", "."))
    return wert


def boxen_pruefen(wert) -> list:
    """Die Box-Zeilen aus dem Rumpf, geprueft und bereinigt.

    ``None`` und ``[]`` heissen "keine Boxen". Sonst eine Liste von hoechstens
    `MAX_ZEILEN` Zeilen ``{"count", "per_box"}``, beide ganze Zahlen ab 1.
    Gespeichert werden nur diese beiden Felder. Fehler als `BoxenFehler` mit
    dem Pfad ``("boxes", i, feld)``.
    """
    if wert is None:
        return []
    if not isinstance(wert, list):
        raise BoxenFehler(("boxes",), "Die Boxen sind eine Liste von Zeilen.")
    if len(wert) > MAX_ZEILEN:
        raise BoxenFehler(("boxes",), f"Höchstens {MAX_ZEILEN} Box-Zeilen je Lieferung.")
    zeilen = []
    for i, zeile in enumerate(wert):
        if not isinstance(zeile, dict):
            raise BoxenFehler(("boxes", i), "Eine Box-Zeile hat Anzahl und Stück je Box.")
        zeilen.append({feld: _ganzzahl(zeile.get(feld), wort, ("boxes", i, feld))
                       for feld, wort in FELDER})
    return zeilen


def _lesbar(zeile) -> tuple | None:
    """(Anzahl, Stueck je Box) einer gespeicherten Zeile, ``None`` wenn sie
    sich nicht lesen laesst. Beim Lesen wird nicht geworfen - eine Pickliste
    soll an einem kaputten Altwert nicht scheitern."""
    if not isinstance(zeile, dict):
        return None
    try:
        anzahl = _ganzzahl(zeile.get("count"), "", ())
        je_box = _ganzzahl(zeile.get("per_box"), "", ())
    except BoxenFehler:
        return None
    return anzahl, je_box


def boxen_summe(boxes) -> int:
    """Stueck ueber alle Box-Zeilen: Σ Anzahl × Stueck je Box."""
    return sum(a * j for a, j in filter(None, map(_lesbar, boxes or [])))


def boxen_anzahl(boxes) -> int:
    """Boxen ueber alle Box-Zeilen: Σ Anzahl."""
    return sum(a for a, _ in filter(None, map(_lesbar, boxes or [])))


def boxen_der_lieferungen(deliveries) -> list:
    """Die Box-Zeilen aller Lieferungen einer Position zusammen.

    Zeilen mit derselben Stueckzahl je Box werden zusammengezaehlt (zwei
    Lieferungen mit je 5 × 1.000 ergeben 10 × 1.000), in der Reihenfolge, in
    der eine Groesse zuerst vorkommt. Unlesbare Zeilen fallen heraus.
    """
    je_groesse: dict = {}
    for lieferung in deliveries or []:
        if not isinstance(lieferung, dict):
            continue
        for zeile in lieferung.get("boxes") or []:
            gelesen = _lesbar(zeile)
            if gelesen:
                anzahl, je_box = gelesen
                je_groesse[je_box] = je_groesse.get(je_box, 0) + anzahl
    return [{"count": anzahl, "per_box": je_box} for je_box, anzahl in je_groesse.items()]


def stueck_text(wert) -> str:
    """10300 -> "10.300" (deutscher Tausenderpunkt)."""
    try:
        return f"{int(wert or 0):,}".replace(",", ".")
    except (TypeError, ValueError):
        return ""


def box_zeile_text(zeile) -> str:
    """{"count": 10, "per_box": 1000} -> "10 × 1.000"."""
    gelesen = _lesbar(zeile)
    if not gelesen:
        return ""
    anzahl, je_box = gelesen
    return f"{stueck_text(anzahl)} × {stueck_text(je_box)}"


def boxen_text(boxes) -> str:
    """"10 × 1.000, 1 × 300" - leer ohne Box-Zeilen."""
    return ", ".join(filter(None, (box_zeile_text(z) for z in boxes or [])))


def boxen_anzahl_text(anzahl) -> str:
    """"11 Boxen", "1 Box" - leer bei 0."""
    anzahl = int(anzahl or 0)
    if anzahl <= 0:
        return ""
    return f"{stueck_text(anzahl)} {'Box' if anzahl == 1 else 'Boxen'}"
