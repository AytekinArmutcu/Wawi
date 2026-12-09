"""
Muster-Service (Musterlager).

Zentrale Zubuchungs-Logik für das Musterlager. Es gibt zwei Wege, auf denen
Ware zu Mustern wird:

  1. **Wareneingang** – `routes/samples.py::create_sample_from_incoming`
     behält eine Menge zurück, bevor die Position an die Logistik geht.
  2. **Packliste** – `routes/samples.py::create_sample_from_packing_item`
     bucht eine frei gewählte Menge einer offenen Position („Als Muster buchen").

Beide nutzen `book_sample_in`, damit Gruppierung (`property_hash`), Upsert und
Bewegungs-Historie identisch sind — sonst entstünden zwei Musterlager-Wahrheiten.
"""
from __future__ import annotations

from datetime import datetime, timezone

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from models import SampleArticle, SampleMovement, SampleMovementType
from utils.format import kunden_anzeige, masslegende, masszeile


def build_dimensions(spec: dict) -> str:
    """Die Maße eines Musters in einer Zeile: ``160 x 250 + 50 mm``.

    Seit 2026-12-09 dieselbe Regel wie Einkaufsmail und Beleg-PDFs
    (``utils/format.masszeile``): alle weiteren Maße, die Einheit einmal am
    Ende, „89“ statt „89.0“. Vorher eine eigene Fassung mit Kürzeln
    („200.0 x 300.0 mm + BF 30“), in der Falten und Klappe fehlten.

    Der Text steht zwar am Muster (`dimensions`), angezeigt wird aber, was
    `fuer_anzeige` beim Lesen aus den Zahlen bildet - so sehen auch Muster
    aus der Zeit davor richtig aus, ohne Migration.
    """
    return masszeile(spec)


def _zuerst(erste, weitere) -> list:
    """IDs ohne Dubletten und Leerwerte, die der ersten Buchung vorn."""
    reihe = []
    for wert in [erste, *(weitere or [])]:
        if wert and wert not in reihe:
            reihe.append(wert)
    return reihe


async def fuer_anzeige(db, muster):
    """Muster um alles ergänzen, was die Oberfläche zeigt und was sich
    ableiten lässt (seit 2026-12-09). Gespeichert wird davon nichts.

    * ``dimensions`` und ``dimensions_legend`` aus den Zahlen des Musters;
      ohne Maße bleibt der gespeicherte Text stehen.
    * ``customers`` und ``suppliers`` als ``[{id, name}]``, die der ersten
      Buchung zuerst. Für die erste gilt der am Muster gespeicherte Name, für
      jede weitere der heutige aus dem Stamm. **Ein** Zugriff je Stamm für
      alle Muster, nicht einer je Muster.

    ``muster`` darf ein Dokument oder eine Liste sein; die Rückgabe hat
    dieselbe Form.
    """
    einzeln = isinstance(muster, dict)
    liste = [muster] if einzeln else list(muster or [])

    kunden_ids, lieferanten_ids = set(), set()
    for m in liste:
        m["_kunden"] = _zuerst(m.get("customer_id"), m.get("customer_ids"))
        m["_lieferanten"] = _zuerst(m.get("supplier_id"), m.get("supplier_ids"))
        # Der Name der ersten Buchung steht am Muster; nachgeschlagen wird
        # er nur, wenn er dort fehlt.
        kunden_ids.update(i for i in m["_kunden"]
                          if i != m.get("customer_id") or not m.get("customer_name"))
        lieferanten_ids.update(i for i in m["_lieferanten"]
                               if i != m.get("supplier_id") or not m.get("supplier_name"))

    kunden = {}
    if kunden_ids:
        async for k in db.customers.find(
                {"id": {"$in": sorted(kunden_ids)}},
                {"_id": 0, "id": 1, "company": 1, "first_name": 1, "last_name": 1}):
            kunden[k["id"]] = kunden_anzeige(k)
    lieferanten = {}
    if lieferanten_ids:
        async for lief in db.suppliers.find(
                {"id": {"$in": sorted(lieferanten_ids)}}, {"_id": 0, "id": 1, "name": 1}):
            lieferanten[lief["id"]] = lief.get("name") or ""

    for m in liste:
        zeile = masszeile(m)
        if zeile:
            m["dimensions"] = zeile
        m["dimensions_legend"] = masslegende(m) or None
        m["customers"] = [
            {"id": i, "name": (m.get("customer_name") if i == m.get("customer_id") else None)
                              or kunden.get(i) or ""}
            for i in m.pop("_kunden")]
        m["suppliers"] = [
            {"id": i, "name": (m.get("supplier_name") if i == m.get("supplier_id") else None)
                              or lieferanten.get(i) or ""}
            for i in m.pop("_lieferanten")]
        # Ein Muster ohne ID (Altbestand), aber mit Namen: der Name bleibt sichtbar.
        if not m["customers"] and m.get("customer_name"):
            m["customers"] = [{"id": None, "name": m["customer_name"]}]
        if not m["suppliers"] and m.get("supplier_name"):
            m["suppliers"] = [{"id": None, "name": m["supplier_name"]}]
    return liste[0] if einzeln else liste


