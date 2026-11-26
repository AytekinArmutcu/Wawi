"""Was das Laufzettel-PDF ueber den Laufzettel hinaus braucht (CLAUDE.md 5.13).

Das PDF folgt der Word-Vorlage des Betreibers ("Laufzettel Kundenauftrag").
Der Laufzettel selbst (`running_sheets`) traegt die vereinbarten Angaben; was
die Vorlage darueber hinaus zeigt, wird hier **beim Lesen** zusammengesucht und
nirgends gespeichert:

* ``betreuer``: Kuerzel des Mitarbeiters, der den Laufzettel angelegt hat
  (`created_by`, CLAUDE.md 5.11);
* ``neukunde``: "NK" unter der Kundennummer;
* ``bestellungen``: Lieferanten und Nummern der Bestellungen zum Angebot
  (Feld "SIP/Charge");
* ``positionen``: je Laufzettel-Artikel die Angebotsposition (Masse,
  Artikelnummer), ``None`` ohne sichere Zuordnung;
* ``lieferzeit``, ``klischee_anzahl``, ``klischee_kosten``, ``frei_haus``,
  ``fracht``, ``anlieferzeiten``, ``zahlungsbedingungen``.

Der Renderer (`PDFService.generate_running_sheet_html`) rechnet nichts selbst,
er formatiert und escaped nur.
"""
from __future__ import annotations

from datetime import datetime, timezone

from utils.format import vertreter_kuerzel
from utils.laufzettel import name_ohne_masse
from utils.liefertermine import lieferzeit_spanne
from utils.pricing import resolve_cliche_multiplier, selected_variant, sum_cliche

from .business import zahlungsart_text
from .pricing import belegfracht, load_cliche_multipliers
from .verkaeufer import verkaeufer_des_angebots

#: Lieferzeit-Felder, die die freigegebene Variante ueber die Position legt -
#: dieselben, die `convert-to-purchase-order` aus ihr uebernimmt.
LIEFERZEIT_FELDER = ("delivery_time_min", "delivery_time_max",
                     "supplier_delivery_time_min", "supplier_delivery_time_max")

#: Eine AB in diesem Status ist kein frueherer Auftrag.
KEIN_AUFTRAG = ("cancelled",)

#: Eine Bestellung in diesem Status steht nicht im Feld "SIP/Charge".
KEINE_BESTELLUNG = ("cancelled",)


def _text(wert) -> str:
    return str(wert).strip() if wert not in (None, "") else ""


def freigegebene_positionen(angebot: dict | None) -> list:
    """Die Positionen, aus denen der Laufzettel seine Artikel vorbelegt.

    Wie `RunningSheetModal` (``item.approved !== false``): eine Position ohne
    das Feld zaehlt mit, nur ausdruecklich abgewaehlte nicht.
    """
    return [p for p in (angebot or {}).get("items") or []
            if isinstance(p, dict) and p.get("approved") is not False]


def zuordnen(artikel: list, positionen: list) -> list:
    """Je Laufzettel-Artikel die Angebotsposition, oder ``None``.

    Der Laufzettel fuehrt keinen Verweis auf die Position. Die Vorbelegung
    legt die Artikel aber in der Reihenfolge der freigegebenen Positionen an.
    Deshalb gilt zuerst die Position an derselben Stelle - aber nur, wenn der
    Name noch passt (gleich, oder der Laufzettel-Name beginnt mit dem
    Produktnamen). Sonst die **einzige** Position mit genau diesem Namen.
    Geraten wird nicht: ohne sichere Zuordnung bleibt die Zeile ohne Masse und
    Artikelnummer.
    """
    namen = [_text(p.get("article_name")) for p in positionen]
    ergebnis = []
    for i, eintrag in enumerate(artikel or []):
        name = name_ohne_masse(eintrag.get("article_name") if isinstance(eintrag, dict) else "")
        treffer = None
        if i < len(positionen) and namen[i] and (name == namen[i] or name.startswith(namen[i])):
            treffer = positionen[i]
        else:
            gleich = [p for p, n in zip(positionen, namen) if n and n == name]
            if len(gleich) == 1:
                treffer = gleich[0]
        ergebnis.append(treffer)
    return ergebnis


