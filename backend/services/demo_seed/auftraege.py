"""
Vorgaenge mit Bestellung: vom Angebot ueber Bestellung, Produktionsplan,
Wareneingang, Pickliste, Kommissionierung, Fracht und Warenausgang bis zur
Rechnung. Zahlungen, Gutschriften und Mahnlaeufe dazu stehen in
`buchhaltung`.
"""
from __future__ import annotations

from . import bausteine as b
from .motor import Motor, SeedFehler

UEBERSICHT = {
    "beispiel": "Nordwind Feinkost - 20.000 Flachbeutel bei Rheinfolien, geliefert mit Boxen, "
                "Muster aus dem Wareneingang, Rechnung automatisch, mit Skonto bezahlt "
                "(Vorgang: bezahlt)",
    "bestellt_tr": "Nordwind Feinkost - Seitenfaltenbeutel bei Marmara (TR), Schmückung, "
                   "Positionsnotiz und RPT, AB versendet, Produktion läuft (Vorgang: bestellt)",
    "bestellt_cn": "Bergkräuter (CH) - Siegelrandbeutel bei Shenzhen (EN), Seefracht, KW verschoben "
                   "(Vorgang: bestellt)",
    "teilbestellungen": "Pfotenglück - Angebot mit zwei Lieferanten, BEST-…-1 bei Marmara bestellt, "
                        "BEST-…-2 bei Ege noch Entwurf (Vorgang: bestellt)",
    "sammelbestellung": "Kontor + Nordwind - Zuschnitte zweier Kunden als Sammelbestellung bei "
                        "Rheinfolien bestellt (Vorgang: bestellt)",
    "unterlieferung": "Alpenhof (AT) - Flachbeutel, 40.000 statt 50.000 geliefert, Muster, "
                      "Nachproduktion angelegt, Lieferung nach Wien bereit, Rechnung aus Lieferschein "
                      "(steuerfrei, Fall K) mit Gutschrift (Vorgang: berechnet)",
    "ueberlieferung": "Van der Linden (NL) - Versandbeutel, 34.000 statt 30.000 geliefert, 4.000 ins "
                      "Lager, 15.000 als Teillieferung abgeholt (Rechnung im Entwurf), Rest in der "
                      "Pickliste (Vorgang: teilgeliefert)",
    "anonym": "Löwen-Apotheke - zwei Druckverschlussbeutel, Muster aus der Pickliste, eine Palette, "
              "anonymer Lieferschein, im Warenausgang bereit (Vorgang: geliefert)",
    "vorkasse": "Grünland Gartenmarkt - Zuschnitte (Selbstabholung), Vorkasse-Rechnung aus der AB "
                "bezahlt, Schlussrechnung über die Mehrmenge (nachgezahlt), Ware in der "
                "Kommissionierung (Vorgang: bezahlt)",
    "storno": "Bäckerei Sonnenkorn - Papierbeutel mit Klischee und Paketfracht, Rechnung storniert, "
              "neue Rechnung aus dem Lieferschein, überfällig (Vorgang: überfällig)",
    "schnellanlage": "Kontor Textilhandel - Schnellanlage aus dem Produktionsplan (bestellt, mit "
                     "Schatten-Angebot und AB), geliefert und kommissioniert, wartet auf die Fracht "
                     "(Vorgang: bestellt)",
}


def kette(m: Motor, v: dict, name: str, kunde: str, positionen, start, *,
          laufzettel: dict | None = None, angebot_felder: dict | None = None,
          bestellen: str | int | None = "alle", auswahl: dict | None = None,
          transport: bool = False) -> dict:
    """Der Anfang jedes Auftrags: Angebot (Verkauf) -> Versand -> Freigabe
    (mit Laufzettel) -> Bestellentwurf -> "Bestellt" (Einkauf, legt die AB
    an) -> Bestellung an den Lieferanten, AB an den Kunden.

    ``positionen``: ``async () -> [Position, ...]``. ``bestellen``:
    ``"alle"``, die Stelle einer Bestellung (``0``) oder ``None`` (nur
    Entwurf). Liefert die Zeitpunkte; ``v`` bekommt ``angebot``,
    ``bestellungen`` (IDs) und ``ab``.
    """
    t = {"angebot": start,
         "transport": m.nach(start, stunde=b.stunde(start), minute=40),
         "versand": m.nach(start, werktage=1, stunde=9, minute=15)}
    t["freigabe"] = m.nach(t["versand"], werktage=2, stunde=11)
    t["laufzettel"] = m.nach(t["freigabe"], stunde=11, minute=30)
    t["entwurf"] = m.nach(t["freigabe"], stunde=14)
    t["bestellt"] = m.nach(t["freigabe"], werktage=1, stunde=9, minute=30)
    t["po_versand"] = m.nach(t["bestellt"], stunde=9, minute=45)
    t["ab_versand"] = m.nach(t["bestellt"], stunde=10, minute=30)
    k = m.stamm.kunde(kunde)

    async def angebot():
        v["angebot"] = await b.angebot(m, kunde, await positionen(), ziel=start,
                                       **(angebot_felder or {}))

    async def transportkalkulation():
        await m.transportkalkulation(v["angebot"]["id"], auswahl=0, ziel=t["transport"])
        await b.summen_nachziehen(m, v["angebot"]["id"], ziel=t["transport"])

    async def versenden():
        await b.versenden(m, "sales_quote", v["angebot"]["id"], als="verkauf",
                          an=[b.kontakt(m, kunde)["email"]], ziel=t["versand"])

    async def freigabe():
        v["angebot"] = await b.freigabe(m, v["angebot"]["id"], ziel=t["freigabe"], auswahl=auswahl)

    async def laufzettel_anlegen():
        v["laufzettel"] = await b.laufzettel(m, v["angebot"]["id"], kunde, ziel=t["laufzettel"],
                                             **laufzettel)

    async def entwurf():
        v["bestellungen"] = await b.bestellentwurf(m, v["angebot"]["id"], ziel=t["entwurf"])

    def zu_bestellen():
        if bestellen == "alle":
            return list(v["bestellungen"])
        return [] if bestellen is None else [v["bestellungen"][bestellen]]

    async def bestellt():
        for oid in zu_bestellen():
            ab = await b.bestellt(m, oid, ziel=t["bestellt"], angebot_id=v["angebot"]["id"])
            if ab is None:
                raise SeedFehler(f"{name}: Bestellt hat keine AB angelegt.")
            v.setdefault("ab", ab)

    async def po_versenden():
        for oid in zu_bestellen():
            po = await b.bestellung(m, oid)
            await b.versenden(m, "purchase_order", oid, als="einkauf",
                              an=[b.lieferant_nach_id(m, po["supplier_id"])["email_orders"]],
                              ziel=t["po_versand"])

    async def ab_versenden():
        await b.versenden(m, "order_confirmation", v["ab"]["id"], als="verkauf",
                          an=[k.get("email_order_confirmation") or b.kontakt(m, kunde)["email"]],
                          ziel=t["ab_versand"])
        v["angebot"] = await m.get(f"/api/sales-quotes/{v['angebot']['id']}", als="verkauf")

    schritte = [(start, f"Angebot {name}", angebot)]
    if transport:
        schritte.append((t["transport"], f"Transportkalkulation {name}", transportkalkulation))
    schritte += [(t["versand"], f"Angebot {name} versendet", versenden),
                 (t["freigabe"], f"Freigabe {name}", freigabe)]
    if laufzettel is not None:
        schritte.append((t["laufzettel"], f"Laufzettel {name}", laufzettel_anlegen))
    schritte.append((t["entwurf"], f"Bestellentwurf {name}", entwurf))
    if bestellen is not None:
        schritte += [(t["bestellt"], f"Bestellt {name} (AB entsteht)", bestellt),
                     (t["po_versand"], f"Bestellung {name} versendet", po_versenden),
                     (t["ab_versand"], f"AB {name} versendet", ab_versenden)]
    for ziel, text, schritt in schritte:
        m.schritt(ziel, text, schritt)
    return t


