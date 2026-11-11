"""
Pruefung: passen die Artikel an Belegen und im Lager zu ihrer Spezifikation?
(2026-11-12, CLAUDE.md 5.1b, 5.5d) - **liest nur, schreibt nie**.

Context:
    Ein "Artikel" ist eine Variante im Produkt (``articles.variants[]``).
    Positionen tragen ``article_id``, ``variant_id`` und ``variant_number``.
    Welcher Artikel zu einer Position gehoert, entscheidet ihre Spezifikation
    (Fingerprint, ``generate_variant_property_hash``, CLAUDE.md 5.2).

    Bis 2026-11-12 folgte der Artikel einer geaenderten Spezifikation nicht:
    weder am Angebot (``PUT``, Freigabe mit Alternative) noch an der
    Bestellung (``PUT``, Einkaufsanfrage -> Bestellung). Der Wareneingang
    kopiert die ``variant_id`` der Bestellposition in die
    Verpackungsposition, und der Lagerbestand haengt an
    ``(article_id, variant_id)`` (CLAUDE.md 5.5a). Ware konnte so unter einem
    falschen Artikel ins Lager laufen.

This check (nichts wird geschrieben, es gibt keinen Schreibmodus):
    1. **Belege** (Angebote, Auftragsbestaetigungen, Bestellungen): je
       Position mit Produkt der Fingerprint der Position gegen den der
       verknuepften Variante. Kategorien ``ok``, ``passt_nicht``,
       ``variante_fehlt`` (Variante oder Produkt gibt es nicht mehr),
       ``ohne_variante``; Lagerware (``is_stock_item``) zaehlt getrennt - sie
       traegt nicht die volle Spezifikation und ist nie ``passt_nicht``.
       ``passt_nicht`` und ``variante_fehlt`` werden einzeln gelistet, bei
       Bestellungen mit "Ware haengt" (Wareneingang, Lieferungen, Muster,
       Verpackungsposition).
    2. **Verpackungspositionen** aus einer Bestellung: andere ``variant_id``
       als die Bestellposition, oder die Bestellposition passt nicht zu ihrem
       Artikel. Mit Kennzeichen "im Lager" (Lager-Kunde, Status im Bestand).
    3. **Gemischte Lagerzeilen** - die wichtigste Liste: Bestandszeilen des
       Lager-Kunden je ``(article_id, variant_id)``, deren Lose aus
       Bestellpositionen mit verschiedener Spezifikation stammen, oder deren
       Spezifikation nicht zum Artikel passt. Diese Ware muss im Regal
       geprueft werden: unter einer Artikelnummer liegt womoeglich
       Verschiedenes.

    Exit-Code 0, wenn nichts auffaellt, sonst 1.

Running (auf dem Server im Backend-Container):
    docker exec wawi_backend python -m scripts.pruefe_artikelverknuepfung
"""
import asyncio
import os
import sys
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from models.stock_article import normalize_variant_id  # noqa: E402
from routes.helpers.artikel_verknuepfung import artikel_spez, ohne_produkt  # noqa: E402
from routes.helpers.variants import generate_variant_property_hash  # noqa: E402
from routes.purchase import _ware_an_der_position  # noqa: E402
from services.logistics_service import STOCK_STATUSES  # noqa: E402

#: Belegsammlung -> Feld der Belegnummer.
BELEGE = {
    "sales_quotes": "quote_number",
    "order_confirmations": "confirmation_number",
    "purchase_orders": "order_number",
}

#: Mehr Zeilen je Liste werden nicht ausgegeben, nur gezaehlt.
MAX_ZEILEN = 50

KATEGORIEN = ("ok", "passt_nicht", "variante_fehlt", "ohne_variante", "lagerware")


def _fingerabdruck(item: dict) -> str:
    return generate_variant_property_hash(artikel_spez(item))


class _Artikel:
    """Alle Varianten, einmal gelesen: ``{article_id: {variant_id: variante}}``."""

    def __init__(self, varianten: dict, namen: dict):
        self.varianten = varianten
        self.namen = namen

    def variante(self, article_id, variant_id):
        return (self.varianten.get(article_id) or {}).get(variant_id)

    def name(self, article_id):
        return self.namen.get(article_id)


async def _artikel_lesen(db) -> _Artikel:
    varianten, namen = {}, {}
    async for a in db.articles.find({}, {"_id": 0, "id": 1, "name": 1, "variants": 1}):
        varianten[a.get("id")] = {v.get("id"): v for v in (a.get("variants") or [])
                                  if isinstance(v, dict) and v.get("id")}
        namen[a.get("id")] = a.get("name")
    return _Artikel(varianten, namen)


