"""
Wie weit ein Vorgang ist - und was ein Schritt an den Belegen davor aendert.

Ein Vorgang ist alles, was unter einer Projektnummer haengt: Verkaufs- und
Einkaufsanfrage, Angebot, Bestellung, AB, dazu Rechnungen und die Ware im
Warenausgang. Jeder Beleg fuehrt seinen **eigenen** Status. Dieses Modul regelt
zwei Dinge:

* **Wann ein Schritt den Vorgaenger mitnimmt.** Nur dort, wo der Vorgaenger
  sonst etwas Falsches behauptet - das Angebot "Bestellt", die AB "Bestaetigt".
* **Den Vorgangsstand** (Abschnitt unten): wie weit der ganze Vorgang ist,
  berechnet aus allen Belegen und nirgends gespeichert.
"""
from __future__ import annotations

from datetime import datetime, timezone

#: Bestellungen, die wirklich beim Lieferanten liegen. Ein Entwurf ist keine
#: Bestellung, `merged` und `cancelled` sind aus dem Ablauf raus.
BESTELLT = ("ordered", "delivered", "completed")


# ---------------------------------------------------------------------------
# Was ein Schritt am Vorgaenger aendert
# ---------------------------------------------------------------------------

async def hat_bestellung(db, quote_id: str | None) -> bool:
    """Haengt an diesem Angebot schon eine Bestellung - auch ein Entwurf?

    Das ist die **Sperre** fuer Freigabe und neue Positionen: sobald es eine
    Bestellung gibt, kaeme eine geaenderte Auswahl oder eine nachgeschobene
    Position in keine mehr. Bis 2026-10-12 stand sie im Status - das Angebot
    wurde schon beim **Anlegen** des Bestellentwurfs "Bestellt". Seither haengt
    der Status am echten Bestellen, und die Sperre fragt die Bestellungen.
    """
    if not quote_id:
        return False
    return await db.purchase_orders.find_one(
        {"sales_quote_id": quote_id, "status": {"$ne": "cancelled"}},
        {"_id": 0, "id": 1},
    ) is not None


async def angebot_bestellt(db, quote_id: str | None) -> bool:
    """Das Angebot auf "Bestellt", sobald eine seiner Bestellungen bestellt ist.

    Nur aus ``approved`` heraus: das ist der einzige Stand, aus dem bestellt
    werden kann, und alles andere (``merged``, ein schon ``ordered``) bleibt.
    Bei mehreren Lieferanten genuegt die erste - der Kunde hat bestellt, und
    wie weit die uebrigen sind, zeigt der Vorgangsstand.
    """
    if not quote_id:
        return False
    ergebnis = await db.sales_quotes.update_one(
        {"id": quote_id, "status": "approved"},
        {"$set": {"status": "ordered", "updated_at": datetime.now(timezone.utc)}},
    )
    return ergebnis.modified_count == 1


#: Aus diesen Status wird eine AB "Bestaetigt", sobald ihre Bestellung bestellt
#: ist. ``sent`` gehoert dazu: "Bestaetigt" ist der weitere Stand (§5.9a -
#: eine bestaetigte AB bleibt auch nach dem Versand bestaetigt).
AB_BESTAETIGBAR = ("draft", "pending", "sent")


async def ab_bestaetigen(db, ab_id: str | None) -> bool:
    """Die AB zu einer bestellten Bestellung auf "Bestaetigt".

    Eine AB, die "Bestellt" neu anlegt, ist das von Anfang an. Eine, die vorher
    aus dem Angebot entstand und erst beim Bestellen uebernommen wird
    (`adopt_orphan_confirmation`), blieb bis 2026-10-12 auf "Entwurf" - derselbe
    Schritt ergab je nach Reihenfolge zwei verschiedene Status.
    """
    if not ab_id:
        return False
    ergebnis = await db.order_confirmations.update_one(
        {"id": ab_id, "status": {"$in": list(AB_BESTAETIGBAR)}},
        {"$set": {"status": "confirmed", "updated_at": datetime.now(timezone.utc)}},
    )
    return ergebnis.modified_count == 1


