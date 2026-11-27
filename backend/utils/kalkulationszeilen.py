"""
Preiszeilen aus der Kalkulation speichern (seit 2026-11-27, CLAUDE.md 5.4).

Der Dialog „Alle kalkulieren“ (``AllCalcModal``) schrieb bis 2026-11-27 seine
Eingaben in die Preiszeile: Kalkulationsnamen („PE Reg.“, „Kraft Pap.“) in
``material`` und den Verbund, Staerke, Menge und EK als **Text**, und
``price_calculation`` trug mit ``_variants`` eine Kopie aller Zeilen des
vorigen Laufs (Faktor 4 je Lauf, Lauf 6 = 12 MB). ``PUT
/purchase-inquiries/{id}/items/{i}/variants`` nahm das roh. Danach fanden
Angebots-PDF, Freigabe, Bestellung und ``variantenZuStaffeln`` die Zeile
nicht mehr ihrem Material zu.

Hier stehen die Regeln, nach denen der Endpunkt speichert und
``scripts/repair_preiszeilen_kalkulation`` den Altbestand richtet:

``zahl_lesen(wert)``
    Zahl, Text mit Punkt oder deutschem Komma („12,5“, „1.234,5“) als
    ``float``; leer/``None`` -> ``None``; sonst unlesbar.
``zahlen_der_zeile(zeile)``
    Die Zahlenfelder (:data:`KOMMAZAHLEN`, :data:`GANZZAHLEN`) einer Zeile als
    Zahl, dazu die Liste der unlesbaren Felder (die bleiben unveraendert).
``ohne_verschachtelung(wert)``
    ``_variants`` und ``_itemIndex`` raus, rekursiv.
``identitaet_schuetzen(zeilen, bestand)``
    Material, Staerke, Optik, Verbund, Druck, ``key_version`` und Menge
    (:data:`IDENTITAET`) einer schon
    gespeicherten Zeile bleiben, wie sie gespeichert sind. Zugeordnet wird
    ueber die ``id``, sonst - bei gleicher Zeilenzahl - ueber die Stelle (die
    ``GET``-Antwort vergibt Zeilen ohne gespeicherte ``id`` je Abruf eine
    neue, die der Bestand nicht kennt). Eine Zeile ohne Gegenstueck ist neu
    und behaelt ihre Angaben.

Keine Datenbank, keine Importe aus ``routes/``.
"""
from __future__ import annotations

import math
import re

#: Woran Angebots-PDF, Freigabe, Bestellung und ``variantenZuStaffeln`` eine
#: Preiszeile erkennen. Der Kalkulationsdialog aendert sie nicht. Seit
#: 2026-11-27 (Preis je Kombination) auch Optik, Druck und ``key_version``:
#: Zeilen gibt es je Material x Druck x Menge.
IDENTITAET = ("material", "material_thickness", "material_look", "compound_materials",
              "print_sides", "color_count", "print_motif", "key_version", "quantity")

#: Diese Schluessel gehoeren nie in eine gespeicherte Kalkulation.
VERSCHACHTELUNG = frozenset({"_variants", "_itemIndex"})

#: Zahlenfelder einer Preiszeile mit Nachkommastellen ...
KOMMAZAHLEN = ("material_thickness", "purchase_price_per_1000", "selected_vk_per_1000")
#: ... und ganze Zahlen (so fuehrt sie ``models.common.ItemVariant``).
GANZZAHLEN = ("quantity", "delivery_time_min", "delivery_time_max",
              "supplier_delivery_time_min", "supplier_delivery_time_max")

#: Fuer Meldungen.
FELDNAMEN = {
    "material_thickness": "Stärke",
    "purchase_price_per_1000": "EK",
    "selected_vk_per_1000": "VK",
    "quantity": "Menge",
    "delivery_time_min": "Lieferzeit von",
    "delivery_time_max": "Lieferzeit bis",
    "supplier_delivery_time_min": "Transportzeit von",
    "supplier_delivery_time_max": "Transportzeit bis",
}

_PUNKTZAHL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
#: Deutsches Dezimalkomma, wie ``routes/helpers/variants._DEUTSCHE_ZAHL``.
_KOMMAZAHL = re.compile(r"[+-]?(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+),[0-9]+")

_UNLESBAR = object()