def ware_kommt(m: Motor, v: dict, name: str, index: int, *, boxen, ist: int, ziel,
               muster: int = 0, bestellung: int = 0) -> None:
    """Lieferung im Produktionsplan (mit Boxen), Wareneingang mit Ist-Menge,
    Muster zurueckbehalten, an die Logistik - alles am Tag ``ziel``. Die
    Picklisten-Position steht danach in ``v["positionen"][index]``."""
    def oid():
        return v["bestellungen"][bestellung]

    async def lieferung():
        await b.lieferung(m, oid(), index, boxen=boxen, ziel=ziel)

    async def eingang():
        await b.eingang(m, oid(), index, ist, ziel=m.nach(ziel, stunde=b.stunde(ziel) + 1))

    async def muster_buchen():
        await b.muster_eingang(m, oid(), index, muster, ziel=m.nach(ziel, stunde=b.stunde(ziel) + 1,
                                                                     minute=20),
                               ort="Musterregal M-0" + str(index + 1),
                               notiz="Belegmuster aus dem Wareneingang")

    async def logistik():
        v.setdefault("positionen", {})[index] = await b.an_logistik(
            m, oid(), index, ziel=m.nach(ziel, stunde=b.stunde(ziel) + 1, minute=40))

    m.schritt(ziel, f"Lieferung {name} Pos. {index + 1}", lieferung)
    m.schritt(m.nach(ziel, stunde=b.stunde(ziel) + 1), f"Wareneingang {name} Pos. {index + 1}", eingang)
    if muster:
        m.schritt(m.nach(ziel, stunde=b.stunde(ziel) + 1, minute=20), f"Muster {name}", muster_buchen)
    m.schritt(m.nach(ziel, stunde=b.stunde(ziel) + 1, minute=40),
              f"{name} Pos. {index + 1} an die Logistik", logistik)


def beispiel_bestellt(m: Motor, alle: dict) -> dict:
    """Nordwind Feinkost bestellt 20.000 bedruckte Flachbeutel bei Rheinfolien.

    Der aelteste Vorgang der Demo (Teil 1 hat ihn als Beispiel gebaut): Angebot,
    Versand, Freigabe mit Laufzettel, Bestellung, AB an den Kunden, Lieferung
    mit Boxen (19 x 1.000 + 2 x 650), Wareneingang mit 300 Mustern,
    Pickliste, Kommissionierung, Fracht mit Lieferschein, Abholung mit
    automatischer Rechnung, Versand der Rechnung. Gezahlt wird in
    `buchhaltung` (Skonto), dort auch Provision und Gutschrift.

    Ergebnis: ``angebot``, ``bestellung``, ``bestellung_id``, ``ab``,
    ``fracht``, ``rechnung_id``.
    """
    v: dict = alle.setdefault("beispiel", {})
    kunde = "nordwind"
    kontakt = b.kontakt(m, kunde)
    spec = {"material": "ldpe", "material_thickness": 50, "material_look": "transparent",
            "print_sides": "one_sided", "color_count": "2", "print_motif": "logo",
            "width": 200, "length": 300}

    start = m.tag(-84)
    t_versand = m.nach(start, werktage=1, stunde=9, minute=15)
    t_freigabe = m.nach(start, werktage=3, stunde=11)
    t_laufzettel = m.nach(t_freigabe, stunde=11, minute=30)
    t_entwurf = m.nach(t_freigabe, stunde=14)
    t_bestellt = m.nach(t_freigabe, werktage=1, stunde=9, minute=30)
    t_po_versand = m.nach(t_bestellt, stunde=9, minute=45)
    t_ab_versand = m.nach(t_bestellt, stunde=10, minute=30)
    # Versand ab Rheinfolien am Montag der Liefer-KW, am Dienstag bei uns.
    t_lieferung = m.tag(-49, stunde=7, minute=40)
    t_eingang = m.nach(t_lieferung, stunde=8, minute=30)
    t_muster = m.nach(t_lieferung, stunde=8, minute=45)
    t_logistik = m.nach(t_lieferung, stunde=9, minute=15)
    t_kommission = m.nach(t_logistik, werktage=1, stunde=7, minute=30)
    t_verpackt = m.nach(t_kommission, stunde=13)
    t_fracht = m.nach(t_kommission, stunde=14)
    t_abgeholt = m.nach(t_fracht, werktage=1, stunde=10)
    t_rechnung_versand = m.nach(t_abgeholt, stunde=15)

    async def angebot():
        item = await b.position(m, "flachbeutel", lieferant="rhein", menge=20000, vk=62.4, ek=41.0,
                                spec=spec, werte={"buendelung": "100er", "stanzung": ["euroloch"],
                                                  "aufreisskerbe": True, "kerbe_position": "oben_rechts",
                                                  "verpackungshinweis": "max. 15 kg je Karton"},
                                cliche_costs=95.0, customer_article_number="NW-4711")
        v["angebot"] = await b.angebot(m, kunde, [item], ziel=start,
                                       notes="Druck nach Ihrer Vorlage vom Vormonat.")

    async def angebot_versenden():
        await b.versenden(m, "sales_quote", v["angebot"]["id"], als="verkauf",
                          an=[kontakt["email"]], ziel=t_versand)

    async def freigabe():
        await b.freigabe(m, v["angebot"]["id"], ziel=t_freigabe)

    async def laufzettel():
        woche, _ = b.kw(m.tag(-50))
        v["laufzettel"] = await b.laufzettel(
            m, v["angebot"]["id"], kunde, ziel=t_laufzettel,
            customer_reference="NW-Bestellung 2026-118", calendar_week_request=woche,
            print_approval="Freigabe per Mail am Vortag", delivery_terms="Europalette",
            labels="Etikett mit Artikelnummer NW-4711")

    async def bestellung():
        (v["bestellung_id"],) = await b.bestellentwurf(m, v["angebot"]["id"], ziel=t_entwurf)

    async def bestellt():
        ab = await b.bestellt(m, v["bestellung_id"], ziel=t_bestellt, angebot_id=v["angebot"]["id"])
        if ab is None:
            raise SeedFehler("Bestellt hat keine AB angelegt.")
        v["ab"] = await m.get(f"/api/order-confirmations/{ab['id']}", als="verkauf")

    async def bestellung_versenden():
        await b.versenden(m, "purchase_order", v["bestellung_id"], als="einkauf",
                          an=[m.stamm.lieferant("rhein")["email_orders"]], ziel=t_po_versand)
        v["angebot"] = await m.get(f"/api/sales-quotes/{v['angebot']['id']}", als="verkauf")

    async def ab_versenden():
        await b.versenden(m, "order_confirmation", v["ab"]["id"], als="verkauf",
                          an=[m.stamm.kunde(kunde)["email_order_confirmation"]], ziel=t_ab_versand)

    async def lieferung():
        await b.lieferung(m, v["bestellung_id"], 0, boxen=[(19, 1000), (2, 650)], ziel=t_lieferung,
                          notiz="Anlieferung Spedition Rheinfolien")

    async def eingang():
        await b.eingang(m, v["bestellung_id"], 0, 20300, ziel=t_eingang)

    async def muster():
        await b.muster_eingang(m, v["bestellung_id"], 0, 300, ziel=t_muster, ort="Regal M-03",
                               notiz="Belegmuster für Vertrieb und Messe")

    async def logistik():
        v["position"] = await b.an_logistik(m, v["bestellung_id"], 0, ziel=t_logistik)

    async def kommissionieren():
        await b.kommissionieren(m, [v["position"]["id"]], ziel=t_kommission)

    async def verpacken():
        await b.verpacken(m, {v["position"]["id"]: 20000}, ziel=t_verpackt,
                          packart={"pack_type": "palette", "palette_type": "euro",
                                   "palette_height": 1.6})

    async def fracht():
        v["fracht"] = await b.fracht(m, kunde, [v["position"]["id"]], ziel=t_fracht,
                                     spediteur="Raben Trans European", inhalt="1 Europalette Flachbeutel",
                                     gewicht=round(20 * (v["angebot"]["items"][0].get("weight_per_1000") or 6) + 25, 1))

    async def abgeholt():
        antwort = await b.warenausgang(m, v["fracht"]["id"], "picked_up", ziel=t_abgeholt)
        v["rechnung_id"] = antwort["invoice_id"]

    async def rechnung_versenden():
        await b.rechnung_versenden(m, v["rechnung_id"], kunde, ziel=t_rechnung_versand)
        v["bestellung"] = await b.bestellung(m, v["bestellung_id"])

    for ziel, name, schritt in (
        (start, "Angebot an Nordwind Feinkost (Flachbeutel)", angebot),
        (t_versand, "Angebot an Nordwind versendet", angebot_versenden),
        (t_freigabe, "Nordwind gibt das Angebot frei", freigabe),
        (t_laufzettel, "Laufzettel Nordwind", laufzettel),
        (t_entwurf, "Bestellentwurf bei Rheinfolien", bestellung),
        (t_bestellt, "Bestellt bei Rheinfolien (AB entsteht)", bestellt),
        (t_po_versand, "Bestellung an Rheinfolien versendet", bestellung_versenden),
        (t_ab_versand, "AB an Nordwind versendet", ab_versenden),
        (t_lieferung, "Lieferung Rheinfolien mit Boxen", lieferung),
        (t_eingang, "Wareneingang Nordwind-Flachbeutel", eingang),
        (t_muster, "300 Muster aus dem Wareneingang", muster),
        (t_logistik, "Flachbeutel an die Logistik", logistik),
        (t_kommission, "Kommissionierung Nordwind", kommissionieren),
        (t_verpackt, "Nordwind kommissioniert", verpacken),
        (t_fracht, "Fracht Nordwind angemeldet (Lieferschein)", fracht),
        (t_abgeholt, "Nordwind abgeholt (Rechnung entsteht)", abgeholt),
        (t_rechnung_versand, "Rechnung an Nordwind versendet", rechnung_versenden),
    ):
        m.schritt(ziel, name, schritt)
    return v


