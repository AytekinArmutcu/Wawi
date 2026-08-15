"""
Reine Helfer für die zentrale Kundendatei-Ablage (`customer_files`).

Hier liegt alles, was ohne Datenbank auskommt — damit sowohl `routes/` als auch
`services/` importieren können, ohne einen Import-Zyklus zu erzeugen
(`services` darf nicht auf `routes` zeigen). Die DB-behafteten Gegenstücke
stehen in ``routes/helpers/attachments.py``.
"""
import base64
import binascii
import hashlib
from collections import defaultdict
from pathlib import Path
from typing import Iterable, Optional


# Das 16-MB-BSON-Limit gilt jetzt pro `customer_files`-Dokument statt pro Beleg.
# Base64 bläht um Faktor 4/3 auf, der harte Deckel liegt also bei ~12 MB Rohdatei.
MAX_CUSTOMER_FILE_BYTES = 10 * 1024 * 1024

ALLOWED_EXTENSIONS = {
    '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.csv', '.txt', '.rtf',
    '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.tif', '.tiff',
    '.ai', '.eps', '.psd', '.svg', '.cdr', '.indd',
    '.zip', '.rar', '.7z',
}

# (document_type, collection, Feld mit der Belegnummer, deutsches Label)
DOCUMENT_SOURCES = [
    ("sales_inquiry", "sales_inquiries", "inquiry_number", "Verkaufsanfrage"),
    ("sales_quote", "sales_quotes", "quote_number", "Angebot"),
    ("order_confirmation", "order_confirmations", "confirmation_number", "Auftragsbestätigung"),
    ("purchase_inquiry", "purchase_inquiries", "inquiry_number", "Einkaufsanfrage"),
    ("purchase_order", "purchase_orders", "order_number", "Bestellung"),
]

# Obergrenze je Beleg-Collection bei der Fundstellen-Aggregation.
USAGE_SCAN_LIMIT = 500


def attachment_label(attachment: dict) -> str:
    """Anzeigename eines Anhangs — fällt auf den Dateinamen zurück."""
    if not attachment:
        return ''
    return attachment.get('display_name') or attachment.get('filename') or ''


def filter_attachments_by_file_ids(attachments, file_ids):
    """Positions-Anhänge auf eine Auswahl von ``file_id`` einschränken.

    ``None`` bedeutet „keine Einschränkung" (alter Aufrufweg ohne
    Druckdaten-Auswahl), eine **leere** Liste dagegen ausdrücklich „nichts
    mitsenden". Genutzt vom Versand (welche Datei hängt dran) und vom
    E-Mail-HTML (welche Datei steht in der Zeile „Anhänge: …") — beide müssen
    dieselbe Menge sehen, sonst nennt die Mail eine Datei, die nie ankam.
    """
    if file_ids is None:
        return list(attachments or [])
    allowed = {fid for fid in file_ids if fid}
    return [
        att for att in (attachments or [])
        if isinstance(att, dict) and (att.get('file_id') or att.get('id')) in allowed
    ]


def default_display_name(filename: str) -> str:
    """Dateiname ohne Endung; leerer/fehlender Name ergibt 'Datei'."""
    stem = Path(filename or '').stem.strip()
    return stem or (filename or '').strip() or 'Datei'


def label_with_suffix(label: str, filename: str) -> str:
    """Anzeigename mit der Endung der Originaldatei versehen."""
    suffix = Path(filename or '').suffix
    if not label:
        return filename
    if suffix and not label.lower().endswith(suffix.lower()):
        return f"{label}{suffix}"
    return label


def content_hash(file_data: str) -> str:
    """sha256 über die Base64-Repräsentation — Dedupe und Migrations-Idempotenz."""
    return hashlib.sha256((file_data or '').encode('utf-8')).hexdigest()


def decode_file_data(file_data: str) -> bytes:
    """Base64 dekodieren. Wirft ``ValueError`` bei ungültiger Kodierung."""
    try:
        return base64.b64decode(file_data or '', validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Ungültige Base64-Kodierung") from exc


def is_allowed_filename(filename: str) -> bool:
    return Path(filename or '').suffix.lower() in ALLOWED_EXTENSIONS


def to_file_meta(doc: dict) -> dict:
    """`customer_files`-Dokument auf die Metadaten reduzieren (ohne `file_data`)."""
    return {
        'id': doc.get('id'),
        'customer_id': doc.get('customer_id'),
        'display_name': doc.get('display_name'),
        'filename': doc.get('filename'),
        'file_type': doc.get('file_type'),
        'file_size': doc.get('file_size') or 0,
        'uploaded_at': doc.get('uploaded_at'),
        'uploaded_by': doc.get('uploaded_by'),
        'uploaded_by_name': doc.get('uploaded_by_name'),
    }


def collect_usages_from_documents(
    documents: Iterable[dict],
    document_type: str,
    number_field: str,
    document_label: str,
    customer_id: Optional[str] = None,
) -> dict[str, list[dict]]:
    """``file_id -> [Fundstelle]`` aus den Belegen einer Collection.

    Positionen, deren ``source_customer_id`` auf einen *anderen* Kunden zeigt
    (Sammelbestellung), werden übersprungen — die Datei gehört fachlich dem
    Herkunftskunden der Position, nicht dem Sammel-Header.
    """
    usages: dict[str, list[dict]] = defaultdict(list)
    for doc in documents or []:
        for item in doc.get('items') or []:
            if not isinstance(item, dict):
                continue
            source_customer = item.get('source_customer_id')
            if customer_id and source_customer and source_customer != customer_id:
                continue
            for att in item.get('attachments') or []:
                if not isinstance(att, dict):
                    continue
                file_id = att.get('file_id')
                if not file_id:
                    continue
                usages[file_id].append({
                    'document_type': document_type,
                    'document_label': document_label,
                    'document_id': doc.get('id'),
                    'document_number': doc.get(number_field),
                    'position_number': item.get('position_number'),
                    'article_name': item.get('article_name'),
                    'created_at': doc.get('created_at'),
                })
    return dict(usages)


def matches_query(file_meta: dict, usages: list[dict], query: str) -> bool:
    """Suche über Anzeigename, Dateiname, Belegnummern und Artikelnamen der Fundstellen.

    Die Belegnummer steht bewusst nicht am File-Dokument (sonst wäre sie ein
    denormalisiertes Feld mit Drift-Risiko) — deshalb filtert die Suche nach dem
    Zusammenbau in Python statt per Mongo-``$regex``.
    """
    needle = (query or '').strip().lower()
    if not needle:
        return True
    haystack = [file_meta.get('display_name') or '', file_meta.get('filename') or '']
    haystack += [u.get('document_number') or '' for u in usages]
    haystack += [u.get('article_name') or '' for u in usages]
    return any(needle in value.lower() for value in haystack)
