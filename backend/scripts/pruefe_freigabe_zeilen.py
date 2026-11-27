"""
Pruefung: freigegebene Angebotspositionen, bei denen die **alte** Auswahl der
Preiszeile eine andere Zeile traf als die heutige (2026-11-27, CLAUDE.md 5.4)
- **liest nur, schreibt nie** (es gibt keinen Schreibmodus).

Context:
    Preiszeilen sind die ``variants`` einer Angebotsposition (je Material und
    Menge, mit EK, Lieferant und VK). Bis 2026-11-27 waehlten mehrere Stellen
    nach eigenen Regeln:

    * **Summe** (``calculate_item_total``, damit Angebots- und gespeicherte
      AB-Summe): die **erste** Zeile mit der freigegebenen Menge;
    * **Preis und Bestellung** (``selected_variant`` -> AB-PDF, Rechnung,
      Laufzettel; ``convert-to-purchase-order`` -> Lieferant, EK): Menge und
      Punkte fuer Materialname und Druck - die **Staerke zaehlte nicht**.

    Nach der Freigabe einer Material-Alternative (die Freigabe schreibt sie in
    die Hauptfelder der Position) rechnete die Summe deshalb mit dem
    Hauptmaterial; bei gleichem Material mit anderer Staerke gingen auch
    Rechnung und Bestellung an dessen Zeile. Heute waehlt
    `utils.preiszeilen.gewaehlte_zeile` (Menge, dann Material mit Staerke und
    Verbund). Angebote rechnen beim Lesen neu und stimmen sofort; was
    **gespeichert** oder **verschickt** wurde, bleibt - das listet dieses
    Skript.

This check:
    Jede Angebotsposition mit Zeilen und ``selected_quantity`` (nicht
    abgewaehlt). Die alten Regeln sind hier nachgebildet:

    * ``Summe`` - die alte Summenzeile (erste Zeile, deren Menge genau gleich
      ist, sonst die erste Zeile) ist eine andere als die heutige
      (``gewaehlte_zeile``, sonst die erste);
    * ``Preis/Bestellung`` - das alte ``selected_variant`` traf eine andere
      Zeile als ``gewaehlte_zeile``.

    Je Fund: Angebot, Status, Kundennummer und Firma, Position, die alten und
    die neue Zeile (Material, Staerke, VK, EK, Lieferant), dazu

    * je **AB** des Angebots: Nummer, Status, gespeicherte Nettosumme,
      ``total_price`` der Position und der erwartete Betrag
      (`invoice_position_price` mit der heutigen Regel);
    * je **Bestellung** aus dem Angebot (``sales_quote_id``): Lieferant und
      EK der Position gegen die erwartete Zeile, ``BEIM LIEFERANTEN``, wenn
      bestellt/geliefert/abgeschlossen, ``sent_at`` oder im Versandprotokoll;
    * je **Rechnung** zum Angebot oder zu seiner AB (ohne Storno-Belege): der
      Preis je 1.000 der Position gegen den VK der erwarteten Zeile.

    Am Ende die Zahlen. Exit-Code 0 ohne Fund, 1 mit Fund.

Grenzen:
    * Eine **Kopie** oder ein Sammelangebot traegt keine Freigabe und wird
      nicht gelistet; eine AB ohne ``sales_quote_id`` wird nicht gefunden.
    * Positionen aus der Zeit von „Preis je Kombination“ (seit 2026-11-27:
      Zeilen mit ``key_version`` 2 oder ``is_offered: False``, ``offered_spec``
      aus der Freigabe) zaehlen nicht: ueber sie hat nie eine alte Regel
      entschieden.
    * Positionen in AB, Bestellung und Rechnung werden ueber die
      Angebots-Positionsnummer (``quote_position_number``, sonst
      ``position_number``) zugeordnet.
    * Ob die Abweichung im Einzelfall gewollt war (etwa eine von Hand
      angepasste AB), sagt das Skript nicht. Korrigiert wird von Hand: an der
      AB den Positionsbetrag berichtigen (ein blosses Neuspeichern uebernimmt
      den alten ``total_price``), eine Rechnung ueber Storno/Gutschrift.

Running (auf dem Server im Backend-Container):
    docker exec wawi_backend python -m scripts.pruefe_freigabe_zeilen
"""
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from utils.preiszeilen import gewaehlte_zeile, ist_angeboten, volle_identitaet  # noqa: E402
from utils.pricing import invoice_position_price  # noqa: E402