def bestellt_tr(m: Motor, alle: dict) -> dict:
    """Nordwind: Seitenfaltenbeutel bei Marmara (Bestell-PDF tuerkisch).
    Die Position traegt eine Schmueckung, eine Notiz fuer den Lieferanten
    und die RPT-Angabe der Vorjahresbestellung."""
    v = alle.setdefault("bestellt_tr", {})
    kunde = "nordwind"
    spec = {"material": "ldpe", "material_thickness": 70, "material_look": "weiss_opak",
            "print_sides": "two_sided", "color_count": "3", "print_motif": "vollflaechig",
            "width": 250, "length": 450, "side_pocket": 80}
    marmara = m.stamm.lieferant("marmara")

    async def positionen():
        return [await b.position(
            m, "seitenfaltenbeutel", lieferant="marmara", menge=30000, vk=118.0, ek=79.0, spec=spec,
            werte={"buendelung": "100er", "stanzung": ["griffloch"], "aufreisskerbe": False,
                   "verpackungshinweis": "Kartons max. 12 kg"},
            cliche_costs=95.0, lieferzeit=(1, 1), customer_article_number="NW-5520",
            notes="Seitenfalte exakt 80 mm, Druckfreigabe liegt vor (Proof vom 12.10.).",
            rpt_infos=[{"order_number": "BEST-2025-00412", "date": "2025-11-20T00:00:00Z",
                        "quantity": 30000, "price_per_1000": 76.5, "supplier_id": marmara["id"],
                        "supplier_name": marmara["name"]}])]

    t_schmuecken = m.tag(-27, stunde=10)

    async def schmuecken():
        """Schmuecken auf der Detailseite (`DecorateArticleModal`): die
        Schmueckung entsteht beim Kunden, die Position bekommt ihre Texte
        per ``PUT`` - die Neuanlage kennt das Feld nicht."""
        schmueckung = await m.post("/api/decorated-articles", als="verkauf", json={
            "customer_id": m.stamm.kunde(kunde)["id"], "customer_name": b.kundenname(m, kunde),
            "article_id": m.stamm.produkt("seitenfaltenbeutel")["id"],
            "article_name": "Seitenfaltenbeutel", "decoration_name": "Nordwind Feinkostbeutel",
            "version": "angebot",
            "decorations": {"print_sides": "Rückseite mit Zutatenfeld",
                            "material": "lebensmittelecht nach EU 10/2011"}})
        await m.datieren("decorated_articles", schmueckung["id"], t_schmuecken,
                         felder=("created_at", "updated_at"))
        q = await m.get(f"/api/sales-quotes/{v['angebot']['id']}", als="verkauf")
        q["items"][0].update(decorated_article_id=schmueckung["id"],
                             decorated_number=schmueckung["decorated_number"],
                             decoration_name=schmueckung["decoration_name"],
                             decorations=schmueckung["decorations"])
        await m.put(f"/api/sales-quotes/{q['id']}", als="verkauf", json={"items": q["items"]})
        await m.datieren("sales_quotes", q["id"], t_schmuecken, felder=("updated_at",))

    m.schritt(t_schmuecken, "Schmückung Nordwind Seitenfaltenbeutel", schmuecken)
    woche, _ = b.kw(m.tag(35))
    kette(m, v, "Nordwind Seitenfaltenbeutel", kunde, positionen, m.tag(-27, stunde=9, minute=30),
          laufzettel={"customer_reference": "NW-Bestellung 2026-161", "calendar_week_request": woche,
                      "delivery_terms": "Europalette", "labels": "Etikett NW-5520"})
    return v


