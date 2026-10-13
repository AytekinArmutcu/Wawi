"""
Reparatur: leere "Standard"-Artikel aus dem Produktstamm entfernen (2026-10-12).

Context:
    Bis 2026-10-12 legte die Oberflaeche beim Anlegen eines Produkts
    (`articles`) einen leeren Artikel (Variante in `articles.variants[]`) mit
    `name: "Standard"` an - ohne `article_number_7`, ohne Masse, Material,
    Druck oder `template_values`, nur `additional_info: {}`. Echte Artikel
    entstehen automatisch in `routes/sales.py::_auto_link_articles` (Nummer
    ueber `generate_variant_article_number`, Hash ueber
    `routes/helpers/variants.generate_variant_property_hash`). Seither schickt
    die Oberflaeche `variants: []`. Im Altbestand stehen die leeren Eintraege
    noch als leere Zeile im Reiter "Artikel" und im Artikel-Dropdown der
    Anfrage.

This repair:
    Ein Artikel wird entfernt, wenn alles davon gilt:

    1. er heisst "Standard" (ohne Ruecksicht auf Leerraum aussen und
       Gross-/Kleinschreibung),
    2. er hat keine Artikelnummer,
    3. er traegt keine Spezifikation: jedes Feld ausser `id`, `name`,
       `property_hash` und Zeitstempeln (`*_at`) ist leer
       (None, "", 0, False, [], {}) - `ist_leerer_standard`,
    4. kein Beleg und kein Stammsatz verweist ueber `variant_id` auf ihn
       (Fundstellen in `VERWEISE`).

    Ein referenzierter oder nicht leerer "Standard" bleibt stehen und wird mit
    Grund gemeldet. Geschrieben wird je Produkt bedingt per `$pull` ueber die
    IDs - nie das ganze `variants`-Array, sonst ginge ein gleichzeitig ueber
    `_auto_link_articles` angelegter Artikel verloren. Ein zweiter Lauf findet
    nichts mehr.

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.repair_standard_artikel
    docker exec wawi_backend python -m scripts.repair_standard_artikel --apply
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

#: Wo eine `variant_id` auf einen Artikel zeigen kann: Sammlung -> Feldpfade.
#: Eine fehlende Sammlung oder ein fehlendes Feld liefert schlicht nichts, ein
#: Pfad zu viel kostet also nur eine Abfrage - einer zu wenig loescht einen
#: Artikel, an dem ein Beleg haengt. Deshalb lieber zu viele.
VERWEISE = {
    # Belegpositionen, vom Code geschrieben (InquiryItem, PurchaseInquiryItem,
    # QuoteItem; AB und Bestellung tragen die Angebotsposition weiter).
    "sales_inquiries": ("items.variant_id",),
    "purchase_inquiries": ("items.variant_id",),
    "sales_quotes": ("items.variant_id",),
    "order_confirmations": ("items.variant_id",),
    "purchase_orders": ("items.variant_id",),
    # Rechnung und Gutschrift: das Modell kennt das Feld nicht, die
    # Vorbelegung (`invoices.py`) und rohe Dicts tragen es aber - vorsorglich.
    "invoices": ("items.variant_id",),
    "credit_notes": ("items.variant_id",),
    # Lieferschein (DeliveryNoteItem ohne variant_id) und der alte
    # Produktionsplan - vorsorglich.
    "delivery_notes": ("items.variant_id",),
    "production_plan": ("variant_id", "items.variant_id"),
    # Flache Saetze mit `variant_id`: Lagerpositionen, Lagerware-Stammsatz,
    # Musterlager, Schmueckungen (vgl. `artikelnummer.STAMM_KOPIEN`).
    "packing_items": ("variant_id",),
    "stock_articles": ("variant_id",),
    "sample_articles": ("variant_id",),
    "decorated_articles": ("variant_id",),
}

#: Felder, die keine Spezifikation sind und deshalb nicht leer sein muessen.
#: Dazu jedes Feld auf `_at` (Zeitstempel).
OHNE_BEDEUTUNG = frozenset({"id", "name", "property_hash"})


def _ist_standard(variante: dict) -> bool:
    return str(variante.get("name") or "").strip().lower() == "standard"


def felder_mit_inhalt(variante: dict) -> list:
    """Die Felder, die den Artikel zu mehr als einem leeren "Standard" machen.

    Leer heisst falsy: None, "", 0, False, [] und {} - dieselbe Regel wie im
    Fingerprint (CLAUDE.md 5.2), wo Falsy-Werte als "abwesend" gelten.
    `id`, `name`, `property_hash` und Zeitstempel (`*_at`) zaehlen nicht.
    """
    return sorted(feld for feld, wert in variante.items()
                  if wert and feld not in OHNE_BEDEUTUNG and not feld.endswith("_at"))


def ist_leerer_standard(variante: dict) -> bool:
    """Ein "Standard" ohne Nummer und ohne jede Spezifikation (Bedingungen 1-3).

    Ein unbekanntes Feld mit Inhalt haelt den Artikel fest; im Zweifel bleibt er.
    """
    if not isinstance(variante, dict) or not _ist_standard(variante):
        return False
    return not felder_mit_inhalt(variante)


async def _referenzierte_varianten(db, kandidaten: set) -> dict:
    """``{variant_id: [(sammlung, pfad), ...]}`` fuer die Kandidaten mit Verweis.

    Eine Abfrage je Sammlung und Pfad (`distinct` mit `$in`), nicht eine je
    Variante."""
    gefunden: dict = {}
    if not kandidaten:
        return gefunden
    liste = sorted(kandidaten)
    for sammlung, pfade in VERWEISE.items():
        for pfad in pfade:
            werte = await db[sammlung].distinct(pfad, {pfad: {"$in": liste}})
            for wert in werte:
                if wert in kandidaten:
                    gefunden.setdefault(wert, []).append((sammlung, pfad))
    return gefunden


async def reparieren(db, anwenden: bool = False, ausgabe=print) -> dict:
    """Leere "Standard"-Artikel entfernen. Auch vom Test benutzt.

    Rueckgabe:
        ``geprueft``     Anzahl Produkte mit mindestens einem "Standard"
                         (Produkte ohne werden gar nicht geladen),
        ``entfernt``     ``[{produkt_id, variante_id}]`` - im Probelauf die,
                         die entfernt wuerden,
        ``referenziert`` ``[{produkt_id, variante_id, fundstellen: [{sammlung, pfad}]}]``,
        ``nicht_leer``   ``[{produkt_id, variante_id, grund}]``,
        ``geaendert``    ob etwas zu entfernen war (im Echtlauf: entfernt wurde).
    """
    entfernt, referenziert, nicht_leer = [], [], []
    produkte = await db.articles.find(
        {"variants.name": {"$regex": r"^\s*standard\s*$", "$options": "i"}},
        {"_id": 0, "id": 1, "name": 1, "variants": 1},
    ).to_list(None)
    produkte.sort(key=lambda p: (str(p.get("name") or ""), str(p.get("id") or "")))

    # Kandidaten (Bedingungen 1-3) einmal sammeln, Verweise einmal je Sammlung.
    kandidaten = {
        v["id"]
        for p in produkte for v in (p.get("variants") or [])
        if isinstance(v, dict) and v.get("id") and ist_leerer_standard(v)
    }
    verweise = await _referenzierte_varianten(db, kandidaten)

    geprueft = 0
    for produkt in produkte:
        standards = [v for v in (produkt.get("variants") or [])
                     if isinstance(v, dict) and _ist_standard(v)]
        if not standards:
            continue  # Regex traf, die exakte Pruefung nicht
        geprueft += 1
        pid = produkt.get("id")
        weg = []
        ausgabe(f"Produkt {produkt.get('name') or '(ohne Namen)'} ({pid})")
        for v in standards:
            vid = v.get("id")
            if not vid:
                grund = "ohne ID"
            elif v.get("article_number_7"):
                grund = f"hat die Artikelnummer {v['article_number_7']}"
            elif not ist_leerer_standard(v):
                # Die Felder nennen: auf dem Server entscheidet jemand anhand
                # dieser Zeile, ob der Artikel von Hand zu pruefen ist.
                grund = "traegt eine Spezifikation: " + ", ".join(felder_mit_inhalt(v))
            else:
                grund = None
            if grund:
                ausgabe(f"  = behalten {vid}: {grund}")
                nicht_leer.append({"produkt_id": pid, "variante_id": vid, "grund": grund})
                continue
            if vid in verweise:
                stellen = verweise[vid]
                text = ", ".join(f"{s}.{p}" for s, p in stellen)
                ausgabe(f"  = behalten {vid}: referenziert von {text}")
                referenziert.append({
                    "produkt_id": pid, "variante_id": vid,
                    "fundstellen": [{"sammlung": s, "pfad": p} for s, p in stellen],
                })
                continue
            ausgabe(f"  - {'entfernt' if anwenden else 'wuerde entfernen'} {vid}")
            weg.append(vid)

        if weg and anwenden:
            # Bedingt und je ID: nur die geprueften Eintraege verschwinden, ein
            # gleichzeitig angelegter Artikel bleibt unberuehrt. Die Bedingung
            # auf Name und leere Nummer haelt einen inzwischen benannten oder
            # nummerierten Artikel fest.
            ergebnis = await db.articles.update_one(
                {"id": pid, "variants.id": {"$in": weg}},
                {"$pull": {"variants": {
                    "id": {"$in": weg},
                    "article_number_7": {"$in": [None, ""]},
                    "name": {"$regex": r"^\s*standard\s*$", "$options": "i"},
                }}},
            )
            if not ergebnis.modified_count:
                ausgabe("  ! nichts entfernt - das Produkt hat sich inzwischen geaendert")
                weg = []
        entfernt.extend({"produkt_id": pid, "variante_id": vid} for vid in weg)

    return {
        "geprueft": geprueft,
        "entfernt": entfernt,
        "referenziert": referenziert,
        "nicht_leer": nicht_leer,
        "geaendert": bool(entfernt),
    }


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
        e = await reparieren(db, anwenden=args.apply)
        if not e["geprueft"]:
            print("Kein Produkt hat einen Artikel \"Standard\" - nichts zu tun.")
            return
        print(f"\nProdukte geprueft: {e['geprueft']}")
        print(f"Varianten {'entfernt' if args.apply else 'zu entfernen'}: "
              f"{len(e['entfernt'])}")
        print(f"behalten, referenziert: {len(e['referenziert'])}")
        print(f"behalten, nicht leer: {len(e['nicht_leer'])}")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
