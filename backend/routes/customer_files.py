"""
Customer-File Routes — zentrale Dateiablage je Kunde.

Positions-Anhänge in Verkaufsanfrage, Angebot, Auftragsbestätigung,
Einkaufsanfrage und Bestellung sind Referenzen auf diese Ablage. Der Upload
passiert **vor** dem Speichern des Belegs, damit im Beleg nur die Referenz
landet und nicht der Base64-Blob.

Transportformat ist bewusst Base64-JSON und nicht multipart: das Speicherformat
ist ohnehin Base64, das Frontend liest die Datei per ``FileReader`` sowieso als
Data-URL, und der Präzedenzfall ``POST /email-attachments`` macht es genauso.
Die Dateisystem-basierten Uploads (Frachtdokumente, Eingangsrechnungen) sind
eine getrennte Welt und bleiben davon unberührt.
"""
from typing import Optional
import re
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response

from models import CustomerFileCreate, CustomerFileMeta, User
from utils.uploads import content_type_for_name
from .helpers.nutzer import mit_namen
from .helpers import (
    MAX_CUSTOMER_FILE_BYTES,
    PRINT_FILE_SOURCES,
    build_file_usages,
    collect_print_files,
    decode_file_data,
    default_display_name,
    get_current_user,
    get_db,
    is_allowed_filename,
    matches_query,
    store_customer_file,
    to_file_meta,
)

router = APIRouter()

#: Zeichen, die im `filename="…"`-Teil eines Content-Disposition-Headers nichts
#: zu suchen haben - Anfuehrungszeichen beenden den Wert, Backslash und
#: Zeilenumbrueche zerlegen den Header (AUDIT.md #45).
_HEADER_UNZULAESSIG = re.compile("[" + re.escape(chr(34) + chr(92) + chr(13) + chr(10) + ";") + "]")

# Typen, die der Browser selbst anzeigt (Präfixvergleich auf den Typ aus
# `content_type_for_name`). Nur sie gehen `inline` hinaus, siehe
# `download_customer_file`.
IM_BROWSER_ANZEIGBAR = ("application/pdf", "image/")


async def _get_file_or_404(db, file_id: str, *, with_data: bool = False) -> dict:
    projection = {"_id": 0} if with_data else {"_id": 0, "file_data": 0}
    doc = await db.customer_files.find_one({"id": file_id}, projection)
    if not doc:
        raise HTTPException(status_code=404, detail="Datei nicht gefunden")
    return doc


async def _meta(db, doc: dict) -> CustomerFileMeta:
    """Metadaten samt Namen des Hochladenden - aufgeloest aus der ID, nicht
    gespeichert (CLAUDE.md 5.11)."""
    await mit_namen(db, doc, felder=("uploaded_by",))
    return CustomerFileMeta(**to_file_meta(doc))