def bestellt_cn(m: Motor, alle: dict) -> dict:
    """Bergkräuter: 100.000 Siegelrandbeutel bei Shenzhen (Bestell-PDF
    englisch), Seefracht. Der Lieferant meldet Containerverzug - der Einkauf
    verschiebt die KW im Produktionsplan um zwei Wochen."""
    v = alle.setdefault("bestellt_cn", {})
    spec = {"material": "pet", "material_thickness": 12, "material_look": "matt",
            "print_sides": "two_sided", "color_count": "4", "print_motif": "vollflaechig",
            "width": 110, "length": 170}

    async def positionen():
        return [await b.position(m, "siegelrandbeutel", lieferant="shenzhen", menge=100000, vk=92.0,
                                 ek=54.0, spec=spec, cliche_costs=120.0, lieferzeit=(1, 1),
                                 werte={"buendelung": "500er", "aufreisskerbe": True,
                                        "kerbe_position": "beidseitig"})]

    kette(m, v, "Bergkräuter Siegelrandbeutel", "bergkraeuter", positionen, m.tag(-48, stunde=10),
          laufzettel={"customer_reference": "PO 4500-2231", "delivery_terms": "Europalette"})
    t_shift = m.tag(-10, stunde=11)

    async def verschieben():
        po = await b.bestellung(m, v["bestellungen"][0])
        woche, jahr = po["delivery_week"], po["delivery_year"]
        from datetime import date, timedelta
        neu = date.fromisocalendar(jahr, woche, 1) + timedelta(weeks=2)
        jahr, woche, _ = neu.isocalendar()
        await m.put(f"/api/production-plan/{po['id']}", als="einkauf", json={
            "delivery_week": woche, "delivery_year": jahr,
            "notes": "Containerverzug Shenzhen, Abfahrt zwei Wochen später (Mail Jason Liu)."})
        await m.datieren("purchase_orders", po["id"], t_shift, felder=("updated_at",))

    m.schritt(t_shift, "KW-Verschiebung Bergkräuter (Containerverzug)", verschieben)
    return v


def teilbestellungen(m: Motor, alle: dict) -> dict:
    """Pfotenglück: ein Angebot, zwei Lieferanten -> zwei Teilbestellungen;
    die bei Marmara ist bestellt, die bei Ege wartet als Entwurf auf das
    Muster."""
    v = alle.setdefault("teilbestellungen", {})

    async def positionen():
        return [
            await b.position(m, "versandbeutel", lieferant="marmara", menge=40000, vk=86.0, ek=52.0,
                             spec={"material": "ldpe", "material_thickness": 60,
                                   "material_look": "weiss_opak", "print_sides": "one_sided",
                                   "color_count": "1", "print_motif": "logo",
                                   "width": 250, "length": 350, "flap": 50},
                             werte={"verschluss": "klebe_permanent", "beschriftungsfeld": False,
                                    "buendelung": "lose"}, cliche_costs=90.0, lieferzeit=(1, 1)),
            await b.position(m, "druckverschlussbeutel", lieferant="ege", nummer=2, menge=60000, vk=33.0,
                             ek=19.5, spec={"material": "ldpe", "material_thickness": 60,
                                            "material_look": "transparent", "width": 150, "length": 200},
                             werte={"verschluss": "druckverschluss", "beschriftungsfeld": True,
                                    "buendelung": "100er"}, lieferzeit=(1, 1)),
        ]

    t = kette(m, v, "Pfotenglück Versand- und Druckverschlussbeutel", "pfotenglueck", positionen,
              m.tag(-36, stunde=10), bestellen=None)

    async def bestellt():
        """Nur die Bestellung bei Marmara geht raus."""
        for oid in v["bestellungen"]:
            po = await b.bestellung(m, oid)
            if po["supplier_id"] == m.stamm.lieferant("marmara")["id"]:
                v["ab"] = await b.bestellt(m, oid, ziel=t["bestellt"], angebot_id=v["angebot"]["id"])
                await b.versenden(m, "purchase_order", oid, als="einkauf",
                                  an=[m.stamm.lieferant("marmara")["email_orders"]], ziel=t["po_versand"])

    m.schritt(t["bestellt"], "Bestellt Pfotenglück bei Marmara (Ege bleibt Entwurf)", bestellt)
    return v


def sammelbestellung(m: Motor, alle: dict) -> dict:
    """Zuschnitte fuer Kontor und Nordwind gehen als eine Sammelbestellung
    an Rheinfolien (§5.1c, gemeinsamer Nenner ist der Lieferant)."""
    v = alle.setdefault("sammelbestellung", {})
    kontor, nordwind = v.setdefault("kontor", {}), v.setdefault("nordwind", {})

    def zuschnitt(breite, laenge, staerke, menge, vk, ek):
        async def positionen():
            return [await b.position(m, "zuschnitt", lieferant="rhein", menge=menge, vk=vk, ek=ek,
                                     spec={"material": "ldpe", "material_thickness": staerke,
                                           "material_look": "transparent", "width": breite,
                                           "length": laenge},
                                     werte={"schnitt": "perforiert", "blatt_je_paket": 500},
                                     lieferzeit=(1, 1))]
        return positionen

    t = kette(m, kontor, "Kontor Zuschnitte", "kontor", zuschnitt(600, 800, 25, 30000, 41.0, 27.0),
              m.tag(-47, stunde=9), bestellen=None)
    kette(m, nordwind, "Nordwind Zuschnitte", "nordwind", zuschnitt(400, 600, 30, 50000, 29.0, 18.5),
          m.tag(-47, stunde=11), bestellen=None)
    t_kombi = m.nach(t["entwurf"], werktage=1, stunde=8, minute=30)
    t_bestellt = m.nach(t_kombi, stunde=9)

    async def kombinieren():
        neu = await m.post("/api/purchase-orders/combine", als="einkauf", json={
            "order_ids": [kontor["bestellungen"][0], nordwind["bestellungen"][0]]})
        await m.datieren("purchase_orders", neu["id"], t_kombi)
        for quelle in (kontor, nordwind):
            await m.datieren("purchase_orders", quelle["bestellungen"][0], t_kombi, felder=("updated_at",))
        v["bestellung_id"] = neu["id"]

    async def bestellt():
        """"Bestellt" setzt auch die Angebote dahinter auf bestellt
        (`vorgang.angebote_der_bestellung`). Die Sammelbestellung traegt
        keine Termine (der Endpunkt uebernimmt keine) - der Einkauf traegt
        das Versanddatum von Hand ein: Montag in vier Wochen."""
        from datetime import date

        from utils.liefertermine import als_speicherdatum, liefertermin

        v["ab"] = await b.bestellt(m, v["bestellung_id"], ziel=t_bestellt)
        for quelle in (kontor, nordwind):
            await m.datieren("sales_quotes", quelle["angebot"]["id"], t_bestellt, felder=("updated_at",))
        woche, jahr = b.kw(m.nach(t_bestellt, tage=28))
        versand = date.fromisocalendar(jahr, woche, 1)
        await m.put(f"/api/purchase-orders/{v['bestellung_id']}", als="einkauf", json={
            "shipping_date": als_speicherdatum(versand).isoformat(),
            "delivery_date": als_speicherdatum(liefertermin(versand)).isoformat()})
        await m.datieren("purchase_orders", v["bestellung_id"], t_bestellt, felder=("updated_at",))
        await b.versenden(m, "purchase_order", v["bestellung_id"], als="einkauf",
                          an=[m.stamm.lieferant("rhein")["email_orders"]],
                          ziel=m.nach(t_bestellt, stunde=9, minute=20))

    m.schritt(t_kombi, "Sammelbestellung Rheinfolien (Kontor + Nordwind)", kombinieren)
    m.schritt(t_bestellt, "Sammelbestellung bestellt", bestellt)
    return v