def einstufen(item: dict, artikel: _Artikel) -> str:
    """Kategorie einer Position mit Produkt (siehe Modul-Docstring)."""
    if item.get("is_stock_item"):
        return "lagerware"
    variant_id = normalize_variant_id(item.get("variant_id"))
    if not variant_id:
        return "ohne_variante"
    variante = artikel.variante(item.get("article_id"), variant_id)
    if variante is None:
        return "variante_fehlt"
    if _fingerabdruck(item) != generate_variant_property_hash(variante):
        return "passt_nicht"
    return "ok"


def _liste(ausgabe, titel: str, zeilen: list) -> None:
    if not zeilen:
        return
    ausgabe(f"  {titel}: {len(zeilen)}")
    for zeile in zeilen[:MAX_ZEILEN]:
        ausgabe("    " + zeile)
    if len(zeilen) > MAX_ZEILEN:
        ausgabe(f"    ... und {len(zeilen) - MAX_ZEILEN} weitere (insgesamt {len(zeilen)})")


async def pruefen(db, *, ausgabe=print) -> dict:
    """Liest Belege, Verpackungspositionen und Lager; schreibt nichts.

    Liefert ``{"belege": {sammlung: {kategorie: anzahl}}, "auffaellig":
    {sammlung: [zeile, ...]}, "verpackung": [...], "lagerzeilen": [...],
    "auffaellig_gesamt": int}``.
    """
    artikel = await _artikel_lesen(db)
    lager = await db.customers.find_one({"is_internal_warehouse": True}, {"_id": 0, "id": 1})
    lager_id = (lager or {}).get("id")

    # Verpackungspositionen je Bestellung: fuer "Ware haengt" und Teil 2/3.
    verpackung_je_bestellung = defaultdict(list)
    async for pi in db.packing_items.find(
            {"purchase_order_id": {"$nin": [None, ""]}},
            {"_id": 0, "id": 1, "purchase_order_id": 1, "position_number": 1, "article_id": 1,
             "article_name": 1, "variant_id": 1, "variant_number": 1, "customer_id": 1,
             "status": 1, "quantity_production": 1, "planned_customer_id": 1}):
        verpackung_je_bestellung[pi["purchase_order_id"]].append(pi)

    belege, auffaellig = {}, {}
    bestellpositionen = {}  # (order_id, position_number) -> (bestellung, position)
    for sammlung, nummernfeld in BELEGE.items():
        zahlen = {k: 0 for k in KATEGORIEN}
        zeilen = []
        async for doc in db[sammlung].find({}, {"_id": 0}):
            verpackt = {p.get("position_number")
                        for p in verpackung_je_bestellung.get(doc.get("id"), [])}
            positionen = [it for it in (doc.get("items") or []) if isinstance(it, dict)]
            for item in positionen:
                if sammlung == "purchase_orders":
                    bestellpositionen[(doc.get("id"), item.get("position_number"))] = (doc, item)
                if ohne_produkt(item):
                    continue
                kategorie = einstufen(item, artikel)
                zahlen[kategorie] += 1
                if kategorie not in ("passt_nicht", "variante_fehlt"):
                    continue
                zeile = (f"{doc.get(nummernfeld) or '?'} Pos. {item.get('position_number') or '?'}"
                         f" | Status {doc.get('status') or '-'}"
                         f" | Artikel {item.get('variant_number') or '-'}"
                         f" | {item.get('article_name') or '-'} | {kategorie}")
                if sammlung == "purchase_orders":
                    ware = bool(_ware_an_der_position(item)
                                or item.get("position_number") in verpackt)
                    zeile += f" | Ware haengt: {'ja' if ware else 'nein'}"
                zeilen.append(zeile)
        belege[sammlung] = zahlen
        auffaellig[sammlung] = zeilen

    # 2. Verpackungspositionen aus einer Bestellung
    verpackung = []
    for order_id, liste in verpackung_je_bestellung.items():
        for pi in liste:
            treffer = bestellpositionen.get((order_id, pi.get("position_number")))
            if not treffer:
                continue
            bestellung, position = treffer
            gruende = []
            if (normalize_variant_id(pi.get("variant_id"))
                    != normalize_variant_id(position.get("variant_id"))):
                gruende.append("andere variant_id als die Bestellposition")
            if (not ohne_produkt(position)
                    and einstufen(position, artikel) in ("passt_nicht", "variante_fehlt")):
                gruende.append("Bestellposition passt nicht zu ihrem Artikel")
            if not gruende:
                continue
            im_lager = (lager_id is not None and pi.get("customer_id") == lager_id
                        and pi.get("status") in STOCK_STATUSES)
            verpackung.append(
                f"{bestellung.get('order_number') or '?'} Pos. {pi.get('position_number') or '?'}"
                f" | Status {pi.get('status') or '-'} | Artikel {pi.get('variant_number') or '-'}"
                f" | {pi.get('article_name') or '-'} | {', '.join(gruende)}"
                f"{' | IM LAGER' if im_lager else ''}")

    # 3. Gemischte Lagerzeilen: je (article_id, variant_id) wie der Bestand
    #    (fehlend, null und "" sind dieselbe Variante, `leer_als_null`).
    lagerzeilen = []
    if lager_id is not None:
        gruppen = defaultdict(list)
        async for pi in db.packing_items.find(
                {"customer_id": lager_id, "status": {"$in": list(STOCK_STATUSES)}},
                {"_id": 0, "article_id": 1, "article_name": 1, "variant_id": 1,
                 "variant_number": 1, "purchase_order_id": 1, "position_number": 1,
                 "quantity_production": 1}):
            schluessel = (pi.get("article_id") or None, normalize_variant_id(pi.get("variant_id")))
            gruppen[schluessel].append(pi)
        for (article_id, variant_id), lose in gruppen.items():
            abdruecke, bestellungen = set(), set()
            for pi in lose:
                treffer = bestellpositionen.get((pi.get("purchase_order_id"), pi.get("position_number")))
                if not treffer:
                    continue  # Zugangsbuchung, Lager-Pick: keine Spezifikation
                bestellung, position = treffer
                abdruecke.add(_fingerabdruck(position))
                bestellungen.add(bestellung.get("order_number") or "?")
            if not abdruecke:
                continue
            variante = artikel.variante(article_id, variant_id) if variant_id else None
            gruende = []
            if len(abdruecke) > 1:
                gruende.append(f"Lose aus {len(abdruecke)} verschiedenen Spezifikationen")
            if variante is not None and any(
                    a != generate_variant_property_hash(variante) for a in abdruecke):
                gruende.append("Spezifikation passt nicht zum Artikel")
            if variant_id and variante is None:
                gruende.append("Artikel gibt es nicht mehr")
            if not gruende:
                continue
            menge = sum(int(p.get("quantity_production") or 0) for p in lose)
            nummer = ((variante or {}).get("article_number_7")
                      or next((p.get("variant_number") for p in lose if p.get("variant_number")), None)
                      or "-")
            produkt = artikel.name(article_id) or lose[0].get("article_name") or "-"
            lagerzeilen.append(
                f"Artikel {nummer} | {produkt} | Menge {menge}"
                f" | Bestellungen {', '.join(sorted(bestellungen))} | {', '.join(gruende)}")

    # Ausgabe
    ausgabe("Belege (je Position mit Produkt):")
    for sammlung, zahlen in belege.items():
        ausgabe(f"  {sammlung}: " + ", ".join(f"{k} {zahlen[k]}" for k in KATEGORIEN))
    for sammlung, zeilen in auffaellig.items():
        _liste(ausgabe, f"{sammlung} -> passt_nicht / variante_fehlt", zeilen)
    ausgabe("")
    ausgabe(f"Verpackungspositionen aus Bestellungen, auffaellig: {len(verpackung)}")
    _liste(ausgabe, "Verpackungspositionen", verpackung)
    ausgabe("")
    ausgabe(f"Gemischte Lagerzeilen: {len(lagerzeilen)}")
    _liste(ausgabe, "Lagerzeilen (im Regal pruefen)", lagerzeilen)

    gesamt = sum(len(z) for z in auffaellig.values()) + len(verpackung) + len(lagerzeilen)
    ausgabe("")
    ausgabe("Zusammenfassung:")
    ausgabe(f"  Belegpositionen mit falschem oder fehlendem Artikel: "
            f"{sum(len(z) for z in auffaellig.values())}")
    ausgabe(f"  Verpackungspositionen mit abweichendem Artikel: {len(verpackung)}")
    ausgabe(f"  Gemischte Lagerzeilen (im Regal pruefen): {len(lagerzeilen)}")
    ausgabe("  Nichts auffaellig." if not gesamt else
            "  Auffaellig -> Listen oben durchgehen; diese Pruefung aendert nichts.")
    return {"belege": belege, "auffaellig": auffaellig, "verpackung": verpackung,
            "lagerzeilen": lagerzeilen, "auffaellig_gesamt": gesamt}


async def main() -> int:
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        ergebnis = await pruefen(db)
    finally:
        client.close()
    return 1 if ergebnis["auffaellig_gesamt"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
