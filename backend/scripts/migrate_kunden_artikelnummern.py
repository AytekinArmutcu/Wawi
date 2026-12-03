"""
Migration: gemerkte Kunden-Artikelnummern aus dem Bestand vorbefuellen (2026-11-11).

Context:
    Seit 2026-11-11 merkt sich das System die Kunden-Artikelnummer je Kunde und
    Artikel (`customer_article_numbers`, `routes/helpers/kundenartikel.py`,
    CLAUDE.md 5.15) - beim Speichern eines Angebots oder einer AB. Nummern, die
    vorher schon an Angeboten und ABs standen, kennt der Speicher erst, wenn der
    Beleg noch einmal gespeichert wird.

This repair:
    Geht alle Angebote und ABs mit Kunden-Artikelnummer durch und legt je
    ``(customer_id, article_id, variant_id)`` einen Eintrag an - mit der Nummer
    des **juengsten** Belegs (`updated_at`, sonst `created_at`). Dieselben
    Regeln wie die Anwendung: kein Eintrag ohne Kunden, ohne echtes Produkt
    oder **ohne Variante** (die Nummer gilt je Artikel mit eigener
    Artikelnummer). Positionen mit Nummer, aber ohne Produkt oder Variante
    werden gezaehlt und am Ende gemeldet - die muss der Betreiber bei Bedarf
    von Hand nachtragen. Eine AB ohne `customer_id` nimmt den Kunden ihres
    Angebots.

    Widersprechen sich Belege (verschiedene Nummern fuer dasselbe Tripel),
    gilt die juengste, die Abweichung wird gemeldet.

    **Ein bestehender Eintrag bleibt stehen** - er stammt aus dem laufenden
    Betrieb und ist damit mindestens so aktuell. Weicht er vom Bestand ab, wird
    das nur gemeldet. Ein zweiter Lauf meldet "nichts zu tun".

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.migrate_kunden_artikelnummern
    docker exec wawi_backend python -m scripts.migrate_kunden_artikelnummern --apply
"""
import argparse
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import DuplicateKeyError

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

# Dieselbe Lesart von Artikel, Variante und Nummer wie in der Anwendung.
from routes.helpers.kundenartikel import (  # noqa: E402
    SAMMLUNG,
    positionsnummer,
    positionsschluessel,
)

#: Sammlung -> (Feld mit der Belegnummer, Bezeichnung).
QUELLEN = {
    "sales_quotes": ("quote_number", "Angebot"),
    "order_confirmations": ("confirmation_number", "AB"),
}

MIT_NUMMER = {"items": {"$elemMatch": {"customer_article_number": {"$nin": [None, ""]}}}}

_UR = datetime.min.replace(tzinfo=timezone.utc)


def _zeit(doc) -> datetime:
    """`updated_at`, sonst `created_at` - als Datum oder ISO-Text (§5.10)."""
    for feld in ("updated_at", "created_at"):
        wert = doc.get(feld)
        if isinstance(wert, str):
            try:
                wert = datetime.fromisoformat(wert.replace("Z", "+00:00"))
            except ValueError:
                continue
        if isinstance(wert, datetime):
            return wert if wert.tzinfo else wert.replace(tzinfo=timezone.utc)
    return _UR


def _nutzer(doc):
    """Wer zuletzt gespeichert hat - nur eine ID, nie eine Adresse (§5.11)."""
    for feld in ("updated_by", "created_by"):
        wert = doc.get(feld)
        if isinstance(wert, str) and wert and "@" not in wert:
            return wert
    return None


async def _namen(db, schluessel) -> tuple:
    """Lesbare Namen fuer die Ausgabe: ``({customer_id: "K-… Firma"},
    {(article_id, variant_id): "1234567 (Produkt)"})`` - zwei Zugriffe fuer
    alle Eintraege. Was sich nicht aufloesen laesst, bleibt bei seiner ID."""
    from utils.format import kunden_anzeige

    kunden, artikel = {}, {}
    kunden_ids = sorted({k for k, _a, _v in schluessel})
    artikel_ids = sorted({a for _k, a, _v in schluessel})
    if kunden_ids:
        async for k in db.customers.find(
                {"id": {"$in": kunden_ids}},
                {"_id": 0, "id": 1, "customer_number": 1, "company": 1,
                 "first_name": 1, "last_name": 1}):
            kunden[k.get("id")] = " ".join(
                t for t in (k.get("customer_number"), kunden_anzeige(k)) if t)
    if artikel_ids:
        async for a in db.articles.find(
                {"id": {"$in": artikel_ids}},
                {"_id": 0, "id": 1, "name": 1, "variants.id": 1,
                 "variants.article_number_7": 1}):
            for v in a.get("variants") or []:
                if isinstance(v, dict) and v.get("article_number_7"):
                    artikel[(a.get("id"), v.get("id"))] = (
                        f"{v['article_number_7']} ({a.get('name')})" if a.get("name")
                        else str(v["article_number_7"]))
    return kunden, artikel


