"""Produktauswahl und Artikelsuche ohne die Artikel aller Produkte
(seit 2026-11-24, CLAUDE.md §5.10).

Ein Produkt (`articles`) traegt seine Artikel eingebettet (`variants`).
`GET /articles` liefert die Produkte **samt allen Artikeln**; aus einem
Altsystem kommen etwa 1.000 Produkte mit zusammen bis zu 100.000 Artikeln.
Drei schlanke Wege ersetzen das fuer die Auswahlfelder:

* ``auswahl_zeile`` - ein Produkt ohne Artikel, mit ``variant_count`` und den
  Kennzeichen, die die Positionsformulare **am Produkt** lesen
  (``AUSWAHL_KENNZEICHEN``). ``GET /articles/lookup``.
* ``suche_pipeline`` - die treffenden Artikel ueber alle Produkte, wie
  ``matchArticles`` (`shared/articleSearch.js`) sie im Browser fand.
  ``GET /articles/variant-search``.
* ``variante_pipeline`` - ein Artikel ueber seine ID samt Produktzeile.
  ``GET /articles/variants/{variant_id}``.

MongoDB uebertraegt die Artikel dabei nicht: ``variant_count`` ist ein
``$size`` in der Projektion, die Suche filtert die Artikel im Server.
"""
from __future__ import annotations

from .suche import sortierschluessel, suchmuster

#: Die Kennzeichen, die Auswahl- und Positionsformulare am **Produkt** lesen,
#: mit der Vorgabe des Modells (`models/article.py`) fuer Altbestand ohne
#: Feld: Material und Druck (`articleFields.hatMaterial/hatDruck`,
#: `PositionSpecifications`, `PurchaseInquiryItemCard`) und die
#: Zusatzmasse (`articleFields.ZUSATZMASSE`, auch in `QuoteItemCard`) und
#: die Laenge (`articleFields.hatLaenge`, Meterware hat keine; seit 2026-11-26).
AUSWAHL_KENNZEICHEN = {
    "has_material": True,
    "has_printing": True,
    "has_length": True,
    "has_bottom_width": False,
    "has_bottom_fold": False,
    "has_header": False,
    "has_side_pocket": False,
    "has_folds": False,
    "has_flap": False,
}

#: Die Artikel als Liste - Altbestand ohne oder mit ``null`` zaehlt als leer.
_VARIANTEN = {"$cond": [{"$isArray": "$variants"}, "$variants", []]}

#: Projektion der Auswahl. ``variant_count`` rechnet MongoDB, die Artikel
#: selbst gehen nicht hinaus.
AUSWAHL_PROJEKTION = {
    "_id": 0, "id": 1, "name": 1, "is_active": 1,
    "variant_count": {"$size": _VARIANTEN},
    **{feld: 1 for feld in AUSWAHL_KENNZEICHEN},
}

#: Was eine Trefferzeile der Artikelsuche zeigt (`InquiryPositionForm`,
#: `AddPositionModal`, `StockArticleModal`).
TREFFER_FELDER = ("id", "article_number_7", "name", "material", "material_thickness",
                  "width", "length")

#: Hoechstzahl der Artikel je Suche und Vorgabe.
SUCHE_STANDARD = 20
SUCHE_MAX = 100


def auswahl_zeile(produkt: dict, mit_beschreibung: bool = False) -> dict:
    """Ein Produkt, wie die Auswahlfelder es brauchen - ohne Artikel,
    Beschreibung und Uebersetzungen.

    ``mit_beschreibung`` legt ``description`` dazu (Text, sonst leer): die
    Produktliste zeigt sie unter dem Namen, die Auswahlfelder brauchen sie
    nicht (seit 2026-11-25)."""
    zeile = {
        "id": produkt.get("id"),
        "name": produkt.get("name"),
        # Altbestand ohne Feld gilt als aktiv - wie `waehlbareProdukte`.
        "is_active": produkt.get("is_active") is not False,
        "variant_count": int(produkt.get("variant_count") or 0),
    }
    for feld, vorgabe in AUSWAHL_KENNZEICHEN.items():
        wert = produkt.get(feld)
        zeile[feld] = vorgabe if wert is None else bool(wert)
    if mit_beschreibung:
        beschreibung = produkt.get("description")
        zeile["description"] = beschreibung if isinstance(beschreibung, str) else ""
    return zeile