def mit_freigegebener_variante(position: dict) -> dict:
    """Die Position mit den Lieferzeiten der freigegebenen Variante.

    Dieselbe Variante wie in Rechnung und Bestellung (`utils.pricing.selected_variant`);
    ohne Varianten oder ohne passende bleiben die Felder der Position.
    """
    variante = selected_variant(position) or {}
    ergebnis = dict(position)
    for feld in LIEFERZEIT_FELDER:
        if variante.get(feld) is not None:
            ergebnis[feld] = variante[feld]
    return ergebnis


def betreuer_kuerzel(nutzer: dict | None) -> str:
    """Das Kuerzel des Betreuers - dasselbe wie in den Beleguebersichten
    („Torben Andreas" -> „TOA", `utils/format.vertreter_kuerzel`). Bis
    2026-11-25 stand hier „TA" aus je einem Buchstaben."""
    return vertreter_kuerzel(nutzer)


def _zeitpunkt(wert) -> datetime | None:
    """Ein gespeicherter Zeitpunkt (datetime oder ISO-Text) mit Zeitzone."""
    if isinstance(wert, datetime):
        return wert if wert.tzinfo else wert.replace(tzinfo=timezone.utc)
    if isinstance(wert, str) and wert.strip():
        try:
            zeit = datetime.fromisoformat(wert.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return zeit if zeit.tzinfo else zeit.replace(tzinfo=timezone.utc)
    return None


async def ist_neukunde(db, kunde: dict | None, quote_id: str | None, stichtag) -> bool:
    """"NK" auf dem Laufzettel: Interessent, oder noch kein frueherer Auftrag.

    Ein frueherer Auftrag ist eine AB des Kunden zu einem **anderen** Angebot,
    angelegt vor dem Laufzettel (``stichtag``), nicht storniert. `created_at`
    liegt je nach Erzeuger als Datum oder als Text vor (CLAUDE.md 5.10); ein
    Vergleich in der Abfrage saehe nur eine der beiden Arten, deshalb wird in
    Python verglichen. Eine AB ohne lesbares Datum zaehlt als frueher - sie
    gibt es, nur das Datum fehlt.

    Ohne Kunden (geloeschtes Angebot) gibt es kein "NK": unbekannt ist nicht neu.
    """
    if not kunde:
        return False
    if _text(kunde.get("customer_type")).lower() == "interessent":
        return True
    grenze = _zeitpunkt(stichtag)
    async for ab in db.order_confirmations.find(
            {"customer_id": kunde.get("id")},
            {"_id": 0, "created_at": 1, "sales_quote_id": 1, "status": 1}):
        if quote_id and ab.get("sales_quote_id") == quote_id:
            continue
        if ab.get("status") in KEIN_AUFTRAG:
            continue
        angelegt = _zeitpunkt(ab.get("created_at"))
        if angelegt is None or grenze is None or angelegt < grenze:
            return False
    return True


async def bestellungen_zum_angebot(db, quote_id: str | None) -> list:
    """Lieferanten und Nummern der Bestellungen zum Angebot, fuer "SIP/Charge".

    ``[{"lieferant": "AS Plastik", "nummern": ["BEST-2026-00012"]}]``, je
    Lieferant eine Zeile, nach der ersten Nummer sortiert. Eine stornierte
    Bestellung zaehlt nicht. Ist eine in einer Sammelbestellung aufgegangen
    (`merged_into`), steht deren Nummer da - unter der wird bestellt.
    """
    if not quote_id:
        return []
    bestellungen = []
    async for bestellung in db.purchase_orders.find(
            {"sales_quote_id": quote_id},
            {"_id": 0, "id": 1, "order_number": 1, "supplier_id": 1, "supplier_name": 1,
             "status": 1, "merged_into": 1}):
        if bestellung.get("status") in KEINE_BESTELLUNG:
            continue
        bestellungen.append(bestellung)

    ziele = {b["merged_into"] for b in bestellungen if b.get("merged_into")}
    sammel = {}
    if ziele:
        async for ziel in db.purchase_orders.find(
                {"id": {"$in": sorted(ziele)}},
                {"_id": 0, "id": 1, "order_number": 1, "supplier_id": 1, "supplier_name": 1}):
            sammel[ziel["id"]] = ziel

    lieferanten_ids = sorted({b.get("supplier_id") for b in [*bestellungen, *sammel.values()]
                              if b.get("supplier_id") and not _text(b.get("supplier_name"))})
    stamm = {}
    if lieferanten_ids:
        async for lieferant in db.suppliers.find(
                {"id": {"$in": lieferanten_ids}}, {"_id": 0, "id": 1, "name": 1}):
            stamm[lieferant["id"]] = _text(lieferant.get("name"))

    gruppen: dict[str, list] = {}
    for bestellung in bestellungen:
        quelle = sammel.get(bestellung.get("merged_into")) or bestellung
        name = _text(quelle.get("supplier_name")) or stamm.get(quelle.get("supplier_id"), "")
        nummer = _text(quelle.get("order_number"))
        nummern = gruppen.setdefault(name, [])
        if nummer and nummer not in nummern:
            nummern.append(nummer)
    zeilen = [{"lieferant": name, "nummern": sorted(nummern)} for name, nummern in gruppen.items()]
    return sorted(zeilen, key=lambda z: (z["nummern"][:1] or ["~"], z["lieferant"]))


_NUTZER_FELDER = {"_id": 0, "first_name": 1, "last_name": 1, "email": 1, "geloescht_am": 1}


async def _nutzer_zu(db, kennung):
    """Der Zugang zu einer Nutzer-ID, Altbestand ueber die E-Mail-Adresse
    (CLAUDE.md 5.11); nur Text, nie ein Operator in die Query."""
    if not isinstance(kennung, str) or not kennung:
        return None
    return (await db.users.find_one({"id": kennung}, _NUTZER_FELDER)
            or await db.users.find_one({"email": kennung}, _NUTZER_FELDER))


async def _verkaeufer_als_nutzer(db, angebot: dict | None):
    """Der wirksame Verkaeufer des Angebots als Zugang, ``None`` ohne Angebot,
    ohne Verkaeufer oder fuer einen pseudonymisierten Zugang."""
    if not angebot:
        return None
    nutzer = await _nutzer_zu(db, await verkaeufer_des_angebots(db, angebot))
    if not nutzer or nutzer.get("geloescht_am"):
        return None
    return nutzer


async def laufzettel_pdf_kontext(db, sheet: dict) -> dict:
    """Kontext fuer `PDFService.generate_running_sheet_html` (CLAUDE.md 5.13).

    * ``betreuer``: Kuerzel des wirksamen Verkaeufers des Angebots
      (`helpers.verkaeufer.verkaeufer_des_angebots`), sonst des Anlegers des
      Laufzettels (seit 2026-11-26; vorher immer der Anleger);
    * ``positionen``: `zuordnen` ueber die freigegebenen Positionen des Angebots;
    * ``lieferzeit``: `utils.liefertermine.lieferzeit_spanne` ueber dieselben
      Positionen, mit den Werten der freigegebenen Variante - **nicht**
      ``delivery_time`` des Laufzettels, das sind die Anlieferzeiten;
    * ``klischee_anzahl``: Summe der Klischee-Faktoren der Positionen mit
      Klischeekosten (`resolve_cliche_multiplier`), ``klischee_kosten``:
      `sum_cliche` (Grundbetrag x Faktor, CLAUDE.md 5.4); beide ``None`` ohne;
    * ``frei_haus``: Kundenkennzeichen `frei_haus` (ein Hinweis fuers Lager,
      CLAUDE.md 5.6b); ``fracht``: was dem Angebot an Fracht zu berechnen ist
      (`belegfracht`, Freigrenze eingerechnet), ``None`` ohne;
    * ``anlieferzeiten``: ``delivery_time`` des Laufzettels, sonst
      `delivery_times` des Kunden (Laufzettel vor Kundenstamm);
    * ``zahlungsbedingungen``: der Text des Laufzettels, sonst die
      Zahlungsbedingung des Kunden (`zahlungsart_text`);
    * ``kunden_nr``/``angebots_nr``: Laufzettel, sonst Kunde bzw. Angebot.
    """
    quote_id = sheet.get("quote_id")
    angebot = None
    if quote_id:
        angebot = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})

    kunde = None
    if angebot and angebot.get("customer_id"):
        kunde = await db.customers.find_one(
            {"id": angebot["customer_id"]},
            {"_id": 0, "id": 1, "customer_type": 1, "customer_number": 1, "frei_haus": 1,
             "delivery_times": 1, "payment_terms": 1})

    # Betreuer ist der **wirksame Verkaeufer des Angebots** (seit 2026-11-26,
    # Entscheidung des Betreibers; dieselbe Regel wie Liste und Angebots-PDF,
    # `helpers.verkaeufer`). Abgeleitet beim Drucken, nichts am Laufzettel
    # gespeichert (CLAUDE.md 5.13). Laesst sich das Angebot oder sein
    # Verkaeufer nicht aufloesen (Altbestand, pseudonymisierter Zugang), gilt
    # wie bisher der Anleger des Laufzettels.
    nutzer = await _verkaeufer_als_nutzer(db, angebot)
    angelegt_von = sheet.get("created_by")
    if nutzer is None and angelegt_von:
        nutzer = await _nutzer_zu(db, angelegt_von)

    positionen = freigegebene_positionen(angebot)
    multiplikatoren = await load_cliche_multipliers(db)
    mit_klischee = [p for p in positionen if _zahl(p.get("cliche_costs")) > 0]
    klischee_anzahl = sum(resolve_cliche_multiplier(p.get("color_count"), multiplikatoren)
                          for p in mit_klischee)
    klischee_kosten = sum_cliche(mit_klischee, multiplikatoren)

    fracht = await belegfracht(db, angebot) if angebot else 0.0

    return {
        "betreuer": betreuer_kuerzel(nutzer),
        "neukunde": await ist_neukunde(db, kunde, quote_id,
                                       sheet.get("created_at") or sheet.get("date")),
        "kunden_nr": _text(sheet.get("customer_number")) or _text((kunde or {}).get("customer_number")),
        "angebots_nr": _text(sheet.get("quote_number")) or _text((angebot or {}).get("quote_number")),
        "bestellungen": await bestellungen_zum_angebot(db, quote_id),
        "positionen": zuordnen(sheet.get("articles") or [], positionen),
        "lieferzeit": lieferzeit_spanne([mit_freigegebener_variante(p) for p in positionen]),
        "klischee_anzahl": klischee_anzahl or None,
        "klischee_kosten": klischee_kosten or None,
        "frei_haus": bool((kunde or {}).get("frei_haus")),
        "fracht": fracht or None,
        "anlieferzeiten": _text(sheet.get("delivery_time")) or _text((kunde or {}).get("delivery_times")),
        "zahlungsbedingungen": zahlungsart_text(
            _text(sheet.get("payment_terms")) or (kunde or {}).get("payment_terms")),
    }