#: Betraege gelten auf den Cent als gleich (Rundung zugelassen).
TOLERANZ = 0.011
BEIM_LIEFERANTEN = ("ordered", "delivered", "completed")


def _zahl(wert) -> float:
    try:
        return float(wert or 0)
    except (TypeError, ValueError):
        return 0.0


def _gleich(a, b) -> bool:
    return abs(_zahl(a) - _zahl(b)) <= TOLERANZ


# ---------------------------------------------------------------------------
# Die alten Regeln (bis 2026-11-27), nur hier nachgebildet
# ---------------------------------------------------------------------------

def alte_summenzeile(item: dict):
    """``calculate_item_total`` nach der Freigabe: die erste Zeile, deren Menge
    **genau** ``selected_quantity`` ist, sonst die erste Zeile."""
    varianten = item.get("variants") or []
    if not varianten:
        return None
    gewaehlt = item.get("selected_quantity")
    return next((v for v in varianten if isinstance(v, dict) and v.get("quantity") == gewaehlt),
                varianten[0])


def alte_preiszeile(item: dict):
    """Das alte ``selected_variant`` (= Auswahl der Bestellung): Menge, dann
    Punkte fuer Materialname und Druck der Position, die erste bei
    Gleichstand; ohne Zeile der Menge ``None``."""
    varianten = [v for v in item.get("variants") or [] if isinstance(v, dict)]
    if not varianten:
        return None
    gewaehlt = item.get("selected_quantity")
    if gewaehlt in (None, ""):
        return next((v for v in varianten if v.get("is_base")), varianten[0])
    try:
        gewaehlt = int(gewaehlt)
    except (TypeError, ValueError):
        return next((v for v in varianten if v.get("is_base")), varianten[0])
    passend = [v for v in varianten if v.get("quantity") == gewaehlt]
    if not passend:
        return None

    def punkte(v):
        return sum(1 for feld in ("material", "print_sides", "color_count")
                   if item.get(feld) and v.get(feld) == item.get(feld))

    return max(passend, key=punkte)


def neue_summenzeile(item: dict):
    """``calculate_item_total`` heute: die gewaehlte Zeile, sonst die erste."""
    varianten = item.get("variants") or []
    return (gewaehlte_zeile(item) or varianten[0]) if varianten else None


def zeile_kurz(zeile) -> dict | None:
    if not isinstance(zeile, dict):
        return None
    return {"material": zeile.get("material"), "staerke": zeile.get("material_thickness"),
            "vk": _zahl(zeile.get("selected_vk_per_1000")) or None,
            "ek": _zahl(zeile.get("purchase_price_per_1000")) or None,
            "lieferant": zeile.get("supplier_name") or zeile.get("supplier_id")}


def zeile_text(info: dict | None) -> str:
    if not info:
        return "keine"
    staerke = f" {info['staerke']}" if info.get("staerke") not in (None, "") else ""
    vk = f"{info['vk']:.2f}" if info.get("vk") else "-"
    ek = f"{info['ek']:.2f}" if info.get("ek") else "-"
    return f"{info.get('material') or '-'}{staerke} VK {vk} EK {ek} {info.get('lieferant') or '-'}"


def nur_neue_regel(item: dict) -> bool:
    """Entstand die Position erst mit „Preis je Kombination“ (Zeilen mit
    ``key_version`` 2 oder ``is_offered: False``, ``offered_spec`` aus der
    Freigabe)? Dann hat nie eine alte Regel ueber sie entschieden - alles
    daran wurde schon mit `gewaehlte_zeile` gerechnet und gespeichert, ein
    Vergleich mit den alten Regeln waere ein falscher Fund."""
    if isinstance(item.get("offered_spec"), dict):
        return True
    return any(volle_identitaet(v) or not ist_angeboten(v)
               for v in item.get("variants") or [] if isinstance(v, dict))