async def herkunft_entfernen(db, *, kunde_id: str | None = None,
                             lieferant_id: str | None = None) -> dict:
    """Einen Kunden oder Lieferanten von allen Mustern und Bewegungen nehmen.

    Aufgerufen, wenn er geloescht wird (`loeschen.loesche_geschaeftspartner`,
    Entscheidung des Nutzers 2026-12-09): **das Muster und sein Bestand
    bleiben** - es liegt im Regal -, Name und Kennung gehen. Ein Muster ist
    kein Buchhaltungsbeleg; es gibt keinen Grund, den Namen aufzubewahren, und
    es haelt die Person nicht fest (`Fundstelle.verweis`).

    * am Muster: ``customer_id``/``customer_name`` bzw. die des Lieferanten
      werden leer, die Kennung faellt aus ``customer_ids``/``supplier_ids``;
    * an den Bewegungen: das Ziel einer Entnahme, die Herkunft einer
      Zubuchung, der Lieferant einer Zubuchung. Mengen, Daten und
      Bestellnummern bleiben.

    Gibt ``{"muster": n, "bewegungen": m}`` zurueck - die Zahl der
    geaenderten Dokumente. Idempotent.
    """
    ergebnis = {"muster": 0, "bewegungen": 0}
    for kennung, feld, name, liste in (
            (kunde_id, "customer_id", "customer_name", "customer_ids"),
            (lieferant_id, "supplier_id", "supplier_name", "supplier_ids")):
        if not kennung:
            continue
        betroffen = {"$or": [{feld: kennung}, {liste: kennung}]}
        ergebnis["muster"] += await db.sample_articles.count_documents(betroffen)
        await db.sample_articles.update_many({feld: kennung}, {"$set": {feld: None, name: None}})
        await db.sample_articles.update_many({liste: kennung}, {"$pull": {liste: kennung}})
        geleert = await db.sample_movements.update_many(
            {feld: kennung}, {"$set": {feld: None, name: None}})
        ergebnis["bewegungen"] += geleert.modified_count
    if kunde_id:
        herkunft = await db.sample_movements.update_many(
            {"origin_customer_id": kunde_id}, {"$set": {"origin_customer_id": None}})
        ergebnis["bewegungen"] += herkunft.modified_count
    return ergebnis