def unterlieferung(m: Motor, alle: dict) -> dict:
    """Alpenhof (AT): 50.000 Flachbeutel bestellt, 40.000 geliefert - die
    Abweichung steht im Wareneingang, die Nachproduktion ueber 10.000 ist
    angelegt. Die Teilmenge geht nach Wien (Lieferadresse), die Rechnung
    entsteht aus dem Lieferschein (innergemeinschaftlich, Fall K)."""
    v = alle.setdefault("unterlieferung", {})
    kunde = "alpenhof"
    spec = {"material": "ldpe", "material_thickness": 40, "material_look": "transparent",
            "print_sides": "one_sided", "color_count": "1", "print_motif": "logo",
            "width": 180, "length": 280}

    async def positionen():
        return [await b.position(m, "flachbeutel", lieferant="rhein", menge=50000, vk=31.0, ek=19.0,
                                 spec=spec, cliche_costs=95.0, lieferzeit=(1, 1),
                                 werte={"buendelung": "500er", "aufreisskerbe": True,
                                        "kerbe_position": "oben_links"},
                                 customer_article_number="AH-BIO-280")]

    kette(m, v, "Alpenhof Flachbeutel", kunde, positionen, m.tag(-62, stunde=10),
          laufzettel={"customer_reference": "Bestellung 2026/0815", "delivery_terms": "Europalette"})
    t_we = m.tag(-27, stunde=7)
    ware_kommt(m, v, "Alpenhof", 0, boxen=[(40, 1000)], ist=40000, ziel=t_we, muster=200)
    t_nach = m.nach(t_we, stunde=9, minute=15)
    t_kom = m.tag(-10, stunde=7, minute=30)
    t_fertig = m.nach(t_kom, stunde=12)
    t_fracht = m.nach(t_kom, stunde=14)
    t_bereit = m.nach(t_fracht, werktage=1, stunde=9)
    t_rechnung = m.nach(t_bereit, stunde=11)
    t_re_versand = m.nach(t_bereit, stunde=11, minute=30)

    async def nachproduktion():
        woche, jahr = b.kw(m.tag(14))
        antwort = await m.post("/api/warehouse/incoming/reorder", als="lager", json={
            "order_id": v["bestellungen"][0], "item_index": 0, "reorder_quantity": 10000,
            "target_week": woche, "target_year": jahr})
        v["nachproduktion_id"] = antwort["order"]["id"]
        await m.datieren("purchase_orders", v["nachproduktion_id"], t_nach)

    async def kommissionieren():
        await b.kommissionieren(m, [v["positionen"][0]["id"]], ziel=t_kom)

    async def verpacken():
        await b.verpacken(m, {v["positionen"][0]["id"]: 39800}, ziel=t_fertig,
                          packart={"pack_type": "palette", "palette_type": "euro"})

    async def fracht():
        v["fracht"] = await b.fracht(m, kunde, [v["positionen"][0]["id"]], ziel=t_fracht,
                                     spediteur="Hellmann Worldwide", inhalt="2 Europaletten Flachbeutel",
                                     gewicht=520.0)

    async def bereit():
        await b.warenausgang(m, v["fracht"]["id"], "ready", ziel=t_bereit)

    async def rechnung():
        v["rechnung"] = await b.rechnung_aus(m, "ls", v["fracht"]["delivery_note_id"], ziel=t_rechnung)

    async def rechnung_versenden():
        await b.rechnung_versenden(m, v["rechnung"]["id"], kunde, ziel=t_re_versand)

    for ziel, name, schritt in (
        (t_nach, "Nachproduktion 10.000 Alpenhof angelegt", nachproduktion),
        (t_kom, "Kommissionierung Alpenhof", kommissionieren),
        (t_fertig, "Alpenhof kommissioniert", verpacken),
        (t_fracht, "Fracht Alpenhof nach Wien", fracht),
        (t_bereit, "Alpenhof bereit zur Abholung", bereit),
        (t_rechnung, "Rechnung Alpenhof aus Lieferschein", rechnung),
        (t_re_versand, "Rechnung an Alpenhof versendet", rechnung_versenden),
    ):
        m.schritt(ziel, name, schritt)
    return v


