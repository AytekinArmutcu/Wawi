"""
Feldfilter fuer PUT-Endpunkte (AUDIT.md #4).

Mehrere Endpunkte nahmen den Rumpf als rohes ``dict`` entgegen und schrieben
ihn unveraendert per ``$set`` in die Datenbank::

    async def update_invoice(invoice_id: str, invoice_data: dict, ...):
        await db.invoices.update_one({"id": invoice_id}, {"$set": invoice_data})

Damit war **jedes** Feld beschreibbar, auch die, die es nie sein duerfen:
``id`` (Beleg unauffindbar machen), ``invoice_number`` (Nummernkreis
aushebeln), ``status: "paid"`` (am Zahlungsweg vorbei), ``datev_exported_at``
(Beleg aus dem Buchungsstapel verstecken oder doppelt exportieren),
``approved`` (Freigabe ohne Freigabe).

**Gefiltert, nicht abgelehnt.** Die Oberflaeche schickt an mehreren Stellen das
*ganze* Objekt zurueck (``{...quote, items, ...totals}`` in
`AddPositionModal`, `ApprovalModal`, den Detailseiten). Ein 422 auf unbekannte
Felder braeche das Bearbeiten sofort. Fuer die Sicherheit macht es keinen
Unterschied: was nicht auf der Liste steht, erreicht das ``$set`` nicht.

Die Liste entsteht als **Modellfelder minus Sperrliste**. So ist ein neu
ergaenztes Feld automatisch bearbeitbar, und der sicherheitsrelevante Teil -
die Sperrliste - steht kurz und explizit da, wo man ihn pruefen kann. Felder,
die es im Modell gar nicht gibt (``datev_exported_at``), fallen ohne
Zusatzregel heraus.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from fastapi import HTTPException
from pydantic import ValidationError

#: Diese Felder setzt in jedem Beleg der Server, nie der Client.
GEMEINSAM_GESPERRT = frozenset({
    "id", "created_at", "created_by", "created_by_name", "updated_at",
})

#: Nummernkreise, Herkunftsangaben und Freigabe. Alles davon hat entweder einen
#: eigenen Endpunkt oder entsteht bei der Anlage (CLAUDE.md 5.1b, 5.1c, 5.3).
QUOTE_GESPERRT = GEMEINSAM_GESPERRT | {
    "quote_number", "project_number",
    "sales_inquiry_id", "purchase_inquiry_id",
    "copied_from_quote_id", "copied_from_quote_number", "vorherige_bestellungen",
    "merged_into", "merged_from", "status_vor_zusammenfuehrung",
    "approved", "approved_by", "approved_at",
    "seller_name",            # beim Lesen ergaenzt, nie gespeichert
}

CONFIRMATION_GESPERRT = GEMEINSAM_GESPERRT | {
    "confirmation_number", "project_number",
    "purchase_order_id", "order_number",
    "sales_quote_id", "quote_number",
    "audit_log",              # schreibt der Endpunkt selbst
    "vorkasse_paid", "vorkasse_paid_date",
    # Der Verkaeufer der AB folgt dem Angebot und wird hier nicht geaendert
    # (2026-11-26, CLAUDE.md 5.11); der Name ist ohnehin nur Anzeige.
    "seller_id", "seller_name",
}

#: Bei der Rechnung ist die Liste am laengsten, weil fast jeder Zustand einen
#: eigenen Weg hat: Zahlungen, Skonto, Storno, Gutschriften, Vorkasse.
INVOICE_GESPERRT = GEMEINSAM_GESPERRT | {
    "invoice_number", "invoice_type",
    "status",                                   # PUT /invoices/{id}/status
    "storno_of_invoice_id", "storno_of_invoice_number",
    "storno_invoice_id", "storno_invoice_number", "is_storno",
    "paid_date", "paid_amount", "skonto_applied", "skonto_amount",
    "payments", "applied_credit_note_ids",
    # Vorkasse setzt allein `POST /invoices/{id}/mark-vorkasse`, das Betrag,
    # Deckung und Vorzustand prueft. `create-final-invoice` liest
    # `vorkasse_amount` als bereits gezahlten Betrag - ueber PUT gesetzt,
    # entstand eine Schlussrechnung mit einer Zahlung, die nie einging
    # (AUDIT.md #60). Beide Felder: `is_vorkasse` allein genuegte nicht, eine
    # Rechnung mit echter Teil-Vorkasse bleibt bearbeitbar, und ihr Betrag
    # liesse sich sonst nachtraeglich aufblaehen.
    "is_vorkasse", "vorkasse_amount",
    "vorkasse_invoice_id", "vorkasse_invoice_number",
    "is_final_invoice", "final_amount", "vorkasse_difference",
    "order_confirmation_id", "order_confirmation_number",
    "sales_quote_id", "quote_number", "order_number", "freight_id",
    "pdf_generated", "zugferd_generated",
}

#: Status, in die ein Angebot **nicht** per PUT wechseln darf: daran haengen
#: Folgeschritte. `convert-to-purchase-order` laesst nur `approved` und
#: `ordered` durch (routes/sales.py) - wer den Status frei setzen koennte,
#: umginge die Freigabe samt Aufloesung der Alternativen.
QUOTE_GESCHUETZTE_STATUS = frozenset({"approved", "ordered", "merged"})


#: Die Einkaufsanfrage (AUDIT.md #76): Nummern und die Verknuepfung zur
#: Verkaufsanfrage entstehen bei der Anlage bzw. Umwandlung.
INQUIRY_GESPERRT = GEMEINSAM_GESPERRT | {
    "inquiry_number", "project_number",
    "sales_inquiry_id", "sales_inquiry_number", "folder_name",
}


def filter_update(payload: Mapping[str, Any], model, gesperrt: Iterable[str]) -> dict:
    """Nur bekannte, nicht gesperrte Modellfelder uebernehmen."""
    erlaubt = set(model.model_fields) - set(gesperrt)
    return {k: v for k, v in payload.items() if k in erlaubt}


def validiere_gegen(model, bestand: Mapping[str, Any], daten: Mapping[str, Any]) -> None:
    """422 **vor** dem Schreiben, wenn die geaenderten Felder den Beleg
    unlesbar machten (AUDIT.md #76).

    Die `dict`-Endpunkte prueften Schluessel, aber keine Werte. Was
    geschrieben war, musste spaeter durch ein `response_model` - und fiel dort
    mit 500: eine Menge als Text, eine Kundennummer als Objekt. Bei den
    Anfragen riss ein einziger solcher Beleg die ganze Uebersicht mit.

    Gemeldet werden nur Fehler an Feldern, die **dieser** Aufruf aendert. Ein
    Altbeleg, der schon vorher nicht ganz zum Modell passt, bleibt damit
    speicherbar, solange man die kaputte Stelle nicht anfasst - sonst liesse
    sich an ihm gar nichts mehr aendern, auch nicht die Reparatur.
    """
    try:
        model(**{**dict(bestand), **dict(daten)})
    except ValidationError as fehler:
        eigene = [f for f in fehler.errors() if f.get("loc") and f["loc"][0] in daten]
        if eigene:
            raise HTTPException(status_code=422, detail=[
                {"loc": list(f["loc"]), "msg": f["msg"]} for f in eigene[:5]])


def assert_status_transition(payload: Mapping[str, Any], vorhanden: Mapping[str, Any],
                             geschuetzt: Iterable[str], beleg: str = "Beleg") -> None:
    """Verbietet den Wechsel **in** einen geschuetzten Status.

    Bewusst nur der Wechsel: die Oberflaeche schickt an mehreren Stellen das
    ganze Objekt zurueck, also auch den unveraenderten aktuellen Status. Ein
    Vergleich auf Gleichheit statt auf Zugehoerigkeit wuerde das Bearbeiten
    eines freigegebenen Angebots grundlos blockieren.
    """
    neu = payload.get("status")
    if neu is None or neu == vorhanden.get("status"):
        return
    if neu in set(geschuetzt):
        raise HTTPException(
            status_code=409,
            detail=(f"Status '{neu}' laesst sich nicht direkt setzen - "
                    f"dafuer gibt es den eigenen Weg am {beleg}."),
        )


#: Was Produktionsplan (Teillieferungen), Wareneingang (Ist-Menge, an die
#: Logistik), Musterlager und Abweichungsmail an eine **Bestellposition**
#: schreiben (CLAUDE.md 5.5a). Bis auf ``deliveries`` kennt ``QuoteItem`` keines
#: davon - `bewahre_serverfelder` bewahrt sie deshalb beim ``PUT``.
#: `ohne_wareneingang` nimmt sie aus einer kopierten Position heraus (die
#: Nachproduktion, `warehouse.create_reorder`); `tests/test_bestellsumme_eine_quelle.py`
#: hält die Liste gegen jeden Schreiber ``items.<i>.<feld>``.
WARENEINGANG_FELDER = (
    "deliveries", "delivered_quantity", "ready_for_incoming",
    "received_quantity", "received_at", "sample_quantity", "sent_to_logistics",
    "deviation_email_sent", "deviation_email_sent_at",
)


def ohne_wareneingang(position: Mapping[str, Any]) -> dict:
    """Kopie einer Bestellposition ohne ihren Wareneingang
    (`WARENEINGANG_FELDER`): sie kommt wie eine frische Position in
    Produktionsplan und Wareneingang."""
    return {k: v for k, v in position.items() if k not in WARENEINGANG_FELDER}


def bewahre_serverfelder(neu: Iterable[Any], alt: Iterable[Mapping[str, Any]], model,
                         zuordnung: list | None = None) -> list:
    """Positionen aus dem Rumpf, ergaenzt um die Felder, die das Modell nicht kennt.

    **Warum (AUDIT.md #61).** ``PurchaseOrderUpdate.items`` ist als
    ``List[QuoteItem]`` typisiert. Der Wareneingang, der Produktionsplan und
    das Musterlager schreiben aber Felder an die Bestellposition, die
    ``QuoteItem`` gar nicht kennt: ``received_quantity``, ``sent_to_logistics``,
    ``sample_quantity``, ``delivered_quantity``, ``quote_position_number``,
    ``sales_price_per_1000`` und weitere. Pydantic verwirft Unbekanntes, und der
    Endpunkt schrieb danach das **ganze** Array zurueck. Jedes Speichern der
    Bestellung - die Oberflaeche schickt beim Schmuecken einer Position
    ``{...order, items}`` - loeschte damit still die Ist-Menge, die Mustermenge
    und das Logistik-Kennzeichen.

    **Die Regel:** Was das Modell nicht kennt, kann der Client nicht setzen -
    Pydantic hat es schon verworfen. Also bleibt es, wie es war. Bewusst ohne
    feste Feldliste: jeder neue Schreiber an der Position (etwa ein weiterer
    Wareneingangs-Schritt) ist damit automatisch geschuetzt, statt erst in eine
    Liste eingetragen werden zu muessen, die sonst veraltet. Welche Felder es
    heute sind, nennt `WARENEINGANG_FELDER` - die Liste braucht, wer eine
    Position **kopiert** (`ohne_wareneingang`), nicht diese Funktion.

    **Zuordnung.** Hat der Client eine ID mitgeschickt, zaehlt nur die: eine
    unbekannte ID ist eine neue Position und erbt nichts. Ohne ID - die
    Schnellanlage legt Positionen ohne ID an, und ``QuoteItem`` wuerfelt dann
    beim Parsen eine neue - wird ueber die **Positionsnummer** zugeordnet.
    Das ist derselbe Schluessel, ueber den der Wareneingang seine Positionen
    selbst findet (``purchase_order_id`` + ``position_number``, CLAUDE.md 5.5a).
    Zwei Sperren dabei: die Nummer muss im Bestand eindeutig sein, und eine
    Position, deren ID ein anderer Eintrag des Rumpfs ausdruecklich
    beansprucht, wird nicht ein zweites Mal vergeben.

    Felder, die das Modell **kennt**, bleiben unberuehrt: dort gilt, was der
    Client schickt.

    ``zuordnung`` (eine Liste, optional): bekommt je Ergebnis-Position die
    gespeicherte, der sie zugeordnet wurde, sonst ``None`` - in derselben
    Reihenfolge. Damit vergleicht der Aufrufer mit genau der Position, deren
    Felder hier bewahrt wurden (`PUT /purchase-orders`: hat sich die
    Spezifikation geaendert, CLAUDE.md 5.5d).
    """
    bekannt = set(model.model_fields)
    alt_liste = [a for a in (alt or []) if isinstance(a, Mapping)]
    nach_id = {a["id"]: a for a in alt_liste if a.get("id")}

    eintraege = []
    for item in neu or []:
        if hasattr(item, "model_dump"):
            daten = item.model_dump()
            id_geschickt = "id" in item.model_fields_set
        else:
            # Dieselbe Regel wie beim Modell: Unbekanntes aus dem Rumpf zaehlt
            # nicht, es kommt ausschliesslich aus dem Bestand.
            daten = {k: v for k, v in dict(item).items() if k in bekannt}
            id_geschickt = bool(daten.get("id"))
        eintraege.append((daten, id_geschickt))

    beansprucht = {d.get("id") for d, geschickt in eintraege if geschickt}
    frei = [a for a in alt_liste if not (a.get("id") and a["id"] in beansprucht)]
    nummern = [a.get("position_number") for a in frei]
    nach_nummer = {
        a.get("position_number"): a for a in frei
        if a.get("position_number") is not None
        and nummern.count(a.get("position_number")) == 1
    }

    ergebnis = []
    for daten, id_geschickt in eintraege:
        if id_geschickt:
            vorher = nach_id.get(daten.get("id"))
        else:
            # `pop`: jede alte Position genau einmal - zwei neue Eintraege mit
            # derselben Nummer teilen sich nicht eine Ist-Menge.
            vorher = nach_nummer.pop(daten.get("position_number"), None)
            if vorher is not None and vorher.get("id"):
                # Die Position behaelt ihre Identitaet, statt bei jedem
                # Speichern eine neue zufaellige ID zu bekommen.
                daten["id"] = vorher["id"]

        if vorher is not None:
            for feld, wert in vorher.items():
                if feld not in bekannt and feld != "_id":
                    daten[feld] = wert
        ergebnis.append(daten)
        if zuordnung is not None:
            zuordnung.append(vorher)
    return ergebnis


#: Felder, die an einer AB-Position ausschliesslich `pick-stock` schreibt -
#: per `$inc`/`$push` (AUDIT.md #6). Aus ihnen rechnet die naechste
#: Auslagerung die noch offene Menge.
AB_ENTNAHME_FELDER = ("picked_quantity", "stock_picks")


def bewahre_entnahmen(neu: Iterable[Any], alt: Iterable[Mapping[str, Any]]) -> list:
    """AB-Positionen aus dem Rumpf, die Entnahmefelder aus dem Bestand.

    **Warum (AUDIT.md #62).** `PUT /order-confirmations/{id}` schrieb die
    Positionen als rohe Liste ins `$set`. `picked_quantity` und `stock_picks`
    waren damit frei setzbar - und `pick-stock` rechnet die offene Menge genau
    daraus. Wer `picked_quantity` auf 0 setzte, bekam dieselbe Lagerware ein
    zweites Mal. Das passierte auch ohne Absicht: die Detailseite schickt beim
    Entfernen einer Position das ganze Objekt zurueck, mit dem Stand von vor
    einer inzwischen gelaufenen Auslagerung.

    * Bekannte Position (gleiche `id`): die Entnahmefelder kommen aus dem
      Bestand, was der Rumpf dazu sagt, zaehlt nicht.
    * Neue Position, oder eine `id` zum zweiten Mal im Rumpf: ohne
      Entnahmefelder - sie ist noch nicht ausgelagert.
    * **Eine bereits ausgelagerte Position darf nicht verschwinden.** Sonst
      liesse sie sich loeschen und neu anlegen; mit neuer `id` gaelte sie als
      nicht entnommen, und die Ware ginge ein zweites Mal aus dem Lager.

    Zugeordnet wird nur ueber die `id`. `pick-stock` findet seine Position
    ebenfalls nur darueber - eine Position ohne `id` kann nie ausgelagert
    worden sein.
    """
    alt_nach_id = {a["id"]: a for a in (alt or []) if isinstance(a, Mapping) and a.get("id")}
    gesehen: set = set()
    ergebnis = []
    for item in neu or []:
        if not isinstance(item, Mapping):
            raise HTTPException(status_code=422, detail="items: jede Position muss ein Objekt sein")
        daten = dict(item)
        pid = daten.get("id")
        vorher = alt_nach_id.get(pid) if pid not in gesehen else None
        for feld in AB_ENTNAHME_FELDER:
            if vorher is not None and feld in vorher:
                daten[feld] = vorher[feld]
            else:
                daten.pop(feld, None)
        if vorher is not None:
            gesehen.add(pid)
        ergebnis.append(daten)

    for pid, vorher in alt_nach_id.items():
        menge = int(vorher.get("picked_quantity") or 0)
        if pid not in gesehen and menge > 0:
            stueck = f"{menge:,}".replace(",", ".")
            raise HTTPException(status_code=409, detail=(
                f"„{vorher.get('article_name') or 'Position'}“ ist bereits aus dem Lager "
                f"ausgelagert ({stueck} Stk.) und laesst sich nicht mehr entfernen. "
                f"Eine Korrektur geht ueber den Lagerbestand."))
    return ergebnis


def entnahme_bedingung(alt: Iterable[Mapping[str, Any]]) -> list:
    """Filterteile, die den gelesenen Entnahmestand jeder Position festhalten.

    Das `$set` auf `items` ersetzt das ganze Array. Laeuft zwischen Lesen und
    Schreiben eine Auslagerung (`$inc` auf `picked_quantity`), ginge sie
    verloren. Mit diesen Bedingungen im Filter trifft das Schreiben dann
    nichts, und der Aufrufer meldet 409 statt die Entnahme zu ueberschreiben.
    """
    return [
        {"items": {"$elemMatch": {"id": a["id"], "picked_quantity": a.get("picked_quantity")}}}
        for a in (alt or []) if isinstance(a, Mapping) and a.get("id")
    ]


def kunden_artikelnummern_pruefen(items) -> None:
    """Die Kunden-Artikelnummer jeder Position bereinigen, in-place.

    Fuer die Endpunkte mit freiem ``dict``-Rumpf (`PUT` von Angebot, AB und
    Rechnung, CLAUDE.md 5.15, 5.6d): dort laeuft keine Modellpruefung, die den
    Wert kuerzen koennte. Aussen bereinigt, leer wird ``None``, zu lang oder
    kein Text gibt 422 mit dem Feldpfad (`models.sales.kunden_artikelnummer`).
    """
    from models.sales import kunden_artikelnummer

    for nr, item in enumerate(items or []):
        if not isinstance(item, dict) or "customer_article_number" not in item:
            continue
        try:
            item["customer_article_number"] = kunden_artikelnummer(item["customer_article_number"])
        except ValueError as fehler:
            raise HTTPException(status_code=422, detail=[
                {"loc": ["items", nr, "customer_article_number"], "msg": str(fehler)}])


def angebotene_spezifikation_bewahren(items, bestand=None) -> None:
    """``offered_spec`` jeder Angebotsposition festhalten, in-place
    (Preis je Kombination, CLAUDE.md 5.1/5.4).

    Die Freigabe (`ApprovalModal`) sichert die urspruengliche Hauptauswahl
    **einmal** in ``offered_spec``, bevor sie die gewaehlte Alternative in die
    Hauptfelder schreibt. Danach gilt die gespeicherte:

    * Traegt die gespeicherte Position (gleiche ``id``) schon ein
      ``offered_spec``, bleibt es - egal, was der Rumpf schickt, auch ``null``
      oder gar nichts (die Detailseite schickt das ganze Angebot zurueck).
    * Sonst wird ein mitgeschicktes ``offered_spec`` geprueft: nur ein Objekt
      mit den sieben Spezifikationsfeldern, Werte mit den Typen der
      Hauptfelder (`models.sales.AngeboteneSpezifikation`), sonst 422 mit dem
      Feldpfad. Gespeichert werden die geschickten Schluessel.
    """
    from models.sales import AngeboteneSpezifikation

    alt = {a["id"]: a.get("offered_spec") for a in (bestand or [])
           if isinstance(a, Mapping) and a.get("id")}
    for nr, item in enumerate(items or []):
        if not isinstance(item, dict):
            continue
        gespeichert = alt.get(item.get("id"))
        if isinstance(gespeichert, Mapping):
            item["offered_spec"] = dict(gespeichert)
            continue
        wert = item.get("offered_spec")
        if wert is None:
            continue
        if not isinstance(wert, Mapping):
            raise HTTPException(status_code=422, detail=[
                {"loc": ["items", nr, "offered_spec"],
                 "msg": "offered_spec muss ein Objekt mit den Spezifikationsfeldern sein"}])
        try:
            item["offered_spec"] = AngeboteneSpezifikation.model_validate(dict(wert)).model_dump(
                exclude_unset=True)
        except ValidationError as fehler:
            raise HTTPException(status_code=422, detail=[
                {"loc": ["items", nr, "offered_spec", *f.get("loc", ())], "msg": f["msg"]}
                for f in fehler.errors()[:5]]) from fehler


def positionsnotizen_pruefen(items, bestand=None) -> None:
    """Die Notiz fuer den Lieferanten jeder Position bereinigen, in-place
    (CLAUDE.md 5.5g).

    Fuer `PUT` von Angebot (freier ``dict``-Rumpf) und Bestellung (``QuoteItem``
    ohne Pruefung im Lesemodell). Aussen bereinigt, leer wird ``None``, zu
    lang oder kein Text gibt 422 mit dem Feldpfad
    (`models.sales.positionsnotiz`). Eine **unveraendert** mitgeschickte Notiz
    (gleiche Positions-ID, gleicher Text) wird nicht beanstandet: eine laengere
    Notiz aus der Einkaufsanfrage soll den Beleg nicht unspeicherbar machen.
    """
    from models.sales import positionsnotiz

    alt = {a["id"]: a.get("notes") for a in (bestand or [])
           if isinstance(a, Mapping) and a.get("id")}
    for nr, item in enumerate(items or []):
        if not isinstance(item, dict) or "notes" not in item:
            continue
        if item.get("id") in alt and item["notes"] == alt[item.get("id")]:
            continue
        try:
            item["notes"] = positionsnotiz(item["notes"])
        except ValueError as fehler:
            raise HTTPException(status_code=422, detail=[
                {"loc": ["items", nr, "notes"], "msg": str(fehler)}])
