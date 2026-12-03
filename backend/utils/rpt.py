"""RPT-Angaben einer Position: die Wiederholung einer frueheren Bestellung.

Eine RPT-Angabe (``rpt_infos`` an der Position, `models.sales.RptInfo`) nennt
Bestellnummer, Datum, Menge und Preis je 1.000 einer frueheren Bestellung,
optional mit Lieferant. Sie entsteht in der Verkaufsanfrage und steht in der
Einkaufsanfrage-Mail und seit 2026-10-21 auf dem Bestell-PDF
(CLAUDE.md 5.5g).

Hier steht **einmal**, wie eine Angabe als Zeile aussieht - die Teile, ihre
Reihenfolge und das Datum - und welche Angaben fuer einen Lieferanten gelten.
Mail (`email_service`) und PDF (`pdf_service`) setzen beides nur zusammen.
Den Preis schreibt jeder Aufrufer selbst: die Mail wie bisher, das PDF in der
Schreibweise der Belegsprache (`utils.format.betrag`, CLAUDE.md 7).

Alles hier liefert **Rohtext**; escaped wird beim Aufrufer.
"""
from __future__ import annotations

from datetime import datetime
from typing import Callable, Iterable

#: Trenner zwischen den Teilen einer Zeile, wie in der Einkaufsanfrage-Mail.
TRENNER = " – "


def rpt_datum(wert) -> str:
    """``TT.MM.JJJJ`` aus einem Datum oder ISO-Text; anderer Text bleibt."""
    if not wert:
        return ""
    if isinstance(wert, datetime):
        return wert.strftime("%d.%m.%Y")
    if isinstance(wert, str):
        try:
            return datetime.fromisoformat(wert.replace("Z", "+00:00")).strftime("%d.%m.%Y")
        except (ValueError, TypeError):
            return wert
    return str(wert)


def _menge(wert) -> str:
    """20000 -> ``20.000``; ein unlesbarer Wert bleibt, wie er ist."""
    try:
        return f"{int(float(wert)):,}".replace(",", ".")
    except (TypeError, ValueError):
        return str(wert)


def rpt_preis(rpt: dict):
    """Der Preis je 1.000 einer Angabe (``price_per_1000``, Altbestand
    ``sales_price_per_1000``) - oder ``None``."""
    return rpt.get("price_per_1000") or rpt.get("sales_price_per_1000") or None


#: Zwei Preise je 1.000 gelten als gleich, wenn sie auf den Cent stimmen.
GLEICH_BIS = 0.005


def _zahl(wert) -> float:
    try:
        return float(wert or 0)
    except (TypeError, ValueError):
        return 0.0


def ek_preise(*positionen) -> list:
    """Die Einkaufspreise frueherer Bestellungen an diesen Positionen: der
    Preis jeder RPT-Angabe. Eine Position im Altformat (ohne ``rpt_infos``,
    Bestellnummer direkt an der Position) traegt ihn in ``price_per_1000`` -
    so speicherte die Verkaufsanfrage die RPT-Angabe, bevor es mehrere gab."""
    preise = []
    for pos in positionen:
        if not isinstance(pos, dict):
            continue
        infos = [r for r in (pos.get("rpt_infos") or []) if isinstance(r, dict)]
        if infos:
            preise += [p for p in (_zahl(rpt_preis(r)) for r in infos) if p > 0]
        elif pos.get("order_number"):
            p = _zahl(pos.get("price_per_1000"))
            if p > 0:
                preise.append(p)
    return preise


def ohne_ek_preis(preis, *positionen) -> float:
    """``preis`` als Verkaufspreis - oder 0, wenn er der Preis einer RPT-Angabe
    der Positionen ist.

    Der Preis der letzten Bestellung ist ein **Einkaufspreis** und geht an den
    Lieferanten (CLAUDE.md 5.5g). Die Verkaufsanfrage hat kein eigenes VK-Feld;
    bis 2026-11-25 spiegelte ihr Formular den RPT-Preis in ``price_per_1000``
    der Position, und die Umwandlungen machten daraus den Kundenpreis. Ein
    gespeicherter Positionspreis zaehlt deshalb nur, wenn er von jedem
    RPT-Preis abweicht - etwa der VK, den der Vorab-Dialog dort ablegt."""
    p = _zahl(preis)
    if p <= 0:
        return 0.0
    if any(abs(p - ek) < GLEICH_BIS for ek in ek_preise(*positionen)):
        return 0.0
    return p


def rpt_der_einkaufsposition(item: dict) -> list:
    """Die RPT-Angaben einer **Einkaufsposition** - ihre eigene Kopie.

    Die Einkaufsanfrage traegt seit der Umwandlung (`convert-to-purchase`)
    eine Kopie der Angaben der Verkaufsanfrage. Ein auf ihrer Detailseite
    geaenderter „Letzter Einkaufspreis“ steht seit 2026-11-26 in
    ``rpt_infos[i].price_per_1000`` dieser Kopie (CLAUDE.md 5.5g). Bis dahin
    schrieb die Detailseite ihn in die parallele Liste ``rpt_purchase_prices``
    (Index = Angabe), die niemand las; ein Wert dort wird hier uebernommen,
    wenn sein Index eine Angabe der Kopie trifft und er gesetzt ist
    (``None`` hiess „nicht geaendert“ - die alte Maske schrieb beim Leeren
    ebenfalls ``None``, das bleibt also beim Preis der Angabe).
    """
    infos = [dict(r) for r in ((item or {}).get("rpt_infos") or []) if isinstance(r, dict)]
    preise = (item or {}).get("rpt_purchase_prices")
    if isinstance(preise, list):
        for index, preis in enumerate(preise):
            if index >= len(infos) or preis in (None, ""):
                continue
            try:
                infos[index]["price_per_1000"] = float(preis)
            except (TypeError, ValueError):
                continue
    return infos


def rpt_teile(rpt: dict, preis_text: Callable[[object], str]) -> list:
    """Die Teile einer Angabe in fester Reihenfolge: Bestellnummer, Datum,
    Menge, Preis. Leere Teile fallen weg. ``preis_text`` macht aus dem Preis
    je 1.000 den Text."""
    if not isinstance(rpt, dict):
        return []
    teile = []
    if rpt.get("order_number"):
        teile.append(str(rpt["order_number"]))
    datum = rpt_datum(rpt.get("date"))
    if datum:
        teile.append(datum)
    if rpt.get("quantity"):
        teile.append(_menge(rpt["quantity"]))
    preis = rpt_preis(rpt)
    if preis:
        teile.append(preis_text(preis))
    return teile


def rpt_fuer_lieferant(rpt_infos: Iterable | None, lieferant_id: str | None) -> list:
    """Die Angaben, die auf eine Bestellung an diesen Lieferanten gehoeren:
    seine eigenen und die ohne Lieferant. Eine Angabe eines anderen
    Lieferanten nennt dessen Bestellung und Preis - die hat beim Wettbewerber
    nichts verloren."""
    return [r for r in (rpt_infos or [])
            if isinstance(r, dict)
            and (not r.get("supplier_id") or r.get("supplier_id") == lieferant_id)]
