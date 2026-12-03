"""
Buchhaltung und Querschnitt: Zahlungen (mit Skonto, Teilzahlung),
Gutschriften (verrechnet, offen), Mahnlaeufe, Provisionen,
Eingangsrechnungen, eine freie Rechnung, Ordner und Kundenhistorie.

Die Rechnungen selbst entstehen in den Vorgaengen (`auftraege`, `lager`);
hier wird auf sie ueber ``alle`` zugegriffen.

Direkt geschrieben (aeussere Ereignisse ohne Endpunkt):

* **Mahnlauf in der Vergangenheit** (`mahnlauf`): der Endpunkt rechnet
  ``days_overdue`` (Tage offen) aus *heute*. Nach dem Rueckdatieren von
  Lauf und Mahnungen setzt der Baustein den Wert mit derselben Regel auf den
  Tag des Laufs (Rechnungsdatum bis Laufdatum, deutsche Kalendertage) -
  Brief, Liste und Lauf zeigen dann, was am Laufdatum dort stand. Fuer den
  Lauf von heute aendert das nichts.
* **Auszahlung einer Provision** (`provisionen`): das Programm fuehrt den
  Status ``paid`` ("Ausgezahlt", §5.14), hat aber keinen Weg dorthin - die
  Ueberweisung an den Handelsvertreter ist ein Ereignis ausserhalb.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import bausteine as b
from .motor import Motor

UEBERSICHT = {
    "zahlungen": "Zahlungseingänge: Nordwind mit Skonto (bezahlt), Anadolu Teilzahlung (teilbezahlt)",
    "gutschriften": "Alpenhof - Rechnungskorrektur über 600 Stk Liefermengen-Differenz, mit der "
                    "Rechnung verrechnet; Nordwind - Gutschrift für 1.000 retournierte Beutel, offen",
    "freie_rechnung": "Bäckerei Sonnenkorn - freie Rechnung über Andruckmuster, überfällig",
    "mahnlaeufe": "Mahnläufe: Pfotenglück Zahlungserinnerung vor drei Wochen und 1. Mahnung heute; "
                  "Sonnenkorn Zahlungserinnerung über zwei Rechnungen heute",
    "provisionen": "Provisionen: Nordwind (Albrecht, ausgezahlt), Grünland Vorkasse und "
                   "Schlussrechnung (Vogt, offen; die zweite im laufenden Monat)",
    "eingangsrechnungen": "Eingangsrechnungen mit PDF: Rheinfolien (bezahlt), Weser und Ege (offen)",
    "querschnitt": "Ordner (privat/öffentlich) für Anfragen, Angebote und Bestellungen; Kundenhistorie",
}


def zahlungen(m: Motor, alle: dict) -> dict:
    v = alle.setdefault("zahlungen", {})
    t_nordwind = m.tag(-40, stunde=10)
    t_anadolu = m.tag(-30, stunde=11)

    async def nordwind():
        """Nordwind zahlt innerhalb der Skontofrist (14 Tage, 2 %)."""
        v["nordwind"] = await b.zahlung(m, alle["beispiel"]["rechnung_id"], ziel=t_nordwind, skonto=True,
                                        notiz="Überweisung abzgl. 2 % Skonto")

    async def anadolu():
        """Anadolu zahlt die Haelfte an - der Rest folgt nach Verzollung."""
        info = await m.get(f"/api/invoices/{alle['drittland']['rechnung_id']}/payment-info",
                           als="buchhaltung")
        v["anadolu"] = await b.zahlung(m, alle["drittland"]["rechnung_id"], ziel=t_anadolu,
                                       betrag=round(info["expected_without_skonto"] / 2, 2), voll=False,
                                       notiz="Anzahlung 50 %, Rest nach Verzollung")

    m.schritt(t_nordwind, "Zahlungseingang Nordwind mit Skonto", nordwind)
    m.schritt(t_anadolu, "Teilzahlung Anadolu", anadolu)
    return v


_GUTSCHRIFT_FELDER = ("article_id", "article_name", "article_number", "description", "price_per_1000",
                      "tax_rate", "width", "length", "weight_per_1000", "material", "material_thickness",
                      "material_look", "print_sides", "color_count", "print_motif", "side_pocket",
                      "header_size", "flap", "template_id", "template_version", "template_values",
                      "customer_article_number", "quote_position_number")


def _gutschriftposition(item: dict, menge: int, **extra) -> dict:
    """Wie `gutschriftPositionen.gutschriftPosition`: die Felder der
    Rechnungsposition, die gutgeschriebene Menge und der Verweis."""
    pos = {k: item[k] for k in _GUTSCHRIFT_FELDER if item.get(k) is not None}
    pos.update(quantity=menge, total_price=round(menge / 1000 * (item.get("price_per_1000") or 0), 2),
               invoice_item_id=item.get("id"), **extra)
    return pos


def gutschriften(m: Motor, alle: dict) -> dict:
    v = alle.setdefault("gutschriften", {})
    t_alpenhof = m.tag(-4, stunde=10)
    t_verrechnet = m.nach(t_alpenhof, stunde=11)
    t_nordwind = m.tag(-30, stunde=14)

    async def alpenhof():
        """Alpenhof hat 39.200 statt 39.800 gezaehlt - Rechnungskorrektur."""
        rechnung = await m.get(f"/api/invoices/{alle['unterlieferung']['rechnung']['id']}", als="buchhaltung")
        item = rechnung["items"][0]
        gs = await m.post("/api/credit-notes", als="buchhaltung", json={
            "original_invoice_id": rechnung["id"], "reason": "correction", "settlement_type": "verrechnung",
            "reason_description": "Lt. Wareneingang des Kunden 39.200 statt 39.800 Stück angekommen.",
            "items": [_gutschriftposition(item, 600, invoiced_quantity=39800, actual_quantity=39200)]})
        await m.datieren("credit_notes", gs["id"], t_alpenhof)
        v["alpenhof"] = gs

    async def verrechnen():
        rid = alle["unterlieferung"]["rechnung"]["id"]
        await m.put(f"/api/credit-notes/{v['alpenhof']['id']}/settle", als="buchhaltung",
                    json={"settlement_type": "verrechnung", "invoice_id": rid})
        await m.datieren("credit_notes", v["alpenhof"]["id"], t_verrechnet,
                         felder=("updated_at", "settled_date"))
        await m.datieren("invoices", rid, t_verrechnet,
                         felder=("payments[-1].created_at", "payments[-1].date", "paid_date", "updated_at"))

    async def nordwind():
        """Nordwind schickt 1.000 Beutel mit Fehldruck zurueck - Gutschrift
        zur Auszahlung, noch offen."""
        rechnung = await m.get(f"/api/invoices/{alle['beispiel']['rechnung_id']}", als="buchhaltung")
        item = rechnung["items"][0]
        gs = await m.post("/api/credit-notes", als="buchhaltung", json={
            "original_invoice_id": rechnung["id"], "reason": "return", "settlement_type": "auszahlung",
            "reason_description": "Rücksendung 1.000 Stück mit verwischtem Druck.",
            "items": [_gutschriftposition(item, 1000)]})
        await m.datieren("credit_notes", gs["id"], t_nordwind)
        v["nordwind"] = gs

    m.schritt(t_alpenhof, "Rechnungskorrektur Alpenhof (Liefermengen-Differenz)", alpenhof)
    m.schritt(t_verrechnet, "Gutschrift Alpenhof mit der Rechnung verrechnet", verrechnen)
    m.schritt(t_nordwind, "Gutschrift Nordwind (Rücksendung), offen", nordwind)
    return v


def freie_rechnung(m: Motor, alle: dict) -> dict:
    """Sonnenkorn: Andruckmuster, frei im Rechnungsformular erfasst."""
    v = alle.setdefault("freie_rechnung", {})
    t = m.tag(-30, stunde=9)
    t_versand = m.nach(t, stunde=10)

    async def rechnung():
        produkt = m.stamm.produkt("seitenfaltenbeutel")
        v["rechnung"] = await m.post("/api/invoices", als="buchhaltung", json={
            "invoice_type": "outgoing", "customer_id": m.stamm.kunde("sonnenkorn")["id"],
            "customer_name": b.kundenname(m, "sonnenkorn"), "payment_terms": "net_14",
            "notes": "Andruckmuster für die Filialen, wie telefonisch besprochen.",
            "items": [{"article_id": produkt["id"], "article_name": "Seitenfaltenbeutel – Andruckmuster",
                       "quantity": 2000, "price_per_1000": 95.0, "total_price": 190.0, "tax_rate": 19.0,
                       "material": "paper", "material_thickness": 60, "width": 120, "length": 350,
                       "side_pocket": 60, "print_sides": "one_sided", "color_count": "2"}]})
        await m.datieren("invoices", v["rechnung"]["id"], t)

    async def versenden():
        await b.rechnung_versenden(m, v["rechnung"]["id"], "sonnenkorn", ziel=t_versand)

    m.schritt(t, "Freie Rechnung Sonnenkorn (Andruckmuster)", rechnung)
    m.schritt(t_versand, "Freie Rechnung an Sonnenkorn versendet", versenden)
    return v


async def mahnlauf(m: Motor, kunde: str, ziel: datetime) -> dict:
    """Mahnlauf je Kunde (Buchhaltung, §5.6c), danach auf ``ziel``
    rueckdatiert. ``days_overdue`` direkt nachgezogen (Modul-Docstring)."""
    from utils.liefertermine import als_speicherdatum, deutsche_zeit

    lauf = await m.post("/api/dunning-runs", als="buchhaltung",
                        json={"customer_id": m.stamm.kunde(kunde)["id"]})
    lauftag = deutsche_zeit(ziel).date()
    tagesbeginn = als_speicherdatum(lauftag)
    await m.datieren("dunning_runs", lauf["id"], tagesbeginn, felder=("run_date", "payment_deadline"))
    await m.datieren("dunning_runs", lauf["id"], ziel, felder=("created_at",))
    lauf = await m.db.dunning_runs.find_one({"id": lauf["id"]}, {"_id": 0})
    for mahnung_id in lauf["dunning_ids"]:
        await m.datieren("dunning_processes", mahnung_id, ziel, felder=("dunning_date", "created_at"))
        await m.datieren("dunning_processes", mahnung_id, lauf["payment_deadline"],
                         felder=("payment_deadline",))
        mahnung = await m.db.dunning_processes.find_one({"id": mahnung_id}, {"_id": 0, "invoice_id": 1})
        rechnung = await m.db.invoices.find_one({"id": mahnung["invoice_id"]}, {"_id": 0, "invoice_date": 1})
        from .motor import _als_zeitpunkt
        tage = (lauftag - deutsche_zeit(_als_zeitpunkt(rechnung["invoice_date"])).date()).days
        await m.db.dunning_processes.update_one({"id": mahnung_id}, {"$set": {"days_overdue": tage}})
        await m.datieren("invoices", mahnung["invoice_id"], ziel, felder=("updated_at",))
    return lauf


def mahnlaeufe(m: Motor, alle: dict) -> dict:
    v = alle.setdefault("mahnlaeufe", {})
    t_erinnerung = m.tag(-21, stunde=9)
    # Heute frueh - laeuft die Demo vor 08:45, eine halbe Stunde vor dem
    # Laufdatum (nichts der Demo liegt nach dem Laufdatum).
    t_heute_1 = min(m.tag(0, stunde=8, minute=30), m.jetzt - timedelta(minutes=30))
    t_heute_2 = t_heute_1 + timedelta(minutes=15)

    async def pfoten_1():
        v["pfoten_1"] = await mahnlauf(m, "pfotenglueck", t_erinnerung)

    async def sonnenkorn():
        v["sonnenkorn"] = await mahnlauf(m, "sonnenkorn", t_heute_1)

    async def pfoten_2():
        v["pfoten_2"] = await mahnlauf(m, "pfotenglueck", t_heute_2)

    m.schritt(t_erinnerung, "Zahlungserinnerung Pfotenglück", pfoten_1)
    m.schritt(t_heute_1, "Zahlungserinnerung Sonnenkorn (zwei Rechnungen)", sonnenkorn)
    m.schritt(t_heute_2, "1. Mahnung Pfotenglück", pfoten_2)
    return v


def provisionen(m: Motor, alle: dict) -> dict:
    v = alle.setdefault("provisionen", {})
    t_nordwind = m.tag(-45, stunde=15)
    t_ausgezahlt = m.tag(-15, stunde=10)
    t_gruenland = m.tag(-35, stunde=15)

    async def nordwind():
        v["nordwind"] = await m.post("/api/commissions", als="buchhaltung", json={
            "partner_id": m.stamm.vertreter("nord")["id"], "invoice_id": alle["beispiel"]["rechnung_id"]})
        await m.datieren("commissions", v["nordwind"]["id"], t_nordwind)

    async def ausgezahlt():
        """Direkt geschrieben: siehe Modul-Docstring (kein Endpunkt)."""
        await m.db.commissions.update_one({"id": v["nordwind"]["id"]}, {"$set": {"status": "paid"}})

    async def gruenland():
        v["gruenland"] = await m.post("/api/commissions", als="buchhaltung", json={
            "partner_id": m.stamm.vertreter("sued")["id"], "invoice_id": alle["vorkasse"]["rechnung"]["id"],
            "commission_rate": 4.0})
        await m.datieren("commissions", v["gruenland"]["id"], t_gruenland)

    t_nachzahlung = _im_laufenden_monat(m, m.tag(-1, stunde=11))
    t_schluss = t_nachzahlung + timedelta(minutes=20)

    async def nachzahlung():
        """Grünland zahlt die Schlussrechnung - danach rechnet die
        Buchhaltung die Provision darauf ab. Sie entsteht im Monat des
        Laufdatums, so zeigt die Dashboard-Kachel "Provisionen" (laufender
        Monat) einen Betrag."""
        v["nachzahlung"] = await b.zahlung(m, alle["vorkasse"]["schlussrechnung_id"], ziel=t_nachzahlung,
                                           notiz="Nachzahlung Mehrmenge")

    async def gruenland_schluss():
        v["gruenland_schluss"] = await m.post("/api/commissions", als="buchhaltung", json={
            "partner_id": m.stamm.vertreter("sued")["id"],
            "invoice_id": alle["vorkasse"]["schlussrechnung_id"], "commission_rate": 4.0})
        await m.datieren("commissions", v["gruenland_schluss"]["id"], t_schluss)

    m.schritt(t_nordwind, "Provision Albrecht (Nordwind)", nordwind)
    m.schritt(t_ausgezahlt, "Provision Albrecht ausgezahlt", ausgezahlt)
    m.schritt(t_gruenland, "Provision Vogt (Grünland)", gruenland)
    m.schritt(t_nachzahlung, "Nachzahlung Grünland (Schlussrechnung)", nachzahlung)
    m.schritt(t_schluss, "Provision Vogt auf die Schlussrechnung", gruenland_schluss)
    return v


def _im_laufenden_monat(m: Motor, ziel: datetime) -> datetime:
    """``ziel``, aber nicht vor dem Monat des Laufdatums (deutsche Zeit) -
    am 1. eines Monats liegt "gestern" im Vormonat. Dann eine halbe Stunde
    vor dem Laufdatum."""
    from utils.liefertermine import deutsche_zeit

    if deutsche_zeit(ziel).strftime("%Y-%m") == deutsche_zeit(m.jetzt).strftime("%Y-%m"):
        return ziel
    return m.jetzt - timedelta(minutes=30)


async def eingangsrechnung(m: Motor, lieferant: str, bestellung_id: str, nummer: str, netto: float, *,
                           ziel: datetime, faellig: datetime, steuer: float = 19.0) -> dict:
    """Eingangsrechnung mit PDF hochladen (Buchhaltung, Multipart wie der
    Dialog). Das PDF baut `bausteine.pdf_datei`."""
    l = m.stamm.lieferant(lieferant)
    po = await b.bestellung(m, bestellung_id)
    brutto = round(netto * (1 + steuer / 100), 2)
    datei = b.pdf_datei(f"{l['name']} - Rechnung {nummer}",
                        [f"Rechnungsdatum: {b.iso_tag(ziel)}", f"Ihre Bestellung: {po['order_number']}",
                         f"Netto: {netto:.2f} EUR", f"MwSt {steuer:.0f} %: {brutto - netto:.2f} EUR",
                         f"Brutto: {brutto:.2f} EUR"])
    r = await m.post("/api/incoming-invoices", als="buchhaltung",
                     files={"file": (f"Rechnung_{nummer.replace('/', '-')}.pdf", datei, "application/pdf")},
                     data={"purchase_order_ids": bestellung_id, "supplier_id": l["id"],
                           "supplier_invoice_number": nummer, "invoice_date": b.iso_tag(ziel),
                           "due_date": b.iso_tag(faellig), "tax_rate": str(steuer),
                           "net_amount": f"{netto:.2f}", "gross_amount": f"{brutto:.2f}",
                           "notes": f"Zu {po['order_number']}"})
    rid = r.get("id") or r.get("invoice", {}).get("id")
    await m.datieren("incoming_invoices", rid, ziel, felder=("created_at",))
    return {"id": rid}


def eingangsrechnungen(m: Motor, alle: dict) -> dict:
    v = alle.setdefault("eingangsrechnungen", {})
    t_rhein = m.tag(-46, stunde=9)
    t_rhein_bezahlt = m.tag(-35, stunde=10)
    t_weser = m.tag(-24, stunde=9)
    t_ege = m.tag(-2, stunde=9)

    async def rhein():
        v["rhein"] = await eingangsrechnung(m, "rhein", alle["beispiel"]["bestellung_id"], "RF-26-04417",
                                            20300 / 1000 * 41.0 + 190.0, ziel=t_rhein,
                                            faellig=b.frist(t_rhein, 30))

    async def rhein_bezahlt():
        await m.put(f"/api/incoming-invoices/{v['rhein']['id']}/toggle-paid", als="buchhaltung")
        await m.datieren("incoming_invoices", v["rhein"]["id"], t_rhein_bezahlt,
                         felder=("updated_at", "paid_date", "paid_at"))

    async def weser():
        v["weser"] = await eingangsrechnung(m, "weser", alle["storno"]["bestellungen"][0], "WVD-2026-1187",
                                            10000 / 1000 * 41.0 + 170.0, ziel=t_weser,
                                            faellig=b.frist(t_weser, 30))

    async def ege():
        v["ege"] = await eingangsrechnung(m, "ege", alle["anonym"]["bestellungen"][0], "EGE-2026/0931",
                                          60000 / 1000 * 11.6 + 40000 / 1000 * 20.9, ziel=t_ege,
                                          faellig=b.frist(t_ege, 30), steuer=0.0)

    m.schritt(t_rhein, "Eingangsrechnung Rheinfolien", rhein)
    m.schritt(t_rhein_bezahlt, "Eingangsrechnung Rheinfolien bezahlt", rhein_bezahlt)
    m.schritt(t_weser, "Eingangsrechnung Weser", weser)
    m.schritt(t_ege, "Eingangsrechnung Ege", ege)
    return v


def querschnitt(m: Motor, alle: dict) -> dict:
    """Ordner und Kundenhistorie - wie man sie im Alltag anlegt."""
    v = alle.setdefault("querschnitt", {})
    t_ordner = m.tag(-1, stunde=16)
    t_historie = ((m.tag(-6, stunde=14), "nordwind", "meeting", "Jahresgespräch 2027",
                   "Planung Saison 2027: Flachbeutel wie Vorjahr, neue Seitenfaltenbeutel mit Zutatenfeld."),
                  (m.tag(-2, stunde=15), "hafenblick", "phone", "Erstkontakt Bäckertüten",
                   "Frau Möller ruft an, Muster der Bäckertüte kommt per Post, Angebot bis Ende der Woche."),
                  (m.tag(-1, stunde=11), "sonnenkorn", "phone", "Offene Rechnungen",
                   "Frau Wessel sagt Zahlung für nächste Woche zu, Zahlungserinnerung folgt trotzdem."))

    async def ordner():
        privat = await m.post("/api/sales-folders", als="verkauf", json={
            "name": "Messe-Kontakte 2026", "color": "#86154B", "is_public": False})
        anfrage_id = alle['anfrage_offen']['anfrage']['id']
        await m.patch(f"/api/sales-inquiries/{anfrage_id}/folder", als="verkauf",
                      json={"folder_id": privat["id"]})
        await m.datieren("sales_inquiries", anfrage_id, t_ordner, felder=("updated_at",))
        saison = await m.post("/api/quote-folders", als="verkauf", json={
            "name": "Saison 2027", "color": "#2563eb", "is_public": True,
            "description": "Angebote für die Saison 2027"})
        for angebot in (alle["kopie"]["angebot"], alle["entwurf"]["angebot"]):
            await m.put(f"/api/sales-quotes/{angebot['id']}", als="verkauf", json={"folder_id": saison["id"]})
            await m.datieren("sales_quotes", angebot["id"], t_ordner, felder=("updated_at",))
        uebersee = await m.post("/api/order-folders", als="einkauf", json={
            "name": "Übersee (Seefracht)", "color": "#0f766e", "is_public": True})
        for oid in (alle["bestellt_cn"]["bestellungen"][0], alle["zulauf"]["bestellung_id"]):
            await m.put(f"/api/purchase-orders/{oid}", als="einkauf", json={"folder_id": uebersee["id"]})
            await m.datieren("purchase_orders", oid, t_ordner, felder=("updated_at",))
        v["ordner"] = [privat["id"], saison["id"], uebersee["id"]]
        for sammlung, ordner_id in (("sales_folders", privat["id"]), ("quote_folders", saison["id"]),
                                    ("order_folders", uebersee["id"])):
            await m.datieren(sammlung, ordner_id, t_ordner, felder=("created_at",))

    async def historie(ziel, kunde, art, betreff, text):
        eintrag = await m.post(f"/api/customers/{m.stamm.kunde(kunde)['id']}/history", als="verkauf", json={
            "customer_id": m.stamm.kunde(kunde)["id"], "interaction_type": art, "subject": betreff,
            "description": text})
        await m.datieren("customer_history", eintrag["id"], ziel, felder=("timestamp",))

    m.schritt(t_ordner, "Ordner angelegt und Belege einsortiert", ordner)
    for ziel, kunde, art, betreff, text in t_historie:
        async def schritt(ziel=ziel, kunde=kunde, art=art, betreff=betreff, text=text):
            await historie(ziel, kunde, art, betreff, text)
        m.schritt(ziel, f"Kundenhistorie {kunde}: {betreff}", schritt)
    return v


def anlegen(m: Motor, alle: dict) -> None:
    for vorgang in (zahlungen, gutschriften, freie_rechnung, mahnlaeufe, provisionen, eingangsrechnungen,
                    querschnitt):
        vorgang(m, alle)
