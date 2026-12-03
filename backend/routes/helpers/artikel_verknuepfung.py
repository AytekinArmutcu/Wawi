"""Der Artikel einer Position folgt ihrer Spezifikation (CLAUDE.md 5.1b, 5.5d).

Ein "Artikel" ist eine Variante im Produkt (``articles.variants[]``). Eine
Position traegt ``article_id`` (Produkt), ``variant_id`` und
``variant_number`` (Artikelnummer). Welcher Artikel zu einer Position gehoert,
entscheidet ihre Spezifikation - ueber den Fingerprint
(``generate_variant_property_hash`` ueber :data:`ARTIKEL_SPEZ_FELDER`,
CLAUDE.md 5.2).

Die Bausteine standen bis 2026-11-12 in ``routes/sales.py``; seitdem nutzen
Angebot (``PUT /sales-quotes``), Bestellung (``PUT /purchase-orders``,
Angebot -> Bestellung) und die Wege aus der Einkaufsanfrage dieselben.

* :func:`auto_link_articles` - verknuepft jede Position mit dem passenden
  Artikel oder legt einen neuen an. Lagerware mit ``variant_id`` und
  Positionen ohne Produkt bleiben, wie sie sind.
* :func:`spez_geaendert` - hat ein Speichern die Spezifikation einer Position
  geaendert? ``"89"`` gegen ``89.0`` oder ``""`` gegen ``None`` ist keine
  Aenderung.
* :func:`artikel_folgt_spezifikation` - die Regel des Angebots: nur
  geaenderte Positionen werden neu verknuepft, unveraenderte behalten die
  gespeicherte Verknuepfung.

Alles, was Artikel anlegt, laeuft **nach** allen Pruefungen des Aufrufers:
ein abgelehntes Speichern soll keinen Artikel im Produktstamm hinterlassen.
"""

from __future__ import annotations

import uuid

from fastapi import HTTPException

from .kundenartikel import KEIN_ARTIKEL
from .numbering import generate_variant_article_number
from .variants import find_duplicate_variant, generate_variant_property_hash

#: Die Felder einer Position, aus denen ihr Artikel (die Variante im Produkt)
#: besteht. ``auto_link_articles`` legt daraus einen neuen Artikel an, und
#: ``spez_geaendert`` erkennt daran eine geaenderte Position - beides immer
#: ueber ``generate_variant_property_hash``, das ``template_id``/
#: ``template_version`` bewusst nicht hasht (CLAUDE.md 5.2).
ARTIKEL_SPEZ_FELDER = (
    "material", "material_thickness", "material_look",
    "width", "length", "bottom_width", "bottom_fold",
    "header_size", "side_pocket", "folds", "flap",
    "print_sides", "color_count", "print_motif",
    "compound_materials",
    "template_id", "template_version", "template_values",
)

#: Was eine Position mit ihrem Artikel verbindet.
VERKNUEPFUNG = ("variant_id", "variant_number")

#: Wie oft `artikel_anhaengen` nach einem gleichzeitigen Schreiben neu liest.
ANHAENGEN_VERSUCHE = 5


