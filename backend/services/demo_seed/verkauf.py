"""
Vorgaenge im Verkauf, die (noch) ohne Bestellung enden: offene Anfragen,
der Hauptweg ueber die Einkaufsanfrage, Angebote in jedem Status,
Sammelangebot, Kopie, Transportkalkulation.
"""
from __future__ import annotations

from datetime import timedelta

from . import bausteine as b
from .motor import Motor

UEBERSICHT = {
    "anfrage_offen": "Café Hafenblick (Interessent) - Verkaufsanfrage Bäckertüten mit Material- und "
                     "Druckalternative und Logo-Datei (Vorgang: Entwurf/angefragt)",
    "im_einkauf": "Pfotenglück - Anfrage Druckverschlussbeutel, Einkaufsanfrage an Ningbo und Ege "
                  "versendet, noch ohne Preise (Vorgang: im Einkauf)",
    "hauptweg": "Kontor Textilhandel - Headerbeutel: Verkaufsanfrage -> Einkaufsanfrage an Weser und "
                "Marmara -> Preise je Kombination (2 Materialien x 2 Drucke x 3 Staffeln, OPP 1-farbig "
                "nicht angeboten) -> Angebot über convert-to-quote, "
                "versendet (Vorgang: angeboten)",
    "freigegeben": "Bäckerei Sonnenkorn - Papier-Seitenfaltenbeutel, Paketversand berechnet, "
                   "freigegeben mit Laufzettel, noch nicht bestellt (Vorgang: freigegeben)",
    "angebot_en": "Van der Linden (NL) - Versandbeutel, englisches Angebot mit Spediteurskalkulation, "
                  "Staffel über der Frei-Haus-Grenze, versendet (Vorgang: angeboten)",
    "entwurf": "Bergkräuter (CH) - Siegelrandbeutel, Angebot im Entwurf (Vorgang: Angebot in Arbeit)",
    "abgelehnt": "Druckhaus Elbe - Zuschnitte mit Spediteur/Palette kalkuliert, versendet und abgelehnt; Kunde heute inaktiv "
                 "(Vorgang: abgelehnt)",
    "kopie": "Nordwind Feinkost - Kopie des Flachbeutel-Angebots für die nächste Saison, Entwurf "
             "(Vorgang: Angebot in Arbeit)",
    "sammelangebot": "Löwen-Apotheke - zwei Angebote Druckverschlussbeutel zum Sammelangebot "
                     "zusammengeführt und versendet (Quellen: zusammengeführt, Sammelangebot: angeboten)",
}

#: Spezifikationen, die mehrfach vorkommen.
PAPIERBEUTEL = {"material": "paper", "material_thickness": 60, "material_look": "matt",
                "print_sides": "one_sided", "color_count": "2", "print_motif": "logo",
                "width": 120, "length": 350, "side_pocket": 60}


async def anfrage_anlegen(m: Motor, kunde: str, items: list, *, ziel, notiz: str | None = None) -> dict:
    """Verkaufsanfrage (Verkauf, `POST /sales-inquiries`)."""
    a = await m.post("/api/sales-inquiries", als="verkauf", json={
        "customer_id": m.stamm.kunde(kunde)["id"], "items": items, "notes": notiz})
    await m.datieren("sales_inquiries", a["id"], ziel)
    return a


async def an_einkauf(m: Motor, anfrage_id: str, *, ziel) -> dict:
    """Verkaufsanfrage -> Einkaufsanfrage (`convert-to-purchase`)."""
    antwort = await m.post(f"/api/sales-inquiries/{anfrage_id}/convert-to-purchase", als="verkauf")
    await m.datieren("purchase_inquiries", antwort["id"], ziel)
    await m.datieren("sales_inquiries", anfrage_id, ziel, felder=("updated_at",))
    return antwort


