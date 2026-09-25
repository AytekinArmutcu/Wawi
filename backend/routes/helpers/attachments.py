"""
DB-behaftete Helfer für die zentrale Kundendatei-Ablage (`customer_files`).

Positions-Anhänge (`item.attachments[]`) sind seit der Umstellung reine
Referenzen auf `customer_files`. Dieses Modul kapselt die drei Aufgaben, die
dabei überall gebraucht werden:

* ``adopt_inline_attachments`` — schreibt Legacy-Anhänge (Base64 inline im
  Beleg) in die zentrale Ablage um. Hängt in jedem Schreibpfad **und** wird vom
  Migrationsskript genutzt, damit es nur eine Implementierung gibt.
* ``resolve_attachment_contents`` — löst Referenzen für den E-Mail-Versand auf,
  mit genau einem DB-Roundtrip.
* ``build_file_usages`` — ermittelt für den Drucksachen-Tab, in welchen Belegen
  und Positionen eine Datei vorkommt.

Warum Live-Aggregation statt eines denormalisierten ``usages``-Arrays am
File-Dokument: die Positionen werden an über einem Dutzend Stellen geschrieben
(6× PUT, davon eines in zwei Collections, 2 Nested-Updates, 5 Konvertierungen,
4× DELETE, dazu ``deduplicate_inquiry_items``). Ein denormalisiertes Array
müsste an jeder einzelnen Stelle gediffed werden; jede vergessene Stelle
erzeugt stille Drift. Da die Belege nach der Umstellung keine Blobs mehr
tragen, sind die dafür nötigen Projektionen billig.

Die reinen (DB-freien) Funktionen liegen in ``utils/attachments.py``, damit
``services/`` sie nutzen kann, ohne auf ``routes/`` zu zeigen. Sie werden hier
re-exportiert, damit Aufrufer nur einen Import brauchen.
"""
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

from utils.uploads import content_type_for_name
from utils.attachments import (  # noqa: F401  (Re-Export für Aufrufer)
    ALLOWED_EXTENSIONS,
    DOCUMENT_SOURCES,
    MAX_CUSTOMER_FILE_BYTES,
    USAGE_SCAN_LIMIT,
    attachment_label,
    collect_usages_from_documents,
    content_hash,
    decode_file_data,
    default_display_name,
    filter_attachments_by_file_ids,
    is_allowed_filename,
    label_with_suffix,
    matches_query,
    to_file_meta,
)


def to_attachment_ref(file_doc: dict) -> dict:
    """Referenz-Attachment aus einem `customer_files`-Dokument bauen."""
    return {
        'id': str(uuid.uuid4()),
        'file_id': file_doc.get('id'),
        'display_name': file_doc.get('display_name'),
        'filename': file_doc.get('filename'),
        'file_type': file_doc.get('file_type'),
        'file_size': file_doc.get('file_size') or 0,
        'uploaded_at': file_doc.get('uploaded_at') or datetime.now(timezone.utc),
        'uploaded_by': file_doc.get('uploaded_by'),
    }


# ============================================================================
# ABLAGE UND ADOPTION VON LEGACY-ANHÄNGEN
# ============================================================================

