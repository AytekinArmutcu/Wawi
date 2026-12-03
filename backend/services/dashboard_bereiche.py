"""
Die Dashboards je Bereich (seit 2026-12-02, CLAUDE.md 5.8).

``GET /dashboard/bereiche`` nennt die Reiter, die ein Nutzer sehen darf,
``GET /dashboard/bereich/{name}`` liefert einen davon: die Kennzahlen (wo
sinnvoll mit Vorjahr und einer Zusatzzeile, etwa dem Jahreswert) und „Zu
erledigen“ (Zahlen, die eine Handlung brauchen). Gerechnet wird **nur hier**,
die Oberfläche zeigt an.

**Jede Zahl prüft ihr eigenes Leserecht** (wie ``dashboard.KENNZAHLEN``,
AUDIT.md #131): ein :class:`Eintrag` trägt seine Rechte, ohne eines davon wird
er nicht ausgerechnet und fehlt in der Antwort. Der Bereich selbst ist eine
zweite, gröbere Grenze (:data:`BEREICH_RECHTE`, die Route antwortet 403).

**Eine Zahl, die scheitert, reißt die Antwort nicht mit** (`_zeilen`): sie wird
protokolliert (Schlüssel und Fehlerart, keine Personendaten) und fehlt.

**Nie gekappt.** Gezählt und summiert wird über ``alle_dokumente`` (CLAUDE.md
5.10), ``count_documents``, ``distinct`` oder eine Aggregation - keine Liste mit
``to_list(1000)``. Ein Beleg wird je Anfrage einmal gelesen (:class:`Kontext`
hält die Ladungen), nichts je Beleg nachgeladen.

**Datum.** ``created_at`` und Co. stehen mal als Datum, mal als Text in der
Datenbank (CLAUDE.md 5.5a/5.10). Verglichen wird deshalb nicht in MongoDB,
sondern nach :func:`deutsches_datum` in Python.

Ein Modul unter ``services/``, das Helfer aus ``routes/`` braucht
(``alle_dokumente``, Steuerkunden, Klischee-Faktoren, DATEV-Auswahl): die
Importe stehen in den Funktionen, wie in ``logistics_service`` - so zieht das
Laden dieses Moduls nicht die ganze App nach sich.
"""
from __future__ import annotations

import logging
import re
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Awaitable, Callable

from utils.format import kunden_anzeige, number_de
from utils.kalenderwoche import liefer_kw
from utils.liefertermine import deutsche_zeit
from utils.pricing import (bestellsumme, effective_quantity, frachtbetrag, getilgt,
                           invoice_position_price, recalculate_totals, selected_variant)
from utils.tax import document_totals

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Zeit: deutsche Kalendertage
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Zeitraum:
    """Kalendertage ``von`` bis ``bis``, beide eingeschlossen."""
    von: date
    bis: date

    def enthaelt(self, tag: date | None) -> bool:
        return tag is not None and self.von <= tag <= self.bis


@dataclass(frozen=True)
class Zeitrahmen:
    """Alle Grenzen eines Aufrufs, einmal ausgerechnet (:func:`zeitrahmen`)."""
    jetzt: datetime          # UTC, mit Zeitzone
    heute: date              # deutscher Kalendertag
    monat: Zeitraum          # 1. des Monats bis heute
    monat_vorjahr: Zeitraum  # derselbe Abschnitt ein Jahr vorher
    jahr: Zeitraum           # 1. Januar bis heute
    jahr_vorjahr: Zeitraum
    kw: tuple                # (ISO-Jahr, KW) von heute
    naechste_kw: tuple


def _gleicher_tag_vorjahr(tag: date) -> date:
    """Derselbe Tag ein Jahr früher; der 29. Februar wird zum 28."""
    jahr = tag.year - 1
    return date(jahr, tag.month, min(tag.day, monthrange(jahr, tag.month)[1]))