async def ea_versenden(m: Motor, ea_id: str, lieferanten: list, *, ziel) -> None:
    """Je Lieferant eine Mail an dessen Anfrage-Postfach (§5.9b)."""
    for i, schluessel in enumerate(lieferanten):
        await b.versenden(m, "purchase_inquiry", ea_id, als="einkauf",
                          an=[m.stamm.lieferant(schluessel)["email_inquiries"]],
                          ziel=ziel + timedelta(minutes=10 * i))


def anfrage_offen(m: Motor, alle: dict) -> dict:
    """Café Hafenblick fragt bedruckte Bäckertüten an - frisch, unbearbeitet."""
    v = alle.setdefault("anfrage_offen", {})
    t = m.tag(-2, stunde=15, minute=20)

    async def anfrage():
        logo = await b.druckdatei(m, "hafenblick", "Hafenblick_Logo_2027.png", b.png_datei(),
                                  ziel=t, anzeigename="Logo Hafenblick (Entwurf)")
        item = await b.position(
            m, "flachbeutel", menge=5000, spec={
                "material": "paper", "material_thickness": 50, "material_look": "matt",
                "print_sides": "one_sided", "color_count": "1", "print_motif": "logo",
                "width": 160, "length": 250},
            werte={"buendelung": "lose", "aufreisskerbe": False},
            staffeln=[(10000, None)], lieferzeit=(1, 2),
            material_alternatives=[{"material": "pe_recycled", "material_thickness": 40,
                                    "material_look": "transparent"}],
            print_alternatives=[{"print_sides": "two_sided", "color_count": "2",
                                 "print_motif": "logo"}],
            attachments=[logo], notes="Kunde wünscht Papier, Recycling-PE als Alternative anbieten.")
        v["anfrage"] = await anfrage_anlegen(m, "hafenblick", [item], ziel=t,
                                             notiz="Anfrage per Telefon, Muster der Bäckertüte liegt vor.")

    m.schritt(t, "Verkaufsanfrage Café Hafenblick", anfrage)
    return v


def im_einkauf(m: Motor, alle: dict) -> dict:
    """Pfotenglück fragt Druckverschlussbeutel in grossen Mengen an; der
    Einkauf fragt bei Ningbo und Ege an - Antworten stehen aus."""
    v = alle.setdefault("im_einkauf", {})
    t_anfrage = m.tag(-7, stunde=11)
    t_ea = m.nach(t_anfrage, werktage=1, stunde=9)
    t_versand = m.nach(t_ea, stunde=10)

    async def anfrage():
        item = await b.position(
            m, "druckverschlussbeutel", menge=50000, spec={
                "material": "ldpe", "material_thickness": 50, "material_look": "transparent",
                "print_sides": "one_sided", "color_count": "1", "print_motif": "schriftzug",
                "width": 80, "length": 120},
            werte={"verschluss": "druckverschluss", "beschriftungsfeld": True, "buendelung": "100er"},
            staffeln=[(100000, None), (150000, None)], lieferzeit=(1, 1))
        v["anfrage"] = await anfrage_anlegen(m, "pfotenglueck", [item], ziel=t_anfrage,
                                             notiz="Leckerli-Verpackung, Lebensmittelkontakt nötig.")

    async def einkauf():
        v["einkaufsanfrage"] = await an_einkauf(m, v["anfrage"]["id"], ziel=t_ea)

    async def versenden():
        await ea_versenden(m, v["einkaufsanfrage"]["id"], ["ningbo", "ege"], ziel=t_versand)

    m.schritt(t_anfrage, "Verkaufsanfrage Pfotenglück", anfrage)
    m.schritt(t_ea, "Pfotenglück an den Einkauf", einkauf)
    m.schritt(t_versand, "Einkaufsanfrage an Ningbo und Ege", versenden)
    return v