def _zahl(wert) -> float:
    try:
        return float(wert or 0)
    except (TypeError, ValueError):
        return 0.0


async def laufzettel_pdf_html(db, sheet: dict) -> str:
    """HTML des Laufzettel-PDFs (CLAUDE.md 5.13) - fuer alle Abrufwege.

    Die Vorlage folgt der Word-Vorlage des Betreibers: schwarz-weiss, ohne
    Logo und ohne Fusszeile, deshalb ohne Firmendaten. Was ueber den
    Laufzettel hinaus darauf steht (Betreuer, NK, Bestellungen, Masse,
    Lieferzeit, Klischee, Fracht), sucht `laufzettel_pdf_kontext` zusammen.

    Liegt seit 2026-11-11 hier statt in `routes/sales.py`: auch die Pickliste
    (`routes/logistics.py`, Modul `logistics`) baut den Laufzettel darueber,
    ohne ein zweites Layout und ohne Import quer zwischen den Fachroutern.
    """
    from services import pdf_service

    kontext = await laufzettel_pdf_kontext(db, sheet)
    return pdf_service.generate_running_sheet_html(sheet, kontext)


def laufzettel_dateiname(sheet: dict) -> str:
    """Dateiname des Laufzettel-PDFs, gleich fuer alle Abrufwege."""
    return f"Laufzettel_{sheet.get('quote_number') or sheet.get('id', 'unknown')}.pdf"