def abweichung(item: dict) -> list:
    """Welche alten Auswahlen eine andere Zeile trafen: ``["Summe",
    "Preis/Bestellung"]`` oder leer. Positionen nach der neuen Regel
    (:func:`nur_neue_regel`) nie."""
    if nur_neue_regel(item):
        return []
    art = []
    if alte_summenzeile(item) is not neue_summenzeile(item):
        art.append("Summe")
    if alte_preiszeile(item) is not gewaehlte_zeile(item):
        art.append("Preis/Bestellung")
    return art


def _zur_position(belegpositionen, nummer):
    return [p for p in belegpositionen or [] if isinstance(p, dict)
            and (p.get("quote_position_number") or p.get("position_number")) == nummer]


async def pruefen(db, *, ausgabe=print) -> dict:
    """``{"funde": [...], "positionen": n}``. Auch vom Test benutzt; schreibt
    nichts."""
    versendet = {e.get("document_id") async for e in db.sent_emails.find(
        {"document_type": "purchase_order"}, {"_id": 0, "document_id": 1})}
    kunden: dict = {}
    funde = []
    geprueft = 0

    async def kunde_von(kunde_id):
        if kunde_id and kunde_id not in kunden:
            kunden[kunde_id] = await db.customers.find_one(
                {"id": kunde_id}, {"_id": 0, "customer_number": 1, "company": 1}) or {}
        return kunden.get(kunde_id) or {}

    async for angebot in db.sales_quotes.find(
            {"items.selected_quantity": {"$nin": [None, ""]}}, {"_id": 0}).sort("quote_number", 1):
        positionen = []
        for item in angebot.get("items") or []:
            if (not isinstance(item, dict) or item.get("approved") is False
                    or not item.get("variants") or item.get("selected_quantity") in (None, "")):
                continue
            geprueft += 1
            art = abweichung(item)
            if art:
                positionen.append((item, art))
        if not positionen:
            continue

        qid = angebot.get("id")
        kunde = await kunde_von(angebot.get("customer_id"))
        abs_ = [a async for a in db.order_confirmations.find({"sales_quote_id": qid}, {"_id": 0})]
        bestellungen = [b async for b in db.purchase_orders.find({"sales_quote_id": qid}, {"_id": 0})]
        rechnungen = [r async for r in db.invoices.find(
            {"is_storno": {"$ne": True},
             "$or": [{"sales_quote_id": qid},
                     {"order_confirmation_id": {"$in": [a.get("id") for a in abs_ if a.get("id")]}}]},
            {"_id": 0})]

        for item, art in positionen:
            nummer = item.get("position_number")
            neu = gewaehlte_zeile(item)
            zeile = {
                "angebot": angebot.get("quote_number"), "status": angebot.get("status"),
                "kundennummer": kunde.get("customer_number"), "firma": kunde.get("company"),
                "position": nummer, "art": art,
                "alt_summe": zeile_kurz(alte_summenzeile(item)),
                "alt_preis": zeile_kurz(alte_preiszeile(item)),
                "neu": zeile_kurz(neu), "abs": [], "bestellungen": [], "rechnungen": [],
            }
            for ab in abs_:
                for p in _zur_position(ab.get("items"), nummer):
                    zeile["abs"].append({
                        "nummer": ab.get("confirmation_number"), "status": ab.get("status"),
                        "nettosumme": _zahl(ab.get("subtotal")), "total_price": _zahl(p.get("total_price")),
                        "erwartet": invoice_position_price(p)[1]})
            for best in bestellungen:
                beim_lieferanten = (best.get("status") in BEIM_LIEFERANTEN or bool(best.get("sent_at"))
                                    or best.get("id") in versendet)
                for p in _zur_position(best.get("items"), nummer):
                    falsch = bool(neu) and bool(
                        (neu.get("supplier_id") and p.get("supplier_id") != neu.get("supplier_id"))
                        or (_zahl(neu.get("purchase_price_per_1000"))
                            and not _gleich(p.get("purchase_price_per_1000"), neu.get("purchase_price_per_1000"))))
                    zeile["bestellungen"].append({
                        "nummer": best.get("order_number"), "status": best.get("status"),
                        "lieferant": p.get("supplier_name") or p.get("supplier_id"),
                        "ek": _zahl(p.get("purchase_price_per_1000")) or None,
                        "abweichend": falsch, "beim_lieferanten": beim_lieferanten})
            vk = _zahl((neu or {}).get("selected_vk_per_1000"))
            for rg in rechnungen:
                for p in _zur_position(rg.get("items"), nummer):
                    zeile["rechnungen"].append({
                        "nummer": rg.get("invoice_number"), "status": rg.get("status"),
                        "preis": _zahl(p.get("price_per_1000")), "erwartet": vk or None,
                        "abweichend": bool(vk) and not _gleich(p.get("price_per_1000"), vk)})
            funde.append(zeile)
            _melden(zeile, ausgabe)
    return {"funde": funde, "positionen": geprueft}