async def book_sample_in(
    db,
    *,
    spec: dict,
    quantity: int,
    current_user,
    location: str | None = None,
    note: str | None = None,
    customer_id: str | None = None,
    customer_name: str | None = None,
    supplier_id: str | None = None,
    supplier_name: str | None = None,
    source_order_id: str | None = None,
    source_order_number: str | None = None,
    source_item_index: int | None = None,
    now: datetime | None = None,
) -> dict:
    """Bucht `quantity` als Zugang ins Musterlager und protokolliert die Bewegung.

    `spec` muss die **vollständige Spezifikation** tragen (Maße, Material, Druck,
    `template_values`) — daraus entsteht der `property_hash`, über den Muster je
    Artikel/Variante gruppiert werden. Ein Packing-Item reicht dafür **nicht**,
    es führt nur Maße und Artikel-Referenz; dort muss vorher die Bestellposition
    aufgelöst werden.

    Existiert bereits ein Muster mit gleichem Hash, wird dessen Menge erhöht,
    sonst ein neuer Eintrag angelegt. Gibt `{sample_id, quantity, created}` zurück.
    """
    from routes.helpers import generate_variant_property_hash

    if quantity <= 0:
        raise ValueError("Mustermenge muss größer als 0 sein")

    now = now or datetime.now(timezone.utc)
    property_hash = generate_variant_property_hash(spec)

    schluessel = {"article_id": spec.get("article_id"), "property_hash": property_hash}
    existing = await db.sample_articles.find_one(schluessel, {"_id": 0})
    created = False

    if existing is None:
        template_name = None
        if spec.get("template_id"):
            template = await db.product_templates.find_one(
                {"id": spec["template_id"]}, {"_id": 0, "name": 1}
            )
            if template:
                template_name = template.get("name")

        sample = SampleArticle(
            property_hash=property_hash,
            article_id=spec.get("article_id"),
            article_name=spec.get("article_name"),
            variant_id=spec.get("variant_id"),
            variant_number=spec.get("variant_number"),
            quantity=quantity,
            width=spec.get("width"),
            length=spec.get("length"),
            bottom_width=spec.get("bottom_width"),
            bottom_fold=spec.get("bottom_fold"),
            header_size=spec.get("header_size"),
            side_pocket=spec.get("side_pocket"),
            folds=spec.get("folds"),
            flap=spec.get("flap"),
            dimensions=build_dimensions(spec),
            material=spec.get("material"),
            material_thickness=spec.get("material_thickness"),
            material_look=spec.get("material_look"),
            compound_materials=spec.get("compound_materials") or [],
            print_sides=spec.get("print_sides"),
            color_count=spec.get("color_count"),
            print_motif=spec.get("print_motif"),
            weight_per_1000=spec.get("weight_per_1000"),
            template_id=spec.get("template_id"),
            template_version=spec.get("template_version"),
            template_values=spec.get("template_values") or {},
            template_name=template_name,
            customer_id=customer_id,
            customer_name=customer_name,
            supplier_id=supplier_id,
            supplier_name=supplier_name,
            customer_ids=[customer_id] if customer_id else [],
            supplier_ids=[supplier_id] if supplier_id else [],
            source_order_numbers=[source_order_number] if source_order_number else [],
            location=location,
            created_by=getattr(current_user, "id", None),
            created_at=now,
            updated_at=now,
        )
        try:
            await db.sample_articles.insert_one(sample.dict())
            sample_id = sample.id
            new_quantity = sample.quantity
            created = True
        except DuplicateKeyError:
            # Zwei Erstbuchungen zugleich: der Unique-Index auf
            # (article_id, property_hash) laesst nur eine durch (AUDIT.md #86).
            # Die andere bucht auf das eben entstandene Muster.
            existing = await db.sample_articles.find_one(schluessel, {"_id": 0})

    if not created:
        if existing.get("quantity") is None:
            await db.sample_articles.update_one(
                {"id": existing["id"], "quantity": None}, {"$set": {"quantity": 0}})
        # `$inc` statt `$set` der gelesenen Menge plus Zugang (AUDIT.md #86):
        # zwei gleichzeitige Buchungen ueberschrieben sich sonst, und eine
        # Menge ging verloren.
        update = {"$inc": {"quantity": quantity}, "$set": {"updated_at": now}}
        # Lagerplatz nur setzen, wenn noch keiner hinterlegt ist
        if location and not existing.get("location"):
            update["$set"]["location"] = location
        # Bestellnummer für den Filter mitführen — ein Muster wächst über
        # mehrere Wareneingänge zusammen, daher $addToSet statt Überschreiben.
        # Ebenso Kunde und Lieferant (seit 2026-12-09): das Muster zeigte
        # sonst für immer nur die der ersten Buchung. Nur die ID - der Name
        # kommt beim Lesen aus dem Stamm (`fuer_anzeige`).
        gesammelt = {
            "source_order_numbers": source_order_number,
            "customer_ids": customer_id,
            "supplier_ids": supplier_id,
        }
        gesammelt = {feld: wert for feld, wert in gesammelt.items() if wert}
        if gesammelt:
            update["$addToSet"] = gesammelt
        nachher = await db.sample_articles.find_one_and_update(
            {"id": existing["id"]}, update,
            projection={"_id": 0, "quantity": 1},
            return_document=ReturnDocument.AFTER,
        )
        sample_id = existing["id"]
        new_quantity = nachher["quantity"]

    movement = SampleMovement(
        sample_id=sample_id,
        movement_type=SampleMovementType.IN,
        quantity=quantity,
        quantity_after=new_quantity,
        source_order_id=source_order_id,
        source_order_number=source_order_number,
        source_item_index=source_item_index,
        supplier_id=supplier_id,
        supplier_name=supplier_name,
        origin_customer_id=customer_id,
        note=note,
        created_by=getattr(current_user, "id", None),
        created_at=now,
    )
    await db.sample_movements.insert_one(movement.dict())

    return {
        "sample_id": sample_id,
        "quantity": new_quantity,
        "created": created,
    }
