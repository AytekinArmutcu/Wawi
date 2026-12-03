"""
Pruefung: wie gross sind die Produkte? (2026-11-25, CLAUDE.md 5.10)
- **liest nur, schreibt nie** (es gibt keinen Schreibmodus).

Context:
    Ein Produkt (``articles``) traegt seine Artikel eingebettet
    (``variants``). Ein MongoDB-Datensatz fasst hoechstens 16 MB. Aus einem
    Altsystem kommen etwa 1.000 Produkte mit zusammen bis zu 100.000
    Artikeln; verteilen die sich ungleich, kann ein einzelnes Produkt dieser
    Grenze nahekommen. Gemessen (Wegwerf-Stack, 2026-11-24): bis etwa 10.000
    Artikel je Produkt bleiben Laden und Anlegen unter 0,3 s, rund 25.000
    Artikel sind die harte Grenze.

This check:
    1. Zahl der Produkte und Artikel, Gesamtgroesse aller Produkte.
    2. Die 20 groessten Produkte: Name, ID, Artikelzahl, Groesse des
       Datensatzes in MB (``$bsonSize``). Gerechnet wird in MongoDB, die
       Artikel gehen nicht nach Python.
    3. Warnungen (Zeile mit ``!``): ab ``--warn-artikel`` (Vorgabe 5.000)
       Artikeln oder ``--warn-mb`` (Vorgabe 8) MB je Produkt; ab 12 MB
       zusaetzlich eine Zeile mit ``!!`` - nahe an der Grenze von 16 MB.

    Exit-Code 0 ohne Warnung, 1 mit Warnung.

Running (auf dem Server im Backend-Container):
    docker exec wawi_backend python -m scripts.pruefe_produktgroessen
    docker exec wawi_backend python -m scripts.pruefe_produktgroessen --warn-artikel 2000 --warn-mb 4
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

MB = 1024 * 1024

#: Groesste Produkte in der Ausgabe.
GROESSTE = 20

#: Ab hier steht eine eigene, deutliche Zeile: nahe an der Grenze.
GRENZE_NAH_MB = 12

#: Die harte Grenze von MongoDB je Datensatz.
GRENZE_MB = 16

#: Hoechstzahl der Warnzeilen; mehr werden nur gezaehlt.
MAX_WARNUNGEN = 200

EINORDNUNG = (
    "Einordnung: gemessen bleiben Laden und Anlegen bis etwa 10.000 Artikel je "
    "Produkt unter 0,3 s; rund 25.000 Artikel sind die harte Grenze "
    f"({GRENZE_MB} MB je Datensatz).")

#: Die Artikel als Liste - Altbestand ohne oder mit ``null`` zaehlt als leer.
_VARIANTEN = {"$cond": [{"$isArray": "$variants"}, "$variants", []]}


def zahl(wert: int) -> str:
    """Ganze Zahl mit Tausenderpunkt: 12345 -> „12.345“."""
    return f"{int(wert):,}".replace(",", ".")


def mb(groesse: int) -> str:
    """Bytes als MB mit Komma: 8.912.896 -> „8,50 MB“."""
    return f"{groesse / MB:.2f}".replace(".", ",") + " MB"


def pipeline(warn_artikel: int, warn_bytes: int, nah_bytes: int) -> list:
    """Eine Aggregation: Summen, die groessten und die auffaelligen Produkte.
    ``$bsonSize`` rechnet MongoDB, nach Python gehen nur Name, ID und Zahlen."""
    return [
        {"$project": {"_id": 0, "id": 1, "name": 1,
                      "artikel": {"$size": _VARIANTEN},
                      "bytes": {"$bsonSize": "$$ROOT"}}},
        {"$facet": {
            "gesamt": [{"$group": {"_id": None, "produkte": {"$sum": 1},
                                   "artikel": {"$sum": "$artikel"},
                                   "bytes": {"$sum": "$bytes"}}}],
            "groesste": [{"$sort": {"bytes": -1, "id": 1}}, {"$limit": GROESSTE}],
            "auffaellig": [
                {"$match": {"$or": [{"artikel": {"$gte": warn_artikel}},
                                    {"bytes": {"$gte": min(warn_bytes, nah_bytes)}}]}},
                {"$sort": {"bytes": -1, "id": 1}},
            ],
        }},
    ]


def _bezeichnung(p: dict) -> str:
    return f"{p.get('name') or '(ohne Namen)'} [{p.get('id') or '?'}]"


async def pruefen(db, *, warn_artikel: int = 5000, warn_mb: float = 8,
                  ausgabe=print) -> dict:
    """Liest die Produkte (nur Zahlen, ueber eine Aggregation); schreibt nichts.

    Liefert ``{"produkte", "artikel", "bytes", "groesste": [...],
    "warnungen": [zeile, ...], "nah": [zeile, ...]}``.
    """
    warn_bytes = int(warn_mb * MB)
    nah_bytes = GRENZE_NAH_MB * MB
    ergebnis = await db.articles.aggregate(
        pipeline(warn_artikel, warn_bytes, nah_bytes), allowDiskUse=True).to_list(1)
    facette = ergebnis[0] if ergebnis else {}
    summe = (facette.get("gesamt") or [{}])[0]
    produkte = int(summe.get("produkte") or 0)
    artikel = int(summe.get("artikel") or 0)
    gesamt_bytes = int(summe.get("bytes") or 0)
    groesste = facette.get("groesste") or []

    warnungen, nah = [], []
    for p in facette.get("auffaellig") or []:
        n, b = int(p.get("artikel") or 0), int(p.get("bytes") or 0)
        gruende = []
        if n >= warn_artikel:
            gruende.append(f"{zahl(n)} Artikel (ab {zahl(warn_artikel)})")
        if b >= warn_bytes:
            gruende.append(f"{mb(b)} (ab {mb(warn_bytes)})")
        if gruende:
            warnungen.append(f"! {_bezeichnung(p)}: " + ", ".join(gruende))
        if b >= nah_bytes:
            nah.append(f"!! {_bezeichnung(p)}: {mb(b)} mit {zahl(n)} Artikeln - nahe an der "
                       f"Grenze von {GRENZE_MB} MB je Datensatz")

    ausgabe(f"Produkte: {zahl(produkte)}")
    ausgabe(f"Artikel: {zahl(artikel)}")
    ausgabe(f"Gesamtgroesse: {mb(gesamt_bytes)}")
    ausgabe("")
    ausgabe(f"Die {min(GROESSTE, len(groesste))} groessten Produkte:")
    for p in groesste:
        ausgabe(f"  {mb(int(p.get('bytes') or 0)):>10}  {zahl(int(p.get('artikel') or 0)):>7} Artikel"
                f"  {_bezeichnung(p)}")
    ausgabe("")
    ausgabe(f"Warnungen (ab {zahl(warn_artikel)} Artikeln oder {mb(warn_bytes)} je Produkt): "
            f"{len(warnungen)}")
    for zeile in warnungen[:MAX_WARNUNGEN]:
        ausgabe("  " + zeile)
    if len(warnungen) > MAX_WARNUNGEN:
        ausgabe(f"  ... und {len(warnungen) - MAX_WARNUNGEN} weitere")
    if nah:
        ausgabe("")
        ausgabe(f"Nahe an der Grenze (ab {GRENZE_NAH_MB} MB): {len(nah)}")
        for zeile in nah[:MAX_WARNUNGEN]:
            ausgabe("  " + zeile)
    ausgabe("")
    ausgabe(EINORDNUNG)
    return {"produkte": produkte, "artikel": artikel, "bytes": gesamt_bytes,
            "groesste": groesste, "warnungen": warnungen, "nah": nah}


def argumente(argv=None):
    parser = argparse.ArgumentParser(
        description="Groesse der Produkte (Artikel je Produkt, MB je Datensatz); liest nur.")
    parser.add_argument("--warn-artikel", type=int, default=5000,
                        help="Warnen ab so vielen Artikeln je Produkt (Vorgabe 5000)")
    parser.add_argument("--warn-mb", type=float, default=8,
                        help="Warnen ab so vielen MB je Produkt (Vorgabe 8)")
    return parser.parse_args(argv)


async def main(argv=None) -> int:
    args = argumente(argv)
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        ergebnis = await pruefen(db, warn_artikel=args.warn_artikel, warn_mb=args.warn_mb)
    finally:
        client.close()
    return 1 if (ergebnis["warnungen"] or ergebnis["nah"]) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