def hauptweg(m: Motor, alle: dict) -> dict:
    """Kontor Textilhandel: der Hauptweg zum Angebot (§5.1b) -
    Verkaufsanfrage, Einkaufsanfrage an zwei Lieferanten, Preise je Material
    und Staffel, Angebot ueber ``convert-to-quote`` (mit entschaerfter
    Transportautomatik, `motor.ENTSCHAERFT`), VK, Versand."""
    v = alle.setdefault("hauptweg", {})
    t_anfrage = m.tag(-31, stunde=9, minute=30)
    t_ea = m.nach(t_anfrage, werktage=1, stunde=10)
    t_versand = m.nach(t_ea, stunde=11)
    t_preise = m.nach(t_ea, werktage=4, stunde=15)
    t_angebot = m.nach(t_preise, werktage=1, stunde=9)
    t_vk = m.nach(t_angebot, stunde=10)
    t_an_kunde = m.nach(t_angebot, stunde=16)
    staffeln = (10000, 25000, 50000)
    #: Die Antworten der Lieferanten je Material und Farbanzahl: EK je Staffel.
    #: Marmara bietet OPP nur 2-farbig an - die 1-farbige Kombination bleibt
    #: ohne Preis und wird nicht angeboten ("Anbieten" aus).
    material = {"ldpe": "weser", "opp": "marmara"}
    preisliste = {("ldpe", "2"): (71.0, 58.0, 49.0), ("ldpe", "1"): (66.0, 54.0, 45.5),
                  ("opp", "2"): (64.0, 52.0, 44.0)}

    async def anfrage():
        vorlage = await b.druckdatei(
            m, "kontor", "Kontor_Header_Druckvorlage.pdf",
            b.pdf_datei("Kontor Textilhandel - Druckvorlage Header",
                        ["Headerbeutel 250 x 350 + 40 mm", "Logo 2-farbig, Pantone 286 C / Schwarz",
                         "Euroloch mittig im Header"]),
            ziel=t_anfrage, anzeigename="Druckvorlage Header 2027")
        item = await b.position(
            m, "headerbeutel", menge=staffeln[0], spec={
                "material": "ldpe", "material_thickness": 40, "material_look": "transparent",
                "print_sides": "one_sided", "color_count": "2", "print_motif": "logo",
                "width": 250, "length": 350, "header_size": 40},
            # Bündelung mit Alternative (Template-Feld mit `allow_alternatives`).
            werte={"buendelung": {"primary": "100er", "alternatives": ["500er"]},
                   "stanzung": ["euroloch"], "aufreisskerbe": False},
            staffeln=[(q, None) for q in staffeln[1:]], lieferzeit=(1, 1),
            material_alternatives=[{"material": "opp", "material_thickness": 35,
                                    "material_look": "transparent"}],
            print_alternatives=[{"print_sides": "one_sided", "color_count": "1",
                                 "print_motif": "logo"}],
            attachments=[vorlage])
        v["anfrage"] = await anfrage_anlegen(m, "kontor", [item], ziel=t_anfrage,
                                             notiz="Neue Kollektion Frühjahr 2027, Hemden und Strick.")

    async def einkauf():
        v["einkaufsanfrage"] = await an_einkauf(m, v["anfrage"]["id"], ziel=t_ea)

    async def versenden():
        await ea_versenden(m, v["einkaufsanfrage"]["id"], ["weser", "marmara"], ziel=t_versand)

    async def preise():
        """Die Antworten der Lieferanten - wie der Einkauf sie in der Maske
        der Einkaufsanfrage eintraegt (Preis je Kombination, CLAUDE.md 5.4):
        die Zeilen Material x Druck x Menge, wie die Maske sie zeigt
        (`bausteine.preiszeilen_der_position`), je Zeile EK, Lieferant und
        Lieferzeit; ohne Preis "Anbieten" aus."""
        ea = await m.get(f"/api/purchase-inquiries/{v['einkaufsanfrage']['id']}", als="einkauf")
        item = ea["items"][0]
        zeilen = await b.preiszeilen_mit_beschriftung(m, item)
        for zeile in zeilen:
            preise = preisliste.get((zeile["material"], zeile["color_count"]))
            if preise is None:
                zeile["is_offered"] = False
                continue
            l = m.stamm.lieferant(material[zeile["material"]])
            zeile.update(supplier_id=l["id"], supplier_name=l["name"],
                         purchase_price_per_1000=preise[staffeln.index(zeile["quantity"])],
                         delivery_time_min=l["delivery_time_min"], delivery_time_max=l["delivery_time_max"])
        weser = m.stamm.lieferant("weser")
        item.update(variants=zeilen, supplier_id=weser["id"], supplier_name=weser["name"],
                    purchase_price_per_1000=preisliste[("ldpe", "2")][0], cliche_costs=110.0,
                    delivery_time_min=1, delivery_time_max=1)
        await m.put(f"/api/purchase-inquiries/{ea['id']}", als="einkauf",
                    json={"items": ea["items"], "notes": "Preise Weser (LDPE, 1- und 2-farbig) und "
                                                         "Marmara (OPP, nur 2-farbig) liegen vor."})
        await m.datieren("purchase_inquiries", ea["id"], t_preise, felder=("updated_at",))
        # Der Endpunkt spiegelt die Preise in die Verkaufsanfrage zurueck.
        await m.datieren("sales_inquiries", v["anfrage"]["id"], t_preise, felder=("updated_at",))

    async def angebot():
        antwort = await m.post(f"/api/purchase-inquiries/{v['einkaufsanfrage']['id']}/convert-to-quote",
                               als="einkauf")
        await m.datieren("sales_quotes", antwort["id"], t_angebot)
        await m.datieren("purchase_inquiries", v["einkaufsanfrage"]["id"], t_angebot,
                         felder=("updated_at",))
        v["angebot_id"] = antwort["id"]

    async def vk():
        """Der Verkauf setzt je angebotener Preiszeile den VK (Aufschlag
        ~38 %); nicht angebotene Zeilen bleiben ohne."""
        q = await m.get(f"/api/sales-quotes/{v['angebot_id']}", als="verkauf")
        for item in q["items"]:
            for variante in item.get("variants") or []:
                if variante.get("is_offered") is not False and variante.get("purchase_price_per_1000"):
                    variante["selected_vk_per_1000"] = round(variante["purchase_price_per_1000"] * 1.38, 1)
        await m.put(f"/api/sales-quotes/{q['id']}", als="verkauf", json={
            "items": q["items"], "valid_until": b.frist(t_vk, 30).isoformat(),
            "notes": "Preise je 1.000 Stück, zzgl. Klischeekosten pro Farbe."})
        await b.summen_nachziehen(m, q["id"], ziel=t_vk)

    async def an_kunde():
        await b.versenden(m, "sales_quote", v["angebot_id"], als="verkauf",
                          an=[b.kontakt(m, "kontor")["email"], "s.lehner@kontor-textil.example"],
                          ziel=t_an_kunde)

    for ziel, name, schritt in (
        (t_anfrage, "Verkaufsanfrage Kontor Headerbeutel (mit Druckvorlage)", anfrage),
        (t_ea, "Kontor an den Einkauf", einkauf),
        (t_versand, "Einkaufsanfrage an Weser und Marmara", versenden),
        (t_preise, "Preise Weser und Marmara eingetragen", preise),
        (t_angebot, "Einkaufsanfrage -> Angebot Kontor", angebot),
        (t_vk, "VK je Variante gesetzt", vk),
        (t_an_kunde, "Angebot an Kontor versendet", an_kunde),
    ):
        m.schritt(ziel, name, schritt)
    return v