async def artikel_anhaengen(db, article_id: str, neu: dict, gelesen, setzen: dict | None = None):
    """Einen neuen Artikel an das Produkt **anhaengen** (seit 2026-11-24).

    Vorher schrieben ``auto_link_articles`` und ``add-variant`` das ganze
    ``variants``-Array per ``$set`` zurueck: zwei gleichzeitige Speicherungen
    zum selben Produkt verloren einen Artikel, und je neuem Artikel ging das
    ganze Produkt neu in die Datenbank.

    * ``$push`` mit der Bedingung, dass noch kein Artikel den Fingerprint
      ``neu["property_hash"]`` traegt. Zwei gleichzeitige Aufrufe mit
      derselben Spezifikation legen so nur **einen** Artikel an; mit
      verschiedenen Spezifikationen kommen beide durch.
    * Greift die Bedingung nicht, wird neu gelesen: findet
      ``find_duplicate_variant`` (Fingerprint neu berechnet, CLAUDE.md 5.2)
      jetzt eine Dublette, gilt sie. Sonst traegt ein Altbestand den Hash
      veraltet - dann haengt die Bedingung an der gelesenen Laenge des Arrays.
    * ``gelesen`` ist das gelesene ``variants`` (``None`` bei fehlendem oder
      ``null``-Feld - dort geht ``$push`` nicht, es wird gesetzt).

    Liefert ``(artikel, angelegt, varianten)``: den angelegten oder den
    vorhandenen Artikel, ob angelegt wurde, und die Artikel des Produkts
    danach (fuer Caches). ``(None, False, [])``, wenn das Produkt
    inzwischen fehlt; 409 nach ``ANHAENGEN_VERSUCHE`` vergeblichen Versuchen.
    """
    fingerprint = neu["property_hash"]
    roh = gelesen
    for _ in range(ANHAENGEN_VERSUCHE):
        varianten = [v for v in roh if isinstance(v, dict)] if isinstance(roh, list) else []
        if not isinstance(roh, list):
            filter_ = {"id": article_id, "variants": None}
            aenderung = {"$set": {"variants": [neu], **(setzen or {})}}
        else:
            if any(v.get("property_hash") == fingerprint for v in varianten):
                # Veralteter Hash im Bestand (die Neuberechnung fand keine
                # Dublette): auf die gelesene Laenge schreiben.
                filter_ = {"id": article_id, "variants": {"$size": len(roh)}}
            else:
                filter_ = {"id": article_id, "variants.property_hash": {"$ne": fingerprint}}
            aenderung = {"$push": {"variants": neu}}
            if setzen:
                aenderung["$set"] = setzen
        ergebnis = await db.articles.update_one(filter_, aenderung)
        if ergebnis.matched_count:
            return neu, True, varianten + [neu]
        produkt = await db.articles.find_one({"id": article_id}, {"_id": 0, "variants": 1})
        if not produkt:
            return None, False, []
        roh = produkt.get("variants")
        vorhanden = find_duplicate_variant(
            [v for v in roh if isinstance(v, dict)] if isinstance(roh, list) else [], neu)
        if vorhanden:
            return vorhanden, False, [v for v in roh if isinstance(v, dict)]
    raise HTTPException(status_code=409,
                        detail="Das Produkt wurde gerade mehrfach gleichzeitig geändert. "
                               "Bitte erneut speichern.")


def artikel_spez(item: dict) -> dict:
    """Die Spezifikation einer Position, wie sie in ihren Artikel eingeht."""
    return {k: item.get(k) for k in ARTIKEL_SPEZ_FELDER}


def ohne_produkt(item: dict) -> bool:
    """Position ohne echtes Produkt (``article_id`` leer oder ``"unknown"``)."""
    article_id = item.get("article_id")
    return not isinstance(article_id, str) or article_id.strip() in KEIN_ARTIKEL


def spez_geaendert(gespeichert: dict, neu: dict) -> bool:
    """Hat dieses Speichern die Spezifikation der Position geaendert?

    Ueber den Fingerprint, nicht Feld fuer Feld: ``"89"`` gegen ``89.0`` oder
    ``""`` gegen ``None`` ist keine Aenderung. Ein anderes Produkt ist eine -
    der gespeicherte Artikel gehoert dann zu einem anderen.
    """
    return (gespeichert.get("article_id") != neu.get("article_id")
            or generate_variant_property_hash(artikel_spez(gespeichert))
            != generate_variant_property_hash(artikel_spez(neu)))


def verknuepfung_uebernehmen(item: dict, gespeichert: dict) -> None:
    """Die gespeicherte Verknuepfung gilt - was der Browser dazu schickt,
    zaehlt nicht (ein veralteter Stand gaebe der Position einen anderen
    Artikel)."""
    for feld in VERKNUEPFUNG:
        if gespeichert.get(feld) is None:
            item.pop(feld, None)
        else:
            item[feld] = gespeichert[feld]