def ueberlieferung(m: Motor, alle: dict) -> dict:
    """Van der Linden: 34.000 statt 30.000 Versandbeutel. Die Mehrmenge geht
    ins Lager (Herkunftskunde bleibt stehen), 15.000 gehen als Teillieferung
    raus, der Rest wartet in der Pickliste. Die automatische Rechnung ueber
    die Teillieferung steht noch im Entwurf."""
    v = alle.setdefault("ueberlieferung", {})
    kunde = "vanderlinden"

    async def positionen():
        return [await b.position(m, "versandbeutel", lieferant="marmara", menge=30000, vk=87.0, ek=56.0,
                                 spec={"material": "ldpe", "material_thickness": 60,
                                       "material_look": "weiss_opak", "print_sides": "one_sided",
                                       "color_count": "1", "print_motif": "schriftzug",
                                       "width": 320, "length": 430, "flap": 50},
                                 werte={"verschluss": "klebe_permanent", "beschriftungsfeld": False,
                                        "buendelung": "lose"}, cliche_costs=90.0, lieferzeit=(1, 1))]

    kette(m, v, "Van der Linden Versandbeutel", kunde, positionen, m.tag(-70, stunde=9, minute=30),
          laufzettel={"customer_reference": "PO VDL-77812", "delivery_terms": "Europalette",
                      "labels": "neutral, ohne Firmenangabe"})
    t_we = m.tag(-18, stunde=7)
    ware_kommt(m, v, "Van der Linden", 0, boxen=[(34, 1000)], ist=34000, ziel=t_we)
    t_lager = m.nach(t_we, werktage=1, stunde=8)
    t_teil = m.nach(t_lager, stunde=8, minute=20)
    t_fertig = m.nach(t_teil, stunde=13)
    t_fracht = m.nach(t_teil, stunde=15)
    t_ab = m.nach(t_fracht, werktage=1, stunde=10)

    async def ins_lager():
        antwort = await m.post("/api/packing-items/split-off", als="lager", json={
            "packing_item_id": v["positionen"][0]["id"], "quantity": 4000, "target": "lager",
            "note": "Überlieferung, Kunde nimmt nur 30.000 ab"})
        v["lager_id"] = antwort["new_item_id"]
        await m.datieren("packing_items", v["lager_id"], t_lager)
        await m.datieren("packing_items", v["positionen"][0]["id"], t_lager, felder=("updated_at",))

    async def teillieferung():
        antwort = await m.post("/api/packing-items/split-off", als="lager", json={
            "packing_item_id": v["positionen"][0]["id"], "quantity": 15000, "target": "teilbestellung",
            "note": "Erste Teillieferung, Rest auf Abruf"})
        v["teil_id"] = antwort["new_item_id"]
        await m.datieren("packing_items", v["teil_id"], t_teil)
        await m.datieren("packing_items", v["positionen"][0]["id"], t_teil, felder=("updated_at",))

    async def verpacken():
        await b.verpacken(m, {v["teil_id"]: 15000}, ziel=t_fertig, packart={"pack_type": "palette",
                                                                            "palette_type": "einweg"})

    async def fracht():
        v["fracht"] = await b.fracht(m, kunde, [v["teil_id"]], ziel=t_fracht, spediteur="Raben Trans European",
                                     inhalt="1 Einwegpalette Versandbeutel", gewicht=260.0)

    async def abgeholt():
        antwort = await b.warenausgang(m, v["fracht"]["id"], "picked_up", ziel=t_ab)
        v["rechnung_id"] = antwort["invoice_id"]

    for ziel, name, schritt in (
        (t_lager, "Van der Linden: 4.000 Überlieferung ins Lager", ins_lager),
        (t_teil, "Van der Linden: 15.000 als Teillieferung", teillieferung),
        (t_fertig, "Teillieferung Van der Linden kommissioniert", verpacken),
        (t_fracht, "Fracht Van der Linden", fracht),
        (t_ab, "Van der Linden abgeholt (Rechnung entsteht als Entwurf)", abgeholt),
    ):
        m.schritt(ziel, name, schritt)
    return v


def anonym(m: Motor, alle: dict) -> dict:
    """Löwen-Apotheke (Versandapotheke, neutrale Etiketten): zwei
    Druckverschlussbeutel, Muster aus der Pickliste (in der Kommissionierung
    bestaetigt), beide Positionen auf einer Palette, anonymer Lieferschein,
    im Warenausgang bereit zur Abholung."""
    v = alle.setdefault("anonym", {})
    kunde = "loewenapotheke"

    def dvb(breite, laenge, menge, vk, ek, nummer):
        return b.position(m, "druckverschlussbeutel", lieferant="ege", nummer=nummer, menge=menge, vk=vk,
                          ek=ek, spec={"material": "ldpe", "material_thickness": 50,
                                       "material_look": "transparent", "width": breite, "length": laenge},
                          werte={"verschluss": "druckverschluss", "beschriftungsfeld": True,
                                 "buendelung": "100er"}, lieferzeit=(1, 1))

    async def positionen():
        return [await dvb(100, 150, 60000, 19.8, 11.6, 1), await dvb(150, 220, 40000, 34.5, 20.9, 2)]

    kette(m, v, "Löwen-Apotheke Druckverschlussbeutel", kunde, positionen, m.tag(-64, stunde=10),
          laufzettel={"customer_reference": "Rahmenvertrag 2026", "delivery_terms": "Europalette",
                      "neutral_labels": True})
    t_we = m.tag(-6, stunde=7)
    ware_kommt(m, v, "Löwen-Apotheke", 0, boxen=[(60, 1000)], ist=60000, ziel=t_we)
    ware_kommt(m, v, "Löwen-Apotheke", 1, boxen=[(39, 1000), (2, 500)], ist=40000,
               ziel=m.nach(t_we, stunde=8))
    t_muster = m.nach(t_we, werktage=1, stunde=8)
    t_kom = m.nach(t_muster, stunde=9)
    t_bestaetigt = m.nach(t_kom, stunde=10)
    t_palette = m.nach(t_kom, stunde=11)
    t_fertig = m.nach(t_kom, stunde=13)
    t_fracht = m.nach(t_kom, stunde=15)
    t_bereit = m.nach(t_fracht, werktage=1, stunde=9)

    async def muster():
        await m.post("/api/samples/from-packing-item", als="lager", json={
            "packing_item_id": v["positionen"][0]["id"], "quantity": 150, "location": "Musterregal M-07",
            "note": "Muster für die Apothekenmesse"})
        await m.datieren("packing_items", v["positionen"][0]["id"], t_muster, felder=("updated_at",))

    async def kommissionieren():
        await b.kommissionieren(m, [v["positionen"][0]["id"], v["positionen"][1]["id"]], ziel=t_kom)

    async def bestaetigen():
        antwort = await m.post(f"/api/samples/packing-request/{v['positionen'][0]['id']}/confirm",
                               als="lager")
        if antwort.get("sample_id"):
            await b._muster_datieren(m, antwort["sample_id"], t_bestaetigt)
        await m.datieren("packing_items", v["positionen"][0]["id"], t_bestaetigt, felder=("updated_at",))

    async def palette():
        await m.post("/api/warehouse/packing/group-pallet", als="lager", json={
            "item_ids": [v["positionen"][0]["id"], v["positionen"][1]["id"]]})

    async def verpacken():
        await b.verpacken(m, {v["positionen"][0]["id"]: 59850, v["positionen"][1]["id"]: 40000},
                          ziel=t_fertig, packart={"pack_type": "palette", "palette_type": "euro"})

    async def fracht():
        v["fracht"] = await b.fracht(
            m, kunde, [v["positionen"][0]["id"], v["positionen"][1]["id"]], ziel=t_fracht,
            spediteur="DB Schenker", inhalt="1 Europalette Druckverschlussbeutel", gewicht=310.0,
            anonym={"anonymous_sender_name": "Löwen-Apotheke Versand", "anonymous_sender_address": "Postfach 10 04 11",
                    "anonymous_sender_zip": "04004", "anonymous_sender_city": "Leipzig",
                    "anonymous_sender_country": "Deutschland"})

    async def bereit():
        await b.warenausgang(m, v["fracht"]["id"], "ready", ziel=t_bereit)

    for ziel, name, schritt in (
        (t_muster, "Musterentnahme Löwen beauftragt (Pickliste)", muster),
        (t_kom, "Kommissionierung Löwen-Apotheke", kommissionieren),
        (t_bestaetigt, "Muster Löwen in der Kommissionierung entnommen", bestaetigen),
        (t_palette, "Löwen: beide Positionen auf eine Palette", palette),
        (t_fertig, "Löwen kommissioniert", verpacken),
        (t_fracht, "Fracht Löwen (anonymer Lieferschein)", fracht),
        (t_bereit, "Löwen bereit zur Abholung", bereit),
    ):
        m.schritt(ziel, name, schritt)
    return v