def freigegeben(m: Motor, alle: dict) -> dict:
    """Sonnenkorn: Papier-Seitenfaltenbeutel, Paketversand fuer 10.000 Stk,
    die 25.000er Staffel liegt ueber der Frei-Haus-Grenze. Freigegeben mit
    10.000 Stk und Laufzettel; bestellt wird erst naechste Woche."""
    v = alle.setdefault("freigegeben", {})
    t_angebot = m.tag(-16, stunde=10)
    t_transport = m.nach(t_angebot, stunde=10, minute=40)
    t_versand = m.nach(t_angebot, stunde=11, minute=30)
    t_freigabe = m.tag(-9, stunde=14)
    t_laufzettel = m.nach(t_freigabe, stunde=15)

    async def angebot():
        item = await b.position(m, "seitenfaltenbeutel", lieferant="weser", menge=10000, vk=58.0, ek=39.0,
                                spec=PAPIERBEUTEL, staffeln=[(25000, 49.0)], lieferzeit=(1, 1),
                                werte={"buendelung": "100er", "aufreisskerbe": False},
                                cliche_costs=85.0)
        v["angebot"] = await b.angebot(m, "sonnenkorn", [item], ziel=t_angebot,
                                       notes="Brötchentüte mit Sichtfenster-Druck.")

    async def transport():
        await m.transportkalkulation(v["angebot"]["id"], auswahl=0, ziel=t_transport)
        await b.summen_nachziehen(m, v["angebot"]["id"], ziel=t_transport)

    async def versenden():
        await b.versenden(m, "sales_quote", v["angebot"]["id"], als="verkauf",
                          an=[b.kontakt(m, "sonnenkorn")["email"]], ziel=t_versand)

    async def freigabe():
        await b.freigabe(m, v["angebot"]["id"], ziel=t_freigabe, auswahl={0: {"selected_quantity": 10000}})

    async def laufzettel():
        woche, _ = b.kw(m.tag(28))
        v["laufzettel"] = await b.laufzettel(m, v["angebot"]["id"], "sonnenkorn", ziel=t_laufzettel,
                                             customer_reference="Bestellung per Telefon (Frau Wessel)",
                                             calendar_week_request=woche, delivery_terms="Paket (DPD)")

    for ziel, name, schritt in (
        (t_angebot, "Angebot Sonnenkorn Papierbeutel", angebot),
        (t_transport, "Transportkalkulation Sonnenkorn (Paket)", transport),
        (t_versand, "Angebot an Sonnenkorn versendet", versenden),
        (t_freigabe, "Sonnenkorn gibt 10.000 Stk frei", freigabe),
        (t_laufzettel, "Laufzettel Sonnenkorn", laufzettel),
    ):
        m.schritt(ziel, name, schritt)
    return v


