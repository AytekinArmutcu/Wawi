"""
Aufräumen: Frachtdokumente ohne Fracht (AUDIT.md #84).

Context:
    `DELETE /registered-freight/{id}` löschte bis 2026-09-25 nur den
    Datensatz. Die hochgeladenen Palettenscheine, Etiketten und
    Kunden-Lieferscheine blieben im Upload-Volume liegen — ohne jeden Verweis,
    über die Anwendung nicht mehr auffindbar, nicht löschbar und nicht in der
    Auskunft, aber in jeder Sicherung. Seitdem gehen die Dateien mit der Fracht.

This script:
    Sucht im Ablageordner der Frachtdokumente jede Datei, auf die kein
    `registered_freight.documents[].file_path` mehr zeigt, und entfernt sie.

    - **Ohne `--apply` wird nur aufgelistet.** Das Löschen ist nicht umkehrbar;
      vorher eine Sicherung ziehen (`deploy/backup.sh`).
    - Dateien, die jünger als `--min-alter-minuten` (Vorgabe 60) sind, bleiben
      stehen: ein Upload schreibt erst die Datei und dann den Verweis.
    - Nur Dateien direkt im Ordner, keine Unterordner. Ein zweiter Lauf meldet
      „nichts zu tun".

Running (im Backend-Container):
    python -m scripts.cleanup_freight_docs
    python -m scripts.cleanup_freight_docs --apply
"""
import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from utils.uploads import FREIGHT_DOC_DIR  # noqa: E402  (eine Ablage, eine Stelle)


async def verwaiste_dateien(db, ordner: str, min_alter_sekunden: float) -> list:
    """Dateien im Ordner, auf die keine Fracht mehr zeigt."""
    if not os.path.isdir(ordner):
        return []
    verweise = set()
    async for f in db.registered_freight.find({}, {"_id": 0, "documents.file_path": 1}):
        for d in f.get("documents") or []:
            if d.get("file_path"):
                verweise.add(os.path.realpath(d["file_path"]))
    jetzt = time.time()
    funde = []
    for eintrag in sorted(os.scandir(ordner), key=lambda e: e.name):
        if not eintrag.is_file(follow_symlinks=False):
            continue
        if os.path.realpath(eintrag.path) in verweise:
            continue
        if jetzt - eintrag.stat().st_mtime < min_alter_sekunden:
            continue
        funde.append(eintrag.path)
    return funde


async def aufraeumen(db, ordner: str = FREIGHT_DOC_DIR, apply: bool = False,
                     min_alter_minuten: float = 60) -> dict:
    funde = await verwaiste_dateien(db, ordner, min_alter_minuten * 60)
    entfernt = 0
    for pfad in funde:
        groesse = os.path.getsize(pfad)
        print(f"  {'-' if apply else '?'} {os.path.basename(pfad)} ({groesse // 1024} KB)")
        if apply:
            os.remove(pfad)
            entfernt += 1
    return {"verwaist": len(funde), "entfernt": entfernt}


async def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--apply", action="store_true", help="wirklich löschen")
    parser.add_argument("--min-alter-minuten", type=float, default=60)
    parser.add_argument("--ordner", default=FREIGHT_DOC_DIR)
    args = parser.parse_args()

    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        ergebnis = await aufraeumen(db, args.ordner, args.apply, args.min_alter_minuten)
    finally:
        client.close()
    if not ergebnis["verwaist"]:
        print("Nichts zu tun: keine verwaisten Frachtdokumente.")
    elif args.apply:
        print(f"{ergebnis['entfernt']} verwaiste Datei(en) entfernt.")
    else:
        print(f"{ergebnis['verwaist']} verwaiste Datei(en) gefunden. Mit --apply entfernen.")


if __name__ == "__main__":
    asyncio.run(main())