def _melden(zeile: dict, ausgabe) -> None:
    ausgabe(f"  {zeile['angebot']} [{zeile['status']}] {zeile['kundennummer'] or '-'} "
            f"{zeile['firma'] or '-'} Pos. {zeile['position']}: {', '.join(zeile['art'])}")
    if "Summe" in zeile["art"]:
        ausgabe(f"      alt Summe:      {zeile_text(zeile['alt_summe'])}")
    if "Preis/Bestellung" in zeile["art"]:
        ausgabe(f"      alt Preis/Best.: {zeile_text(zeile['alt_preis'])}")
    ausgabe(f"      neu:            {zeile_text(zeile['neu'])}")
    for ab in zeile["abs"]:
        ausgabe(f"      AB {ab['nummer']} [{ab['status']}]: Netto {ab['nettosumme']:.2f}, "
                f"Position {ab['total_price']:.2f}, erwartet {ab['erwartet']:.2f}")
    for best in zeile["bestellungen"]:
        ausgabe(f"      Bestellung {best['nummer']} [{best['status']}]: {best['lieferant'] or '-'}, "
                f"EK {best['ek'] if best['ek'] is not None else '-'}"
                + (" - ABWEICHEND" if best["abweichend"] else "")
                + (" - BEIM LIEFERANTEN" if best["beim_lieferanten"] else ""))
    for rg in zeile["rechnungen"]:
        erwartet = f"{rg['erwartet']:.2f}" if rg["erwartet"] else "-"
        ausgabe(f"      Rechnung {rg['nummer']} [{rg['status']}]: Preis {rg['preis']:.2f}, "
                f"erwartet {erwartet}" + (" - ABWEICHEND" if rg["abweichend"] else ""))


async def main() -> int:
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        print("Freigegebene Positionen, bei denen die alte Auswahl eine andere Preiszeile traf "
              "(liest nur).\n")
        ergebnis = await pruefen(db)
        funde = ergebnis["funde"]
        print()
        print(f"Freigegebene Positionen mit Preiszeilen geprueft: {ergebnis['positionen']}")
        print(f"Andere Zeile: {len(funde)} Position(en)"
              f", davon Summe {sum('Summe' in z['art'] for z in funde)}"
              f", Preis/Bestellung {sum('Preis/Bestellung' in z['art'] for z in funde)}")
        print(f"  mit AB: {sum(bool(z['abs']) for z in funde)}"
              f", Bestellung abweichend: {sum(any(b['abweichend'] for b in z['bestellungen']) for z in funde)}"
              f" (beim Lieferanten: {sum(any(b['abweichend'] and b['beim_lieferanten'] for b in z['bestellungen']) for z in funde)})"
              f", Rechnung abweichend: {sum(any(r['abweichend'] for r in z['rechnungen']) for z in funde)}")
        if not funde:
            print("\nKein Fund.")
            return 0
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