async def auto_link_articles(db, inquiry_dict: dict) -> dict:
    """For each position that has an article_id, check if a matching variant exists
    (fingerprint check). If yes, link it. If not, create a new variant with a 7-digit number."""
    items = inquiry_dict.get("items", [])
    if not items:
        return inquiry_dict

    # Cache articles to avoid repeated DB lookups
    article_cache = {}

    for item in items:
        article_id = item.get("article_id")
        if not article_id:
            continue

        # Lagerware ist per Definition an eine bestehende Variante gebunden –
        # sie *ist* der Lagerartikel. Die Position trägt aber nicht zwingend die
        # volle Spezifikation, der Fingerprint träfe also nie und es entstünde
        # bei jedem Angebot eine neue Geistervariante. Danach stünde die Ware
        # unter zwei `variant_id`s und `perform_lager_pick` fände nichts mehr.
        if item.get("is_stock_item") and item.get("variant_id"):
            continue

        # Load article (from cache or DB) - nur die Artikel, mehr wird hier
        # nicht gelesen.
        if article_id not in article_cache:
            article = await db.articles.find_one({"id": article_id},
                                                 {"_id": 0, "id": 1, "variants": 1})
            article_cache[article_id] = article
        else:
            article = article_cache[article_id]

        if not article:
            continue

        # Build variant properties from the position
        variant_props = artikel_spez(item)

        # If already linked to a variant, check if properties still match
        if item.get("variant_id"):
            existing_variants = article.get("variants", [])
            linked_variant = None
            for v in existing_variants:
                if v.get("id") == item["variant_id"]:
                    linked_variant = v
                    break

            if linked_variant:
                # Compare fingerprints: current item props vs linked variant
                current_hash = generate_variant_property_hash(variant_props)
                linked_hash = generate_variant_property_hash(linked_variant)
                if current_hash == linked_hash:
                    # Properties unchanged – keep link, ensure name is set
                    if not item.get("variant_number"):
                        item["variant_number"] = linked_variant.get("article_number_7") or linked_variant.get("name")
                    continue
                # Properties changed! Clear variant_id so we re-check below
                item.pop("variant_id", None)
                item.pop("variant_number", None)

        gelesen = article.get("variants")
        existing_variants = gelesen if isinstance(gelesen, list) else []
        duplicate = find_duplicate_variant(existing_variants, variant_props)

        if not duplicate:
            # Neuer Artikel - angehaengt, nicht das ganze Array ueberschrieben
            # (seit 2026-11-24). Hat ein gleichzeitiges Speichern denselben
            # Artikel eben angelegt, gilt dessen.
            art_number_7 = await generate_variant_article_number()
            new_variant = {
                **variant_props,
                "id": str(uuid.uuid4()),
                "name": art_number_7,
                "article_number_7": art_number_7,
                "property_hash": generate_variant_property_hash(variant_props),
            }
            duplicate, _, varianten = await artikel_anhaengen(db, article_id, new_variant, gelesen)
            if duplicate is None:
                continue  # Produkt inzwischen geloescht
            # Der Cache muss den neuen Artikel kennen, sonst legte die
            # naechste gleiche Position dieses Belegs einen zweiten an.
            article_cache[article_id]["variants"] = varianten

        item["variant_id"] = duplicate.get("id")
        item["variant_number"] = duplicate.get("article_number_7") or duplicate.get("name")

    inquiry_dict["items"] = items
    return inquiry_dict


async def artikel_folgt_spezifikation(db, items: list, gespeichert: list) -> list:
    """``PUT /sales-quotes/{id}``: der Artikel einer Position folgt ihrer
    Spezifikation - aber nur, wenn **dieses** Speichern sie geaendert hat
    (seit 2026-11-12, CLAUDE.md 5.1b).

    * Geaenderte Position mit echtem Produkt: ``auto_link_articles``
      verknuepft den passenden Artikel oder legt einen neuen an.
    * Neu mitgeschickte Position (keine gespeicherte mit dieser ``id``) mit
      Produkt und ohne ``variant_id``: verknuepft wie bei
      ``POST /sales-quotes/{id}/items``.
    * Unveraenderte Position: es gilt die **gespeicherte** Verknuepfung, auch
      wenn der Browser einen veralteten Stand schickt und auch wenn die
      Spezifikation schon nicht mehr zum Artikel passt (Altbestand) - eine
      Notiz soll keinem Angebot eine andere Artikelnummer geben. Am Angebot
      gibt es keine bewusste Artikelwahl.
    * Lagerware nie (sie *ist* ihr Lagerartikel, CLAUDE.md 5.5c), Positionen
      ohne Produkt nie.

    Aendert die Positionen in ``items`` an Ort und Stelle. Liefert
    ``(position, gespeicherte)`` je Position, deren Artikel gewechselt hat -
    fuer die Kunden-Artikelnummer (``nummern_nach_artikelwechsel``).

    Legt Artikel an: erst aufrufen, wenn alle Pruefungen durch sind.
    """
    alte = {p.get("id"): p for p in (gespeichert or [])
            if isinstance(p, dict) and p.get("id")}
    zu_verknuepfen = []
    for item in items or []:
        if not isinstance(item, dict) or ohne_produkt(item):
            continue
        alt = alte.get(item.get("id")) if item.get("id") else None
        if alt is None:
            if not item.get("variant_id") and not item.get("is_stock_item"):
                zu_verknuepfen.append(item)
            continue
        if item.get("is_stock_item") or alt.get("is_stock_item") or not spez_geaendert(alt, item):
            verknuepfung_uebernehmen(item, alt)
            continue
        zu_verknuepfen.append(item)

    if zu_verknuepfen:
        await auto_link_articles(db, {"items": zu_verknuepfen})
    return [(item, alte[item["id"]]) for item in zu_verknuepfen
            if item.get("id") in alte
            and item.get("variant_id") != alte[item["id"]].get("variant_id")]