def zahl_lesen(wert):
    """``float`` aus Zahl oder Text; ``None`` fuer leer; :data:`_UNLESBAR` sonst."""
    if wert is None:
        return None
    if isinstance(wert, bool):
        return _UNLESBAR
    if isinstance(wert, (int, float)):
        return float(wert) if math.isfinite(wert) else _UNLESBAR
    if isinstance(wert, str):
        text = wert.strip()
        if not text:
            return None
        if _KOMMAZAHL.fullmatch(text):
            return float(text.replace(".", "").replace(",", "."))
        if _PUNKTZAHL.fullmatch(text):
            zahl = float(text)
            return zahl if math.isfinite(zahl) else _UNLESBAR
    return _UNLESBAR


def ist_unlesbar(wert) -> bool:
    return wert is _UNLESBAR


def zahlen_der_zeile(zeile: dict) -> tuple[dict, list]:
    """``(kopie, fehler)``: die Zahlenfelder der Zeile als Zahl. ``fehler``
    ist eine Liste ``(feld, wert)`` der unlesbaren - die stehen in der Kopie
    unveraendert; eine Kommazahl in einem Ganzzahlfeld gilt als unlesbar."""
    kopie = dict(zeile)
    fehler = []
    for feld in KOMMAZAHLEN + GANZZAHLEN:
        if feld not in kopie:
            continue
        zahl = zahl_lesen(kopie[feld])
        if ist_unlesbar(zahl):
            fehler.append((feld, kopie[feld]))
            continue
        if zahl is not None and feld in GANZZAHLEN:
            if zahl != int(zahl):
                fehler.append((feld, kopie[feld]))
                continue
            zahl = int(zahl)
        kopie[feld] = zahl
    return kopie, fehler


def ohne_verschachtelung(wert):
    """``_variants``/``_itemIndex`` raus - in jeder Tiefe."""
    if isinstance(wert, dict):
        return {k: ohne_verschachtelung(v) for k, v in wert.items() if k not in VERSCHACHTELUNG}
    if isinstance(wert, list):
        return [ohne_verschachtelung(v) for v in wert]
    return wert


def gegenstuecke(zeilen: list, bestand: list) -> list:
    """Je Zeile die Stelle ihres Gegenstuecks im Bestand oder ``None``:
    erst ueber die ``id``, dann - nur bei gleicher Zeilenzahl - ueber die
    Stelle. Jedes Gegenstueck wird hoechstens einmal vergeben."""
    nach_id = {}
    for j, alt in enumerate(bestand):
        if isinstance(alt, dict) and alt.get("id") and alt["id"] not in nach_id:
            nach_id[alt["id"]] = j
    gleich_viele = len(zeilen) == len(bestand)
    benutzt, aus = set(), []
    for k, zeile in enumerate(zeilen):
        j = nach_id.get(zeile.get("id")) if zeile.get("id") else None
        if j is None or j in benutzt:
            j = k if gleich_viele and k not in benutzt and isinstance(bestand[k], dict) else None
        if j is not None:
            benutzt.add(j)
        aus.append(j)
    return aus


def identitaet_schuetzen(zeilen: list, bestand: list) -> tuple[list, list]:
    """``(zeilen, bewahrt)``: Material, Staerke, Verbund und Menge kommen fuer
    jede Zeile mit Gegenstueck aus dem Bestand (als Zahl gelesen; ein dort
    unlesbarer Wert weicht dem der Zeile). ``bewahrt``: die Stellen (0-basiert),
    an denen der Rumpf davon abwich."""
    if not bestand:
        return zeilen, []
    aus, bewahrt = [], []
    for k, (zeile, j) in enumerate(zip(zeilen, gegenstuecke(zeilen, bestand))):
        if j is None:
            aus.append(zeile)
            continue
        alt, fehler = zahlen_der_zeile(bestand[j])
        unlesbar = {feld for feld, _ in fehler}
        neu = dict(zeile)
        for feld in IDENTITAET:
            if feld in unlesbar:
                continue
            if feld in alt:
                neu[feld] = alt[feld]
            else:
                neu.pop(feld, None)
        if any(neu.get(feld) != zeile.get(feld) for feld in IDENTITAET):
            bewahrt.append(k)
        aus.append(neu)
    return aus, bewahrt