async def angebot_ist_bestellt(db, quote_id: str | None) -> bool:
    """Liegt eine Bestellung dieses Angebots wirklich beim Lieferanten?

    Eine in eine Sammelbestellung aufgegangene Bestellung (`merged_into`) zaehlt
    mit dem Status der Sammelbestellung.
    """
    if not quote_id:
        return False
    ziele = []
    async for b in db.purchase_orders.find({"sales_quote_id": quote_id},
                                           {"_id": 0, "status": 1, "merged_into": 1}):
        if b.get("status") in BESTELLT:
            return True
        if b.get("merged_into"):
            ziele.append(b["merged_into"])
    if not ziele:
        return False
    return await db.purchase_orders.find_one(
        {"order_number": {"$in": ziele}, "status": {"$in": list(BESTELLT)}},
        {"_id": 0, "id": 1},
    ) is not None


async def angebote_der_bestellung(db, order: dict) -> list[str]:
    """Die Angebote hinter einer Bestellung - bei einer Sammelbestellung alle.

    Die Sammelbestellung traegt als `sales_quote_id` nur die **erste** Quelle
    (§5.1c). Die Angebote der uebrigen stehen an deren Bestellungen, die mit
    `merged_into` auf diese zeigen.
    """
    ids = [order.get("sales_quote_id") or order.get("quote_id")]
    if order.get("merged_from"):
        async for quelle in db.purchase_orders.find(
            {"order_number": {"$in": list(order["merged_from"])}},
            {"_id": 0, "sales_quote_id": 1, "quote_id": 1},
        ):
            ids.append(quelle.get("sales_quote_id") or quelle.get("quote_id"))
    return list(dict.fromkeys(i for i in ids if i))


# ---------------------------------------------------------------------------
# Der Vorgangsstand
# ---------------------------------------------------------------------------
#
# **Berechnet, nie gespeichert.** Den Stand in jeden Beleg zu schreiben hiesse,
# dass jeder spaetere Schritt alle Belege davor kennen und anfassen muss - genau
# die Art Verkettung, die beim Versand (AUDIT.md #142) Belege falsch
# zurueckgesetzt hat. Hier liest ein Aufruf die Belege und leitet ab; wird ein
# Beleg geloescht oder storniert, stimmt der Stand beim naechsten Lesen von selbst.

#: Die Stufen in ihrer Reihenfolge, mit Anzeigetext. **Die Reihenfolge der
#: Schluessel ist die Treppe** - die Oberflaeche sortiert danach und faerbt die
#: Stufen ueber `shared/belegStatus.js` (`VORGANG`). Seit 2026-10-13 ist der
#: Vorgang dort die Statuspille jedes Belegs; deshalb ist die Treppe vorne feiner
#: ("Im Einkauf" zwischen den beiden Entwurfsstufen) - eine Anfrage, die seit
#: zwei Wochen beim Lieferanten liegt, hiess vorher weiter "Angefragt".
#: "angefragt" und "angebot_in_arbeit" heissen beide "Entwurf" (seit
#: 2026-10-13): noch nichts ist beim Kunden. Welcher Beleg im Entwurf steht,
#: sagt die Zeile unter der Pille; sortiert wird weiter ueber den Schluessel.
STUFEN = {
    "angefragt": "Entwurf",
    "im_einkauf": "Im Einkauf",
    "angebot_in_arbeit": "Entwurf",
    "angeboten": "Angeboten",
    "freigegeben": "Freigegeben",
    "bestellt": "Bestellt",
    "teilgeliefert": "Teilgeliefert",
    "geliefert": "Geliefert",
    "berechnet": "Berechnet",
    "ueberfaellig": "Überfällig",
    "bezahlt": "Bezahlt",
    # Kein Weiter: alle Angebote abgelehnt oder in ein Sammelangebot aufgegangen.
    "abgelehnt": "Abgelehnt",
    "zusammengefuehrt": "Zusammengeführt",
}

#: Ohne Leserecht auf die Buchhaltung endet der Stand vor der Rechnung - dieselbe
#: Grenze wie beim Reiter "Umsätze" am Kunden.
NUR_BUCHHALTUNG = ("berechnet", "ueberfaellig", "bezahlt")

