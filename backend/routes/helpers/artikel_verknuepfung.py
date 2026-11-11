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

        # Load article (from cache or DB)
        if article_id not in article_cache:
            article = await db.articles.find_one({"id": article_id}, {"_id": 0})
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

        existing_variants = article.get("variants", [])
        duplicate = find_duplicate_variant(existing_variants, variant_props)

        if duplicate:
            # Link existing variant
            item["variant_id"] = duplicate.get("id")
            item["variant_number"] = duplicate.get("article_number_7") or duplicate.get("name")
        else:
            # Create new variant
            new_variant_id = str(uuid.uuid4())
            art_number_7 = await generate_variant_article_number()
            new_variant = {
                **variant_props,
                "id": new_variant_id,
                "name": art_number_7,
                "article_number_7": art_number_7,
                "property_hash": generate_variant_property_hash(variant_props),
            }
            existing_variants.append(new_variant)
            await db.articles.update_one(
                {"id": article_id},
                {"$set": {"variants": existing_variants}}
            )
            # Update cache
            article_cache[article_id]["variants"] = existing_variants

            item["variant_id"] = new_variant_id
            item["variant_number"] = art_number_7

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
