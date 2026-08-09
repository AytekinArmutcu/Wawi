"""
Zuordnung von Produkten zu Gewichtsformeln und Längenzuschlägen.

Die Zuordnung lebt in ``business_rules.weight_calculation`` – jede Formel bzw.
jeder Längenzuschlag trägt eine Liste ``product_types`` mit **kleingeschriebenen
Produktnamen**. ``utils/weight.py`` und der Frontend-Spiegel
``InquiryFormHelpers.js`` matchen darauf per Teilstring auf den Artikelnamen.

Dieses Modul kapselt das Lesen und Schreiben dieser Listen, damit die
Produktmaske dieselbe Quelle nutzt wie die Geschäftsregeln-Seite – es gibt
bewusst keinen zweiten Speicherort am Artikel.
"""
from typing import Iterable, Optional


# Alle Regel-Listen, die Produkte über ``product_types`` referenzieren.
# (Abschnitt, Listenname)
ASSIGNMENT_LISTS = (
    ("weight_calculation", "formulas"),
    ("weight_calculation", "length_adjustments"),
    ("folientyp_mapping", "mappings"),
)


def normalize_product_key(name: Optional[str]) -> str:
    """Produktname → Schlüssel, wie er in ``product_types`` abgelegt wird."""
    return (name or "").strip().lower()


def _iter_assignment_rows(rules: dict):
    """Liefert alle Regel-Zeilen, die eine ``product_types``-Liste tragen."""
    for section, list_key in ASSIGNMENT_LISTS:
        rows = (rules.get(section) or {}).get(list_key)
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    yield row


def rename_product_assignments(rules: dict, old_name: str, new_name: str) -> bool:
    """Produktnamen in allen ``product_types``-Listen umbenennen.

    Ohne das verliert ein umbenanntes Produkt still seine Formel-Zuordnung.
    Gibt True zurück, wenn etwas geändert wurde.
    """
    old_key = normalize_product_key(old_name)
    new_key = normalize_product_key(new_name)
    if not old_key or not new_key or old_key == new_key:
        return False

    changed = False
    for row in _iter_assignment_rows(rules):
        types = row.get("product_types")
        if not isinstance(types, list) or old_key not in types:
            continue
        # Umbenennen und dabei ein evtl. schon vorhandenes Duplikat vermeiden
        updated = [t for t in types if t != old_key]
        if new_key not in updated:
            updated.insert(types.index(old_key), new_key)
        row["product_types"] = updated
        changed = True
    return changed


def remove_product_assignments(rules: dict, names: Iterable[str]) -> bool:
    """Produkte aus allen ``product_types``-Listen entfernen (z. B. beim Löschen).

    Verwaiste Einträge sind nicht harmlos: das Matching läuft per Teilstring,
    ein zurückgelassener Name kann später ein neues Produkt mitfangen.
    """
    keys = {normalize_product_key(n) for n in names if normalize_product_key(n)}
    if not keys:
        return False

    changed = False
    for row in _iter_assignment_rows(rules):
        types = row.get("product_types")
        if not isinstance(types, list):
            continue
        remaining = [t for t in types if t not in keys]
        if len(remaining) != len(types):
            row["product_types"] = remaining
            changed = True
    return changed


def read_weight_assignment(rules: dict, article_name: str) -> dict:
    """Aktuelle Zuordnung eines Produkts auslesen.

    ``formula_id`` / ``length_adjustment_ids`` enthalten nur **exakte**
    Treffer – also das, was die Produktmaske selbst geschrieben hat.
    ``inherited_*`` meldet zusätzlich Regeln, die per Teilstring greifen
    (z. B. Formel-Zuordnung „beutel" für das Produkt „Headerbeutel"), damit die
    UI keine Zuordnung verschweigt, die in der Berechnung sehr wohl wirkt.
    """
    key = normalize_product_key(article_name)
    wc = rules.get("weight_calculation") or {}
    formulas = wc.get("formulas") or []
    adjustments = wc.get("length_adjustments") or []

    formula_id = None
    inherited_formula = None
    for f in formulas:
        types = [normalize_product_key(t) for t in (f.get("product_types") or [])]
        if key and key in types:
            formula_id = f.get("id")
            break
        if inherited_formula is None and key and any(t and t in key for t in types):
            inherited_formula = {"id": f.get("id"), "name": f.get("name"), "matched_by": next(t for t in types if t and t in key)}

    adjustment_ids = []
    inherited_adjustments = []
    for a in adjustments:
        types = [normalize_product_key(t) for t in (a.get("product_types") or [])]
        if key and key in types:
            adjustment_ids.append(a.get("id"))
        elif key and any(t and t in key for t in types):
            inherited_adjustments.append({"id": a.get("id"), "name": a.get("name"), "matched_by": next(t for t in types if t and t in key)})

    return {
        "formula_id": formula_id,
        "length_adjustment_ids": adjustment_ids,
        "inherited_formula": inherited_formula if formula_id is None else None,
        "inherited_length_adjustments": inherited_adjustments,
    }


def set_weight_assignment(
    rules: dict,
    article_name: str,
    formula_id: Optional[str],
    length_adjustment_ids: Optional[Iterable[str]],
) -> None:
    """Zuordnung setzen: Produkt genau einer Formel und n Längenzuschlägen zuordnen.

    Bei allen nicht gewählten Einträgen wird das Produkt entfernt, damit keine
    Doppelzuordnung entsteht – die Berechnung nimmt die erste passende Formel.
    Erwartet, dass ``formula_id``/``length_adjustment_ids`` bereits validiert sind.
    """
    key = normalize_product_key(article_name)
    if not key:
        return

    wc = rules.setdefault("weight_calculation", {})
    wanted_adjustments = {a for a in (length_adjustment_ids or []) if a}

    def _apply(rows, selected_ids):
        for row in rows:
            if not isinstance(row, dict):
                continue
            types = [normalize_product_key(t) for t in (row.get("product_types") or [])]
            should_have = row.get("id") in selected_ids
            has = key in types
            if should_have and not has:
                types.append(key)
            elif has and not should_have:
                types = [t for t in types if t != key]
            row["product_types"] = types

    _apply(wc.get("formulas") or [], {formula_id} if formula_id else set())
    _apply(wc.get("length_adjustments") or [], wanted_adjustments)