#: Einkaufsanfragen, die beim Lieferanten liegen oder schon beantwortet sind:
#: ``sent`` (der Versand hebt ``draft``/``pending`` darauf, `versand.VERSAND_HEBT`),
#: ``quoted`` (daraus wurde ein Angebot, `convert-to-quote`) und ``ordered``
#: (daraus wurden Bestellungen). ``draft`` und ``pending`` (die Vorgabe beim
#: Anlegen) zaehlen nicht - die Anfrage ist noch nicht raus.
EINKAUF_UNTERWEGS = ("sent", "quoted", "ordered")

_ANGEBOT_RAUS = ("merged", "rejected", "cancelled")
_RECHNUNG_RAUS = ("draft", "storniert", "cancelled")


def vorgangsstand(belege: dict, *, mit_buchhaltung: bool = True) -> str | None:
    """Die hoechste erreichte Stufe, oder ``None`` ohne einen einzigen Beleg.

    ``belege`` (alles Listen, fehlende Schluessel zaehlen als leer):

    * ``verkaufsanfragen`` - Verkaufsanfragen (nur ihre Anzahl zaehlt)
    * ``einkaufsanfragen`` - ``{status}`` je Einkaufsanfrage
    * ``angebote``     - ``{status, approved, merged_into}``
    * ``bestellungen`` - wirksamer Status je Bestellung (eine zusammengefuehrte
      traegt den der Sammelbestellung, siehe `vorgangsstaende`)
    * ``abs``          - Auftragsbestaetigungen (nur ihre Anzahl zaehlt)
    * ``positionen``   - Status der Ware fuer den Kunden (`packing_items`)
    * ``rechnungen``   - ``{status, is_storno}``

    Vorne entscheiden die Angebote, der Einkauf nur ohne jedes Angebot: ein
    Angebot ``sent`` ist "angeboten", auch neben einem Entwurf; nur Entwuerfe
    sind "angebot_in_arbeit"; sind alle Angebote raus, bleibt es "abgelehnt"
    bzw. "zusammengefuehrt", auch wenn daneben eine Einkaufsanfrage laeuft.
    """
    if mit_buchhaltung:
        rechnungen = [r for r in belege.get("rechnungen") or []
                      if not r.get("is_storno") and r.get("status") not in _RECHNUNG_RAUS]
        if rechnungen:
            if any(r.get("status") == "overdue" for r in rechnungen):
                return "ueberfaellig"
            if all(r.get("status") == "paid" for r in rechnungen):
                return "bezahlt"
            return "berechnet"

    positionen = belege.get("positionen") or []
    versendet = sum(1 for p in positionen if p == "versendet")
    if positionen and versendet == len(positionen):
        return "geliefert"
    if versendet:
        return "teilgeliefert"

    if any(s in BESTELLT for s in belege.get("bestellungen") or []):
        return "bestellt"

    angebote = belege.get("angebote") or []
    aktiv = [q for q in angebote
             if q.get("status") not in _ANGEBOT_RAUS and not q.get("merged_into")]
    if belege.get("abs") or any(q.get("approved") or q.get("status") in ("approved", "ordered")
                                for q in aktiv):
        return "freigegeben"
    if any(q.get("status") == "sent" for q in aktiv):
        return "angeboten"
    if aktiv:
        return "angebot_in_arbeit"
    if angebote:
        if all(q.get("merged_into") or q.get("status") == "merged" for q in angebote):
            return "zusammengefuehrt"
        return "abgelehnt"
    einkauf = belege.get("einkaufsanfragen") or []
    if any(e.get("status") in EINKAUF_UNTERWEGS for e in einkauf):
        return "im_einkauf"
    if belege.get("verkaufsanfragen") or einkauf:
        return "angefragt"
    return None