def auswahl_filter(q: str = "", aktiv: bool | None = None) -> dict:
    """Filter der Produktauswahl: ``q`` im Namen; ``aktiv`` True nur aktive
    (Altbestand ohne Feld zaehlt als aktiv, wie in ``auswahl_zeile``), False
    nur stillgelegte, None alle."""
    teile = []
    if q.strip():
        teile.append({"name": suchmuster(q)})
    if aktiv is True:
        teile.append({"is_active": {"$ne": False}})
    elif aktiv is False:
        teile.append({"is_active": False})
    if not teile:
        return {}
    return teile[0] if len(teile) == 1 else {"$and": teile}


def auswahl_sortiert(zeilen: list) -> list:
    """Nach Name, deutsch und ohne Gross-/Kleinschreibung; ein Produkt ohne
    Namen steht unten, bei gleichem Namen entscheidet die ID (stabil)."""
    return sorted(zeilen, key=lambda z: (not z["name"], sortierschluessel(z["name"]),
                                         str(z.get("id") or "")))


def _text(ausdruck):
    """Ein Feld als Text fuer ``$regexMatch`` - alles andere als leerer Text
    (wie ``(v.article_number_7 || '')`` im Browser)."""
    return {"$cond": [{"$eq": [{"$type": ausdruck}, "string"]}, ausdruck, ""]}


def suche_pipeline(muster: dict, limit: int) -> list:
    """Artikelsuche ueber alle Produkte: die Artikel, deren Artikelnummer
    oder Name den Begriff enthaelt - ohne Ruecksicht auf Gross-/Kleinschreibung,
    Sonderzeichen als Text (``muster`` aus `suchmuster`).

    Eine ``$facet`` liefert die Gesamtzahl der treffenden Artikel und die
    ersten ``limit``, sortiert nach Produktname (klein geschrieben), Produkt
    und Artikelnummer. Den Feinschliff der Reihenfolge (Umlaute) macht
    ``suche_ergebnis``.
    """
    regex = {"$literal": muster["$regex"]}

    def trifft(feld):
        return {"$regexMatch": {"input": _text(f"$$v.{feld}"), "regex": regex,
                                "options": muster.get("$options", "i")}}

    return [
        {"$match": {"$or": [{"variants.article_number_7": muster},
                            {"variants.name": muster}]}},
        {"$project": {
            "_id": 0, "id": 1, "name": 1, "is_active": 1,
            "variants": {"$filter": {"input": _VARIANTEN, "as": "v",
                                     "cond": {"$or": [trifft("article_number_7"),
                                                      trifft("name")]}}},
        }},
        {"$unwind": "$variants"},
        {"$project": {
            "id": 1, "name": 1, "is_active": 1,
            "v": {feld: f"$variants.{feld}" for feld in TREFFER_FELDER},
            "sk": {"$toLower": _text("$name")},
            "nk": {"$toLower": _text("$variants.article_number_7")},
        }},
        {"$facet": {
            "gesamt": [{"$count": "n"}],
            "zeilen": [{"$sort": {"sk": 1, "id": 1, "nk": 1}}, {"$limit": limit}],
        }},
    ]


def suche_ergebnis(zeilen: list) -> list:
    """Die Treffer je Produkt: ``[{article: {id, name, is_active}, variants: [...]}]``.

    Je Produkt nur die treffenden Artikel; Reihenfolge Produktname (deutsch),
    dann Artikelnummer."""
    zeilen = sorted(zeilen, key=lambda z: (not z.get("name"), sortierschluessel(z.get("name")),
                                           str(z.get("id") or ""),
                                           sortierschluessel(z["v"].get("article_number_7"))))
    gruppen: list = []
    for z in zeilen:
        if not gruppen or gruppen[-1]["article"]["id"] != z.get("id"):
            gruppen.append({"article": {"id": z.get("id"), "name": z.get("name"),
                                        "is_active": z.get("is_active") is not False},
                            "variants": []})
        gruppen[-1]["variants"].append({feld: z["v"].get(feld) for feld in TREFFER_FELDER})
    return gruppen


def variante_pipeline(variant_id: str) -> list:
    """Ein Artikel ueber seine ID: die Produktzeile wie in der Auswahl und
    nur dieser eine Artikel (``variant``)."""
    return [
        {"$match": {"variants.id": variant_id}},
        {"$limit": 1},
        {"$project": {
            **AUSWAHL_PROJEKTION,
            "variant": {"$first": {"$filter": {
                "input": _VARIANTEN, "as": "v",
                "cond": {"$eq": ["$$v.id", {"$literal": variant_id}]}}}},
        }},
    ]