async def vorbefuellen(db, *, anwenden: bool = False, ausgabe=print) -> dict:
    """``{"neu": [...], "vorhanden": [...], "widerspruch": [...],
    "ohne_variante": N}``. Auch vom Test benutzt.

    Je Eintrag ``(customer_id, article_id, variant_id, nummer)``; bei
    ``widerspruch`` statt der Nummer ``(gewaehlt, alle Nummern)``.
    ``ohne_variante`` zaehlt die Positionen mit Nummer, aber ohne Produkt oder
    Variante (nicht uebernommen).
    """
    kandidaten: dict = {}
    ohne_variante = 0
    angebotskunden: dict = {}
    for sammlung, (feld, bezeichnung) in QUELLEN.items():
        async for doc in db[sammlung].find(MIT_NUMMER, {"_id": 0}):
            kunde = doc.get("customer_id")
            if not kunde and isinstance(doc.get("sales_quote_id"), str):
                qid = doc["sales_quote_id"]
                if qid not in angebotskunden:
                    angebot = await db.sales_quotes.find_one({"id": qid}, {"_id": 0, "customer_id": 1})
                    angebotskunden[qid] = (angebot or {}).get("customer_id")
                kunde = angebotskunden[qid]
            if not isinstance(kunde, str) or not kunde:
                continue
            for item in doc.get("items") or []:
                schluessel = positionsschluessel(item)
                nummer = positionsnummer(item)
                if nummer and not schluessel:
                    ohne_variante += 1
                if schluessel and nummer:
                    kandidaten.setdefault((kunde, *schluessel), []).append(
                        (_zeit(doc), nummer, f"{bezeichnung} {doc.get(feld) or doc.get('id')}",
                         _nutzer(doc)))

    # Namen statt IDs in der Ausgabe - der Betreiber liest die Liste vor dem
    # `--apply`. Die Rueckgabe bleibt bei den IDs.
    kunden_namen, artikel_namen = await _namen(db, list(kandidaten))

    def wer(kunde, article_id, variant_id) -> str:
        return (f"Kunde {kunden_namen.get(kunde) or kunde}, Artikel "
                f"{artikel_namen.get((article_id, variant_id)) or f'{article_id}/{variant_id}'}")

    ergebnis = {"neu": [], "vorhanden": [], "widerspruch": [], "ohne_variante": ohne_variante}
    for (kunde, article_id, variant_id), liste in sorted(
            kandidaten.items(), key=lambda e: tuple(str(t) for t in e[0])):
        liste.sort(key=lambda e: e[0])
        _zeitpunkt, nummer, beleg, nutzer = liste[-1]
        nummern = sorted({e[1] for e in liste})
        if len(nummern) > 1:
            ergebnis["widerspruch"].append((kunde, article_id, variant_id, (nummer, nummern)))
            ausgabe(f"  ! {wer(kunde, article_id, variant_id)}: "
                    f"verschiedene Nummern {', '.join(nummern)} - genommen {nummer} ({beleg})")
        filter_ = {"customer_id": kunde, "article_id": article_id, "variant_id": variant_id}
        vorhanden = await db[SAMMLUNG].find_one(filter_, {"_id": 0, "number": 1})
        if vorhanden:
            ergebnis["vorhanden"].append((kunde, article_id, variant_id, vorhanden.get("number")))
            if vorhanden.get("number") != nummer:
                ausgabe(f"  = {wer(kunde, article_id, variant_id)}: "
                        f"gemerkt ist {vorhanden.get('number')}, im Bestand {nummer} - bleibt")
            continue
        if anwenden:
            try:
                await db[SAMMLUNG].insert_one({
                    "id": str(uuid.uuid4()), **filter_, "number": nummer,
                    "updated_at": datetime.now(timezone.utc), "updated_by": nutzer,
                })
            except DuplicateKeyError:
                # Inzwischen im Betrieb gemerkt - der gilt.
                ergebnis["vorhanden"].append((kunde, article_id, variant_id, None))
                continue
        ergebnis["neu"].append((kunde, article_id, variant_id, nummer))
        # Bewusst "->" statt eines Pfeils: die Windows-Konsole laeuft in cp1252.
        ausgabe(f"  + {wer(kunde, article_id, variant_id)} -> {nummer} ({beleg})")
    if ohne_variante:
        ausgabe(f"  ! {ohne_variante} Position(en) mit Nummer, aber ohne Artikel/Variante "
                "- nicht uebernommen")
    return ergebnis


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true",
                        help="wirklich schreiben (ohne: nur anzeigen)")
    args = parser.parse_args()

    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        if not args.apply:
            print("Probelauf - es wird nichts geschrieben. Schreiben mit --apply.\n")
        ergebnis = await vorbefuellen(db, anwenden=args.apply)
        if not ergebnis["neu"]:
            print("Alle Kunden-Artikelnummern aus dem Bestand sind gemerkt - nichts zu tun.")
            if ergebnis["ohne_variante"]:
                print(f"{ergebnis['ohne_variante']} Position(en) mit Nummer, aber ohne "
                      "Artikel/Variante - nicht uebernommen.")
            return
        verb = "angelegt" if args.apply else "anzulegen"
        print(f"\n{len(ergebnis['neu'])} Eintrag/Eintraege {verb}, "
              f"{len(ergebnis['vorhanden'])} schon gemerkt, "
              f"{len(ergebnis['widerspruch'])} mit widerspruechlichen Nummern (juengste genommen), "
              f"{ergebnis['ohne_variante']} Position(en) mit Nummer, aber ohne Artikel/Variante "
              "- nicht uebernommen.")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