async def vorgangsstaende(db, projekte, *, mit_buchhaltung: bool = True) -> dict:
    """``{projektnummer: stufe}`` fuer viele Projekte - eine Abfrage je Sammlung.

    Fuer die Uebersichten: eine Liste mit 200 Belegen fragt **einmal**, nicht
    200-mal. Projekte ohne Beleg fehlen in der Antwort.
    """
    projekte = sorted({p for p in projekte if p})
    if not projekte:
        return {}
    filter_ = {"project_number": {"$in": projekte}}
    belege = {p: {"verkaufsanfragen": [], "einkaufsanfragen": [], "angebote": [],
                  "bestellungen": [], "abs": [], "positionen": [], "rechnungen": []}
              for p in projekte}

    async for d in db.sales_inquiries.find(filter_, {"_id": 0, "project_number": 1}):
        belege[d["project_number"]]["verkaufsanfragen"].append(1)
    # Die Einkaufsanfrage mit Status: ob sie schon beim Lieferanten liegt.
    async for d in db.purchase_inquiries.find(filter_, {"_id": 0, "project_number": 1,
                                                        "status": 1}):
        belege[d["project_number"]]["einkaufsanfragen"].append({"status": d.get("status")})

    angebot_projekt = {}
    async for d in db.sales_quotes.find(filter_, {"_id": 0, "id": 1, "project_number": 1,
                                                  "status": 1, "approved": 1, "merged_into": 1}):
        belege[d["project_number"]]["angebote"].append(d)
        angebot_projekt[d["id"]] = d["project_number"]

    bestellungen = await db.purchase_orders.find(
        filter_, {"_id": 0, "id": 1, "project_number": 1, "status": 1, "merged_into": 1}
    ).to_list(None)
    # Eine zusammengefuehrte Bestellung ist so weit wie ihre Sammelbestellung -
    # die kann unter einer anderen Projektnummer stehen.
    ziele = sorted({b["merged_into"] for b in bestellungen if b.get("merged_into")})
    ziel_von = {}
    if ziele:
        async for d in db.purchase_orders.find({"order_number": {"$in": ziele}},
                                               {"_id": 0, "id": 1, "order_number": 1, "status": 1}):
            ziel_von[d["order_number"]] = d
    bestell_projekt = {}
    for b in bestellungen:
        ziel = ziel_von.get(b.get("merged_into") or "")
        belege[b["project_number"]]["bestellungen"].append(
            ziel.get("status") if ziel else b.get("status"))
        bestell_projekt[b["id"]] = b["project_number"]
        if ziel:
            bestell_projekt.setdefault(ziel["id"], b["project_number"])

    ab_projekt = {}
    async for d in db.order_confirmations.find(filter_, {"_id": 0, "id": 1, "project_number": 1}):
        belege[d["project_number"]]["abs"].append(1)
        ab_projekt[d["id"]] = d["project_number"]

    # Die Ware fuer den Kunden. Lagerware (beim Lager-Kunden) geht nicht an ihn,
    # eine Position ohne Menge ist die erledigte Huelle eines Splits (§5.5a).
    if ab_projekt or bestell_projekt:
        lager = await db.customers.find_one({"is_internal_warehouse": True}, {"_id": 0, "id": 1})
        async for d in db.packing_items.find(
            {"$or": [{"order_confirmation_id": {"$in": list(ab_projekt)}},
                     {"purchase_order_id": {"$in": list(bestell_projekt)}}]},
            {"_id": 0, "order_confirmation_id": 1, "purchase_order_id": 1, "status": 1,
             "customer_id": 1, "quantity_production": 1},
        ):
            if lager and d.get("customer_id") == lager["id"]:
                continue
            if d.get("status") != "versendet" and not (d.get("quantity_production") or 0):
                continue
            projekt = (ab_projekt.get(d.get("order_confirmation_id"))
                       or bestell_projekt.get(d.get("purchase_order_id")))
            if projekt:
                belege[projekt]["positionen"].append(d.get("status"))

    if mit_buchhaltung and (angebot_projekt or ab_projekt):
        async for d in db.invoices.find(
            {"$or": [{"sales_quote_id": {"$in": list(angebot_projekt)}},
                     {"order_confirmation_id": {"$in": list(ab_projekt)}}]},
            {"_id": 0, "sales_quote_id": 1, "order_confirmation_id": 1,
             "status": 1, "is_storno": 1},
        ):
            projekt = (ab_projekt.get(d.get("order_confirmation_id"))
                       or angebot_projekt.get(d.get("sales_quote_id")))
            if projekt:
                belege[projekt]["rechnungen"].append(d)

    ergebnis = {}
    for projekt, b in belege.items():
        stufe = vorgangsstand(b, mit_buchhaltung=mit_buchhaltung)
        if stufe:
            ergebnis[projekt] = stufe
    return ergebnis