def angebot_en(m: Motor, alle: dict) -> dict:
    """Van der Linden: englisches Angebot ueber Versandbeutel, Spediteur in
    die Niederlande; ab 25.000 Stk frei Haus."""
    v = alle.setdefault("angebot_en", {})
    t_angebot = m.tag(-15, stunde=9)
    t_transport = m.nach(t_angebot, stunde=9, minute=30)
    t_versand = m.nach(t_angebot, stunde=11)

    async def angebot():
        item = await b.position(
            m, "versandbeutel", lieferant="marmara", menge=10000, vk=89.0, ek=58.0, spec={
                "material": "ldpe", "material_thickness": 60, "material_look": "weiss_opak",
                "print_sides": "one_sided", "color_count": "1", "print_motif": "schriftzug",
                "width": 320, "length": 430, "flap": 50},
            werte={"verschluss": "klebe_permanent", "beschriftungsfeld": False, "buendelung": "lose"},
            staffeln=[(25000, 79.0), (50000, 72.0)], lieferzeit=(1, 1), cliche_costs=90.0)
        v["angebot"] = await b.angebot(m, "vanderlinden", [item], ziel=t_angebot,
                                       notes="Neutral packaging, labels without our company name.")

    async def transport():
        await m.transportkalkulation(v["angebot"]["id"], auswahl=0, ziel=t_transport)
        await b.summen_nachziehen(m, v["angebot"]["id"], ziel=t_transport)

    async def versenden():
        await b.versenden(m, "sales_quote", v["angebot"]["id"], als="verkauf",
                          an=[b.kontakt(m, "vanderlinden")["email"]], ziel=t_versand)

    m.schritt(t_angebot, "Angebot Van der Linden (englisch)", angebot)
    m.schritt(t_transport, "Transportkalkulation Van der Linden (Spediteur NL)", transport)
    m.schritt(t_versand, "Angebot an Van der Linden versendet", versenden)
    return v