async def store_customer_file(
    db,
    customer_id: str,
    filename: str,
    file_data: str,
    *,
    display_name: Optional[str] = None,
    file_type: Optional[str] = None,
    file_size: Optional[int] = None,
    uploaded_by: Optional[str] = None,
    uploaded_by_name: Optional[str] = None,
    uploaded_at: Optional[datetime] = None,
) -> tuple[dict, bool]:
    """Datei in `customer_files` ablegen.

    Dedupliziert über ``(customer_id, content_hash)``: dieselbe Datei, die durch
    VA → Angebot → Bestellung gewandert ist, landet genau einmal in der Ablage
    und alle Fundstellen teilen sich eine ``file_id``.

    Rückgabe: ``(file_doc, created)`` — ``created`` ist ``False``, wenn ein
    vorhandenes Dokument wiederverwendet wurde.
    """
    digest = content_hash(file_data)
    existing = await db.customer_files.find_one(
        {"customer_id": customer_id, "content_hash": digest}, {"_id": 0}
    )
    if existing:
        return existing, False

    doc = {
        'id': str(uuid.uuid4()),
        'customer_id': customer_id,
        'display_name': (display_name or '').strip() or default_display_name(filename),
        'filename': filename,
        # Aus der Endung, nie aus dem Request (AUDIT.md #109): der Typ geht
        # beim Download als `Content-Type` wieder hinaus. `file_type` bleibt
        # als Parameter fuer die Aufrufer stehen, wird aber nicht mehr benutzt.
        'file_type': content_type_for_name(filename),
        'file_size': file_size if file_size is not None else len(decode_file_data(file_data)),
        'file_data': file_data,
        'content_hash': digest,
        'uploaded_at': uploaded_at or datetime.now(timezone.utc),
        'uploaded_by': uploaded_by,
        'uploaded_by_name': uploaded_by_name,
    }
    await db.customer_files.insert_one(dict(doc))
    return doc, True


async def relink_orphan_attachment(db, attachment: dict, customer_id: str) -> bool:
    """Eine Referenz ohne `file_id` und ohne `file_data` wieder an ihre Datei binden.

    Solche „toten Hüllen" entstehen, wenn ein Client die Position über eine
    unvollständige Feldliste speichert und dabei `file_id` verliert — die Datei
    liegt dann in der Ablage, die Position zeigt aber ins Leere: kein Download,
    keine Fundstelle im Drucksachen-Tab.

    Geheilt wird nur bei **genau einem** Treffer über
    ``(customer_id, filename, file_size)``. Bei mehreren Kandidaten bleibt die
    Hülle stehen — lieber sichtbar kaputt als falsch verknüpft.
    """
    filename = attachment.get('filename')
    if not filename or not customer_id:
        return False

    query = {"customer_id": customer_id, "filename": filename}
    if attachment.get('file_size'):
        query["file_size"] = attachment['file_size']

    candidates = await db.customer_files.find(
        query, {"_id": 0, "file_data": 0}
    ).limit(2).to_list(2)
    if len(candidates) != 1:
        return False

    found = candidates[0]
    attachment['file_id'] = found['id']
    attachment['display_name'] = attachment.get('display_name') or found.get('display_name')
    attachment['file_type'] = attachment.get('file_type') or found.get('file_type')
    attachment['file_size'] = attachment.get('file_size') or found.get('file_size')
    if not attachment.get('id'):
        attachment['id'] = str(uuid.uuid4())
    return True


