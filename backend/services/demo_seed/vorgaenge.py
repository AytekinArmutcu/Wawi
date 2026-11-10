"""
Die Vorgaenge der Demo - **Teil 2 baut hier die rund 25 Vorgaenge**.

Bis dahin steht hier ein einziger, vollstaendiger Beispielvorgang als
Beweis, dass der Motor traegt (``beispiel_bestellt``):

    Angebot (Verkauf) -> an den Kunden versendet -> freigegeben
    -> Bestellung (Entwurf) -> "Bestellt" (Einkauf, legt die AB an)
    -> Bestellung an den Lieferanten versendet

Jeder Schritt ist ein Endpunktaufruf als der zustaendige Demo-Zugang, danach
wird rueckdatiert. Die Schritte meldet der Vorgang nur beim `Zeitplan` an;
`seed_demo` fuehrt alle Schritte aller Vorgaenge nach Datum sortiert aus
(siehe `motor` - so steigen die Belegnummern mit dem Datum).

Muster fuer einen Vorgang::

    def mein_vorgang(m, start):
        v = {}                                   # teilt Ergebnisse zwischen Schritten

        async def angebot():
            v["angebot"] = await m.post("/api/sales-quotes", als="verkauf", json=...)
            await m.datieren("sales_quotes", v["angebot"]["id"], start)

        m.schritt(start, "Angebot …", angebot)
        m.schritt(m.nach(start, werktage=2), "Freigabe …", freigabe)
"""
from __future__ import annotations

from .motor import Motor, SeedFehler


def position(m: Motor, produkt: str, *, lieferant: str, menge: int, vk: float, ek: float,
             spec: dict, template_values: dict, nummer: int = 1, **extra) -> dict:
    """Eine Angebotsposition (`SalesQuoteItemCreate`) fuer ein Demo-Produkt.

    Das Gewicht rechnet der Aufrufer vorher ueber `Motor.gewicht` aus und
    gibt es in ``spec`` mit; Template und Version kommen aus dem Register.
    """
    p = m.stamm.produkt(produkt)
    t = m.stamm.template(produkt)
    l = m.stamm.lieferant(lieferant)
    return {"position_number": nummer, "article_id": p["id"], "article_name": p["name"],
            "quantity": menge, "price_per_1000": vk, "purchase_price_per_1000": ek,
            "supplier_id": l["id"], "supplier_name": l["name"],
            "delivery_time_min": 1, "delivery_time_max": 1,
            "template_id": t["id"], "template_version": t["version"],
            "template_values": template_values, **spec, **extra}


async def freigeben(m: Motor, angebot_id: str, *, als: str = "verkauf") -> dict:
    """Alle Positionen freigeben und das Angebot ueber `approve` freigeben -
    wie `tests/_testdaten.Testdaten.freigeben` (den Status per PUT setzen
    lehnt der Server ab)."""
    angebot = await m.get(f"/api/sales-quotes/{angebot_id}", als=als)
    for item in angebot["items"]:
        item["approved"] = True
    await m.put(f"/api/sales-quotes/{angebot_id}", als=als, json=angebot)
    await m.post(f"/api/sales-quotes/{angebot_id}/approve", als=als)
    return await m.get(f"/api/sales-quotes/{angebot_id}", als=als)