def vorkasse(m: Motor, alle: dict) -> dict:
    """Grünland (Vorkasse): Abdeckfolie als Zuschnitte, Selbstabholung (ohne
    Fracht - die Schlussrechnung rechnet nur Positionen). Rechnung aus der AB, Vorkasse vermerkt; nach dem Wareneingang
    (Mehrmenge 5.150 statt 5.000) die Schlussrechnung ueber die Differenz.
    Die Ware steht in der Kommissionierung."""
    v = alle.setdefault("vorkasse", {})
    kunde = "gruenland"

    async def positionen():
        return [await b.position(m, "zuschnitt", lieferant="rhein", menge=5000, vk=148.0, ek=96.0,
                                 spec={"material": "ldpe", "material_thickness": 100,
                                       "material_look": "transparent", "width": 600, "length": 800},
                                 werte={"schnitt": "gerade", "blatt_je_paket": 100,
                                        "verpackungshinweis": "auf Palette, lagenweise mit Zwischenkarton"},
                                 lieferzeit=(1, 1))]

    t = kette(m, v, "Grünland Abdeckfolie", kunde, positionen, m.tag(-50, stunde=9),
              laufzettel={"customer_reference": "Frühjahrssortiment", "delivery_terms": "Europalette",
                          "payment_terms": "prepayment"})
    t_rechnung = m.nach(t["ab_versand"], stunde=11)
    t_re_versand = m.nach(t["ab_versand"], stunde=11, minute=30)
    t_vorkasse = m.nach(t_rechnung, werktage=2, stunde=10)
    t_we = m.tag(-14, stunde=7)
    ware_kommt(m, v, "Grünland", 0, boxen=[(51, 100), (1, 50)], ist=5150, ziel=t_we)
    t_schluss = m.nach(t_we, werktage=1, stunde=10)
    t_schluss_versand = m.nach(t_schluss, stunde=10, minute=30)
    t_kom = m.tag(-2, stunde=8)
    t_teil = m.nach(t_kom, stunde=11)

    async def rechnung():
        v["rechnung"] = await b.rechnung_aus(m, "ab", v["ab"]["id"], ziel=t_rechnung)

    async def rechnung_versenden():
        await b.rechnung_versenden(m, v["rechnung"]["id"], kunde, ziel=t_re_versand)

    async def vorkasse_vermerken():
        info = await m.get(f"/api/invoices/{v['rechnung']['id']}/payment-info", als="buchhaltung")
        await m.post(f"/api/invoices/{v['rechnung']['id']}/mark-vorkasse", als="buchhaltung", json={
            "vorkasse_amount": info["expected_without_skonto"], "vorkasse_paid_date": b.iso_tag(t_vorkasse)})
        await m.datieren("invoices", v["rechnung"]["id"], t_vorkasse,
                         felder=("payments[-1].created_at", "updated_at"))

    async def schlussrechnung():
        vorher = await m.get(f"/api/invoices/{v['rechnung']['id']}", als="buchhaltung")
        positionen = []
        for item in vorher["items"]:
            item = dict(item, quantity=5150)
            item["total_price"] = round(5150 / 1000 * item["price_per_1000"], 2)
            positionen.append(item)
        antwort = await m.post(f"/api/invoices/{v['rechnung']['id']}/create-final-invoice",
                               als="buchhaltung", json={
                                   "final_items": positionen,
                                   "notes": "Schlussrechnung: geliefert 5.150 Stk (Mehrmenge 3 %)."})
        v["schlussrechnung_id"] = antwort["invoice_id"]
        # Die Verrechnung der Vorkasse steht als Zahlung mit "jetzt" darin.
        await m.datieren("invoices", antwort["invoice_id"], t_schluss, felder=(
            "invoice_date", "created_at", "updated_at", "due_date", "skonto_deadline",
            "payments[].created_at"))
        await m.datieren("invoices", v["rechnung"]["id"], t_schluss, felder=("updated_at",))

    async def schluss_versenden():
        await b.rechnung_versenden(m, v["schlussrechnung_id"], kunde, ziel=t_schluss_versand)

    async def kommissionieren():
        await b.kommissionieren(m, [v["positionen"][0]["id"]], ziel=t_kom)

    async def teilweise():
        await b.verpacken(m, {v["positionen"][0]["id"]: 3000}, ziel=t_teil, fertig=False,
                          packart={"pack_type": "palette", "palette_type": "euro"})

    for ziel, name, schritt in (
        (t_rechnung, "Vorkasse-Rechnung Grünland aus der AB", rechnung),
        (t_re_versand, "Vorkasse-Rechnung an Grünland versendet", rechnung_versenden),
        (t_vorkasse, "Vorkasse Grünland eingegangen", vorkasse_vermerken),
        (t_schluss, "Schlussrechnung Grünland (Mehrmenge)", schlussrechnung),
        (t_schluss_versand, "Schlussrechnung an Grünland versendet", schluss_versenden),
        (t_kom, "Kommissionierung Grünland", kommissionieren),
        (t_teil, "Grünland: 3.000 von 5.150 kommissioniert", teilweise),
    ):
        m.schritt(ziel, name, schritt)
    return v