@router.post("/customer-files", response_model=CustomerFileMeta)
async def upload_customer_file(
    payload: CustomerFileCreate,
    current_user: User = Depends(get_current_user),
):
    """Datei beim Kunden hinterlegen und die Referenz-Metadaten zurückgeben."""
    db = get_db()

    if not await db.customers.find_one({"id": payload.customer_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")

    if not is_allowed_filename(payload.filename):
        raise HTTPException(status_code=400, detail="Dateityp nicht erlaubt")

    try:
        raw = decode_file_data(payload.file_data)
    except ValueError:
        raise HTTPException(status_code=400, detail="Ungültige Base64-Kodierung")
    if not raw:
        raise HTTPException(status_code=400, detail="Datei ist leer")
    if len(raw) > MAX_CUSTOMER_FILE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Datei zu groß. Maximum: {MAX_CUSTOMER_FILE_BYTES // (1024 * 1024)} MB",
        )

    file_doc, _ = await store_customer_file(
        db,
        payload.customer_id,
        payload.filename,
        payload.file_data,
        display_name=payload.display_name or default_display_name(payload.filename),
        file_type=payload.file_type,
        file_size=len(raw),
        uploaded_by=current_user.id,
    )
    return await _meta(db, file_doc)


@router.post("/customer-files/{file_id}/copy", response_model=CustomerFileMeta)
async def copy_customer_file(
    file_id: str,
    payload: dict = Body(...),
    current_user: User = Depends(get_current_user),
):
    """Eine hinterlegte Datei einem weiteren Kunden zuordnen.

    Gebraucht beim RPT-Import in der Verkaufsanfrage: die Anhänge der
    Quell-Bestellung gehören deren Kunden. Wird in eine Anfrage eines *anderen*
    Kunden importiert, muss die Datei auch bei diesem hinterlegt sein — sonst
    hinge sie zwar an der Position, tauchte aber in dessen Drucksachen nie auf.

    Gleicher Kunde oder gleicher Inhalt ⇒ es entsteht nichts Neues,
    `store_customer_file` dedupliziert über `(customer_id, content_hash)`.
    """
    db = get_db()
    target_customer_id = (payload or {}).get("customer_id")
    if not target_customer_id:
        raise HTTPException(status_code=400, detail="customer_id fehlt")

    source = await _get_file_or_404(db, file_id, with_data=True)

    if not await db.customers.find_one({"id": target_customer_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")

    if source["customer_id"] == target_customer_id:
        return await _meta(db, source)

    copied, _ = await store_customer_file(
        db,
        target_customer_id,
        source["filename"],
        source["file_data"],
        display_name=source.get("display_name"),
        file_type=source.get("file_type"),
        file_size=source.get("file_size"),
        uploaded_by=current_user.id,
    )
    return await _meta(db, copied)


@router.get("/customer-files/{file_id}", response_model=CustomerFileMeta)
async def get_customer_file(file_id: str, current_user: User = Depends(get_current_user)):
    """Metadaten einer Datei (ohne die Base64-Daten)."""
    doc = await _get_file_or_404(get_db(), file_id)
    return await _meta(get_db(), doc)


@router.get("/customer-files/{file_id}/download")
async def download_customer_file(file_id: str, current_user: User = Depends(get_current_user)):
    """Datei ausliefern: PDF und Bilder zum Ansehen, alles andere als Download.

    ``get_current_user`` akzeptiert ein Download-Token als ``?token=``, weil
    der Abruf über Top-Level-Navigation läuft (Blob-Downloads sind im
    Sandbox-Iframe blockiert).

    Druckdaten werden angesehen, nicht abgelegt: die Oberfläche öffnet sie in
    einem neuen Tab, gespeichert wird bei Bedarf aus dem Viewer des Browsers -
    wie bei den Beleg-PDFs. Deshalb ``inline`` für die Typen aus
    ``IM_BROWSER_ANZEIGBAR``. Alles andere bleibt ``attachment``: ein Typ, den
    der Browser nicht rendert, würde mit ``inline`` ohnehin heruntergeladen.
    SVG geht als ``application/octet-stream`` hinaus (AUDIT.md #109) und wird
    so nie als Bild im Kontext der Anwendung geöffnet.
    """
    doc = await _get_file_or_404(get_db(), file_id, with_data=True)
    try:
        raw = decode_file_data(doc.get("file_data"))
    except ValueError:
        raise HTTPException(status_code=500, detail="Datei ist beschädigt")

    filename = doc.get("filename") or "download"
    # RFC 5987: die Namen sind benutzergeneriert und enthalten regelmäßig Umlaute.
    #
    # Der **ASCII-Teil muss zusätzlich von Anführungszeichen befreit werden**
    # (AUDIT.md #45): der Upload nimmt beliebige Namen an und prüft nur die
    # Endung. Ein `re"port.pdf` schloss den `filename="…"`-Wert vorzeitig, und
    # der Rest des Namens landete als eigenes Header-Feld - der Browser bekam
    # einen kaputten Header und speicherte unter irgendetwas.
    ascii_name = filename.encode("ascii", "ignore").decode()
    ascii_name = _HEADER_UNZULAESSIG.sub("_", ascii_name) or "download"
    media_type = content_type_for_name(filename)
    art = "inline" if media_type.startswith(IM_BROWSER_ANZEIGBAR) else "attachment"
    disposition = (
        f'{art}; filename="{ascii_name}"; '
        f"filename*=UTF-8''{quote(filename)}"
    )
    # Der Typ kommt aus der Endung, nicht aus dem gespeicherten `file_type`
    # (AUDIT.md #109) - der stammte bei Altbestand vom Browser. `nosniff`
    # zusaetzlich, damit auch ohne Caddy nichts als HTML gedeutet wird.
    return Response(
        content=raw,
        media_type=media_type,
        headers={"Content-Disposition": disposition, "X-Content-Type-Options": "nosniff"},
    )


@router.get("/print-files/{document_type}/{document_id}")
async def list_document_print_files(
    document_type: str,
    document_id: str,
    current_user: User = Depends(get_current_user),
):
    """Druckdaten, die beim Mailversand dieses Belegs zur Auswahl stehen.

    Speist die Auswahlliste im Versand-Dialog. Enthält auch die Dateien der
    Vorbelege (Anfrage → Angebot → Bestellung → AB), dedupliziert über
    ``file_id``. Der Versand bekommt anschließend nur noch die ausgewählten
    IDs als ``selected_file_ids``.
    """
    if document_type not in PRINT_FILE_SOURCES:
        raise HTTPException(
            status_code=400,
            detail=f"Unbekannte Belegart: {document_type}",
        )
    db = get_db()
    collection = PRINT_FILE_SOURCES[document_type][0]
    if not await db[collection].find_one({"id": document_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Beleg nicht gefunden")

    return await collect_print_files(db, document_type, document_id)


@router.get("/customers/{customer_id}/files")
async def list_customer_files(
    customer_id: str,
    q: Optional[str] = Query(None, description="Suche über Anzeigename, Dateiname und Belegnummer"),
    document_type: Optional[str] = Query(None, description="Belegart oder 'unused' für Dateien ohne Fundstelle"),
    current_user: User = Depends(get_current_user),
):
    """Alle beim Kunden hinterlegten Dateien inkl. ihrer Fundstellen in Belegen."""
    db = get_db()
    if not await db.customers.find_one({"id": customer_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")

    file_docs = await db.customer_files.find(
        {"customer_id": customer_id}, {"_id": 0, "file_data": 0}
    ).sort("uploaded_at", -1).to_list(2000)
    await mit_namen(db, file_docs, felder=("uploaded_by",))

    usages_by_file = await build_file_usages(db, customer_id)

    files = []
    # Zählt DATEIEN je Belegart (nicht Fundstellen) — das ist die Zahl, die zu
    # einem Filter passt: eine Datei in drei Angeboten ist ein Treffer, nicht drei.
    # Bewusst vor dem Filtern erhoben, damit die Auswahl vollständig bleibt.
    type_counts: dict[str, int] = {}
    for doc in file_docs:
        meta = to_file_meta(doc)
        usages = usages_by_file.get(meta["id"], [])
        for document_type_key in ({u["document_type"] for u in usages} or {"unused"}):
            type_counts[document_type_key] = type_counts.get(document_type_key, 0) + 1

        if document_type:
            if document_type == "unused":
                if usages:
                    continue
            elif not any(u["document_type"] == document_type for u in usages):
                continue
        if not matches_query(meta, usages, q):
            continue

        files.append({**meta, "usages": usages, "usage_count": len(usages)})

    return {
        "customer_id": customer_id,
        "files": files,
        "total_files": len(files),
        "document_types": type_counts,
    }


@router.delete("/customer-files/{file_id}")
async def delete_customer_file(file_id: str, current_user: User = Depends(get_current_user)):
    """Datei endgültig löschen — nur möglich, solange sie in keinem Beleg referenziert wird.

    Das Entfernen eines Anhangs *an einer Position* löscht die Datei bewusst
    nicht: sie bleibt beim Kunden hinterlegt und im Drucksachen-Tab auffindbar.
    """
    db = get_db()
    doc = await _get_file_or_404(db, file_id)

    usages = (await build_file_usages(db, doc["customer_id"])).get(file_id, [])
    if usages:
        numbers = [u.get("document_number") for u in usages[:5] if u.get("document_number")]
        raise HTTPException(
            status_code=409,
            detail=(
                f"Datei wird noch in {len(usages)} Beleg(en) verwendet: "
                f"{', '.join(numbers) if numbers else 'unbekannt'}"
            ),
        )

    await db.customer_files.delete_one({"id": file_id})
    return {"message": "Datei gelöscht", "id": file_id}