def entwurf(m: Motor, alle: dict) -> dict:
    """Bergkräuter: Siegelrandbeutel fuer Teemischungen, noch im Entwurf."""
    v = alle.setdefault("entwurf", {})
    t = m.tag(-3, stunde=16)

    async def angebot():
        item = await b.position(
            m, "siegelrandbeutel", lieferant="shenzhen", menge=20000, vk=118.0, ek=71.0, spec={
                "material": "pet", "material_thickness": 12, "material_look": "matt",
                "print_sides": "two_sided", "color_count": "4", "print_motif": "vollflaechig",
                "width": 90, "length": 140},
            werte={"buendelung": "500er", "aufreisskerbe": True, "kerbe_position": "beidseitig"},
            staffeln=[(50000, 96.0)], lieferzeit=(1, 1), cliche_costs=120.0)
        v["angebot"] = await b.angebot(m, "bergkraeuter", [item], ziel=t,
                                       internal_notes="Verbund PET/PE klären, Muster anfordern.")

    m.schritt(t, "Angebotsentwurf Bergkräuter", angebot)
    return v


def abgelehnt(m: Motor, alle: dict) -> dict:
    """Druckhaus Elbe: Zuschnitte angeboten, der Kunde lehnt ab (Betrieb
    eingestellt) - heute ist der Kunde inaktiv (`stammdaten.abschluss`)."""
    v = alle.setdefault("abgelehnt", {})
    t_angebot = m.tag(-66, stunde=10)
    t_transport = m.nach(t_angebot, stunde=11)
    t_versand = m.nach(t_angebot, stunde=14)
    t_ablehnung = m.nach(t_angebot, werktage=6, stunde=9)

    async def angebot():
        item = await b.position(m, "zuschnitt", lieferant="rhein", menge=20000, vk=34.0, ek=22.0, spec={
            "material": "ldpe", "material_thickness": 30, "material_look": "transparent",
            "width": 500, "length": 700}, werte={"schnitt": "gerade", "blatt_je_paket": 250})
        v["angebot"] = await b.angebot(m, "elbdruck", [item], ziel=t_angebot)

    async def transport():
        """Zuschnitte sind schwer und billig: knapp 200 kg unter der
        Frei-Haus-Grenze - Spediteur mit zwei Europaletten."""
        await m.transportkalkulation(v["angebot"]["id"], auswahl=0, ziel=t_transport)
        await b.summen_nachziehen(m, v["angebot"]["id"], ziel=t_transport)

    async def versenden():
        await b.versenden(m, "sales_quote", v["angebot"]["id"], als="verkauf",
                          an=[b.kontakt(m, "elbdruck")["email"]], ziel=t_versand)

    async def ablehnung():
        await m.put(f"/api/sales-quotes/{v['angebot']['id']}", als="verkauf",
                    json={"status": "rejected",
                          "internal_notes": "Kunde stellt die Beutelfertigung ein (Telefonat Herr Kühn)."})
        await m.datieren("sales_quotes", v["angebot"]["id"], t_ablehnung, felder=("updated_at",))

    m.schritt(t_angebot, "Angebot Druckhaus Elbe", angebot)
    m.schritt(t_transport, "Transportkalkulation Druckhaus Elbe (Spediteur, Palette)", transport)
    m.schritt(t_versand, "Angebot an Druckhaus Elbe versendet", versenden)
    m.schritt(t_ablehnung, "Druckhaus Elbe lehnt ab", ablehnung)
    return v


#: Was beim Duplizieren nicht mitgeht (CLAUDE.md §5.1b, `positionFromQuoteItem`).
_KOPIE_OHNE = {"id", "approved", "selected_quantity", "deliveries", "picked_quantity", "stock_picks",
               "variant_id", "variant_number", "total_price", "unit_price"}