def storno(m: Motor, alle: dict) -> dict:
    """Sonnenkorn: Papierbeutel mit Klischee und Paketfracht. Die
    automatische Rechnung traegt den Listenpreis statt des vereinbarten -
    Storno (hebt Ware, Klischee und Fracht auf, §5.6e), neue Rechnung aus dem
    Lieferschein mit 58,00 je 1.000. Sie bleibt unbezahlt (Mahnlauf in
    `buchhaltung`)."""
    v = alle.setdefault("storno", {})
    kunde = "sonnenkorn"
    from .verkauf import PAPIERBEUTEL

    async def positionen():
        return [await b.position(m, "seitenfaltenbeutel", lieferant="weser", menge=10000, vk=61.0, ek=41.0,
                                 spec=PAPIERBEUTEL, cliche_costs=85.0, lieferzeit=(1, 1),
                                 werte={"buendelung": "100er", "aufreisskerbe": False})]

    kette(m, v, "Sonnenkorn Brötchentüten", kunde, positionen, m.tag(-74, stunde=10), transport=True,
          laufzettel={"customer_reference": "Herbstaktion", "delivery_terms": "Paket (DPD)"})
    t_we = m.tag(-28, stunde=7)
    ware_kommt(m, v, "Sonnenkorn", 0, boxen=[(20, 500)], ist=10000, ziel=t_we)
    t_kom = m.nach(t_we, werktage=1, stunde=8)
    t_fertig = m.nach(t_kom, stunde=11)
    t_fracht = m.nach(t_kom, stunde=13)
    t_ab = m.nach(t_fracht, werktage=1, stunde=10)
    t_re_versand = m.nach(t_ab, stunde=14)
    t_storno = m.nach(t_ab, werktage=1, stunde=9)
    t_neu = m.nach(t_storno, stunde=9, minute=30)
    t_neu_versand = m.nach(t_storno, stunde=10)

    async def kommissionieren():
        await b.kommissionieren(m, [v["positionen"][0]["id"]], ziel=t_kom)

    async def verpacken():
        await b.verpacken(m, {v["positionen"][0]["id"]: 10000}, ziel=t_fertig, packart={"pack_type": "paket"})

    async def fracht():
        v["fracht"] = await b.fracht(m, kunde, [v["positionen"][0]["id"]], ziel=t_fracht, spediteur="DPD",
                                     inhalt="4 Pakete Brötchentüten", gewicht=82.0, packart="paket")

    async def abgeholt():
        antwort = await b.warenausgang(m, v["fracht"]["id"], "picked_up", ziel=t_ab)
        v["rechnung_id"] = antwort["invoice_id"]

    async def versenden():
        await b.rechnung_versenden(m, v["rechnung_id"], kunde, ziel=t_re_versand)

    async def stornieren():
        antwort = await m.post(f"/api/invoices/{v['rechnung_id']}/storno", als="buchhaltung")
        v["storno_id"] = antwort.get("storno_invoice_id") or antwort.get("id")
        # Die Faelligkeit uebernimmt `create_storno` von der (schon
        # rueckdatierten) Rechnung - sie bleibt stehen, sonst laege sie vor
        # dem Belegdatum.
        await m.datieren("invoices", v["storno_id"], t_storno,
                         felder=("invoice_date", "created_at", "updated_at", "skonto_deadline"))
        await m.datieren("invoices", v["rechnung_id"], t_storno, felder=("updated_at",))
        await b.rechnung_versenden(m, v["storno_id"], kunde, ziel=m.nach(t_storno, stunde=9, minute=10))

    async def neue_rechnung():
        vorlage = await m.get(f"/api/invoices/prefill-from-delivery-note/{v['fracht']['delivery_note_id']}",
                              als="buchhaltung")
        positionen = []
        for item in vorlage["items"]:
            item = dict(item, price_per_1000=58.0)
            item["total_price"] = round(item["quantity"] / 1000 * 58.0, 2)
            positionen.append(item)
        v["neue_rechnung"] = await b.rechnung_aus(
            m, "ls", v["fracht"]["delivery_note_id"], ziel=t_neu, items=positionen,
            notes="Ersetzt die stornierte Rechnung - Preis laut Angebot 58,00 € je 1.000.")

    async def neu_versenden():
        await b.rechnung_versenden(m, v["neue_rechnung"]["id"], kunde, ziel=t_neu_versand)

    for ziel, name, schritt in (
        (t_kom, "Kommissionierung Sonnenkorn", kommissionieren),
        (t_fertig, "Sonnenkorn kommissioniert", verpacken),
        (t_fracht, "Fracht Sonnenkorn (DPD)", fracht),
        (t_ab, "Sonnenkorn abgeholt (Rechnung entsteht)", abgeholt),
        (t_re_versand, "Rechnung an Sonnenkorn versendet", versenden),
        (t_storno, "Rechnung Sonnenkorn storniert", stornieren),
        (t_neu, "Neue Rechnung Sonnenkorn aus dem Lieferschein", neue_rechnung),
        (t_neu_versand, "Neue Rechnung an Sonnenkorn versendet", neu_versenden),
    ):
        m.schritt(ziel, name, schritt)
    return v


def schnellanlage(m: Motor, alle: dict) -> dict:
    """Kontor: Nachbestellung Headerbeutel direkt im Produktionsplan
    (`quick-create`, bestellt, mit Schatten-Angebot und AB). Geliefert,
    kommissioniert - wartet auf die Fracht."""
    v = alle.setdefault("schnellanlage", {})
    t = m.tag(-50, stunde=14)
    t_we = m.tag(-18, stunde=7)
    t_kom = m.nach(t_we, werktage=1, stunde=8)
    t_fertig = m.nach(t_kom, stunde=15)

    async def anlegen_():
        item = await b.position(m, "headerbeutel", menge=25000, spec={
            "material": "ldpe", "material_thickness": 40, "material_look": "transparent",
            "print_sides": "one_sided", "color_count": "2", "print_motif": "logo",
            "width": 250, "length": 350, "header_size": 40},
            werte={"buendelung": "100er", "stanzung": ["euroloch"], "aufreisskerbe": False},
            lieferzeit=(1, 1))
        item.update(purchase_price_per_1000=58.0, sales_price_per_1000=80.0)
        woche, jahr = b.kw(m.tag(-18))
        antwort = await m.post("/api/purchase-orders/quick-create", als="einkauf", json={
            "customer_id": m.stamm.kunde("kontor")["id"], "supplier_id": m.stamm.lieferant("weser")["id"],
            "delivery_week": woche, "delivery_year": jahr, "status_target": "ordered",
            "create_sales_quote": True, "items": [item]})
        v["bestellungen"] = [antwort["order_id"]]
        await m.datieren("purchase_orders", antwort["order_id"], t)
        await m.datieren("sales_quotes", antwort["sales_quote_id"], t)
        ab = await m.db.order_confirmations.find_one({"purchase_order_id": antwort["order_id"]},
                                                     {"_id": 0, "id": 1})
        await m.datieren("order_confirmations", ab["id"], t)
        v["ab_id"] = ab["id"]
        await b.versenden(m, "purchase_order", antwort["order_id"], als="einkauf",
                          an=[m.stamm.lieferant("weser")["email_orders"]], ziel=m.nach(t, stunde=14, minute=30))

    ware_kommt(m, v, "Kontor Schnellanlage", 0, boxen=[(25, 1000)], ist=25000, ziel=t_we)

    async def kommissionieren():
        await b.kommissionieren(m, [v["positionen"][0]["id"]], ziel=t_kom)

    async def verpacken():
        await b.verpacken(m, {v["positionen"][0]["id"]: 25000}, ziel=t_fertig,
                          packart={"pack_type": "palette", "palette_type": "euro"})

    m.schritt(t, "Schnellanlage Kontor Headerbeutel (Produktionsplan)", anlegen_)
    m.schritt(t_kom, "Kommissionierung Kontor", kommissionieren)
    m.schritt(t_fertig, "Kontor kommissioniert (wartet auf Fracht)", verpacken)
    return v


def anlegen(m: Motor, alle: dict) -> None:
    for vorgang in (beispiel_bestellt, bestellt_tr, bestellt_cn, teilbestellungen, sammelbestellung,
                    unterlieferung, ueberlieferung, anonym, vorkasse, storno, schnellanlage):
        vorgang(m, alle)
