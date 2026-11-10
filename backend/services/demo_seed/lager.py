"""
Lagerware (§5.5a/c): Zugangsbuchungen, Verkauf aus dem Lager (Angebot ->
AB -> ``pick-stock``), Mengenkorrektur, Nachbestellung aufs eigene Lager
(Zulauf) und eine geplante Auslagerung in einer kuenftigen KW.

Am Ende stehen die drei Lagerwaren in den drei Warnstufen: Druckverschluss-
beutel ``ok``, Versandbeutel ``low`` (unter Mindestbestand), Flachbeutel
``empty`` (Bestand ganz fuer die geplante Auslagerung reserviert).
"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from . import bausteine as b
from .motor import Motor, SeedFehler

UEBERSICHT = {
    "lagerzugang": "Eigenes Lager - Zugangsbuchungen Versandbeutel 25.000, Druckverschlussbeutel "
                   "100.000, Flachbeutel 12.000; Inventurkorrektur -500",
    "lagerverkauf": "Pfotenglück - 20.000 Versandbeutel aus dem Lager (AB, pick-stock), abgeholt, "
                    "Rechnung zweimal gemahnt (Vorgang: überfällig; Lagerware danach unter Mindestbestand)",
    "drittland": "Anadolu Gıda (TR) - 30.000 Druckverschlussbeutel aus dem Lager, türkisches Angebot, "
                 "Ausfuhr steuerfrei, teilbezahlt (Vorgang: berechnet)",
    "zulauf": "Eigenes Lager - Nachbestellung 100.000 Druckverschlussbeutel bei Ningbo über die "
              "Schnellanlage, bestellt (Zulauf)",
    "geplant": "Kontor Textilhandel - 12.000 Flachbeutel aus dem Lager, Auslagerung in zwei Wochen "
               "geplant (Lagerware dadurch leer)",
}


async def _los(m: Motor, lagerware: str) -> dict | None:
    """Das juengste Los einer Lagerware beim Lager-Kunden."""
    lw = m.stamm.lagerware(lagerware)
    lager = await m.db.customers.find_one({"is_internal_warehouse": True}, {"_id": 0, "id": 1})
    return await m.db.packing_items.find_one(
        {"customer_id": lager["id"], "article_id": lw["article_id"], "variant_id": lw["variant_id"]},
        {"_id": 0}, sort=[("created_at", -1)])


async def _bewegungen_datieren(m: Motor, lagerware: str, ziel: datetime) -> None:
    """Abgaenge/Korrekturen, die ein Aufruf eben an die Lose geschrieben hat."""
    lw = m.stamm.lagerware(lagerware)
    grenze = datetime.now(timezone.utc) - timedelta(minutes=5)
    async for los in m.db.packing_items.find(
            {"article_id": lw["article_id"], "variant_id": lw["variant_id"],
             "stock_movements.created_at": {"$gte": grenze}}, {"_id": 0, "id": 1}):
        await m.datieren("packing_items", los["id"], ziel,
                         felder=("stock_movements[-1].created_at", "updated_at"))


async def zugang(m: Motor, lagerware: str, menge: int, *, ziel: datetime, notiz: str) -> dict:
    """Zugangsbuchung ohne Bestellung (Lager, §5.5c)."""
    lw = m.stamm.lagerware(lagerware)
    antwort = await m.post(f"/api/stock-articles/{lw['id']}/booking", als="lager",
                           json={"quantity": menge, "note": notiz})
    await m.datieren("packing_items", antwort["packing_item_id"], ziel)
    return antwort


def lagerposition(m: Motor, lagerware: str, menge: int) -> dict:
    """Eine Angebotsposition aus dem Lager: Festpreis des Stammsatzes,
    Spezifikation der Variante (nur lesbar im Angebot, §5.5c)."""
    lw = m.stamm.lagerware(lagerware)
    variante = lw["variante"]
    produkt = m.stamm.produkt(next(k for k, p in m.stamm.alle("produkte").items()
                                   if p["id"] == lw["article_id"]))
    spec = {k: variante.get(k) for k in ("material", "material_thickness", "material_look", "width",
                                         "length", "flap", "weight_per_1000", "template_id",
                                         "template_version", "template_values") if variante.get(k) is not None}
    return {"position_number": 1, "article_id": produkt["id"], "article_name": produkt["name"],
            "variant_id": variante["id"], "variant_number": variante.get("article_number_7"),
            "quantity": menge, "price_per_1000": lw["price_per_1000"], "is_stock_item": True,
            "stock_article_id": lw["id"], **spec}


def lagerverkauf(m: Motor, alle: dict, name: str, kunde: str, lagerware: str, menge: int, start: datetime, *,
                 spediteur: str, packart: str, gewicht: float, sprache_notiz: str | None = None,
                 rechnung_aus_lieferschein: bool = False) -> dict:
    """Angebot mit Lagerware -> Versand -> Freigabe -> AB direkt aus dem
    Angebot (`convert-to-confirmation`, keine Bestellung) -> AB versendet ->
    Auslagern ueber die AB (`pick-stock`) -> kommissioniert -> Fracht ->
    abgeholt (Rechnung entsteht) -> Rechnung versendet.

    ``rechnung_aus_lieferschein``: die Buchhaltung schreibt die Rechnung
    schon vor der Abholung aus dem Lieferschein (mit ``freight_id``, dann
    legt "Abgeholt" keine zweite an, §5.6b). So entsteht eine Rechnung mit
    Datumsfeldern als Datum - die automatische schreibt sie als Text, und
    der Mahnlauf vergleicht ``due_date`` als Datum (siehe Bericht).
    """
    v = alle.setdefault(name, {})
    t = {"angebot": start, "versand": m.nach(start, stunde=b.stunde(start) + 2)}
    t["freigabe"] = m.nach(t["versand"], werktage=1, stunde=10)
    t["ab"] = m.nach(t["freigabe"], stunde=10, minute=30)
    t["ab_versand"] = m.nach(t["freigabe"], stunde=11)
    t["pick"] = m.nach(t["freigabe"], werktage=1, stunde=8)
    t["fertig"] = m.nach(t["pick"], stunde=12)
    t["fracht"] = m.nach(t["pick"], stunde=14)
    t["abgeholt"] = m.nach(t["fracht"], werktage=1, stunde=10)
    t["re_versand"] = m.nach(t["abgeholt"], stunde=15)
    t["rechnung"] = m.nach(t["fracht"], stunde=16)

    async def angebot():
        v["angebot"] = await b.angebot(m, kunde, [lagerposition(m, lagerware, menge)], ziel=start,
                                       notes=sprache_notiz)

    async def versenden():
        await b.versenden(m, "sales_quote", v["angebot"]["id"], als="verkauf",
                          an=[b.kontakt(m, kunde)["email"]], ziel=t["versand"])

    async def freigabe():
        await b.freigabe(m, v["angebot"]["id"], ziel=t["freigabe"])

    async def ab():
        antwort = await m.post(f"/api/sales-quotes/{v['angebot']['id']}/convert-to-confirmation",
                               als="verkauf")
        await m.datieren("order_confirmations", antwort["confirmation_id"], t["ab"])
        await m.datieren("sales_quotes", v["angebot"]["id"], t["ab"], felder=("updated_at",))
        v["ab"] = await m.get(f"/api/order-confirmations/{antwort['confirmation_id']}", als="verkauf")

    async def ab_versenden():
        k = m.stamm.kunde(kunde)
        await b.versenden(m, "order_confirmation", v["ab"]["id"], als="verkauf",
                          an=[k.get("email_order_confirmation") or b.kontakt(m, kunde)["email"]],
                          ziel=t["ab_versand"])

    async def auslagern():
        antwort = await m.post(f"/api/order-confirmations/{v['ab']['id']}/pick-stock", als="verkauf", json={
            "picks": [{"item_id": i["id"], "quantity": menge} for i in v["ab"]["items"]],
            "transport_provider": spediteur})
        if not antwort.get("success"):
            raise SeedFehler(f"{name}: pick-stock {antwort}")
        pi = await m.db.packing_items.find_one({"order_confirmation_id": v["ab"]["id"]}, {"_id": 0})
        v["position"] = pi
        await m.datieren("packing_items", pi["id"], t["pick"])
        await m.datieren("order_confirmations", v["ab"]["id"], t["pick"],
                         felder=("items[].stock_picks[-1].picked_at", "updated_at"))
        await _bewegungen_datieren(m, lagerware, t["pick"])

    async def verpacken():
        await b.verpacken(m, {v["position"]["id"]: menge}, ziel=t["fertig"],
                          packart={"pack_type": packart, "palette_type": "einweg" if packart == "palette" else None})

    async def fracht():
        v["fracht"] = await b.fracht(m, kunde, [v["position"]["id"]], ziel=t["fracht"], spediteur=spediteur,
                                     inhalt=f"{menge:,} Stk {lagerposition(m, lagerware, menge)['article_name']}".replace(",", "."),
                                     gewicht=gewicht, packart=packart)

    async def rechnung_aus_ls():
        r = await b.rechnung_aus(m, "ls", v["fracht"]["delivery_note_id"], ziel=t["rechnung"],
                                 freight_id=v["fracht"]["id"])
        v["rechnung_id"] = r["id"]

    async def abgeholt():
        antwort = await b.warenausgang(m, v["fracht"]["id"], "picked_up", ziel=t["abgeholt"])
        if not rechnung_aus_lieferschein:
            v["rechnung_id"] = antwort["invoice_id"]
        elif antwort.get("invoice_id"):
            raise SeedFehler(f"{name}: Abholung legte eine zweite Rechnung an.")

    async def rechnung_versenden():
        await b.rechnung_versenden(m, v["rechnung_id"], kunde, ziel=t["re_versand"])

    for ziel, text, schritt in (
        (start, f"Angebot {name} (Lagerware)", angebot),
        (t["versand"], f"Angebot {name} versendet", versenden),
        (t["freigabe"], f"Freigabe {name}", freigabe),
        (t["ab"], f"AB {name} aus dem Angebot", ab),
        (t["ab_versand"], f"AB {name} versendet", ab_versenden),
        (t["pick"], f"{name}: aus dem Lager ausgelagert", auslagern),
        (t["fertig"], f"{name} kommissioniert", verpacken),
        (t["fracht"], f"Fracht {name}", fracht),
        *([(t["rechnung"], f"Rechnung {name} aus dem Lieferschein", rechnung_aus_ls)]
          if rechnung_aus_lieferschein else []),
        (t["abgeholt"], f"{name} abgeholt", abgeholt),
        (t["re_versand"], f"Rechnung {name} versendet", rechnung_versenden),
    ):
        m.schritt(ziel, text, schritt)
    return v


def lagerzugang(m: Motor, alle: dict) -> dict:
    v = alle.setdefault("lagerzugang", {})
    zugaenge = (("versand_250x350", 25000, m.tag(-79, stunde=9), "Restposten Marmara, Lieferschein 8817"),
                ("dvb_100x150", 100000, m.tag(-77, stunde=10), "Container Ningbo, LS NB-2026-0412"),
                ("flach_200x300", 12000, m.tag(-60, stunde=11), "Lagerauffüllung Rheinfolien"))
    for lagerware, menge, ziel, notiz in zugaenge:
        async def buchen(lagerware=lagerware, menge=menge, ziel=ziel, notiz=notiz):
            v[lagerware] = await zugang(m, lagerware, menge, ziel=ziel, notiz=notiz)
        m.schritt(ziel, f"Zugangsbuchung {lagerware} ({menge:,} Stk)".replace(",", "."), buchen)

    t_korrektur = m.tag(-30, stunde=16)

    async def korrektur():
        """Inventur: 500 Druckverschlussbeutel fehlen (beschaedigter Karton)."""
        los = await _los(m, "dvb_100x150")
        await m.post("/api/packing-items/lager-correct", als="lager", json={
            "packing_item_id": los["id"], "quantity": los["quantity_production"] - 500,
            "quantity_before": los["quantity_production"],
            "note": "Inventur: ein Karton beschädigt, 500 Stk ausgebucht"})
        await _bewegungen_datieren(m, "dvb_100x150", t_korrektur)

    m.schritt(t_korrektur, "Inventurkorrektur Druckverschlussbeutel (-500)", korrektur)
    return v


def zulauf(m: Motor, alle: dict) -> dict:
    """Nachbestellen aus dem Lagerbestand (§5.5c): Lieferant steht am
    Stammsatz -> Schnellanlage als Entwurf aufs eigene Lager, danach
    "Bestellt" - die Menge steht im Zulauf."""
    v = alle.setdefault("zulauf", {})
    t = m.tag(-20, stunde=10)
    t_bestellt = m.nach(t, werktage=1, stunde=9)

    async def anlegen_():
        lw = m.stamm.lagerware("dvb_100x150")
        lager = await m.db.customers.find_one({"is_internal_warehouse": True}, {"_id": 0, "id": 1})
        item = lagerposition(m, "dvb_100x150", 100000)
        item.update(purchase_price_per_1000=lw["purchase_price_per_1000"],
                    sales_price_per_1000=lw["price_per_1000"])
        woche, jahr = b.kw(m.tag(63))
        antwort = await m.post("/api/purchase-orders/quick-create", als="einkauf", json={
            "customer_id": lager["id"], "supplier_id": m.stamm.lieferant("ningbo")["id"],
            "delivery_week": woche, "delivery_year": jahr, "status_target": "draft", "items": [item]})
        v["bestellung_id"] = antwort["order_id"]
        await m.datieren("purchase_orders", antwort["order_id"], t)

    async def bestellt():
        await b.bestellt(m, v["bestellung_id"], ziel=t_bestellt)
        await b.versenden(m, "purchase_order", v["bestellung_id"], als="einkauf",
                          an=[m.stamm.lieferant("ningbo")["email_orders"]],
                          ziel=m.nach(t_bestellt, stunde=9, minute=30))

    m.schritt(t, "Nachbestellung Druckverschlussbeutel aufs Lager (Entwurf)", anlegen_)
    m.schritt(t_bestellt, "Nachbestellung Lager bestellt (Zulauf)", bestellt)
    return v


def geplant(m: Motor, alle: dict) -> dict:
    """Kontor bekommt 12.000 Flachbeutel aus dem Lager - geplant fuer
    Montag 08:00 in zwei Wochen (`lager-pick` mit ``scheduled_at``). Der
    Bestand ist damit reserviert."""
    v = alle.setdefault("geplant", {})
    t = m.tag(-3, stunde=14)

    async def planen():
        lw = m.stamm.lagerware("flach_200x300")
        heute = (m.jetzt + timedelta(days=14)).date()
        montag = heute - timedelta(days=heute.weekday())
        termin = datetime.combine(montag, time(7, 0), timezone.utc)   # 08:00 deutsche Winterzeit
        antwort = await m.post("/api/packing-items/lager-pick", als="lager", json={
            "article_id": lw["article_id"], "variant_id": lw["variant_id"], "quantity": 12000,
            "customer_id": m.stamm.kunde("kontor")["id"], "transport_provider": "Raben",
            "scheduled_at": termin.isoformat()})
        v["position_id"] = antwort["new_item_id"]
        await m.datieren("packing_items", antwort["new_item_id"], t)
        await _bewegungen_datieren(m, "flach_200x300", t)

    m.schritt(t, "Auslagerung Kontor in zwei Wochen geplant", planen)
    return v


def anlegen(m: Motor, alle: dict) -> None:
    lagerzugang(m, alle)
    lagerverkauf(m, alle, "lagerverkauf", "pfotenglueck", "versand_250x350", 20000, m.tag(-73, stunde=9),
                 spediteur="Raben", packart="palette", gewicht=230.0, rechnung_aus_lieferschein=True)
    lagerverkauf(m, alle, "drittland", "anadolu", "dvb_100x150", 30000, m.tag(-45, stunde=9),
                 spediteur="Hellmann Worldwide", packart="palette", gewicht=140.0,
                 sprache_notiz="Teslim: EXW Lübeck, gümrük işlemleri alıcıya aittir.")
    zulauf(m, alle)
    geplant(m, alle)