async def adopt_inline_attachments(
    db,
    items: Optional[list],
    customer_id: Optional[str],
    user: Any = None,
    *,
    item_customer_id: Optional[Any] = None,
) -> int:
    """Legacy-Anhänge (Base64 inline) in die zentrale Ablage umschreiben.

    Läuft über ``items[].attachments[]``; findet sie ein Attachment mit
    ``file_data`` und ohne ``file_id``, wird die Datei in `customer_files`
    angelegt und das Attachment **in-place** durch eine Referenz ersetzt.

    Ohne diese Adoption könnten alte Clients (Browser-Cache, Skripte) weiterhin
    Blobs in Belegen hinterlassen — und die tauchen im Drucksachen-Tab nie auf.

    ``item_customer_id`` ist ein optionaler Callback ``(item) -> str|None`` für
    Sammelbestellungen, bei denen jede Position einem anderen Herkunftskunden
    gehören kann (``item.source_customer_id``).

    Rückgabe: Anzahl der adoptierten Anhänge (0 ⇒ nichts verändert).
    """
    if not items:
        return 0

    adopted = 0
    uploaded_by = getattr(user, 'id', None) if user is not None else None
    uploaded_by_name = None
    if user is not None:
        uploaded_by_name = getattr(user, 'full_name', None) or getattr(user, 'email', None)

    for item in items:
        if not isinstance(item, dict):
            continue
        attachments = item.get('attachments')
        if not attachments:
            continue

        target_customer = customer_id
        if item_customer_id is not None:
            target_customer = item_customer_id(item) or customer_id
        if not target_customer:
            continue

        for attachment in attachments:
            if not isinstance(attachment, dict):
                continue
            if attachment.get('file_id'):
                continue
            # Legacy-Feldname `data` kam aus einer frühen Frontend-Version.
            file_data = attachment.get('file_data') or attachment.get('data')
            if not file_data:
                # Weder Referenz noch Daten: tote Hülle — wenn möglich neu binden.
                if await relink_orphan_attachment(db, attachment, target_customer):
                    adopted += 1
                continue

            try:
                file_doc, _ = await store_customer_file(
                    db,
                    target_customer,
                    attachment.get('filename') or 'Anhang',
                    file_data,
                    display_name=attachment.get('display_name'),
                    file_type=attachment.get('file_type'),
                    file_size=attachment.get('file_size'),
                    uploaded_by=attachment.get('uploaded_by') or uploaded_by,
                    uploaded_by_name=uploaded_by_name,
                    uploaded_at=attachment.get('uploaded_at'),
                )
            except ValueError:
                # Unlesbare Base64-Daten: inline liegen lassen, der Reader-Fallback
                # greift weiterhin. Lieber ein Altdatensatz als ein 500er beim Speichern.
                continue

            attachment['file_id'] = file_doc['id']
            attachment['display_name'] = file_doc['display_name']
            attachment['filename'] = file_doc['filename']
            attachment['file_type'] = file_doc.get('file_type')
            attachment['file_size'] = file_doc.get('file_size') or 0
            attachment.pop('file_data', None)
            attachment.pop('data', None)
            if not attachment.get('id'):
                attachment['id'] = str(uuid.uuid4())
            adopted += 1

    return adopted


# ============================================================================
# AUFLÖSUNG FÜR DEN E-MAIL-VERSAND
# ============================================================================

async def resolve_attachment_contents(db, attachments: Optional[Iterable[dict]]) -> list[dict]:
    """Positions-Anhänge zu ``[{filename, content}]`` für den Mailversand auflösen.

    Inline-``file_data`` (Legacy) hat Vorrang; alles Übrige wird über
    ``file_id`` in **einem** ``$in``-Query nachgeladen (kein N+1).
    ``filename`` ist der Anzeigename mit Original-Endung, damit im Postfach des
    Empfängers der vergebene Name steht und nicht ``scan_0034.pdf``.
    """
    attachments = list(attachments or [])
    if not attachments:
        return []

    pending_ids = {
        att.get('file_id') for att in attachments
        if isinstance(att, dict) and att.get('file_id')
        and not (att.get('file_data') or att.get('data'))
    }
    files_by_id: dict[str, dict] = {}
    if pending_ids:
        docs = await db.customer_files.find(
            {"id": {"$in": list(pending_ids)}}, {"_id": 0}
        ).to_list(len(pending_ids))
        files_by_id = {doc['id']: doc for doc in docs}

    resolved: list[dict] = []
    for att in attachments:
        if not isinstance(att, dict):
            continue
        content = att.get('file_data') or att.get('data')
        filename = att.get('filename')
        label = attachment_label(att)
        if not content:
            file_doc = files_by_id.get(att.get('file_id'))
            if not file_doc:
                continue
            content = file_doc.get('file_data')
            filename = filename or file_doc.get('filename')
            label = label or file_doc.get('display_name') or filename
        if not content or not filename:
            continue
        resolved.append({'filename': label_with_suffix(label, filename), 'content': content})
    return resolved


# ============================================================================
# FUNDSTELLEN (DRUCKSACHEN-TAB)
# ============================================================================