def beispiel_bestellt(m: Motor, start) -> dict:
    """Nordwind Feinkost bestellt 20.000 bedruckte Flachbeutel bei Rheinfolien.

    Liefert das Ergebnis-``dict`` des Vorgangs; gefuellt ist es erst nach
    `Motor.zeitplan_ausfuehren` (Schluessel ``angebot``, ``bestellung``,
    ``ab``).
    """
    v: dict = {}
    kunde = m.stamm.kunde("nordwind")
    kontakt = next(c for c in kunde["contacts"] if c.get("is_primary"))
    spec = {"material": "ldpe", "material_thickness": 50, "material_look": "transparent",
            "print_sides": "one_sided", "color_count": "2", "print_motif": "logo",
            "width": 200, "length": 300}

    t_angebot = start
    t_versand = m.nach(start, werktage=1, stunde=9, minute=15)
    t_freigabe = m.nach(start, werktage=3, stunde=11)
    t_entwurf = m.nach(t_freigabe, stunde=14)
    t_bestellt = m.nach(t_freigabe, werktage=1, stunde=9, minute=30)
    t_po_versand = m.nach(t_bestellt, stunde=9, minute=45)

    async def angebot():
        gewicht = await m.gewicht("flachbeutel", spec)
        item = position(m, "flachbeutel", lieferant="rhein", menge=20000, vk=62.4, ek=41.0,
                        spec={**spec, "weight_per_1000": gewicht},
                        template_values={"buendelung": "100er", "stanzung": ["euroloch"],
                                         "aufreisskerbe": True, "kerbe_position": "oben_rechts",
                                         "verpackungshinweis": "max. 15 kg je Karton"},
                        cliche_costs=95.0, customer_article_number="NW-4711")
        q = await m.post("/api/sales-quotes", als="verkauf", json={
            "customer_id": kunde["id"], "items": [item],
            "notes": "Druck nach Ihrer Vorlage vom Vormonat."})
        await m.datieren("sales_quotes", q["id"], t_angebot)
        v["angebot"] = q

    async def angebot_versenden():
        await m.als_versendet("sales_quote", v["angebot"]["id"], als="verkauf",
                              empfaenger=[kontakt["email"]], ziel=t_versand)

    async def freigabe():
        await freigeben(m, v["angebot"]["id"])
        await m.datieren("sales_quotes", v["angebot"]["id"], t_freigabe,
                         felder=("approved_at", "updated_at"))

    async def bestellung():
        antwort = await m.post(f"/api/sales-quotes/{v['angebot']['id']}/convert-to-purchase-order",
                               als="verkauf")
        v["bestellung_id"] = antwort["order_id"]
        await m.datieren("purchase_orders", v["bestellung_id"], t_entwurf)

    async def bestellt():
        oid = v["bestellung_id"]
        await m.put(f"/api/purchase-orders/{oid}", als="einkauf", json={"status": "ordered"})
        await m.datieren("purchase_orders", oid, t_bestellt, felder=("updated_at",),
                         bestellt_am=t_bestellt)
        abs_ = await m.get("/api/order-confirmations", als="verkauf",
                           params={"purchase_order_id": oid})
        ab = next((a for a in abs_ if a.get("purchase_order_id") == oid), None)
        if ab is None:
            raise SeedFehler("Bestellt hat keine AB angelegt.")
        await m.datieren("order_confirmations", ab["id"], t_bestellt)
        await m.datieren("sales_quotes", v["angebot"]["id"], t_bestellt, felder=("updated_at",))
        v["ab"] = await m.get(f"/api/order-confirmations/{ab['id']}", als="verkauf")

    async def bestellung_versenden():
        lieferant = m.stamm.lieferant("rhein")
        await m.als_versendet("purchase_order", v["bestellung_id"], als="einkauf",
                              empfaenger=[lieferant["email_orders"]], ziel=t_po_versand)
        v["angebot"] = await m.get(f"/api/sales-quotes/{v['angebot']['id']}", als="verkauf")
        v["bestellung"] = await m.get(f"/api/purchase-orders/{v['bestellung_id']}", als="einkauf")

    m.schritt(t_angebot, "Angebot an Nordwind Feinkost (Flachbeutel)", angebot)
    m.schritt(t_versand, "Angebot an Nordwind versendet", angebot_versenden)
    m.schritt(t_freigabe, "Nordwind gibt das Angebot frei", freigabe)
    m.schritt(t_entwurf, "Bestellentwurf bei Rheinfolien", bestellung)
    m.schritt(t_bestellt, "Bestellt bei Rheinfolien (AB entsteht)", bestellt)
    m.schritt(t_po_versand, "Bestellung an Rheinfolien versendet", bestellung_versenden)
    return v


def anlegen(m: Motor) -> dict:
    """Alle Vorgaenge der Demo beim Zeitplan anmelden. Liefert je Vorgang
    sein Ergebnis-``dict`` (gefuellt nach `Motor.zeitplan_ausfuehren`)."""
    return {"beispiel": beispiel_bestellt(m, m.tag(-75))}