def zeitrahmen(jetzt: datetime | None = None) -> Zeitrahmen:
    """Monat, Jahr, KW und „heute“ **nach deutscher Zeit** - die eine Stelle dafür.

    Wie ``numbering.belegjahr`` ohne Zeitzonendatenbank (``tzdata``), aber
    über ``utils.liefertermine.deutsche_zeit`` statt „UTC + 1 Stunde“: der
    Trick von ``belegjahr`` trägt nur am Jahreswechsel, wo immer Winterzeit
    gilt. Ein Monatswechsel im Sommer (1. Mai, 00:30 Uhr = 30. April, 22:30
    UTC) läge mit + 1 Stunde noch im April. ``deutsche_zeit`` nimmt die Zone
    Europe/Berlin, wenn es sie gibt, sonst die EU-Sommerzeitregel - ebenfalls
    ohne Zusatzpaket.

    ``vorjahr`` heißt „derselbe Abschnitt ein Jahr vorher“: Monat bzw. Jahr
    bis zum gleichen Kalendertag. Ein halber Monat gegen einen ganzen wäre
    kein Vergleich.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    if jetzt.tzinfo is None:
        jetzt = jetzt.replace(tzinfo=timezone.utc)
    heute = deutsche_zeit(jetzt).date()
    vorjahr = _gleicher_tag_vorjahr(heute)
    diese, naechste = heute.isocalendar(), (heute + timedelta(days=7)).isocalendar()
    return Zeitrahmen(
        jetzt=jetzt, heute=heute,
        monat=Zeitraum(heute.replace(day=1), heute),
        monat_vorjahr=Zeitraum(vorjahr.replace(day=1), vorjahr),
        jahr=Zeitraum(date(heute.year, 1, 1), heute),
        jahr_vorjahr=Zeitraum(date(vorjahr.year, 1, 1), vorjahr),
        kw=(diese[0], diese[1]),
        naechste_kw=(naechste[0], naechste[1]),
    )


def zeitpunkt(wert) -> datetime | None:
    """Gespeicherter Zeitpunkt (Datum oder ISO-Text) mit Zeitzone; naiv = UTC,
    so liefert MongoDB ihn zurück. Ein reines Datum gilt als 00:00 UTC."""
    if isinstance(wert, datetime):
        return wert if wert.tzinfo else wert.replace(tzinfo=timezone.utc)
    if isinstance(wert, date):
        return datetime(wert.year, wert.month, wert.day, tzinfo=timezone.utc)
    if not wert or not isinstance(wert, str):
        return None
    try:
        dt = datetime.fromisoformat(wert.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def deutsches_datum(wert) -> date | None:
    """Der deutsche Kalendertag eines gespeicherten Werts, ``None`` ohne.

    Ein Zeitpunkt wird nach deutscher Zeit umgerechnet (23:30 UTC am 31. ist
    im Winter schon der 1.). Ein **reines Datum** (``"2026-05-31"``, so stehen
    Zahlungsdatum und Fälligkeit der Eingangsrechnung) ist bereits ein
    Kalendertag und bleibt, wie es ist.
    """
    if isinstance(wert, datetime):
        return deutsche_zeit(wert).date()
    if isinstance(wert, date):
        return wert
    if isinstance(wert, str) and len(wert.strip()) == 10:
        try:
            return date.fromisoformat(wert.strip())
        except ValueError:
            return None
    dt = zeitpunkt(wert)
    return deutsche_zeit(dt).date() if dt else None


def letzte_monate(heute: date, anzahl: int = 12) -> list:
    """``[(jahr, monat), ...]``, ältester zuerst, der laufende zuletzt."""
    jahr, monat = heute.year, heute.month
    monate = []
    for _ in range(anzahl):
        monate.append((jahr, monat))
        monat -= 1
        if monat == 0:
            jahr, monat = jahr - 1, 12
    return list(reversed(monate))


# ---------------------------------------------------------------------------
# Kleine Helfer für Texte und Zahlen
# ---------------------------------------------------------------------------

def _zahl(wert) -> float:
    try:
        return float(wert or 0)
    except (TypeError, ValueError):
        return 0.0


def _runden(wert):
    return None if wert is None else round(float(wert), 2)


def _stueck(menge) -> str:
    return f"{number_de(menge, 0)} Stk."


def _mehrzahl(n: int, eins: str, viele: str) -> str:
    return f"{number_de(n, 0)} {eins if n == 1 else viele}"


def _euro(wert) -> str:
    """Ganze Euro wie die Kachel selbst (die Oberfläche rundet ihren Wert)."""
    return f"{number_de(wert, 0)} €"


def _jahr_zeile(wert) -> str:
    """Zusatzzeile einer Monatskachel: derselbe Wert seit dem 1. Januar."""
    return f"Jahr: {_euro(wert)}"


def _schnitt(werte, stellen: int = 1):
    werte = list(werte)
    return round(sum(werte) / len(werte), stellen) if werte else None


def _aelteste(heute: date, werte) -> str | None:
    """„älteste seit N Tagen“ über die Tage, ``None`` ohne einen lesbaren."""
    tage = [t for t in (deutsches_datum(w) for w in werte) if t is not None]
    if not tage:
        return None
    alter = max(0, (heute - min(tage)).days)
    if alter == 0:
        return "älteste von heute"
    return f"älteste seit {_mehrzahl(alter, 'Tag', 'Tagen')}"


def _nicht_zusammengefuehrt(beleg: dict) -> bool:
    return not beleg.get("merged_into")


# ---------------------------------------------------------------------------
# Regeln als reine Funktionen (ohne Datenbank, einzeln getestet)
# ---------------------------------------------------------------------------

#: Ein Angebot, das der Kunde angenommen hat. ``approved`` ist die Freigabe,
#: ``ordered`` kommt danach (CLAUDE.md 5.14); ``accepted``, ``converted`` und
#: ``completed`` sind Altstatus mit derselben Bedeutung (`belegStatus.js`).
ANGENOMMEN = ("approved", "accepted", "ordered", "converted", "completed")
#: Abgelehnt setzt die Detailseite per ``PUT`` (``status: "rejected"``).
ABGELEHNT = ("rejected",)
#: So weit zurück zählt die Abschlussquote.
QUOTE_TAGE = 90


def entscheidungstag(angebot: dict) -> date | None:
    """Wann über ein Angebot entschieden wurde.

    Angenommen: ``approved_at`` (setzt die Freigabe), Ablehnung: es gibt kein
    eigenes Feld - ``updated_at`` (setzt ``PUT /sales-quotes/{id}``, über den
    abgelehnt wird). Fehlt beides (Altbestand), gilt ``created_at``.
    """
    if angebot.get("status") in ANGENOMMEN:
        wert = angebot.get("approved_at") or angebot.get("updated_at") or angebot.get("created_at")
    else:
        wert = angebot.get("updated_at") or angebot.get("created_at")
    return deutsches_datum(wert)


def abschlussquote(angebote, heute: date, tage: int = QUOTE_TAGE) -> tuple:
    """``(angenommen, entschieden)`` über die in den letzten ``tage`` Tagen
    entschiedenen Angebote. Ein zusammengeführtes zählt nicht (über das
    Sammelangebot wird entschieden), eines ohne Entscheidung auch nicht."""
    ab = heute - timedelta(days=tage)
    angenommen = entschieden = 0
    for q in angebote:
        status = q.get("status")
        if q.get("merged_into") or status not in ANGENOMMEN + ABGELEHNT:
            continue
        tag = entscheidungstag(q)
        if tag is None or tag < ab:
            continue
        entschieden += 1
        if status in ANGENOMMEN:
            angenommen += 1
    return angenommen, entschieden


def quote_kennzahl(angenommen: int, entschieden: int) -> dict:
    """Die Abschlussquote als Kennzahl samt Hinweis (Wortlaut abgestimmt)."""
    return {
        "wert": round(angenommen / entschieden * 100, 1) if entschieden else None,
        "hinweis": (f"{number_de(angenommen, 0)} von {number_de(entschieden, 0)} entschieden"
                    " · Angebote ohne Entscheidung zählen nicht mit"),
    }


#: Altersklassen der offenen Posten in Tagen seit dem Rechnungsdatum.
OP_KLASSEN = (("0-30", 30), ("31-60", 60), ("61-90", 90), ("ueber-90", None))


def op_klasse(alter_tage: int) -> str:
    for name, grenze in OP_KLASSEN:
        if grenze is None or alter_tage <= grenze:
            return name
    return OP_KLASSEN[-1][0]


def op_alter(posten, heute: date) -> list:
    """``posten`` = ``[(rechnungstag, offener_betrag), ...]`` -> die vier
    Altersklassen in fester Reihenfolge, auch leere."""
    summen = {name: {"bereich": name, "betrag": 0.0, "anzahl": 0} for name, _ in OP_KLASSEN}
    for tag, offen in posten:
        alter = max(0, (heute - tag).days) if tag else 0
        klasse = summen[op_klasse(alter)]
        klasse["betrag"] += offen
        klasse["anzahl"] += 1
    return [{**summen[name], "betrag": round(summen[name]["betrag"], 2)} for name, _ in OP_KLASSEN]


def nur_lagerware(angebot: dict) -> bool:
    """Besteht das Angebot nur aus Lagerware? Die wird nicht bestellt, sondern
    über die AB ausgelagert (CLAUDE.md 5.5c) - „nicht bestellt“ wäre falsch."""
    positionen = [p for p in angebot.get("items") or []
                  if isinstance(p, dict) and p.get("approved") is not False]
    return bool(positionen) and all(p.get("is_stock_item") for p in positionen)


def nicht_im_wareneingang(position: dict) -> bool:
    """Eine Bestellposition, zu der noch nichts angekommen ist: weder eine
    Ist-Menge erfasst noch an die Logistik gegeben (CLAUDE.md 5.5)."""
    return not position.get("sent_to_logistics") and not _zahl(position.get("received_quantity"))


def offen_auszulagern(position: dict) -> bool:
    """Lagerware einer AB, deren freigegebene Menge noch nicht ganz aus dem
    Lager ist (``picked_quantity`` schreibt nur ``pick-stock``, CLAUDE.md 5.5c)."""
    return bool(position.get("is_stock_item")) and \
        _zahl(position.get("picked_quantity")) < effective_quantity(position)


def rohertrag_der_positionen(positionen) -> tuple:
    """``(rohertrag, positionen_mit_ek)`` - VK netto minus EK x Menge.

    VK: ``invoice_position_price`` (freigegebene Preiszeile und Menge, dieselbe
    Quelle wie AB und Rechnung, CLAUDE.md 5.6b). EK: der der freigegebenen
    Preiszeile (``purchase_price_per_1000``, so übernimmt ihn
    ``convert-to-purchase-order``), sonst der der Position. Ohne EK zählt die
    Position nicht - ein Rohertrag ohne Einkauf wäre der Umsatz.
    """
    rohertrag, gezaehlt, _vk = rohertrag_teile(positionen)
    return rohertrag, gezaehlt


def rohertrag_teile(positionen) -> tuple:
    """``(rohertrag, positionen_mit_ek, vk_mit_ek)`` - wie
    :func:`rohertrag_der_positionen`, dazu der VK netto **derselben**
    Positionen. Die Marge ist Rohertrag durch diesen VK: gegen den ganzen
    Auftragseingang gerechnet drückte jede Position ohne EK sie nach unten."""
    summe, gezaehlt, vk_summe = 0.0, 0, 0.0
    for p in positionen or []:
        if not isinstance(p, dict) or p.get("approved") is False:
            continue
        zeile = selected_variant(p) or {}
        ek = _zahl(zeile.get("purchase_price_per_1000")) or _zahl(p.get("purchase_price_per_1000"))
        if ek <= 0:
            continue
        menge = effective_quantity(p)
        _preis, vk = invoice_position_price(p)
        summe += vk - ek * menge / 1000
        vk_summe += vk
        gezaehlt += 1
    return round(summe, 2), gezaehlt, round(vk_summe, 2)


#: Fenster der Durchschnitte (Zahlungsdauer, Lieferzeit, Auftragswert ...).
FENSTER_TAGE = 90


def zahlungsdauer(rechnungen, heute: date, tage: int = FENSTER_TAGE) -> tuple:
    """``(schnitt_in_tagen, anzahl)`` über die bezahlten Ausgangsrechnungen
    (``paid``, kein Storno-Beleg), deren **letzte** Zahlung in den letzten
    ``tage`` Tagen einging: Tage vom Rechnungsdatum (ohne es ``created_at``)
    bis zu dieser Zahlung. Vorkasse (Zahlung vor der Rechnung) zählt als 0.
    Ohne lesbares Datum zählt die Rechnung nicht."""
    ab = heute - timedelta(days=tage)
    dauern = []
    for r in rechnungen:
        if r.get("status") != "paid" or r.get("is_storno"):
            continue
        gestellt = deutsches_datum(r.get("invoice_date") or r.get("created_at"))
        zahltage = [t for t in (deutsches_datum(p.get("date") or p.get("created_at"))
                                for p in r.get("payments") or [] if isinstance(p, dict))
                    if t is not None]
        if gestellt is None or not zahltage:
            continue
        letzte = max(zahltage)
        if ab <= letzte <= heute:
            dauern.append(max(0, (letzte - gestellt).days))
    if not dauern:
        return None, 0
    return round(sum(dauern) / len(dauern), 1), len(dauern)


def puenktlich(eingang: date, kw: tuple | None) -> bool | None:
    """Kam die Ware spätestens in der zugesagten Woche? ``kw`` = ``(ISO-Jahr,
    KW)``; ohne zugesagte Woche gibt es keine Aussage (``None``)."""
    if kw is None:
        return None
    iso = eingang.isocalendar()
    return (iso[0], iso[1]) <= kw


def auftragsbestand(auftraege, berechnet) -> tuple:
    """``(betrag, vorgaenge)`` - bestätigt und noch nicht berechnet.

    ``auftraege`` = ``[(schluessel, ab_netto), ...]``, ``berechnet`` =
    ``[(schluessel, rechnungs_netto), ...]``; der Schlüssel ist das Angebot
    (mehrere ABs und Rechnungen eines Vorgangs gehören zusammen). Je Vorgang
    bleibt, was die ABs über die Rechnungen hinausgehen - eine Teilrechnung
    mindert, eine Überlieferung macht den Bestand nicht negativ."""
    soll, ist = {}, {}
    for schluessel, netto in auftraege:
        soll[schluessel] = soll.get(schluessel, 0.0) + _zahl(netto)
    for schluessel, netto in berechnet:
        ist[schluessel] = ist.get(schluessel, 0.0) + _zahl(netto)
    offen = [rest for rest in (round(soll[s] - ist.get(s, 0.0), 2) for s in soll) if rest > 0]
    return round(sum(offen), 2), len(offen)


# ---------------------------------------------------------------------------
# Kontext: was eine Anfrage einmal lädt
# ---------------------------------------------------------------------------

#: Verkaufsanfragen in einem Endstand sind nicht offen.
ANFRAGE_ERLEDIGT = ("converted", "closed", "cancelled", "rejected", "merged")
#: Bestellungen, die beim Lieferanten liegen und noch Ware bringen
#: (wie Wareneingang und Zulauf, CLAUDE.md 5.5c).
BESTELLT_OFFEN = ("ordered", "delivered")
#: Bestellt im Sinne des Bestellvolumens (``vorgang.BESTELLT``).
BESTELLT = ("ordered", "delivered", "completed")
#: Offene Posten: gestellt, nicht bezahlt und nicht aufgehoben (wie das
#: Mahnwesen, ``invoices._ueberfaellig_filter``, ohne die Fälligkeit).
OFFEN_STATUS = ("sent", "overdue")
#: Nachfassen, wenn ein versendetes Angebot so lange ohne Antwort ist.
NACHFASSEN_TAGE = 14

_POSITIONSFELDER = ("quantity", "sent_to_logistics", "received_quantity", "total_price",
                    "cliche_costs", "color_count", "approved", "received_at")


class Kontext:
    """Ein Aufruf: Nutzer, Rechte, Zeit und die einmal geladenen Belege."""

    def __init__(self, db, *, nutzer_id: str | None = None, nur_meine: bool = False,
                 darf: Callable[[str], bool] | None = None, jetzt: datetime | None = None):
        self.db = db
        self.nutzer_id = nutzer_id
        self.nur_meine = bool(nur_meine)
        self.darf = darf or (lambda _recht: True)
        self.zeit = zeitrahmen(jetzt)
        self._geladen: dict = {}

    async def _einmal(self, schluessel, laden):
        if schluessel not in self._geladen:
            self._geladen[schluessel] = await laden()
        return self._geladen[schluessel]

    async def _alle(self, sammlung: str, filter_: dict, projektion: dict, zweck: str) -> list:
        from routes.helpers.listen import alle_dokumente
        return await alle_dokumente(self.db, sammlung, filter_, projektion=projektion,
                                    zweck=f"Das Dashboard ({zweck})")

    # ----------------------------------------------------------- Nutzerbezug
    # „Nur meine“ heißt **der wirksame Verkäufer**, wie die Spalte „Vertreter“
    # und das PDF (CLAUDE.md 5.11) - nicht der Anleger: bei „Einkaufsanfrage
    # -> Angebot“ legt der Einkäufer an, verkauft hat der Anleger der
    # Verkaufsanfrage. Die Regel steht einmal in `routes/helpers/verkaeufer`;
    # hier wird sie für alle Belege in festen Zugriffen gerufen, nie nachgebaut.

    def meine_anfrage(self, anfrage: dict) -> bool:
        """Verkaufsanfrage: der Anleger (``created_by``) ist ihr Verkäufer."""
        return not self.nur_meine or anfrage.get("created_by") == self.nutzer_id

    async def mein_angebot(self, angebot: dict) -> bool:
        """Angebot: ``verkaeufer.wirksame_verkaeufer`` - ``seller_id``, sonst
        der Anleger der Verkaufsanfrage (``inquiry_id`` bzw.
        ``purchase_inquiry_id`` -> ``sales_inquiry_id``), sonst ``created_by``."""
        if not self.nur_meine:
            return True

        async def laden():
            from routes.helpers.verkaeufer import wirksame_verkaeufer
            return await wirksame_verkaeufer(self.db, await self.angebote_kurz())
        verkaeufer = await self._einmal("verkaeufer_angebote", laden)
        return verkaeufer.get(angebot.get("id")) == self.nutzer_id

    async def meine_ab(self, ab: dict) -> bool:
        """AB: ``verkaeufer.wirksame_ab_verkaeufer`` - ``seller_id``, sonst der
        wirksame Verkäufer ihres Angebots, sonst ``created_by``."""
        if not self.nur_meine:
            return True

        async def laden():
            from routes.helpers.verkaeufer import wirksame_ab_verkaeufer
            return await wirksame_ab_verkaeufer(self.db, await self.abs_kopf())
        verkaeufer = await self._einmal("verkaeufer_abs", laden)
        return verkaeufer.get(ab.get("id")) == self.nutzer_id

    # ----------------------------------------------------------- Stammwerte
    async def klischee_faktoren(self) -> dict:
        from routes.helpers.pricing import load_cliche_multipliers
        return await self._einmal("faktoren", lambda: load_cliche_multipliers(self.db))

    async def frei_haus_schwelle(self) -> float:
        from routes.helpers.pricing import load_frei_haus_schwelle
        return await self._einmal("schwelle", lambda: load_frei_haus_schwelle(self.db))

    async def lager_kunde_id(self) -> str:
        async def laden():
            from services.logistics_service import ensure_warehouse_customer
            return (await ensure_warehouse_customer(self.db))["id"]
        return await self._einmal("lager_kunde", laden)

    async def lagerbestand(self) -> dict:
        async def laden():
            from services.logistics_service import get_internal_warehouse_stock
            return await get_internal_warehouse_stock(self.db)
        return await self._einmal("lagerbestand", laden)

    # ----------------------------------------------------------- Verkauf
    async def verkaufsanfragen(self) -> list:
        return await self._einmal("va", lambda: self._alle(
            "sales_inquiries", {},
            {"_id": 0, "id": 1, "status": 1, "created_by": 1, "created_at": 1},
            "Verkaufsanfragen"))

    async def einkaufsanfragen(self) -> list:
        return await self._einmal("ea", lambda: self._alle(
            "purchase_inquiries", {},
            {"_id": 0, "id": 1, "status": 1, "sales_inquiry_id": 1, "created_at": 1,
             "sent_at": 1}, "Einkaufsanfragen"))

    async def angebote_kurz(self) -> list:
        """Alle Angebote ohne Positionen: Status, Entscheidung, Herkunft und
        die Felder des wirksamen Verkäufers (``verkaeufer.ANGEBOT_FELDER``)."""
        return await self._einmal("ang_kurz", lambda: self._alle(
            "sales_quotes", {},
            {"_id": 0, "id": 1, "status": 1, "merged_into": 1, "created_by": 1,
             "seller_id": 1, "created_at": 1, "updated_at": 1, "approved_at": 1,
             "inquiry_id": 1, "purchase_inquiry_id": 1}, "Angebote"))

    async def angebote_offen(self) -> list:
        """Angebote im Entwurf, versendet oder freigegeben - mit Positionen,
        weil ihr Nettobetrag beim Lesen gerechnet wird wie in der Liste."""
        return await self._einmal("ang_offen", lambda: self._alle(
            "sales_quotes", {"status": {"$in": ["draft", "sent", "approved"]}},
            {"_id": 0, "id": 1, "status": 1, "merged_into": 1, "created_by": 1,
             "created_at": 1, "sent_at": 1, "items": 1, "transport_costs": 1,
             "transport_calculation_data": 1}, "offene Angebote"))

    async def angebot_netto(self, angebot: dict) -> float:
        """Netto wie die Angebotsliste: ``recalculate_totals`` mit der
        berechenbaren Fracht (``frachtbetrag``). Der Steuerfall ändert den
        Nettobetrag nicht, deshalb ohne Kunde."""
        netto, _steuer, _brutto = recalculate_totals(
            angebot.get("items") or [], quote_status=angebot.get("status"),
            cliche_multipliers=await self.klischee_faktoren(),
            transport_costs=frachtbetrag(angebot, await self.frei_haus_schwelle()))
        return netto

    async def angebote_voll(self, ids: list) -> list:
        """Genau diese Angebote mit Positionen (für :meth:`angebot_netto`),
        eine Abfrage."""
        ids = sorted(set(ids))
        if not ids:
            return []
        return await self._einmal(("ang_voll", tuple(ids)), lambda: self._alle(
            "sales_quotes", {"id": {"$in": ids}},
            {"_id": 0, "id": 1, "status": 1, "items": 1, "transport_costs": 1,
             "transport_calculation_data": 1}, "Angebote des Monats"))

    async def abs_kopf(self) -> list:
        """Alle ABs ohne Positionen (``subtotal`` ist ihr angezeigter Betrag -
        die AB rechnet beim Lesen nicht nach, CLAUDE.md 5.6b)."""
        return await self._einmal("abs", lambda: self._alle(
            "order_confirmations", {},
            {"_id": 0, "id": 1, "status": 1, "created_by": 1, "seller_id": 1, "created_at": 1,
             "sales_quote_id": 1, "subtotal": 1, "customer_id": 1, "customer_name": 1},
            "Auftragsbestätigungen"))

    async def ab_positionen(self, ids: list) -> dict:
        """``{ab_id: items}`` für genau diese ABs, eine Abfrage."""
        ids = sorted(set(ids))
        if not ids:
            return {}
        docs = await self._einmal(("ab_pos", tuple(ids)), lambda: self._alle(
            "order_confirmations", {"id": {"$in": ids}}, {"_id": 0, "id": 1, "items": 1},
            "Positionen der Auftragsbestätigungen"))
        return {d["id"]: d.get("items") or [] for d in docs}

    async def angebote_mit_ab(self) -> set:
        """Angebote, zu denen es eine AB gibt - jede, wie der Doppelschutz von
        ``convert-to-confirmation`` (``confirmations_for_quote``)."""
        return await self._einmal("ang_mit_ab", lambda: self._distinct(
            "order_confirmations", "sales_quote_id", {}))

    async def angebote_mit_bestellung(self) -> set:
        """Angebote mit einer Bestellung, auch einem Entwurf - dieselbe Regel
        wie ``vorgang.hat_bestellung`` (``sales_quote_id``, nicht storniert),
        für alle Angebote in einer Abfrage statt einer je Angebot."""
        return await self._einmal("ang_mit_best", lambda: self._distinct(
            "purchase_orders", "sales_quote_id", {"status": {"$ne": "cancelled"}}))

    async def _distinct(self, sammlung: str, feld: str, filter_: dict) -> set:
        return {w for w in await self.db[sammlung].distinct(feld, filter_) if w}

    # ----------------------------------------------------------- Einkauf
    async def bestellungen(self) -> list:
        """Bestellungen, die noch etwas tun: Entwurf bis abgeschlossen.
        Zusammengeführte (``merged``) sind in ihrer Sammelbestellung."""
        projektion = {"_id": 0, "id": 1, "order_number": 1, "status": 1, "merged_into": 1,
                      "shipping_date": 1, "delivery_week": 1, "delivery_year": 1,
                      "created_at": 1, "ordered_at": 1, "supplier_id": 1, "supplier_name": 1}
        projektion.update({f"items.{f}": 1 for f in _POSITIONSFELDER})
        return await self._einmal("best", lambda: self._alle(
            "purchase_orders",
            {"status": {"$in": ["draft", "pending", "ordered", "delivered", "completed"]}},
            projektion, "Bestellungen"))

    # ----------------------------------------------------------- Buchhaltung
    async def rechnungen(self) -> list:
        """Alle Ausgangsrechnungen - wie der DATEV-Export (``invoice_type``)."""
        return await self._einmal("re", lambda: self._alle(
            "invoices", {"invoice_type": "outgoing"},
            {"_id": 0, "id": 1, "status": 1, "is_storno": 1, "invoice_date": 1,
             "created_at": 1, "due_date": 1, "customer_id": 1, "customer_name": 1,
             "items": 1, "transport_costs": 1, "paid_amount": 1, "payments": 1,
             "freight_id": 1, "order_confirmation_id": 1, "sales_quote_id": 1},
            "Ausgangsrechnungen"))

    async def gutschriften(self) -> list:
        return await self._einmal("gs", lambda: self._alle(
            "credit_notes", {},
            {"_id": 0, "id": 1, "credit_date": 1, "created_at": 1, "customer_id": 1,
             "items": 1, "transport_costs": 1, "settlement_status": 1}, "Gutschriften"))

    async def eingangsrechnungen(self) -> list:
        """Unbezahlte Eingangsrechnungen (``is_paid`` nicht gesetzt)."""
        return await self._einmal("er", lambda: self._alle(
            "incoming_invoices", {"is_paid": {"$ne": True}},
            {"_id": 0, "due_date": 1, "gross_amount": 1, "net_amount": 1},
            "Eingangsrechnungen"))

    async def abgeholte_frachten(self) -> list:
        """``registered_freight``, die raus ist: im Warenausgang „Abgeholt“
        (``outgoing_status = picked_up``) oder als Fracht ``abgeholt`` /
        ``zugestellt``."""
        return await self._einmal("fracht_raus", lambda: self._alle(
            "registered_freight",
            {"$or": [{"outgoing_status": "picked_up"},
                     {"status": {"$in": ["abgeholt", "zugestellt"]}}]},
            {"_id": 0, "id": 1, "invoice_id": 1, "outgoing_status_history": 1,
             "pickup_date": 1, "updated_at": 1, "created_at": 1, "packing_item_ids": 1},
            "versendete Frachten"))

    async def steuerkunden(self) -> dict:
        """Die Kunden aller Rechnungen und Gutschriften, nur die Felder des
        Steuerfalls (``betraege.steuer_kunden``) - eine Abfrage."""
        async def laden():
            from routes.helpers.betraege import steuer_kunden
            ids = (set(await self.db.invoices.distinct("customer_id"))
                   | set(await self.db.credit_notes.distinct("customer_id")))
            return await steuer_kunden(self.db, ids)
        return await self._einmal("steuerkunden", laden)

    async def summen(self, beleg: dict) -> tuple:
        """``(netto, brutto)`` eines Belegs über ``document_totals`` - dieselben
        Beträge wie Rechnungsliste, PDF und DATEV (CLAUDE.md 5.6)."""
        kunde = (await self.steuerkunden()).get(beleg.get("customer_id"))
        netto, _steuer, brutto, _gruppen = document_totals(
            beleg.get("items") or [], kunde, await self.klischee_faktoren(),
            transport_costs=beleg.get("transport_costs"))
        return netto, brutto

    async def offener_betrag(self, rechnung: dict) -> float:
        """Brutto minus Getilgtes - ``paid_amount`` wie im Mahnwesen, ohne es
        die erfassten Zahlungen (``utils.pricing.getilgt``)."""
        _netto, brutto = await self.summen(rechnung)
        getilgt_ = rechnung.get("paid_amount")
        if getilgt_ is None:
            getilgt_ = getilgt(rechnung.get("payments"))
        return round(brutto - _zahl(getilgt_), 2)

    async def umsatzbelege(self) -> list:
        """``[(tag, kunden_id, kundenname, netto), ...]`` - die Umsatzbuchungen.

        **Dieselbe Auswahl und dasselbe Vorzeichen wie der DATEV-Export**
        (``routes/datev._collect_bookings``): jede Ausgangsrechnung außer dem
        Entwurf am Rechnungsdatum, ein Storno-Beleg mindert (DATEV bucht ihn
        auf Haben), jede Gutschrift mindert an ihrem Datum (``credit_date``,
        sonst ``created_at``). Eine stornierte Rechnung zählt also in ihrem
        Monat und ihr Storno im Monat des Stornos - wie beim Steuerberater.
        Netto, mit Klischee und Fracht (``document_totals``).
        """
        async def laden():
            belege = []
            for r in await self.rechnungen():
                if r.get("status") == "draft":
                    continue
                netto, _ = await self.summen(r)
                if r.get("is_storno"):
                    netto = -abs(netto)
                belege.append((deutsches_datum(r.get("invoice_date")), r.get("customer_id"),
                               r.get("customer_name"), netto))
            for g in await self.gutschriften():
                netto, _ = await self.summen(g)
                belege.append((deutsches_datum(g.get("credit_date") or g.get("created_at")),
                               g.get("customer_id"), None, -abs(netto)))
            return belege
        return await self._einmal("umsatz", laden)

    async def offene_rechnungen(self) -> list:
        """``[(rechnung, offen), ...]`` - gestellt (``sent``/``overdue``), kein
        Storno-Beleg, mit offenem Betrag."""
        async def laden():
            offen = []
            for r in await self.rechnungen():
                if r.get("status") not in OFFEN_STATUS or r.get("is_storno"):
                    continue
                betrag_ = await self.offener_betrag(r)
                if betrag_ > 0:
                    offen.append((r, betrag_))
            return offen
        return await self._einmal("op", laden)


# ---------------------------------------------------------------------------
# Die Zahlen - eine Funktion je Schlüssel
# ---------------------------------------------------------------------------
# Zu erledigen liefert {anzahl, betrag?, hinweis?}, eine Kennzahl
# {wert, vorjahr?, hinweis?}. `None` heißt: diese Zahl gibt es hier nicht.

# ............................................................... Verkauf

async def offene_anfragen(k: Kontext) -> dict:
    """Verkaufsanfragen, auf die noch kein Angebot folgte.

    ``sales_inquiries`` außer den Endständen (:data:`ANFRAGE_ERLEDIGT`) **und
    ohne Angebot**: weder ein Angebot mit ``inquiry_id`` (direkt umgewandelt)
    noch eines aus einer Einkaufsanfrage dahinter (``purchase_inquiry_id`` ->
    ``sales_inquiry_id``). Nur „nicht ``converted``“ genügt nicht: der
    Hauptweg über die Einkaufsanfrage lässt die Verkaufsanfrage auf
    ``in_purchase`` stehen, auch wenn das Angebot längst raus ist.
    Hinweis: die älteste nach ``created_at``.
    """
    kurz = await k.angebote_kurz()
    direkt = {q.get("inquiry_id") for q in kurz if q.get("inquiry_id")}
    ea_mit_angebot = {q.get("purchase_inquiry_id") for q in kurz if q.get("purchase_inquiry_id")}
    ueber_einkauf = {e.get("sales_inquiry_id") for e in await k.einkaufsanfragen()
                     if e.get("id") in ea_mit_angebot and e.get("sales_inquiry_id")}
    offen = [a for a in await k.verkaufsanfragen()
             if a.get("status") not in ANFRAGE_ERLEDIGT and k.meine_anfrage(a)
             and a.get("id") not in direkt and a.get("id") not in ueber_einkauf]
    return {"anzahl": len(offen),
            "hinweis": _aelteste(k.zeit.heute, [a.get("created_at") for a in offen])}


async def _angebote(k: Kontext, status: str) -> list:
    return [q for q in await k.angebote_offen()
            if q.get("status") == status and _nicht_zusammengefuehrt(q)
            and await k.mein_angebot(q)]


async def _netto_summe(k: Kontext, angebote: list) -> float:
    return round(sum([await k.angebot_netto(q) for q in angebote]), 2)


async def angebote_entwurf(k: Kontext) -> dict:
    """``sales_quotes`` im Status ``draft`` ohne ``merged_into``; Betrag netto."""
    angebote = await _angebote(k, "draft")
    return {"anzahl": len(angebote), "betrag": await _netto_summe(k, angebote)}


async def angebote_nachfassen(k: Kontext) -> dict:
    """``sales_quotes`` ``sent`` ohne ``merged_into``, versendet vor mehr als
    14 Tagen: ``sent_at`` (setzt der Versand, CLAUDE.md 5.9a), ohne es
    ``created_at``."""
    grenze = k.zeit.jetzt - timedelta(days=NACHFASSEN_TAGE)
    angebote = []
    for q in await _angebote(k, "sent"):
        versendet = zeitpunkt(q.get("sent_at")) or zeitpunkt(q.get("created_at"))
        if versendet is not None and versendet < grenze:
            angebote.append(q)
    return {"anzahl": len(angebote), "betrag": await _netto_summe(k, angebote),
            "hinweis": f"versendet, über {NACHFASSEN_TAGE} Tage ohne Antwort"}


async def freigegeben_ohne_ab(k: Kontext) -> dict:
    """``sales_quotes`` ``approved`` ohne ``merged_into``, zu denen keine AB
    ``sales_quote_id`` trägt."""
    mit_ab = await k.angebote_mit_ab()
    angebote = [q for q in await _angebote(k, "approved") if q.get("id") not in mit_ab]
    return {"anzahl": len(angebote), "betrag": await _netto_summe(k, angebote)}


async def lagerware_nicht_ausgelagert(k: Kontext) -> dict:
    """ABs außer ``cancelled`` mit Lagerware, deren ``picked_quantity`` unter
    der freigegebenen Menge liegt (:func:`offen_auszulagern`). Gezählt werden
    ABs, der Hinweis nennt die Positionen."""
    docs = await k._alle(
        "order_confirmations", {"status": {"$ne": "cancelled"}, "items.is_stock_item": True},
        {"_id": 0, "id": 1, "created_by": 1, "sales_quote_id": 1, "items": 1},
        "Lagerware der Auftragsbestätigungen")
    abs_, positionen = 0, 0
    for ab in docs:
        offen = [p for p in ab.get("items") or [] if isinstance(p, dict) and offen_auszulagern(p)]
        if offen and await k.meine_ab(ab):
            abs_ += 1
            positionen += len(offen)
    return {"anzahl": abs_,
            "hinweis": _mehrzahl(positionen, "Position", "Positionen") if positionen else None}


async def offene_angebote(k: Kontext) -> dict:
    """Netto der versendeten Angebote (``sent``, ohne ``merged_into``) - was
    beim Kunden liegt und auf Antwort wartet."""
    angebote = await _angebote(k, "sent")
    return {"wert": await _netto_summe(k, angebote),
            "hinweis": _mehrzahl(len(angebote), "Angebot", "Angebote")}


async def _auftragseingang(k: Kontext, zeitraum: Zeitraum) -> tuple:
    """``(summe, abs)``: ``subtotal`` der ABs außer ``cancelled``, angelegt
    (``created_at``) im Zeitraum."""
    abs_ = [ab for ab in await k.abs_kopf()
            if ab.get("status") != "cancelled"
            and zeitraum.enthaelt(deutsches_datum(ab.get("created_at")))]
    abs_ = [ab for ab in abs_ if await k.meine_ab(ab)]
    return round(sum(_zahl(ab.get("subtotal")) for ab in abs_), 2), abs_


async def auftragseingang_monat(k: Kontext) -> dict:
    """Netto (``subtotal``) der ABs des laufenden Monats, ohne stornierte;
    Zusatzzeile: dasselbe seit dem 1. Januar."""
    wert, _ = await _auftragseingang(k, k.zeit.monat)
    vorjahr, _ = await _auftragseingang(k, k.zeit.monat_vorjahr)
    jahr, _ = await _auftragseingang(k, k.zeit.jahr)
    return {"wert": wert, "vorjahr": vorjahr, "zusatz": _jahr_zeile(jahr)}


def _fenster(k: Kontext, tage: int = FENSTER_TAGE) -> Zeitraum:
    """Die letzten ``tage`` Tage bis heute."""
    return Zeitraum(k.zeit.heute - timedelta(days=tage), k.zeit.heute)


async def angebote_monat(k: Kontext) -> dict:
    """Angebote, angelegt (``created_at``) im laufenden Monat, jeder Status,
    ohne die Quellen eines Sammelangebots (``merged_into`` - das Sammelangebot
    zählt selbst). Hinweis: ihr Netto wie in der Angebotsliste."""
    async def im(zeitraum: Zeitraum) -> list:
        return [q for q in await k.angebote_kurz()
                if _nicht_zusammengefuehrt(q)
                and zeitraum.enthaelt(deutsches_datum(q.get("created_at")))
                and await k.mein_angebot(q)]
    monat = await im(k.zeit.monat)
    vorjahr = await im(k.zeit.monat_vorjahr)
    netto = await _netto_summe(k, await k.angebote_voll([q["id"] for q in monat if q.get("id")]))
    return {"wert": len(monat), "vorjahr": len(vorjahr),
            "hinweis": f"Wert {_euro(netto)} netto" if monat else None}


async def auftragswert_90(k: Kontext) -> dict:
    """Durchschnittlicher Nettobetrag (``subtotal``) der ABs der letzten 90
    Tage, ohne stornierte."""
    _summe, abs_ = await _auftragseingang(k, _fenster(k))
    werte = [_zahl(ab.get("subtotal")) for ab in abs_]
    return {"wert": _schnitt(werte, 2),
            "hinweis": f"aus {_mehrzahl(len(werte), 'Auftrag', 'Aufträgen')}" if werte else None}


async def anfrage_bis_angebot_90(k: Kontext) -> dict:
    """Tage von der Verkaufsanfrage (``created_at``) bis zu ihrem **ersten**
    Angebot (``created_at``), im Schnitt über die Angebote der letzten 90
    Tage. Die Anfrage eines Angebots: ``inquiry_id``, sonst über die
    Einkaufsanfrage (``purchase_inquiry_id`` -> ``sales_inquiry_id``) - wie
    :func:`offene_anfragen`. Ein Angebot ohne Anfrage zählt nicht."""
    anfragen = {a.get("id"): a for a in await k.verkaufsanfragen()}
    ea_zu_va = {e.get("id"): e.get("sales_inquiry_id") for e in await k.einkaufsanfragen()}
    erste: dict = {}
    for q in await k.angebote_kurz():
        va_id = q.get("inquiry_id") or ea_zu_va.get(q.get("purchase_inquiry_id"))
        ende = zeitpunkt(q.get("created_at"))
        if not va_id or va_id not in anfragen or ende is None:
            continue
        if va_id not in erste or ende < erste[va_id][0]:
            erste[va_id] = (ende, q)
    fenster = _fenster(k)
    dauern = []
    for va_id, (ende, q) in erste.items():
        start = zeitpunkt(anfragen[va_id].get("created_at"))
        if start is None or ende < start or not fenster.enthaelt(deutsche_zeit(ende).date()):
            continue
        if await k.mein_angebot(q):
            dauern.append((ende - start).total_seconds() / 86400)
    return {"wert": _schnitt(dauern),
            "hinweis": (f"Ø aus {_mehrzahl(len(dauern), 'Angebot', 'Angeboten')}"
                        if dauern else "kein Angebot aus einer Anfrage in 90 Tagen")}


async def neue_anfragen_monat(k: Kontext) -> dict:
    """Verkaufsanfragen, angelegt (``created_at``) im laufenden Monat."""
    anfragen = [a for a in await k.verkaufsanfragen() if k.meine_anfrage(a)]

    def im(zeitraum: Zeitraum) -> int:
        return sum(1 for a in anfragen if zeitraum.enthaelt(deutsches_datum(a.get("created_at"))))
    return {"wert": im(k.zeit.monat), "vorjahr": im(k.zeit.monat_vorjahr)}


async def abschlussquote_90(k: Kontext) -> dict:
    """Angenommen / (angenommen + abgelehnt) der in 90 Tagen entschiedenen
    Angebote (:func:`abschlussquote`, Zeitpunkt :func:`entscheidungstag`)."""
    angebote = [q for q in await k.angebote_kurz() if await k.mein_angebot(q)]
    return quote_kennzahl(*abschlussquote(angebote, k.zeit.heute))


# ............................................................... Einkauf

async def anfragen_warten_auf_preis(k: Kontext) -> dict:
    """``purchase_inquiries`` im Status ``sent``; die älteste nach ``sent_at``,
    sonst ``created_at``."""
    anfragen = [e for e in await k.einkaufsanfragen() if e.get("status") == "sent"]
    return {"anzahl": len(anfragen),
            "hinweis": _aelteste(k.zeit.heute,
                                 [e.get("sent_at") or e.get("created_at") for e in anfragen])}


async def freigegeben_nicht_bestellt(k: Kontext) -> dict:
    """``sales_quotes`` ``approved`` ohne ``merged_into`` und ohne Bestellung
    (:meth:`Kontext.angebote_mit_bestellung`); eines nur aus Lagerware zählt
    nicht (:func:`nur_lagerware`)."""
    bestellt = await k.angebote_mit_bestellung()
    angebote = [q for q in await k.angebote_offen()
                if q.get("status") == "approved" and _nicht_zusammengefuehrt(q)
                and q.get("id") not in bestellt and not nur_lagerware(q)]
    return {"anzahl": len(angebote)}


async def bestellentwuerfe(k: Kontext) -> dict:
    """``purchase_orders`` ``draft``/``pending`` ohne ``merged_into``; Betrag
    der Einkaufswert netto (``bestellsumme``, wie die Bestellung ihn führt)."""
    faktoren = await k.klischee_faktoren()
    entwuerfe = [b for b in await k.bestellungen()
                 if b.get("status") in ("draft", "pending") and _nicht_zusammengefuehrt(b)]
    return {"anzahl": len(entwuerfe),
            "betrag": round(sum(bestellsumme(b.get("items") or [], faktoren) for b in entwuerfe), 2),
            "hinweis": "Einkaufswert netto" if entwuerfe else None}


def _offene_lieferungen(bestellungen: list) -> list:
    """``[(bestellung, (jahr, kw), offene_positionen), ...]`` der bestellten
    Bestellungen (``ordered``/``delivered``, nicht zusammengeführt) mit
    Liefer-KW (``utils.kalenderwoche.liefer_kw``) und Positionen, die noch
    nicht im Wareneingang sind (:func:`nicht_im_wareneingang`)."""
    ergebnis = []
    for b in bestellungen:
        if b.get("status") not in BESTELLT_OFFEN or not _nicht_zusammengefuehrt(b):
            continue
        offen = [p for p in b.get("items") or [] if isinstance(p, dict) and nicht_im_wareneingang(p)]
        if not offen:
            continue
        kw, jahr = liefer_kw(b)
        ergebnis.append((b, (jahr, kw) if kw and jahr else None, offen))
    return ergebnis


async def lieferungen_ueberfaellig(k: Kontext) -> dict:
    """Bestellte Bestellungen, deren Liefer-KW vor der laufenden liegt und die
    noch Positionen ohne Wareneingang haben. Ohne KW zählt keine."""
    treffer = [(kw, offen) for _b, kw, offen in _offene_lieferungen(await k.bestellungen())
               if kw is not None and kw < k.zeit.kw]
    if not treffer:
        return {"anzahl": 0}
    aelteste = min(kw for kw, _ in treffer)
    positionen = sum(len(offen) for _, offen in treffer)
    return {"anzahl": len(treffer),
            "hinweis": (f"{_mehrzahl(positionen, 'Position', 'Positionen')}"
                        f" · älteste KW {aelteste[1]}/{aelteste[0]}")}


async def _kritische_lagerware(k: Kontext) -> dict:
    """Lagerware in den Stufen ``empty``/``low`` - über den Lagerbestand-Tab
    (``get_internal_warehouse_stock``, ``stock_level``), nie nachgebaut."""
    zeilen = (await k.lagerbestand()).get("items") or []
    leer = sum(1 for z in zeilen if z.get("stock_level") == "empty")
    knapp = sum(1 for z in zeilen if z.get("stock_level") == "low")
    return {"anzahl": leer + knapp,
            "hinweis": f"{number_de(leer, 0)} leer, {number_de(knapp, 0)} fast leer"}


async def lagerware_unter_mindestbestand(k: Kontext) -> dict:
    werte = await _kritische_lagerware(k)
    return {**werte, "hinweis": werte["hinweis"] if werte["anzahl"] else None}


async def _lieferungen_in_kw(k: Kontext, ziel: tuple) -> dict:
    treffer = [offen for _b, kw, offen in _offene_lieferungen(await k.bestellungen()) if kw == ziel]
    menge = sum(_zahl(p.get("quantity")) for offen in treffer for p in offen)
    return {"wert": len(treffer), "hinweis": _stueck(menge) if treffer else None}


async def lieferungen_diese_kw(k: Kontext) -> dict:
    """Bestellungen mit Liefer-KW = laufende KW und Positionen ohne
    Wareneingang; Hinweis: deren bestellte Menge."""
    return await _lieferungen_in_kw(k, k.zeit.kw)


async def lieferungen_naechste_kw(k: Kontext) -> dict:
    return await _lieferungen_in_kw(k, k.zeit.naechste_kw)


async def _bestellvolumen(k: Kontext, zeitraum: Zeitraum) -> float:
    """EK netto (``bestellsumme``) der bestellten Bestellungen (``ordered``,
    ``delivered``, ``completed``, nicht zusammengeführt) mit Bestellzeitpunkt
    im Zeitraum: ``ordered_at`` (setzt „Bestellt“ seit 2026-12-02), davor
    ``created_at``."""
    faktoren = await k.klischee_faktoren()
    summe = 0.0
    for b in await k.bestellungen():
        if b.get("status") not in BESTELLT or not _nicht_zusammengefuehrt(b):
            continue
        if zeitraum.enthaelt(deutsches_datum(b.get("ordered_at") or b.get("created_at"))):
            summe += bestellsumme(b.get("items") or [], faktoren)
    return round(summe, 2)


async def bestellvolumen_monat(k: Kontext) -> dict:
    return {"wert": await _bestellvolumen(k, k.zeit.monat),
            "vorjahr": await _bestellvolumen(k, k.zeit.monat_vorjahr),
            "zusatz": _jahr_zeile(await _bestellvolumen(k, k.zeit.jahr))}


async def ware_unterwegs(k: Kontext) -> dict:
    """Einkaufswert netto (``bestellsumme``) der Positionen bestellter
    Bestellungen, die noch nicht im Wareneingang sind
    (:func:`_offene_lieferungen`) - Ware, die bestellt ist und noch kommt."""
    faktoren = await k.klischee_faktoren()
    offene = _offene_lieferungen(await k.bestellungen())
    wert = sum(bestellsumme(offen, faktoren) for _b, _kw, offen in offene)
    menge = sum(_zahl(p.get("quantity")) for _b, _kw, offen in offene for p in offen)
    return {"wert": round(wert, 2),
            "hinweis": (f"{_mehrzahl(len(offene), 'Bestellung', 'Bestellungen')} · {_stueck(menge)}"
                        if offene else None)}


#: Einkaufsanfragen, an denen noch gearbeitet wird.
EINKAUFSANFRAGE_OFFEN = ("draft", "pending", "sent")


async def offene_einkaufsanfragen(k: Kontext) -> dict:
    """``purchase_inquiries`` im Entwurf, offen oder beim Lieferanten."""
    offen = [e for e in await k.einkaufsanfragen() if e.get("status") in EINKAUFSANFRAGE_OFFEN]
    beim_lieferanten = sum(1 for e in offen if e.get("status") == "sent")
    return {"wert": len(offen),
            "hinweis": (f"davon {number_de(beim_lieferanten, 0)} beim Lieferanten"
                        if beim_lieferanten else None)}


#: Hinweis der Zahlen, die das Eingangsdatum brauchen, solange es keines gibt.
OHNE_EINGANGSDATUM = "noch kein Wareneingang mit Datum"


def wareneingaenge(bestellungen) -> list:
    """``[(bestellung, position, eingangstag), ...]`` - Positionen bestellter
    Bestellungen (nicht zusammengeführt) mit Ist-Menge **und** Eingangsdatum.

    ``received_at`` schreibt der Wareneingang seit 2026-12-03 bei der ersten
    Erfassung (``PUT /warehouse/incoming/receive``). Ältere Wareneingänge
    haben keines und zählen nicht - ein geratenes Datum wäre schlimmer als
    eine fehlende Zahl."""
    ergebnis = []
    for b in bestellungen:
        if b.get("status") not in BESTELLT or not _nicht_zusammengefuehrt(b):
            continue
        for p in b.get("items") or []:
            if not isinstance(p, dict) or _zahl(p.get("received_quantity")) <= 0:
                continue
            tag = deutsches_datum(p.get("received_at"))
            if tag is not None:
                ergebnis.append((b, p, tag))
    return ergebnis


async def _eingaenge_im_fenster(k: Kontext) -> list:
    fenster = _fenster(k)
    return [(b, p, tag) for b, p, tag in wareneingaenge(await k.bestellungen())
            if fenster.enthaelt(tag)]


async def toleranzabweichungen_90(k: Kontext) -> dict:
    """Wareneingänge der letzten 90 Tage, deren Ist-Menge
    (``received_quantity``) außerhalb der Mengentoleranz der **bestellten**
    Menge (``quantity``) liegt - Grenzen aus ``warehouse.check_tolerance``.

    Bewusst gegen die Bestellmenge, nicht wie die Spalte „Toleranz“ im
    Wareneingang gegen die vom Lieferanten gemeldete Menge
    (``delivered_quantity``): dort geht es um die Zählung (stimmt die
    Lieferung mit dem Lieferschein?), hier um den Lieferanten - 40.000
    geliefert und gezählt bei 50.000 bestellt ist im Wareneingang in Ordnung
    und für den Einkauf eine Unterlieferung."""
    from routes.warehouse import check_tolerance

    eingaenge = await _eingaenge_im_fenster(k)
    if not eingaenge:
        return {"wert": None, "hinweis": OHNE_EINGANGSDATUM}
    ausserhalb = 0
    for _b, p, _tag in eingaenge:
        bestellt = int(_zahl(p.get("quantity")))
        if check_tolerance(bestellt, _zahl(p.get("received_quantity")))["status"] != "ok":
            ausserhalb += 1
    return {"wert": ausserhalb,
            "hinweis": (f"von {_mehrzahl(len(eingaenge), 'Wareneingang', 'Wareneingängen')}"
                        " · Ist-Menge gegen Bestellmenge")}


async def liefertreue_90(k: Kontext) -> dict:
    """Anteil der Wareneingänge der letzten 90 Tage, die spätestens in der
    zugesagten Liefer-KW ankamen (:func:`puenktlich`, KW aus ``liefer_kw`` -
    wie „Lieferungen überfällig“). Ohne zugesagte KW zählt die Position nicht."""
    gewertet = rechtzeitig = 0
    for b, _p, tag in await _eingaenge_im_fenster(k):
        kw, jahr = liefer_kw(b)
        urteil = puenktlich(tag, (jahr, kw) if kw and jahr else None)
        if urteil is None:
            continue
        gewertet += 1
        rechtzeitig += urteil
    if not gewertet:
        return {"wert": None, "hinweis": OHNE_EINGANGSDATUM}
    return {"wert": round(rechtzeitig / gewertet * 100, 1),
            "hinweis": (f"{number_de(rechtzeitig, 0)} von "
                        f"{_mehrzahl(gewertet, 'Position', 'Positionen')} in der zugesagten KW")}


async def lieferzeit_90(k: Kontext) -> dict:
    """Tage vom Bestellen (``ordered_at``, davor ``created_at``) bis zum
    Wareneingang (``received_at``), im Schnitt über die Wareneingänge der
    letzten 90 Tage."""
    dauern = []
    for b, _p, tag in await _eingaenge_im_fenster(k):
        bestellt = deutsches_datum(b.get("ordered_at") or b.get("created_at"))
        if bestellt is not None and tag >= bestellt:
            dauern.append((tag - bestellt).days)
    if not dauern:
        return {"wert": None, "hinweis": OHNE_EINGANGSDATUM}
    return {"wert": _schnitt(dauern),
            "hinweis": f"Bestellt bis Wareneingang · {_mehrzahl(len(dauern), 'Position', 'Positionen')}"}


async def bestellvolumen_12_monate(k: Kontext) -> list:
    """EK netto je Monat wie :func:`_bestellvolumen` (Bestellzeitpunkt
    ``ordered_at``, davor ``created_at``) - der laufende Monat stimmt mit
    „Bestellvolumen im Monat“."""
    faktoren = await k.klischee_faktoren()
    return monatsreihe(k.zeit.heute, [
        (deutsches_datum(b.get("ordered_at") or b.get("created_at")),
         bestellsumme(b.get("items") or [], faktoren))
        for b in await k.bestellungen()
        if b.get("status") in BESTELLT and _nicht_zusammengefuehrt(b)])


async def top_lieferanten(k: Kontext) -> list:
    """Die fünf Lieferanten mit dem höchsten Bestellvolumen im laufenden Jahr
    (wie :func:`_bestellvolumen`); der Name aus dem Lieferantenstamm, sonst
    der an der Bestellung."""
    faktoren = await k.klischee_faktoren()
    je_lieferant, namen = {}, {}
    for b in await k.bestellungen():
        lieferant = b.get("supplier_id")
        if not lieferant or b.get("status") not in BESTELLT or not _nicht_zusammengefuehrt(b):
            continue
        if not k.zeit.jahr.enthaelt(deutsches_datum(b.get("ordered_at") or b.get("created_at"))):
            continue
        je_lieferant[lieferant] = (je_lieferant.get(lieferant, 0.0)
                                   + bestellsumme(b.get("items") or [], faktoren))
        if b.get("supplier_name"):
            namen.setdefault(lieferant, b["supplier_name"])
    beste = _beste(je_lieferant)
    ids = [lid for _netto, lid in beste]
    stamm = {}
    if ids:
        stamm = {s["id"]: s.get("name") for s in await k.db.suppliers.find(
            {"id": {"$in": ids}}, {"_id": 0, "id": 1, "name": 1}).to_list(len(ids))}
    return [{"lieferant_id": lid, "name": stamm.get(lid) or namen.get(lid) or "Unbekannt",
             "netto": round(netto, 2)} for netto, lid in beste]


def _beste(je_schluessel: dict, anzahl: int = 5) -> list:
    """``[(betrag, schluessel), ...]`` - die höchsten Beträge über 0, bei
    Gleichstand nach Schlüssel (feste Reihenfolge)."""
    return sorted(((betrag, s) for s, betrag in je_schluessel.items() if betrag > 0),
                  key=lambda t: (-t[0], t[1]))[:anzahl]


# ............................................................... Buchhaltung

def _abholzeit(fracht: dict):
    """Wann die Ware rausging: der letzte Wechsel auf ``picked_up`` im
    Warenausgang, sonst ``pickup_date``, ``updated_at``, ``created_at``."""
    for eintrag in reversed(fracht.get("outgoing_status_history") or []):
        if isinstance(eintrag, dict) and eintrag.get("to_status") == "picked_up":
            return eintrag.get("changed_at")
    return fracht.get("pickup_date") or fracht.get("updated_at") or fracht.get("created_at")


async def versendet_nicht_berechnet(k: Kontext) -> dict:
    """``registered_freight``, die raus ist - im Warenausgang „Abgeholt“
    (``outgoing_status = picked_up``, dort entsteht die Auto-Rechnung) oder
    als Fracht ``abgeholt``/``zugestellt`` - und zu der es keine Rechnung
    gibt: weder ``invoice_id`` an der Fracht noch eine Ausgangsrechnung (kein
    Storno-Beleg) mit ihrer ``freight_id``. Ein Rechnungsentwurf zählt als
    Rechnung (er steht unter „Rechnungsentwürfe“)."""
    berechnet = {r.get("freight_id") for r in await k.rechnungen()
                 if r.get("freight_id") and not r.get("is_storno")}
    offen = [f for f in await k.abgeholte_frachten()
             if not f.get("invoice_id") and f.get("id") not in berechnet]
    return {"anzahl": len(offen),
            "hinweis": _aelteste(k.zeit.heute, [_abholzeit(f) for f in offen])}


async def rechnungsentwuerfe(k: Kontext) -> dict:
    """Ausgangsrechnungen im Status ``draft``; Betrag netto."""
    entwuerfe = [r for r in await k.rechnungen() if r.get("status") == "draft"]
    netto = sum([(await k.summen(r))[0] for r in entwuerfe])
    return {"anzahl": len(entwuerfe), "betrag": round(netto, 2)}


async def ueberfaellige_rechnungen(k: Kontext) -> dict:
    """Dieselbe Regel wie das Mahnwesen: ``invoices._ueberfaellig_filter``
    (``sent``/``overdue``, fällig vor jetzt, kein Storno-Beleg), dazu wie die
    Arbeitsliste nur mit offenem Betrag. Betrag: offen, also brutto."""
    from routes.invoices import _ueberfaellig_filter

    rechnungen = await k._alle("invoices", _ueberfaellig_filter(k.zeit.jetzt),
                               {"_id": 0, "id": 1, "customer_id": 1, "items": 1,
                                "transport_costs": 1, "paid_amount": 1, "payments": 1},
                               "überfällige Rechnungen")
    offen = [b for b in [await k.offener_betrag(r) for r in rechnungen] if b > 0]
    return {"anzahl": len(offen), "betrag": round(sum(offen), 2),
            "hinweis": "offener Betrag, brutto" if offen else None}


async def eingangsrechnungen_faellig(k: Kontext) -> dict:
    """``incoming_invoices`` ohne ``is_paid`` mit ``due_date`` bis heute + 7
    Tage (überfällige eingeschlossen). Betrag ``gross_amount``, ohne ihn
    ``net_amount`` - zu zahlen ist brutto."""
    bis = k.zeit.heute + timedelta(days=7)
    faellig, ueberfaellig, summe = 0, 0, 0.0
    for d in await k.eingangsrechnungen():
        tag = deutsches_datum(d.get("due_date"))
        if tag is None or tag > bis:
            continue
        faellig += 1
        ueberfaellig += tag < k.zeit.heute
        summe += _zu_zahlen(d)
    hinweis = None
    if faellig:
        hinweis = (f"davon {number_de(ueberfaellig, 0)} überfällig · brutto"
                   if ueberfaellig else "brutto")
    return {"anzahl": faellig, "betrag": round(summe, 2), "hinweis": hinweis}


def _zu_zahlen(eingangsrechnung: dict) -> float:
    """``gross_amount``, ohne ihn ``net_amount`` - zu zahlen ist brutto."""
    return _zahl(eingangsrechnung.get("gross_amount")) or _zahl(eingangsrechnung.get("net_amount"))


#: Text je Belegart der DATEV-Buchungen.
_DATEV_ARTEN = (("invoice", "Ausgangsrechnung", "Ausgangsrechnungen"),
                ("credit_note", "Gutschrift", "Gutschriften"),
                ("incoming_invoice", "Eingangsrechnung", "Eingangsrechnungen"))


async def nicht_an_datev(k: Kontext) -> dict:
    """Was der DATEV-Export mit „nur noch nicht exportierte“ (Vorgabe)
    enthielte - **dieselbe Auswahl**, weil es dieselbe Funktion ist
    (``routes/datev._collect_bookings``), nur ohne Zeitraum. Gezählt werden
    Belege, nicht Buchungszeilen (eine Rechnung mit 19 % und 7 % ist zwei
    Zeilen). Was der Export überspringt (Entwurf, Eingangsrechnung ohne Betrag
    oder Lieferant), zählt nicht - es käme auch nicht in den Stapel."""
    from routes.datev import DOCUMENT_TYPES, _collect_bookings

    daten = await _collect_bookings(k.db, datetime(1900, 1, 1), datetime(2999, 12, 30),
                                    set(DOCUMENT_TYPES), True)
    belege = {(b.document_type, b.source_id) for b in daten["bookings"]}
    teile = []
    for art, eins, viele in _DATEV_ARTEN:
        n = sum(1 for typ, _ in belege if typ == art)
        if n:
            teile.append(_mehrzahl(n, eins, viele))
    return {"anzahl": len(belege), "hinweis": " · ".join(teile) or None}


async def _umsatz(k: Kontext, zeitraum: Zeitraum) -> float:
    return round(sum(netto for tag, _k, _n, netto in await k.umsatzbelege()
                     if zeitraum.enthaelt(tag)), 2)


async def umsatz_monat(k: Kontext) -> dict:
    """Netto nach Rechnungsdatum im laufenden Monat (:meth:`Kontext.umsatzbelege`)."""
    return {"wert": await _umsatz(k, k.zeit.monat),
            "vorjahr": await _umsatz(k, k.zeit.monat_vorjahr)}


async def umsatz_jahr(k: Kontext) -> dict:
    return {"wert": await _umsatz(k, k.zeit.jahr),
            "vorjahr": await _umsatz(k, k.zeit.jahr_vorjahr)}


async def _zahlungen(k: Kontext, zeitraum: Zeitraum) -> tuple:
    """Barbeträge (``payments[].amount``) mit Zahlungsdatum (``date``, sonst
    ``created_at``) im Zeitraum. Eine verrechnete Gutschrift und der Skonto
    sind keine Zahlung (``credit_amount``, ``skonto_amount``)."""
    summe, anzahl = 0.0, 0
    for r in await k.rechnungen():
        for p in r.get("payments") or []:
            if not isinstance(p, dict) or not _zahl(p.get("amount")):
                continue
            if zeitraum.enthaelt(deutsches_datum(p.get("date") or p.get("created_at"))):
                summe += _zahl(p.get("amount"))
                anzahl += 1
    return round(summe, 2), anzahl


async def zahlungseingaenge_monat(k: Kontext) -> dict:
    wert, anzahl = await _zahlungen(k, k.zeit.monat)
    vorjahr, _ = await _zahlungen(k, k.zeit.monat_vorjahr)
    jahr, _ = await _zahlungen(k, k.zeit.jahr)
    return {"wert": wert, "vorjahr": vorjahr,
            "hinweis": _mehrzahl(anzahl, "Zahlung", "Zahlungen"),
            "zusatz": _jahr_zeile(jahr)}


async def zahlungsdauer_90(k: Kontext) -> dict:
    """Wie lange Kunden bis zur Zahlung brauchen (:func:`zahlungsdauer`)."""
    schnitt, anzahl = zahlungsdauer(await k.rechnungen(), k.zeit.heute)
    return {"wert": schnitt,
            "hinweis": (f"Rechnungsdatum bis Zahlung · "
                        f"{_mehrzahl(anzahl, 'Rechnung', 'Rechnungen')}"
                        if anzahl else "keine bezahlte Rechnung in 90 Tagen")}


def _ueberfaellig(k: Kontext, rechnung: dict) -> bool:
    """``due_date`` vor jetzt - dieselbe Grenze wie im Mahnwesen; ohne
    Fälligkeit ist nichts überfällig."""
    return (zeitpunkt(rechnung.get("due_date")) or k.zeit.jetzt) < k.zeit.jetzt


async def forderungen_ueberfaellig(k: Kontext) -> dict:
    """Offener Betrag (brutto) der offenen Ausgangsrechnungen, die fällig
    waren (:meth:`Kontext.offene_rechnungen`, :func:`_ueberfaellig`)."""
    faellig = [(r, b) for r, b in await k.offene_rechnungen() if _ueberfaellig(k, r)]
    hinweis = None
    if faellig:
        teile = [_mehrzahl(len(faellig), "Rechnung", "Rechnungen"),
                 _aelteste(k.zeit.heute, [r.get("due_date") for r, _b in faellig])]
        hinweis = " · ".join(t for t in teile if t)
    return {"wert": round(sum(b for _r, b in faellig), 2), "hinweis": hinweis}


async def verbindlichkeiten(k: Kontext) -> dict:
    """Unbezahlte Eingangsrechnungen, brutto (:func:`_zu_zahlen`)."""
    offen = await k.eingangsrechnungen()
    return {"wert": round(sum(_zu_zahlen(d) for d in offen), 2),
            "hinweis": (f"{_mehrzahl(len(offen), 'Rechnung', 'Rechnungen')} · brutto"
                        if offen else None)}


async def offene_gutschriften(k: Kontext) -> dict:
    """Gutschriften, die weder verrechnet noch ausgezahlt sind
    (``settlement_status = offen``, CLAUDE.md 5.6a) - Guthaben der Kunden,
    brutto wie auf dem Beleg."""
    offen = [g for g in await k.gutschriften()
             if (g.get("settlement_status") or "offen") == "offen"]
    brutto = sum([(await k.summen(g))[1] for g in offen])
    return {"wert": round(abs(brutto), 2),
            "hinweis": _mehrzahl(len(offen), "Gutschrift", "Gutschriften") if offen else None}


async def laufende_mahnungen(k: Kontext) -> dict:
    """Offene Ausgangsrechnungen, zu denen es eine Mahnung gibt
    (``dunning_processes.invoice_id``). Eine bezahlte Rechnung zählt nicht
    mehr, auch wenn ihre Mahnung stehen bleibt."""
    offen = {r.get("id"): b for r, b in await k.offene_rechnungen() if r.get("id")}
    gemahnt = set()
    if offen:
        gemahnt = await k._distinct("dunning_processes", "invoice_id",
                                    {"invoice_id": {"$in": sorted(offen)}})
    betrag = sum(offen[i] for i in gemahnt if i in offen)
    return {"wert": len(gemahnt),
            "hinweis": f"offen {_euro(betrag)}, brutto" if gemahnt else None}


#: So weit schaut die Vorschau.
VORSCHAU_TAGE = 30


async def vorschau_30(k: Kontext) -> dict:
    """Was in 30 Tagen fällig ist, Forderungen minus Verbindlichkeiten.

    Forderungen: offener Betrag der offenen Ausgangsrechnungen mit
    ``due_date`` bis heute + 30 Tage (überfällige eingeschlossen).
    Verbindlichkeiten: unbezahlte Eingangsrechnungen ebenso. Ein Beleg ohne
    Fälligkeit gilt als fällig - er steht offen da. Keine Planung: weder
    Skonto noch offene Gutschriften noch künftige Belege."""
    bis = k.zeit.heute + timedelta(days=VORSCHAU_TAGE)

    def faellig(wert) -> bool:
        return (deutsches_datum(wert) or k.zeit.heute) <= bis
    forderungen = sum(b for r, b in await k.offene_rechnungen() if faellig(r.get("due_date")))
    schulden = sum(_zu_zahlen(d) for d in await k.eingangsrechnungen()
                   if faellig(d.get("due_date")))
    return {"wert": round(forderungen - schulden, 2),
            "hinweis": (f"Forderungen {_euro(forderungen)} · "
                        f"Verbindlichkeiten {_euro(schulden)}")}


async def _provisionen(k: Kontext) -> list:
    return await k._einmal("prov", lambda: k._alle(
        "commissions", {}, {"_id": 0, "status": 1, "commission_amount": 1, "commission_date": 1},
        "Provisionen"))


async def provisionen_offen(k: Kontext) -> dict:
    """``commissions`` noch nicht ausgezahlt: weder ``paid`` („Ausgezahlt“)
    noch storniert (``cancelled``/``storniert``)."""
    offen = [p for p in await _provisionen(k)
             if p.get("status") not in ("paid", "cancelled", "storniert")]
    return {"wert": round(sum(_zahl(p.get("commission_amount")) for p in offen), 2),
            "hinweis": _mehrzahl(len(offen), "Provision", "Provisionen")}


async def _provisionen_im(k: Kontext, zeitraum: Zeitraum) -> float:
    return round(sum(_zahl(p.get("commission_amount")) for p in await _provisionen(k)
                     if zeitraum.enthaelt(deutsches_datum(p.get("commission_date")))), 2)


async def provisionen_monat(k: Kontext) -> dict:
    """Wie ``dashboard._provisionen_des_monats`` (``commission_date`` im
    Monat, jeder Status), aber mit dem deutschen Monat."""
    return {"wert": await _provisionen_im(k, k.zeit.monat),
            "vorjahr": await _provisionen_im(k, k.zeit.monat_vorjahr),
            "zusatz": _jahr_zeile(await _provisionen_im(k, k.zeit.jahr))}


async def op_alter_liste(k: Kontext) -> list:
    """Offene Ausgangsrechnungen (:meth:`Kontext.offene_rechnungen`) nach
    Tagen seit dem Rechnungsdatum (ohne es ``created_at``), offener Betrag."""
    posten = [(deutsches_datum(r.get("invoice_date") or r.get("created_at")), offen)
              for r, offen in await k.offene_rechnungen()]
    return op_alter(posten, k.zeit.heute)


# ............................................................... Lager

async def wareneingaenge_diese_woche(k: Kontext) -> dict:
    """Positionen bestellter Bestellungen mit Liefer-KW = laufende KW, noch
    nicht im Wareneingang (wie :func:`lieferungen_diese_kw`, aber je Position)."""
    treffer = [offen for _b, kw, offen in _offene_lieferungen(await k.bestellungen())
               if kw == k.zeit.kw]
    positionen = sum(len(offen) for offen in treffer)
    menge = sum(_zahl(p.get("quantity")) for offen in treffer for p in offen)
    return {"anzahl": positionen,
            "hinweis": (f"{_stueck(menge)} aus {_mehrzahl(len(treffer), 'Bestellung', 'Bestellungen')}"
                        if positionen else None)}


async def erfasst_nicht_an_logistik(k: Kontext) -> dict:
    """Positionen bestellter Bestellungen mit Ist-Menge (``received_quantity``),
    aber ohne ``sent_to_logistics``."""
    positionen = [p for b in await k.bestellungen()
                  if b.get("status") in BESTELLT_OFFEN and _nicht_zusammengefuehrt(b)
                  for p in b.get("items") or []
                  if isinstance(p, dict) and _zahl(p.get("received_quantity"))
                  and not p.get("sent_to_logistics")]
    menge = sum(_zahl(p.get("received_quantity")) for p in positionen)
    return {"anzahl": len(positionen), "hinweis": _stueck(menge) if positionen else None}


async def _verpackung(k: Kontext, filter_: dict) -> tuple:
    """``(positionen, menge)`` über ``packing_items`` - eine Aggregation."""
    ergebnis = await k.db.packing_items.aggregate([
        {"$match": filter_},
        {"$group": {"_id": None, "n": {"$sum": 1},
                    "menge": {"$sum": {"$ifNull": ["$quantity_production", 0]}}}},
    ]).to_list(1)
    if not ergebnis:
        return 0, 0
    return int(ergebnis[0].get("n") or 0), _zahl(ergebnis[0].get("menge"))


async def in_kommissionierung(k: Kontext) -> dict:
    """``packing_items`` im Status ``in_verpackung`` (Lager -> Kommissionierung)."""
    n, menge = await _verpackung(k, {"status": "in_verpackung"})
    return {"anzahl": n, "hinweis": _stueck(menge) if n else None}


#: Anzeige der Stufen im Warenausgang (``warehouse.OUTGOING_STATUS_LABELS``).
_AUSGANG_STUFEN = (("packed", "kommissioniert"), ("labeled", "beklebt"),
                   ("ready", "bereit zur Abholung"))


async def bereit_zur_abholung(k: Kontext) -> dict:
    """Was der Warenausgang zeigt: ``registered_freight`` mit
    ``sent_to_warehouse`` und noch nicht ``picked_up`` (fehlt der Status,
    gilt ``packed`` wie dort). Der Hinweis teilt nach Stufe."""
    frachten = await k._alle("registered_freight",
                             {"sent_to_warehouse": True, "outgoing_status": {"$ne": "picked_up"}},
                             {"_id": 0, "outgoing_status": 1}, "Warenausgang")
    je_stufe = {}
    for f in frachten:
        stufe = f.get("outgoing_status") or "packed"
        je_stufe[stufe] = je_stufe.get(stufe, 0) + 1
    teile = [f"{number_de(je_stufe[s], 0)} {text}" for s, text in _AUSGANG_STUFEN if je_stufe.get(s)]
    return {"anzahl": len(frachten), "hinweis": " · ".join(teile) or None}


async def offene_musterauftraege(k: Kontext) -> dict:
    """``packing_items`` mit offenem ``sample_request`` (Bestätigen und
    Verwerfen setzen ihn auf ``None``, CLAUDE.md 5.5b)."""
    return {"anzahl": await k.db.packing_items.count_documents({"sample_request": {"$ne": None}})}


async def offene_pickliste(k: Kontext) -> dict:
    """Wie die Pickliste (``GET /packing-items?for_packlist=true``, Filter
    „Offen“ als Vorgabe): Status ``offen``, ``quantity_production > 0``, nicht
    beim Lager-Kunden."""
    lager = await k.lager_kunde_id()
    basis = {"status": "offen", "quantity_production": {"$gt": 0}, "customer_id": {"$ne": lager}}
    anzahl = await k.db.packing_items.count_documents(basis)
    geplant = await k.db.packing_items.count_documents(
        {**basis, "scheduled_send_at": {"$nin": [None, ""]}}) if anzahl else 0
    return {"anzahl": anzahl,
            "hinweis": f"davon {number_de(geplant, 0)} geplant" if geplant else None}


async def lagerbestand(k: Kontext) -> dict:
    """Wie ``dashboard._eingelagerte_menge`` (``warehouse_stock_quantity``):
    ``quantity_production`` der Positionen des Lager-Kunden im Status ``offen``."""
    _n, menge = await _verpackung(k, {"customer_id": await k.lager_kunde_id(), "status": "offen"})
    return {"wert": int(menge)}


async def lagerware_kritisch(k: Kontext) -> dict:
    """Wie ``critical_stock_articles``: Lagerware ``empty``/``low``."""
    werte = await _kritische_lagerware(k)
    return {"wert": werte["anzahl"], "hinweis": werte["hinweis"]}


async def zulauf(k: Kontext) -> dict:
    """``totals.zulauf`` des Lagerbestands (``zulauf_je_artikel``): bestellt,
    noch nicht eingelagert."""
    bestand = await k.lagerbestand()
    bestellungen = {e.get("order_id") for z in bestand.get("items") or []
                    for e in z.get("zulauf") or [] if e.get("order_id")}
    menge = int((bestand.get("totals") or {}).get("zulauf") or 0)
    return {"wert": menge,
            "hinweis": f"aus {_mehrzahl(len(bestellungen), 'Bestellung', 'Bestellungen')}"
            if bestellungen else None}


async def geplante_auslagerungen_7_tage(k: Kontext) -> dict:
    """Geplante Lager-Auslagerungen (``perform_lager_pick`` mit Termin) mit
    ``scheduled_send_at`` bis in sieben Tagen, noch ``offen``.

    Zwei Zustände (CLAUDE.md 5.5a): noch reserviert beim Lager-Kunden
    (``planned_customer_id``) oder sieben Tage vorher an den Kunden übergeben.
    Eine übergebene ist von einem „Geplant senden“ der Pickliste nur über die
    Entnahme zu unterscheiden: ihre ID steht als ``entnahme_id`` an den
    Abgängen der Lose (``stock_movements``). Eine Abfrage dafür, nicht eine
    je Position.
    """
    ende = k.zeit.jetzt + timedelta(days=7)
    kandidaten = await k._alle(
        "packing_items", {"status": "offen", "scheduled_send_at": {"$lte": ende}},
        {"_id": 0, "id": 1, "planned_customer_id": 1, "quantity_production": 1},
        "geplante Auslagerungen")
    uebergeben = [p["id"] for p in kandidaten if not p.get("planned_customer_id") and p.get("id")]
    aus_dem_lager = set()
    if uebergeben:
        aus_dem_lager = await k._distinct(
            "packing_items", "stock_movements.entnahme_id",
            {"customer_id": await k.lager_kunde_id(),
             "stock_movements.entnahme_id": {"$in": uebergeben}})
    treffer = [p for p in kandidaten
               if p.get("planned_customer_id") or p.get("id") in aus_dem_lager]
    menge = sum(_zahl(p.get("quantity_production")) for p in treffer)
    return {"wert": len(treffer), "hinweis": _stueck(menge) if treffer else None}


async def wareneingaenge_monat(k: Kontext) -> dict:
    """Positionen mit Wareneingang (``received_at``) im laufenden Monat;
    Hinweis: ihre Ist-Menge. Gibt es noch gar kein Eingangsdatum, fehlt der
    Wert, statt 0 zu behaupten (:data:`OHNE_EINGANGSDATUM`)."""
    alle = wareneingaenge(await k.bestellungen())
    if not alle:
        return {"wert": None, "hinweis": OHNE_EINGANGSDATUM}
    monat = [p for _b, p, tag in alle if k.zeit.monat.enthaelt(tag)]
    menge = sum(_zahl(p.get("received_quantity")) for p in monat)
    return {"wert": len(monat), "hinweis": _stueck(menge) if monat else None}


async def warenausgaenge_monat(k: Kontext) -> dict:
    """Frachten, die im laufenden Monat rausgingen
    (:meth:`Kontext.abgeholte_frachten`, Zeitpunkt :func:`_abholzeit`)."""
    tage = [deutsches_datum(_abholzeit(f)) for f in await k.abgeholte_frachten()]

    def im(zeitraum: Zeitraum) -> int:
        return sum(1 for tag in tage if zeitraum.enthaelt(tag))
    return {"wert": im(k.zeit.monat), "vorjahr": im(k.zeit.monat_vorjahr),
            "hinweis": "abgeholte Frachten"}


async def lagerwert(k: Kontext) -> dict:
    """Eingelagerte Menge (``offen``) mal EK des Lagerware-Stammsatzes
    (``purchase_price_per_1000``), über die Zeilen des Lagerbestand-Tabs.
    Eine Zeile ohne Stammsatz oder ohne EK hat keinen Wert und wird im
    Hinweis gezählt."""
    wert, ohne_ek = 0.0, 0
    for z in (await k.lagerbestand()).get("items") or []:
        menge = _zahl(z.get("offen"))
        if menge <= 0:
            continue
        ek = _zahl((z.get("stock_article") or {}).get("purchase_price_per_1000"))
        if ek <= 0:
            ohne_ek += 1
            continue
        wert += menge * ek / 1000
    hinweis = "eingelagerte Menge × EK"
    if ohne_ek:
        hinweis += f" · {number_de(ohne_ek, 0)} Artikel ohne EK"
    return {"wert": round(wert, 2), "hinweis": hinweis}


async def musterbestand(k: Kontext) -> dict:
    """``sample_articles`` mit Bestand; aufgebraucht heißt ``quantity`` 0
    (CLAUDE.md 5.5b)."""
    mit = await k.db.sample_articles.count_documents({"quantity": {"$gt": 0}})
    leer = await k.db.sample_articles.count_documents({"quantity": {"$not": {"$gt": 0}}})
    return {"wert": mit,
            "hinweis": f"{number_de(leer, 0)} aufgebraucht" if leer else None}


async def durchlaufzeit_90(k: Kontext) -> dict:
    """Tage von der Übergabe an die Logistik bis zur Abholung, im Schnitt
    über die Positionen der Frachten, die in den letzten 90 Tagen rausgingen.

    Beginn: ``created_at`` der Verpackungsposition - sie entsteht, wenn der
    Wareneingang die Ware an die Logistik gibt. Nur Positionen aus einer
    Bestellung (``purchase_order_id``): eine aus dem Lager entnommene
    entsteht erst beim Auslagern. Ende: :func:`_abholzeit` ihrer Fracht."""
    fenster = _fenster(k)
    abgeholt = {}
    for f in await k.abgeholte_frachten():
        tag = deutsches_datum(_abholzeit(f))
        if fenster.enthaelt(tag):
            for pid in f.get("packing_item_ids") or []:
                abgeholt[pid] = tag
    dauern = []
    if abgeholt:
        positionen = await k._alle(
            "packing_items",
            {"id": {"$in": sorted(abgeholt)}, "purchase_order_id": {"$nin": [None, ""]}},
            {"_id": 0, "id": 1, "created_at": 1}, "versendete Positionen")
        for p in positionen:
            beginn = deutsches_datum(p.get("created_at"))
            if beginn is not None and abgeholt[p["id"]] >= beginn:
                dauern.append((abgeholt[p["id"]] - beginn).days)
    return {"wert": _schnitt(dauern),
            "hinweis": (f"Logistik bis Abholung · {_mehrzahl(len(dauern), 'Position', 'Positionen')}"
                        if dauern else "keine Abholung in 90 Tagen")}


# ............................................................... Überblick

async def offene_posten(k: Kontext) -> dict:
    """Offener Betrag (brutto) der offenen Ausgangsrechnungen
    (:meth:`Kontext.offene_rechnungen`); überfällig = ``due_date`` vor jetzt,
    dieselbe Grenze wie im Mahnwesen."""
    offen = await k.offene_rechnungen()
    gesamt = round(sum(b for _r, b in offen), 2)
    faellig = round(sum(b for r, b in offen if _ueberfaellig(k, r)), 2)
    # Ganze Euro wie der Wert der Kachel darueber (die Oberflaeche rundet ihn).
    return {"wert": gesamt, "hinweis": f"davon {number_de(faellig, 0)} € überfällig"}


async def _rohertrag(k: Kontext, zeitraum: Zeitraum) -> tuple:
    """``(rohertrag, vk_mit_ek)`` über die ABs des Zeitraums
    (:func:`rohertrag_teile`)."""
    _eingang, abs_ = await _auftragseingang(k, zeitraum)
    positionen = await k.ab_positionen([ab["id"] for ab in abs_ if ab.get("id")])
    rohertrag = vk = 0.0
    for ab in abs_:
        teil, _n, teil_vk = rohertrag_teile(positionen.get(ab.get("id")))
        rohertrag += teil
        vk += teil_vk
    return round(rohertrag, 2), round(vk, 2)


def _marge(rohertrag: float, vk: float):
    """Rohertrag durch den VK derselben Positionen in Prozent, ``None`` ohne VK."""
    return round(rohertrag / vk * 100, 1) if vk else None


_NUR_MIT_EK = "nur Positionen mit EK"


async def rohertrag_monat(k: Kontext) -> dict:
    """ABs des Monats (wie :func:`auftragseingang_monat`): VK netto minus EK x
    Menge, nur Positionen mit EK (:func:`rohertrag_der_positionen`). Hinweis:
    die Marge, Zusatzzeile: der Rohertrag seit dem 1. Januar."""
    wert, vk = await _rohertrag(k, k.zeit.monat)
    vorjahr, _ = await _rohertrag(k, k.zeit.monat_vorjahr)
    jahr, _ = await _rohertrag(k, k.zeit.jahr)
    marge = _marge(wert, vk)
    hinweis = _NUR_MIT_EK if marge is None else f"Marge {number_de(marge, 1)} % · {_NUR_MIT_EK}"
    return {"wert": wert, "vorjahr": vorjahr, "hinweis": hinweis, "zusatz": _jahr_zeile(jahr)}


async def marge_monat(k: Kontext) -> dict:
    """Rohertrag durch VK der ABs des Monats (:func:`_marge`), nur Positionen
    mit EK. Kein Vorjahr als Veränderung: „+12 %“ zwischen zwei Prozentwerten
    läse jeder als Prozentpunkte - der Vorjahreswert steht im Hinweis."""
    marge = _marge(*await _rohertrag(k, k.zeit.monat))
    vorjahr = _marge(*await _rohertrag(k, k.zeit.monat_vorjahr))
    hinweis = _NUR_MIT_EK
    if vorjahr is not None:
        hinweis = f"Vorjahr {number_de(vorjahr, 1)} % · {hinweis}"
    return {"wert": marge, "hinweis": hinweis}


async def auftragsbestand_offen(k: Kontext) -> dict:
    """Bestätigt, noch nicht berechnet (:func:`auftragsbestand`).

    ABs außer ``cancelled`` mit ``subtotal`` gegen das Netto ihrer
    Ausgangsrechnungen (``document_totals``). Eine Rechnung gehört zum Vorgang
    über ``order_confirmation_id``, sonst ``sales_quote_id``. Ein Entwurf
    zählt als Rechnung (wie bei „Versendet, nicht berechnet“), ein
    Storno-Beleg und die stornierte Rechnung nicht - der Auftrag ist dann
    wieder offen."""
    abs_ = [ab for ab in await k.abs_kopf() if ab.get("status") != "cancelled" and ab.get("id")]
    vorgang = {ab["id"]: ab.get("sales_quote_id") or ab["id"] for ab in abs_}
    auftraege = [(vorgang[ab["id"]], ab.get("subtotal")) for ab in abs_]
    berechnet = []
    for r in await k.rechnungen():
        if r.get("is_storno") or r.get("status") == "storniert":
            continue
        schluessel = vorgang.get(r.get("order_confirmation_id")) or r.get("sales_quote_id")
        if schluessel:
            berechnet.append((schluessel, (await k.summen(r))[0]))
    betrag, anzahl = auftragsbestand(auftraege, berechnet)
    return {"wert": betrag,
            "hinweis": (f"{_mehrzahl(anzahl, 'Auftrag', 'Aufträge')} · bestätigt, "
                        "noch nicht berechnet")}


async def umsatz_12_monate(k: Kontext) -> list:
    """Netto je Monat (:meth:`Kontext.umsatzbelege`), die letzten zwölf,
    ältester zuerst, Monate ohne Umsatz mit 0. Der laufende bis heute - so
    stimmt er mit „Umsatz Monat“ überein."""
    return monatsreihe(k.zeit.heute, [(tag, netto) for tag, _k, _n, netto
                                      in await k.umsatzbelege()])


def monatsreihe(heute: date, betraege) -> list:
    """``betraege`` = ``[(tag, netto), ...]`` -> die letzten zwölf Monate,
    ältester zuerst, Monate ohne Betrag mit 0, nichts nach heute."""
    summen = {m: 0.0 for m in letzte_monate(heute)}
    for tag, netto in betraege:
        if tag is None or tag > heute:
            continue
        if (tag.year, tag.month) in summen:
            summen[(tag.year, tag.month)] += netto
    return [{"monat": f"{j:04d}-{m:02d}", "netto": round(summen[(j, m)], 2)}
            for j, m in summen]


async def _meine_abs(k: Kontext) -> list:
    return [ab for ab in await k.abs_kopf()
            if ab.get("status") != "cancelled" and await k.meine_ab(ab)]


async def auftragseingang_12_monate(k: Kontext) -> list:
    """Netto (``subtotal``) der ABs je Monat nach ``created_at``, ohne
    stornierte - der laufende Monat stimmt mit „Auftragseingang im Monat“."""
    return monatsreihe(k.zeit.heute, [(deutsches_datum(ab.get("created_at")),
                                       _zahl(ab.get("subtotal"))) for ab in await _meine_abs(k)])


async def top_kunden_auftrag(k: Kontext) -> list:
    """Die fünf Kunden mit dem höchsten Auftragseingang im laufenden Jahr
    (ABs wie :func:`auftragseingang_12_monate`)."""
    je_kunde, namen = {}, {}
    for ab in await _meine_abs(k):
        kunden_id = ab.get("customer_id")
        if not kunden_id or not k.zeit.jahr.enthaelt(deutsches_datum(ab.get("created_at"))):
            continue
        je_kunde[kunden_id] = je_kunde.get(kunden_id, 0.0) + _zahl(ab.get("subtotal"))
        if ab.get("customer_name"):
            namen.setdefault(kunden_id, ab["customer_name"])
    return await _kunden_rangliste(k, je_kunde, namen)


async def _kunden_rangliste(k: Kontext, je_kunde: dict, namen: dict) -> list:
    """Die fünf höchsten Beträge mit dem Namen aus dem Kundenstamm
    (``kunden_anzeige``), sonst dem am Beleg."""
    beste = _beste(je_kunde)
    ids = [kid for _netto, kid in beste]
    kunden = {}
    if ids:
        kunden = {c["id"]: c for c in await k.db.customers.find(
            {"id": {"$in": ids}},
            {"_id": 0, "id": 1, "company": 1, "first_name": 1, "last_name": 1}).to_list(len(ids))}
    return [{"kunde_id": kid, "name": kunden_anzeige(kunden.get(kid), namen.get(kid) or "Unbekannt"),
             "netto": round(netto, 2)} for netto, kid in beste]


async def top_kunden(k: Kontext) -> list:
    """Die fünf Kunden mit dem höchsten Nettoumsatz im laufenden Jahr
    (:meth:`Kontext.umsatzbelege`); Name über ``kunden_anzeige``."""
    je_kunde, namen = {}, {}
    for tag, kunden_id, name, netto in await k.umsatzbelege():
        if not kunden_id or not k.zeit.jahr.enthaelt(tag):
            continue
        je_kunde[kunden_id] = je_kunde.get(kunden_id, 0.0) + netto
        if name:
            namen.setdefault(kunden_id, name)
    return await _kunden_rangliste(k, je_kunde, namen)


# ---------------------------------------------------------------------------
# Die Tabelle: Bereich -> Einträge -> Recht -> Funktion
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Eintrag:
    """Eine Zahl: Schlüssel (Vertrag mit der Oberfläche), Titel, Rechte (eines
    genügt), Funktion und bei Kennzahlen die Einheit."""
    schluessel: str
    titel: str
    rechte: tuple
    rechnen: Callable[[Kontext], Awaitable[dict]]
    einheit: str | None = None


@dataclass(frozen=True)
class Bereich:
    rechte: tuple | None            # None = nur Administratoren
    zu_erledigen: tuple = ()
    kennzahlen: tuple = ()
    #: Weitere Felder der Antwort: Name -> (Rechte, Funktion).
    zusatz: dict = field(default_factory=dict)


VERKAUF = ("can_view_sales",)
EINKAUF = ("can_view_purchase",)
BUCHHALTUNG = ("can_view_accounting",)
PROVISIONEN = ("can_view_commissions",)
LAGER = ("can_view_stock",)
LOGISTIK = ("can_view_logistics",)
#: Das Musterlager gehört zu den Stammdaten (CLAUDE.md 4).
STAMMDATEN = ("can_view_master_data",)

#: Einheiten einer Kennzahl - Vertrag mit ``dashboard/format.js``.
EINHEITEN = ("eur", "stueck", "prozent", "anzahl", "tage")


BEREICHE = {
    "ueberblick": Bereich(
        rechte=None,
        kennzahlen=(
            Eintrag("umsatz_monat", "Umsatz im Monat", BUCHHALTUNG, umsatz_monat, "eur"),
            Eintrag("umsatz_jahr", "Umsatz im Jahr", BUCHHALTUNG, umsatz_jahr, "eur"),
            Eintrag("auftragseingang_monat", "Auftragseingang im Monat", VERKAUF,
                    auftragseingang_monat, "eur"),
            Eintrag("auftragsbestand", "Auftragsbestand", VERKAUF, auftragsbestand_offen, "eur"),
            Eintrag("angebots_pipeline", "Angebote beim Kunden", VERKAUF, offene_angebote, "eur"),
            Eintrag("abschlussquote_90", "Abschlussquote (90 Tage)", VERKAUF,
                    abschlussquote_90, "prozent"),
            Eintrag("rohertrag_monat", "Rohertrag im Monat", VERKAUF, rohertrag_monat, "eur"),
            Eintrag("marge_monat", "Marge im Monat", VERKAUF, marge_monat, "prozent"),
            Eintrag("offene_posten", "Offene Posten", BUCHHALTUNG, offene_posten, "eur"),
            Eintrag("forderungen_ueberfaellig", "Überfällige Forderungen", BUCHHALTUNG,
                    forderungen_ueberfaellig, "eur"),
            Eintrag("zahlungsdauer_90", "Ø Zahlungsdauer (90 Tage)", BUCHHALTUNG,
                    zahlungsdauer_90, "tage"),
            Eintrag("bestellvolumen_monat", "Bestellvolumen im Monat", EINKAUF,
                    bestellvolumen_monat, "eur"),
        ),
        zusatz={
            "umsatz_12_monate": (BUCHHALTUNG, umsatz_12_monate),
            "top_kunden": (BUCHHALTUNG, top_kunden),
            # `aufgaben_je_bereich` rechnet `_aufgaben_je_bereich` (braucht die Tabelle).
        },
    ),
    "verkauf": Bereich(
        rechte=VERKAUF,
        zu_erledigen=(
            Eintrag("offene_anfragen", "Offene Anfragen", VERKAUF, offene_anfragen),
            Eintrag("angebote_entwurf", "Angebote im Entwurf", VERKAUF, angebote_entwurf),
            Eintrag("angebote_nachfassen", "Angebote nachfassen", VERKAUF, angebote_nachfassen),
            Eintrag("freigegeben_ohne_ab", "Freigegeben, ohne Auftragsbestätigung", VERKAUF,
                    freigegeben_ohne_ab),
            Eintrag("lagerware_nicht_ausgelagert", "Lagerware nicht ausgelagert", VERKAUF,
                    lagerware_nicht_ausgelagert),
        ),
        kennzahlen=(
            Eintrag("auftragseingang_monat", "Auftragseingang im Monat", VERKAUF,
                    auftragseingang_monat, "eur"),
            Eintrag("rohertrag_monat", "Rohertrag im Monat", VERKAUF, rohertrag_monat, "eur"),
            Eintrag("offene_angebote", "Offene Angebote", VERKAUF, offene_angebote, "eur"),
            Eintrag("abschlussquote_90", "Abschlussquote (90 Tage)", VERKAUF,
                    abschlussquote_90, "prozent"),
            Eintrag("angebote_monat", "Angebote im Monat", VERKAUF, angebote_monat, "anzahl"),
            Eintrag("auftragswert_90", "Ø Auftragswert (90 Tage)", VERKAUF,
                    auftragswert_90, "eur"),
            Eintrag("anfrage_bis_angebot_90", "Anfrage bis Angebot (90 Tage)", VERKAUF,
                    anfrage_bis_angebot_90, "tage"),
            Eintrag("neue_anfragen_monat", "Neue Anfragen im Monat", VERKAUF,
                    neue_anfragen_monat, "anzahl"),
        ),
        zusatz={
            "auftragseingang_12_monate": (VERKAUF, auftragseingang_12_monate),
            "top_kunden_auftrag": (VERKAUF, top_kunden_auftrag),
        },
    ),
    "einkauf": Bereich(
        rechte=EINKAUF,
        zu_erledigen=(
            Eintrag("anfragen_warten_auf_preis", "Anfragen warten auf Preis", EINKAUF,
                    anfragen_warten_auf_preis),
            Eintrag("freigegeben_nicht_bestellt", "Freigegeben, nicht bestellt", EINKAUF,
                    freigegeben_nicht_bestellt),
            Eintrag("bestellentwuerfe", "Bestellentwürfe", EINKAUF, bestellentwuerfe),
            Eintrag("lieferungen_ueberfaellig", "Lieferungen überfällig", EINKAUF,
                    lieferungen_ueberfaellig),
            Eintrag("lagerware_unter_mindestbestand", "Lagerware unter Mindestbestand",
                    EINKAUF + LOGISTIK, lagerware_unter_mindestbestand),
        ),
        kennzahlen=(
            Eintrag("lieferungen_diese_kw", "Lieferungen diese KW", EINKAUF,
                    lieferungen_diese_kw, "anzahl"),
            Eintrag("lieferungen_naechste_kw", "Lieferungen nächste KW", EINKAUF,
                    lieferungen_naechste_kw, "anzahl"),
            Eintrag("ware_unterwegs", "Ware unterwegs", EINKAUF, ware_unterwegs, "eur"),
            Eintrag("bestellvolumen_monat", "Bestellvolumen im Monat", EINKAUF,
                    bestellvolumen_monat, "eur"),
            Eintrag("offene_einkaufsanfragen", "Offene Einkaufsanfragen", EINKAUF,
                    offene_einkaufsanfragen, "anzahl"),
            Eintrag("toleranzabweichungen_90", "Toleranzabweichungen (90 Tage)", EINKAUF,
                    toleranzabweichungen_90, "anzahl"),
            Eintrag("liefertreue_90", "Liefertreue (90 Tage)", EINKAUF, liefertreue_90, "prozent"),
            Eintrag("lieferzeit_90", "Ø Lieferzeit (90 Tage)", EINKAUF, lieferzeit_90, "tage"),
        ),
        zusatz={
            "bestellvolumen_12_monate": (EINKAUF, bestellvolumen_12_monate),
            "top_lieferanten": (EINKAUF, top_lieferanten),
        },
    ),
    "buchhaltung": Bereich(
        rechte=BUCHHALTUNG,
        zu_erledigen=(
            Eintrag("versendet_nicht_berechnet", "Versendet, nicht berechnet", BUCHHALTUNG,
                    versendet_nicht_berechnet),
            Eintrag("rechnungsentwuerfe", "Rechnungsentwürfe", BUCHHALTUNG, rechnungsentwuerfe),
            Eintrag("ueberfaellige_rechnungen", "Überfällige Rechnungen", BUCHHALTUNG,
                    ueberfaellige_rechnungen),
            Eintrag("eingangsrechnungen_faellig", "Eingangsrechnungen fällig (7 Tage)",
                    BUCHHALTUNG, eingangsrechnungen_faellig),
            Eintrag("nicht_an_datev", "Noch nicht an DATEV", BUCHHALTUNG, nicht_an_datev),
        ),
        kennzahlen=(
            Eintrag("umsatz_monat", "Umsatz im Monat", BUCHHALTUNG, umsatz_monat, "eur"),
            Eintrag("umsatz_jahr", "Umsatz im Jahr", BUCHHALTUNG, umsatz_jahr, "eur"),
            Eintrag("zahlungseingaenge_monat", "Zahlungseingänge im Monat", BUCHHALTUNG,
                    zahlungseingaenge_monat, "eur"),
            Eintrag("offene_posten", "Offene Posten", BUCHHALTUNG, offene_posten, "eur"),
            Eintrag("zahlungsdauer_90", "Ø Zahlungsdauer (90 Tage)", BUCHHALTUNG,
                    zahlungsdauer_90, "tage"),
            Eintrag("verbindlichkeiten", "Offene Eingangsrechnungen", BUCHHALTUNG,
                    verbindlichkeiten, "eur"),
            Eintrag("vorschau_30", "Vorschau 30 Tage", BUCHHALTUNG, vorschau_30, "eur"),
            Eintrag("offene_gutschriften", "Offene Gutschriften", BUCHHALTUNG,
                    offene_gutschriften, "eur"),
            Eintrag("laufende_mahnungen", "Laufende Mahnungen", BUCHHALTUNG,
                    laufende_mahnungen, "anzahl"),
            Eintrag("provisionen_offen", "Provisionen offen", PROVISIONEN,
                    provisionen_offen, "eur"),
            Eintrag("provisionen_monat", "Provisionen im Monat", PROVISIONEN,
                    provisionen_monat, "eur"),
        ),
        zusatz={"op_alter": (BUCHHALTUNG, op_alter_liste)},
    ),
    "lager": Bereich(
        rechte=LAGER + LOGISTIK,
        zu_erledigen=(
            Eintrag("wareneingaenge_diese_woche", "Wareneingänge diese Woche", LAGER,
                    wareneingaenge_diese_woche),
            Eintrag("erfasst_nicht_an_logistik", "Erfasst, nicht an die Logistik", LAGER,
                    erfasst_nicht_an_logistik),
            Eintrag("in_kommissionierung", "In Kommissionierung", LAGER, in_kommissionierung),
            Eintrag("bereit_zur_abholung", "Im Warenausgang, nicht abgeholt", LAGER,
                    bereit_zur_abholung),
            Eintrag("offene_musterauftraege", "Offene Musteraufträge", LAGER,
                    offene_musterauftraege),
            Eintrag("offene_pickliste", "Offene Pickliste", LOGISTIK, offene_pickliste),
        ),
        kennzahlen=(
            Eintrag("lagerbestand", "Lagerbestand", LOGISTIK, lagerbestand, "stueck"),
            Eintrag("lagerwert", "Lagerwert", LOGISTIK, lagerwert, "eur"),
            Eintrag("lagerware_kritisch", "Lagerware kritisch", LOGISTIK,
                    lagerware_kritisch, "anzahl"),
            Eintrag("zulauf", "Zulauf", LOGISTIK, zulauf, "stueck"),
            Eintrag("geplante_auslagerungen_7_tage", "Geplante Auslagerungen (7 Tage)",
                    LOGISTIK, geplante_auslagerungen_7_tage, "anzahl"),
            Eintrag("wareneingaenge_monat", "Wareneingänge im Monat", LAGER,
                    wareneingaenge_monat, "anzahl"),
            Eintrag("warenausgaenge_monat", "Warenausgänge im Monat", LAGER,
                    warenausgaenge_monat, "anzahl"),
            Eintrag("durchlaufzeit_90", "Ø Durchlaufzeit (90 Tage)", LAGER + LOGISTIK,
                    durchlaufzeit_90, "tage"),
            Eintrag("musterbestand", "Muster im Bestand", STAMMDATEN, musterbestand, "anzahl"),
        ),
    ),
}

#: Reihenfolge der Reiter.
REIHENFOLGE = ("ueberblick", "verkauf", "einkauf", "buchhaltung", "lager")
#: Bereiche, deren Aufgaben der Überblick zusammenzählt.
AUFGABEN_BEREICHE = ("verkauf", "einkauf", "buchhaltung", "lager")

#: Die dringenden Aufgaben für die Glocke im Kopf (seit 2026-12-03,
#: ``GET /dashboard/glocke``): je Bereich eine Auswahl aus seinem „Zu
#: erledigen“, in dieser Reihenfolge. Nur Schlüssel - Titel, Rechte und
#: Rechnung kommen aus :data:`BEREICHE`, es gibt keine zweite Zählweise.
GLOCKE = {
    "verkauf": ("angebote_nachfassen", "freigegeben_ohne_ab", "lagerware_nicht_ausgelagert"),
    "einkauf": ("freigegeben_nicht_bestellt", "lieferungen_ueberfaellig", "bestellentwuerfe",
                "lagerware_unter_mindestbestand"),
    "buchhaltung": ("versendet_nicht_berechnet", "ueberfaellige_rechnungen",
                    "eingangsrechnungen_faellig"),
    "lager": ("erfasst_nicht_an_logistik", "bereit_zur_abholung"),
}


def bereich_erlaubt(name: str, ist_admin: bool, darf: Callable[[str], bool]) -> bool:
    """Den Überblick sieht nur ein Administrator, die übrigen Bereiche jeder
    mit einem ihrer Leserechte (Lager: Lager **oder** Logistik)."""
    bereich_ = BEREICHE[name]
    if bereich_.rechte is None:
        return ist_admin
    return ist_admin or any(darf(r) for r in bereich_.rechte)


def erlaubte_bereiche(ist_admin: bool, darf: Callable[[str], bool]) -> list:
    return [n for n in REIHENFOLGE if bereich_erlaubt(n, ist_admin, darf)]


# ---------------------------------------------------------------------------
# Rechnen
# ---------------------------------------------------------------------------

_FEHLERTEXT = re.compile(r"\s+")


def _fehler_melden(schluessel: str, fehler: Exception) -> None:
    """Protokollieren statt die Antwort reißen: Schlüssel und Fehlerart, die
    Meldung gekürzt - keine Belege, keine Namen (CLAUDE.md 5.9a, #113)."""
    meldung = _FEHLERTEXT.sub(" ", str(fehler))[:160]
    logger.warning("Dashboard: %s nicht berechnet (%s: %s)", schluessel,
                   type(fehler).__name__, meldung)


def _darf(k: Kontext, rechte: tuple) -> bool:
    return any(k.darf(r) for r in rechte)


async def _zeilen(k: Kontext, eintraege, art: str) -> list:
    """Die Zeilen eines Blocks - nur mit Recht, eine gescheiterte fällt weg."""
    zeilen = []
    for e in eintraege:
        if not _darf(k, e.rechte):
            continue
        try:
            werte = await e.rechnen(k)
        except Exception as fehler:  # noqa: BLE001 - gemeldet, nicht verschwiegen
            _fehler_melden(e.schluessel, fehler)
            continue
        if werte is None:
            continue
        zeile = {"schluessel": e.schluessel, "titel": e.titel}
        if art == "zu_erledigen":
            zeile.update(anzahl=int(werte.get("anzahl") or 0),
                         betrag=_runden(werte.get("betrag")),
                         hinweis=werte.get("hinweis"))
        else:
            wert, vorjahr = werte.get("wert"), werte.get("vorjahr")
            if e.einheit in ("stueck", "anzahl"):
                wert = None if wert is None else int(wert)
                vorjahr = None if vorjahr is None else int(vorjahr)
            elif e.einheit == "eur":
                wert, vorjahr = _runden(wert), _runden(vorjahr)
            elif e.einheit == "tage":
                wert = None if wert is None else round(float(wert), 1)
            # `zusatz`: eine zweite Zeile unter dem Wert (etwa „Jahr: …“),
            # fertig formuliert wie der Hinweis.
            zeile.update(wert=wert, einheit=e.einheit, vorjahr=vorjahr,
                         hinweis=werte.get("hinweis"), zusatz=werte.get("zusatz"))
        zeilen.append(zeile)
    return zeilen


async def _aufgaben_je_bereich(k: Kontext) -> list:
    """Summe der „Zu erledigen“-Anzahlen je Bereich - aus denselben Zeilen,
    die der Bereich selbst zeigt."""
    return [{"bereich": name,
             "anzahl": sum(z["anzahl"] for z in await _zeilen(k, BEREICHE[name].zu_erledigen,
                                                               "zu_erledigen"))}
            for name in AUFGABEN_BEREICHE]


async def bereich(db, name: str, *, nutzer_id: str | None, darf: Callable[[str], bool],
                  nur_meine: bool = False, jetzt: datetime | None = None) -> dict:
    """Die Antwort von ``GET /dashboard/bereich/{name}``. Ob der Bereich
    erlaubt ist, prüft die Route vorher (:func:`bereich_erlaubt`)."""
    bereich_ = BEREICHE[name]
    k = Kontext(db, nutzer_id=nutzer_id, nur_meine=nur_meine and name == "verkauf",
                darf=darf, jetzt=jetzt)
    antwort = {
        "bereich": name,
        "stand": k.zeit.jetzt.isoformat(),
        "nur_meine": k.nur_meine,
        "zu_erledigen": await _zeilen(k, bereich_.zu_erledigen, "zu_erledigen"),
        "kennzahlen": await _zeilen(k, bereich_.kennzahlen, "kennzahlen"),
    }
    zusatz = dict(bereich_.zusatz)
    if name == "ueberblick":
        zusatz["aufgaben_je_bereich"] = ((), _aufgaben_je_bereich)
    for feld_, (rechte, rechnen) in zusatz.items():
        if rechte and not _darf(k, rechte):
            continue
        try:
            antwort[feld_] = await rechnen(k)
        except Exception as fehler:  # noqa: BLE001 - gemeldet, nicht verschwiegen
            _fehler_melden(feld_, fehler)
    return antwort


def glocken_eintraege(name: str) -> tuple:
    """Die :class:`Eintrag`-Objekte der Glocke eines Bereichs, aus
    :data:`BEREICHE` nachgeschlagen (ein Schlüssel, den es dort nicht gibt,
    ist ein Programmierfehler und wirft)."""
    nach_schluessel = {e.schluessel: e for e in BEREICHE[name].zu_erledigen}
    return tuple(nach_schluessel[s] for s in GLOCKE[name])


async def glocke(db, *, nutzer_id: str | None, ist_admin: bool, darf: Callable[[str], bool],
                 nur_meine: bool = False, jetzt: datetime | None = None) -> dict:
    """Die Antwort von ``GET /dashboard/glocke``: die Aufgaben aus
    :data:`GLOCKE`, die gerade anstehen.

    * Nur erlaubte Bereiche (:func:`bereich_erlaubt`) und je Zeile ihr Recht
      wie im Dashboard (:func:`_zeilen`); ohne jedes Recht eine leere
      Antwort, nie ein Fehler.
    * Nur Zeilen mit Anzahl > 0, Bereiche ohne Zeile fallen weg.
    * Ein :class:`Kontext` für alle Bereiche, die Belege werden also einmal
      geladen. ``nur_meine`` wirkt wie im Dashboard nur im Verkauf.
    * Eine Zahl, die scheitert, wird protokolliert und fehlt.
    """
    k = Kontext(db, nutzer_id=nutzer_id, darf=darf, jetzt=jetzt)
    bereiche = []
    for name in REIHENFOLGE:
        if name not in GLOCKE or not bereich_erlaubt(name, ist_admin, darf):
            continue
        k.nur_meine = bool(nur_meine) and name == "verkauf"
        zeilen = [z for z in await _zeilen(k, glocken_eintraege(name), "zu_erledigen")
                  if z["anzahl"] > 0]
        if zeilen:
            bereiche.append({"bereich": name, "eintraege": zeilen})
    return {
        "stand": k.zeit.jetzt.isoformat(),
        "nur_meine": bool(nur_meine),
        "anzahl": sum(z["anzahl"] for b in bereiche for z in b["eintraege"]),
        "bereiche": bereiche,
    }