async def build_file_usages(db, customer_id: str) -> dict[str, list[dict]]:
    """Fundstellen aller Kundendateien über die fünf Beleg-Collections sammeln."""
    usages: dict[str, list[dict]] = defaultdict(list)

    for document_type, collection, number_field, label in DOCUMENT_SOURCES:
        if collection == 'purchase_orders':
            # Sammelbestellungen können Positionen fremder Kunden enthalten und
            # umgekehrt Positionen dieses Kunden unter fremdem Header führen.
            query = {"$or": [{"customer_id": customer_id},
                             {"items.source_customer_id": customer_id}]}
        else:
            query = {"customer_id": customer_id}

        projection = {
            "_id": 0, "id": 1, number_field: 1, "created_at": 1,
            "items.position_number": 1, "items.article_name": 1,
            "items.attachments": 1, "items.source_customer_id": 1,
        }
        docs = await db[collection].find(query, projection) \
            .sort("created_at", -1).limit(USAGE_SCAN_LIMIT).to_list(USAGE_SCAN_LIMIT)

        for file_id, entries in collect_usages_from_documents(
            docs, document_type, number_field, label, customer_id
        ).items():
            usages[file_id].extend(entries)

    return dict(usages)


# ============================================================================
# DRUCKDATEN-AUSWAHL FÜR DEN E-MAIL-VERSAND
# ============================================================================

# Beleg → (Collection, Nummernfeld, Anzeigename, [(Feld mit der Eltern-ID, Eltern-Beleg)])
# Die Eltern-Kette wird transitiv abgelaufen: eine Auftragsbestätigung erreicht
# darüber Bestellung → Angebot → Verkaufs-/Einkaufsanfrage. Ohne das fehlten in
# der Auswahl genau die Dateien, die am Anfang der Kette hochgeladen wurden und
# nie an den Folgebeleg kopiert werden.
PRINT_FILE_SOURCES = {
    "sales_inquiry": ("sales_inquiries", "inquiry_number", "Verkaufsanfrage", []),
    "purchase_inquiry": ("purchase_inquiries", "inquiry_number", "Einkaufsanfrage",
                         [("sales_inquiry_id", "sales_inquiry")]),
    "sales_quote": ("sales_quotes", "quote_number", "Angebot",
                    [("sales_inquiry_id", "sales_inquiry"),
                     ("purchase_inquiry_id", "purchase_inquiry")]),
    "purchase_order": ("purchase_orders", "order_number", "Bestellung",
                       [("sales_quote_id", "sales_quote")]),
    "order_confirmation": ("order_confirmations", "confirmation_number", "Auftragsbestätigung",
                           [("purchase_order_id", "purchase_order")]),
}

# Schutz gegen Zyklen und ausufernde Ketten (ein Beleg verweist im Bestand
# vereinzelt auf sich selbst zurück).
MAX_PRINT_FILE_DEPTH = 5