def kopie(m: Motor, alle: dict) -> dict:
    """Nordwind: das Flachbeutel-Angebot vom Sommer als Kopie fuer die
    naechste Saison (Duplizieren, §5.1b) - neue Menge, Entwurf."""
    v = alle.setdefault("kopie", {})
    t = m.tag(-5, stunde=11)

    async def angebot():
        vorlage = await m.get(f"/api/sales-quotes/{alle['beispiel']['angebot']['id']}", als="verkauf")
        items = []
        for item in vorlage["items"]:
            neu = {k: w for k, w in item.items()
                   if k not in _KOPIE_OHNE and not (k.startswith("selected_") and k not in (
                       "selected_material_alt", "selected_print_alt"))}
            neu.update(quantity=25000, price_per_1000=59.8,
                       staffed_prices=[{"quantity": 25000, "price_per_1000": 59.8},
                                       {"quantity": 40000, "price_per_1000": 55.9}])
            items.append(neu)
        v["angebot"] = await b.angebot(m, "nordwind", items, ziel=t,
                                       copied_from_quote_id=vorlage["id"],
                                       notes="Wie Vorauftrag, Saison 2027.")

    m.schritt(t, "Kopie des Nordwind-Angebots (Saison 2027)", angebot)
    return v


def sammelangebot(m: Motor, alle: dict) -> dict:
    """Löwen-Apotheke: zwei Angebote ueber Druckverschlussbeutel werden zu
    einem Sammelangebot zusammengefuehrt (§5.1c) und versendet."""
    v = alle.setdefault("sammelangebot", {})
    t_a = m.tag(-21, stunde=9)
    t_b = m.tag(-20, stunde=10)
    t_b_versand = m.nach(t_b, stunde=15)
    t_kombi = m.tag(-18, stunde=11)
    t_versand = m.nach(t_kombi, stunde=14)

    def dvb(breite, laenge, menge, vk, ek):
        return b.position(m, "druckverschlussbeutel", lieferant="ege", menge=menge, vk=vk, ek=ek,
                          spec={"material": "ldpe", "material_thickness": 50,
                                "material_look": "transparent", "width": breite, "length": laenge},
                          werte={"verschluss": "druckverschluss", "beschriftungsfeld": True,
                                 "buendelung": "100er"}, lieferzeit=(1, 1))

    async def angebot_a():
        v["a"] = await b.angebot(m, "loewenapotheke", [await dvb(60, 80, 100000, 14.9, 8.7)], ziel=t_a,
                                 notes="Tablettenbeutel klein.")

    async def angebot_b():
        v["b"] = await b.angebot(m, "loewenapotheke", [await dvb(120, 170, 50000, 31.5, 19.4)], ziel=t_b,
                                 notes="Beutel für Salben und Tuben.")

    async def b_versenden():
        await b.versenden(m, "sales_quote", v["b"]["id"], als="verkauf",
                          an=[b.kontakt(m, "loewenapotheke")["email"]], ziel=t_b_versand)

    async def kombinieren():
        antwort = await m.post("/api/sales-quotes/combine", als="verkauf",
                               json={"quote_ids": [v["a"]["id"], v["b"]["id"]]})
        await m.datieren("sales_quotes", antwort["id"], t_kombi)
        for quelle in (v["a"], v["b"]):
            await m.datieren("sales_quotes", quelle["id"], t_kombi, felder=("updated_at",))
        v["sammel_id"] = antwort["id"]

    async def versenden():
        await b.versenden(m, "sales_quote", v["sammel_id"], als="verkauf",
                          an=[b.kontakt(m, "loewenapotheke")["email"]], ziel=t_versand)

    for ziel, name, schritt in (
        (t_a, "Angebot Löwen-Apotheke (klein)", angebot_a),
        (t_b, "Angebot Löwen-Apotheke (groß)", angebot_b),
        (t_b_versand, "Angebot Löwen (groß) versendet", b_versenden),
        (t_kombi, "Sammelangebot Löwen-Apotheke", kombinieren),
        (t_versand, "Sammelangebot an Löwen versendet", versenden),
    ):
        m.schritt(ziel, name, schritt)
    return v


def anlegen(m: Motor, alle: dict) -> None:
    for vorgang in (anfrage_offen, im_einkauf, hauptweg, freigegeben, angebot_en, entwurf,
                    abgelehnt, kopie, sammelangebot):
        vorgang(m, alle)