async def collect_print_files(db, document_type: str, document_id: str) -> list[dict]:
    """Wählbare Druckdaten eines Belegs — inklusive der Dateien seiner Vorbelege.

    Ein Eintrag je Datei (dedupliziert über ``file_id``, denn dieselbe Datei
    hängt regelmäßig an Anfrage *und* Folgebeleg). Die Fundstellen bleiben als
    ``positions`` erhalten: das UI gruppiert danach und leitet daraus ab, welchem
    Lieferanten eine Datei zuzuordnen ist.

    ``supplier_ids`` ist die Menge der Lieferanten aller Fundstellen. Sie ist
    **leer**, wenn keine Fundstelle einen Lieferanten trägt — solche Dateien
    gehören keinem Empfänger exklusiv und werden allen angeboten.
    """
    if document_type not in PRINT_FILE_SOURCES:
        return []

    by_file: dict[str, dict] = {}
    visited: set[tuple[str, str]] = set()

    async def walk(doc_type: str, doc_id: str, depth: int):
        if not doc_id or depth > MAX_PRINT_FILE_DEPTH or (doc_type, doc_id) in visited:
            return
        visited.add((doc_type, doc_id))
        source = PRINT_FILE_SOURCES.get(doc_type)
        if not source:
            return
        collection, number_field, label, parents = source

        doc = await db[collection].find_one({"id": doc_id}, {"_id": 0})
        if not doc:
            return

        for index, item in enumerate(doc.get("items") or []):
            if not isinstance(item, dict):
                continue
            supplier_id = item.get("supplier_id") or _variant_supplier_id(item)
            usage = {
                "document_type": doc_type,
                "document_label": label,
                "document_number": doc.get(number_field),
                "position_number": item.get("position_number") or index + 1,
                "article_name": item.get("article_name"),
                "item_id": item.get("id"),
                "supplier_id": supplier_id,
                "supplier_name": item.get("supplier_name"),
                "is_own_document": doc_id == document_id,
            }
            for att in item.get("attachments") or []:
                if not isinstance(att, dict):
                    continue
                file_id = att.get("file_id") or att.get("id")
                if not file_id:
                    continue
                entry = by_file.get(file_id)
                if entry is None:
                    entry = {
                        "file_id": file_id,
                        "display_name": attachment_label(att),
                        "filename": att.get("filename"),
                        "file_type": att.get("file_type"),
                        "file_size": att.get("file_size") or 0,
                        "positions": [],
                        "supplier_ids": [],
                    }
                    by_file[file_id] = entry
                entry["positions"].append(usage)
                if supplier_id and supplier_id not in entry["supplier_ids"]:
                    entry["supplier_ids"].append(supplier_id)

        for field, parent_type in parents:
            await walk(parent_type, doc.get(field), depth + 1)

    await walk(document_type, document_id, 0)

    # Dateien des Belegs selbst zuerst, danach die aus den Vorbelegen; innerhalb
    # dessen nach Positionsnummer — dieselbe Reihenfolge wie im Beleg.
    def sort_key(entry: dict):
        first = entry["positions"][0]
        return (0 if any(p["is_own_document"] for p in entry["positions"]) else 1,
                first.get("position_number") or 0,
                (entry.get("display_name") or "").lower())

    return sorted(by_file.values(), key=sort_key)


async def resolve_selected_print_files(db, document_type: str, document_id: str,
                                       selected_file_ids: Optional[Iterable[str]]):
    """Ausgewählte Druckdaten eines Belegs als ``[{filename, content}]``.

    Gegenstück zu ``collect_print_files``: das UI liefert die IDs zurück, hier
    werden daraus versandfertige Anhänge. Sucht bewusst über dieselbe
    Vorbeleg-Kette, damit auch eine Datei mitgeht, die nur an der Anfrage hängt
    und nicht am Beleg selbst.

    Leere oder fehlende Auswahl ⇒ keine Anhänge. Anders als bei der
    Einkaufsanfrage gibt es hier keinen Alles-Schalter: Angebot, AB und
    Bestellung haben nie automatisch Druckdaten verschickt, und das soll sich
    ohne ausdrückliche Auswahl auch nicht ändern.
    """
    wanted = {fid for fid in (selected_file_ids or []) if fid}
    if not wanted:
        return []

    available = await collect_print_files(db, document_type, document_id)
    refs = [
        {"file_id": entry["file_id"],
         "filename": entry.get("filename"),
         "display_name": entry.get("display_name")}
        for entry in available if entry["file_id"] in wanted
    ]
    return await resolve_attachment_contents(db, refs)


def _variant_supplier_id(item: dict) -> Optional[str]:
    """Lieferant einer Position — fällt auf die Basis-Variante zurück.

    In der Einkaufsanfrage steht der Lieferant je nach Entstehungsweg an der
    Position oder nur an ihren Varianten.
    """
    for variant in item.get("variants") or []:
        if isinstance(variant, dict) and variant.get("supplier_id"):
            return variant["supplier_id"]
    return None


