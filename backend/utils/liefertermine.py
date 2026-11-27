"""Versanddatum und Liefertermin einer Bestellung (CLAUDE.md §5.5f).

Eine Stelle für die Frage „wann geht diese Bestellung raus, und wann ist sie
beim Kunden?“. `convert-to-purchase-order` (`routes/sales.py`) rechnet beim
Anlegen, „Bestellt“ (`PUT /purchase-orders/{id}`, `routes/purchase.py`) rechnet
neu, und dasselbe `PUT` entscheidet über eine Änderung von Hand. Die
KW-Verschiebung (`PUT /warehouse/incoming/shift-item`,
`PUT /production-plan/{id}`) zieht das Versanddatum mit. Einkaufsanfrage →
Bestellung (`convert-to-order`, nur aufs eigene Lager) rechnet wie das Angebot.
Alle kommen hierher; reine Funktionen ohne Datenbank.

Die Regel, mit dem Betreiber abgestimmt:

- **Gesamt-Lieferzeit einer Position** in Wochen ist
  ``delivery_time_max + supplier_delivery_time_max``. Fehlt ein ``*_max``,
  gilt das zugehörige ``*_min``. Die Position trägt dabei schon die Werte der
  **freigegebenen** Variante: `convert-to-purchase-order` legt sie aus der zur
  ``selected_quantity`` gewählten Variante auf die Bestellposition, sonst
  bleiben die Felder der Angebotsposition stehen.
- **Je Bestellung gilt die längste** Lieferzeit ihrer Positionen.
- **Startmontag** nach deutscher Zeit: Montag, oder Dienstag **vor** 12:00 Uhr
  → Montag der laufenden Woche; Dienstag ab 12:00 bis Sonntag → Montag der
  nächsten Woche.
- **Versanddatum** = Startmontag + N Wochen, also immer ein Montag.
- **Liefertermin** = Freitag der Woche nach dem Versanddatum, beim Montag also
  Versanddatum + 11 Tage.
- Die **Liefer-KW** ist die ISO-Woche des Versanddatums (`kw_aus_datum`),
  dieselbe Ableitung wie in `utils/kalenderwoche.liefer_kw`.

Gespiegelt ist nur der Liefertermin: `frontend/src/utils/liefertermine.js`
schlägt ihn beim Ändern des Versanddatums vor. Beide Seiten gleich halten.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

from .preiszeilen import ist_angeboten, zeile_passt

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover - Python 3.11 bringt zoneinfo immer mit
    ZoneInfo = None
    ZoneInfoNotFoundError = Exception

#: Dienstag, ab dieser Stunde deutscher Zeit zählt die laufende Woche nicht mehr.
STICHTAG_STUNDE = 12

#: Vom Versandmontag bis zum Freitag der Folgewoche.
LIEFERTERMIN_TAGE = 11


def _deutsche_zone():
    """Die Zeitzone Europe/Berlin, ``None`` ohne Zeitzonendatenbank.

    Im Image steht sie bereit. Beim nativen Start unter Windows fehlt sie ohne
    das Paket `tzdata`; dann rechnet `_nach_eu_regel` dieselbe Zeit aus.
    """
    if ZoneInfo is None:
        return None
    try:
        return ZoneInfo("Europe/Berlin")
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return None


_ZONE = _deutsche_zone()


def _letzter_sonntag(jahr: int, monat: int) -> date:
    """Letzter Sonntag eines Monats mit 31 Tagen (März, Oktober)."""
    letzter = date(jahr, monat, 31)
    return letzter - timedelta(days=(letzter.weekday() + 1) % 7)


def _nach_eu_regel(utc: datetime) -> datetime:
    """Deutsche Zeit ohne Zeitzonendatenbank, nach der EU-Sommerzeitregel.

    Sommerzeit (UTC+2) gilt vom letzten Sonntag im März 01:00 UTC bis zum
    letzten Sonntag im Oktober 01:00 UTC, sonst Winterzeit (UTC+1). Rückfall
    für `deutsche_zeit`, wenn `zoneinfo` die Zone nicht findet.
    """
    utc = utc.astimezone(timezone.utc)
    beginn = datetime.combine(_letzter_sonntag(utc.year, 3), datetime.min.time(),
                              tzinfo=timezone.utc) + timedelta(hours=1)
    ende = datetime.combine(_letzter_sonntag(utc.year, 10), datetime.min.time(),
                            tzinfo=timezone.utc) + timedelta(hours=1)
    stunden = 2 if beginn <= utc < ende else 1
    return utc.astimezone(timezone(timedelta(hours=stunden)))


def deutsche_zeit(jetzt: datetime) -> datetime:
    """``jetzt`` in deutscher Zeit. Ohne Zeitzone gilt der Wert als UTC –
    so liefert MongoDB gespeicherte Zeitpunkte zurück."""
    if jetzt.tzinfo is None:
        jetzt = jetzt.replace(tzinfo=timezone.utc)
    if _ZONE is not None:
        return jetzt.astimezone(_ZONE)
    return _nach_eu_regel(jetzt)


def als_datum(wert) -> date | None:
    """Das Kalenderdatum eines gespeicherten oder mitgeschickten Werts.

    ``date``, ``datetime`` oder ISO-Text; ``None`` für leer oder unlesbar.
    Gelesen wird das Datum, wie es dasteht (``str(wert)[:10]``), ohne
    Umrechnung der Zeitzone – genau so leitet `PUT /purchase-orders/{id}` seit
    jeher die KW ab, und so liest es `utils/kalenderwoche.liefer_kw`.
    """
    if wert in (None, ""):
        return None
    if isinstance(wert, datetime):
        return wert.date()
    if isinstance(wert, date):
        return wert
    try:
        return date.fromisoformat(str(wert)[:10])
    except (ValueError, TypeError):
        return None


def als_speicherdatum(tag: date) -> datetime:
    """Ein Datum, wie es im Bestellkopf steht: ``datetime`` um 00:00 UTC.

    So landet auch ein Datum aus dem Formular dort (das Datumsfeld schickt
    ``JJJJ-MM-TT``). Die Detailseite liest ``split('T')[0]``,
    `utils/kalenderwoche.liefer_kw` ``str(wert)[:10]`` – beides passt.
    """
    return datetime(tag.year, tag.month, tag.day, tzinfo=timezone.utc)


def kw_aus_datum(wert) -> tuple[int | None, int | None]:
    """``(kw, jahr)`` nach ISO-Woche, ``(None, None)`` ohne lesbares Datum.

    Das ISO-Jahr, nicht das Kalenderjahr: der 1. Januar 2027 liegt in
    KW 53/2026.
    """
    tag = als_datum(wert)
    if tag is None:
        return None, None
    jahr, kw, _ = tag.isocalendar()
    return kw, jahr


def startmontag(jetzt: datetime) -> date:
    """Der Montag, ab dem die Lieferzeit zählt.

    Montag oder Dienstag vor 12:00 Uhr deutscher Zeit: Montag der laufenden
    Woche. Dienstag ab 12:00:00 bis Sonntag: Montag der nächsten Woche.
    """
    lokal = deutsche_zeit(jetzt)
    tag = lokal.date()
    montag = tag - timedelta(days=tag.weekday())
    if tag.weekday() == 0 or (tag.weekday() == 1 and lokal.hour < STICHTAG_STUNDE):
        return montag
    return montag + timedelta(weeks=1)


def versanddatum(jetzt: datetime, wochen: int) -> date:
    """Startmontag + ``wochen`` Wochen – immer ein Montag."""
    return startmontag(jetzt) + timedelta(weeks=int(wochen))


def liefertermin(versand) -> date | None:
    """Freitag der Woche nach dem Versanddatum.

    Bei einem Versandmontag sind das 11 Tage. Ein von Hand gesetztes
    Versanddatum muss kein Montag sein; gerechnet wird dann vom Montag seiner
    Woche aus, damit der Liefertermin immer ein Freitag bleibt.
    """
    tag = als_datum(versand)
    if tag is None:
        return None
    return tag - timedelta(days=tag.weekday()) + timedelta(days=LIEFERTERMIN_TAGE)


def _wochen(wert) -> float | None:
    """Eine Lieferzeit in Wochen, ``None`` ohne Angabe.

    0, leer, negativ oder unlesbar gilt als „keine Angabe“ – wie in der
    Anzeige der Gesamt-Lieferzeit am Angebot (`QuoteItemCard.getCombinedDelivery`).
    """
    if wert in (None, ""):
        return None
    try:
        zahl = float(str(wert).replace(",", ".")) if isinstance(wert, str) else float(wert)
    except (TypeError, ValueError):
        return None
    if math.isnan(zahl) or zahl <= 0:
        return None
    return zahl


def _teil(position: dict, praefix: str) -> float | None:
    hoechst = _wochen(position.get(f"{praefix}_max"))
    return hoechst if hoechst is not None else _wochen(position.get(f"{praefix}_min"))


def gesamt_lieferzeit_wochen(position: dict) -> int | None:
    """Gesamt-Lieferzeit einer Position in Wochen, ``None`` ohne jede Angabe.

    ``delivery_time_max + supplier_delivery_time_max``; fehlt ein ``*_max``,
    gilt das ``*_min`` daneben. Fehlt einer der beiden Teile ganz, zählt der
    andere allein. Eine angebrochene Woche zählt voll (aufgerundet).

    Die Position muss die Werte der freigegebenen Variante schon tragen – so
    wie jede Position einer Bestellung aus `convert-to-purchase-order`.
    """
    if not isinstance(position, dict):
        return None
    teile = [t for t in (_teil(position, "delivery_time"),
                         _teil(position, "supplier_delivery_time")) if t is not None]
    if not teile:
        return None
    return math.ceil(sum(teile))


def laengste_lieferzeit(positionen) -> int | None:
    """Die längste Gesamt-Lieferzeit unter den Positionen, ``None`` ohne jede."""
    zeiten = [z for z in (gesamt_lieferzeit_wochen(p) for p in (positionen or []))
              if z is not None]
    return max(zeiten) if zeiten else None


def lieferzeit_spanne(positionen) -> tuple[float | None, float | None]:
    """Gesamt-Lieferzeit als Spanne ``(von, bis)`` in Wochen, für den Laufzettel.

    Je Position wie die Anzeige am Angebot (`QuoteItemCard.getCombinedDelivery`):
    ``von`` = ``delivery_time_min + supplier_delivery_time_min``, ``bis`` =
    ``delivery_time_max + supplier_delivery_time_max``; ein fehlender Teil
    zählt 0, 0 und leer sind „keine Angabe“ (`_wochen`). Über die Positionen
    gilt die längste: ``von`` und ``bis`` sind je das Maximum. Liegt ``von``
    danach über ``bis`` (eine Position nur mit Mindestwert), gilt ``bis =
    von``. ``(None, None)`` ohne jede Angabe.

    Die Positionen tragen schon die Werte der freigegebenen Variante – der
    Aufrufer legt sie darüber (`routes/helpers/laufzettel_pdf`).
    """
    von = bis = None
    for position in positionen or []:
        if not isinstance(position, dict):
            continue
        teile_von = [w for w in (_wochen(position.get("delivery_time_min")),
                                 _wochen(position.get("supplier_delivery_time_min")))
                     if w is not None]
        teile_bis = [w for w in (_wochen(position.get("delivery_time_max")),
                                 _wochen(position.get("supplier_delivery_time_max")))
                     if w is not None]
        if teile_von:
            von = max(von or 0, sum(teile_von))
        if teile_bis:
            bis = max(bis or 0, sum(teile_bis))
    if von is not None and bis is not None and von > bis:
        bis = von
    return von, bis


def termine_aus_lieferzeit(wochen: int, jetzt: datetime) -> dict:
    """Die Felder des Bestellkopfs für ``wochen`` Wochen Lieferzeit ab ``jetzt``.

    Versanddatum, Liefertermin (beide als `als_speicherdatum`) und die KW des
    Versanddatums. Die Kennzeichen ``*_auto`` setzt der Aufrufer.
    """
    versand = versanddatum(jetzt, wochen)
    kw, jahr = kw_aus_datum(versand)
    return {
        "shipping_date": als_speicherdatum(versand),
        "delivery_date": als_speicherdatum(liefertermin(versand)),
        "delivery_week": kw,
        "delivery_year": jahr,
    }


def termine_der_bestellung(positionen, jetzt: datetime) -> dict | None:
    """Termine einer Bestellung aus der längsten Lieferzeit ihrer Positionen.

    ``None``, wenn keine Position eine Lieferzeit trägt – dann bleibt alles,
    wie es ist (beim Anlegen gilt die Wunsch-KW des Laufzettels).
    """
    wochen = laengste_lieferzeit(positionen)
    if wochen is None:
        return None
    return termine_aus_lieferzeit(wochen, jetzt)


def kopffelder_der_termine(positionen, jetzt: datetime, rueckfall_kw=None) -> dict:
    """Die Terminfelder des Bestellkopfs beim Anlegen einer Bestellung.

    Gemeinsam für Angebot → Bestellung (`routes/sales.py`) und
    Einkaufsanfrage → Bestellung (`routes/purchase.py`). Aus der längsten
    Lieferzeit der Positionen (`termine_der_bestellung`); ohne jede Lieferzeit
    bleiben Versanddatum und Liefertermin leer, und die KW kommt aus
    ``rueckfall_kw`` = ``(kw, jahr)`` (beim Angebot die Wunsch-KW des
    Laufzettels), sonst bleibt auch sie leer.

    Die Kennzeichen ``*_auto`` stehen auch **ohne** Lieferzeit auf ``True``:
    von Hand ist dann nichts gesetzt, das zu schützen wäre, und trägt eine
    Position bis „Bestellt“ doch noch eine Lieferzeit (etwa nach einem
    Lieferantenwechsel), rechnet „Bestellt“ die Termine aus. Ohne Lieferzeit
    lässt „Bestellt“ alles stehen.
    """
    termine = termine_der_bestellung(positionen, jetzt)
    if termine is None:
        kw, jahr = rueckfall_kw or (None, None)
        termine = {"shipping_date": None, "delivery_date": None,
                   "delivery_week": kw, "delivery_year": jahr}
    return {**termine, "shipping_date_auto": True, "delivery_date_auto": True}


def _menge(wert) -> float | None:
    try:
        zahl = float(wert)
    except (TypeError, ValueError):
        return None
    return zahl if zahl > 0 and not math.isnan(zahl) else None


def lieferzeit_der_variante(position: dict, supplier_id, quantity) -> dict | None:
    """Lieferzeit der Variante einer Einkaufsposition, die bestellt wird.

    Preiszeilen entstehen je Material x Druck x Menge und tragen Lieferant
    und Lieferzeit (`shared/preiszeilenErzeugen.js`). Bestellt wird die
    **angebotene** Zeile, die nach ``utils.preiszeilen.zeile_passt`` zur
    Position und zur bestellten Menge passt - Material, Staerke, Verbund und
    (bei ``key_version`` 2) Optik und Druck der Position; eine Altzeile gilt
    fuer jede Optik und jeden Druck -, mit ``supplier_id`` der Position.
    Seit 2026-11-27 (Preis je Kombination); vorher nur Material, Staerke und
    Verbund, so dass zwei Drucke desselben Materials nicht zu trennen waren.

    ``{"delivery_time_min": …, "delivery_time_max": …}`` der passenden
    Variante; ``None``, wenn keine passt oder die passende keine Lieferzeit
    trägt – dann gelten die Felder der Position.
    """
    if not isinstance(position, dict):
        return None
    menge = _menge(quantity)
    for variante in position.get("variants") or []:
        if not isinstance(variante, dict):
            continue
        if (variante.get("supplier_id") or None) != (supplier_id or None):
            continue
        if menge is None or not ist_angeboten(variante):
            continue
        if not zeile_passt(variante, position, menge):
            continue
        zeiten = {"delivery_time_min": variante.get("delivery_time_min"),
                  "delivery_time_max": variante.get("delivery_time_max")}
        if _teil(zeiten, "delivery_time") is None:
            return None
        return zeiten
    return None


def termine_aus_formular(bestand: dict, versand_neu=None, liefer_neu=None) -> dict:
    """Was `PUT /purchase-orders/{id}` aus mitgeschickten Terminen schreibt.

    ``versand_neu``/``liefer_neu`` sind die Werte des Aufrufs, ``None`` heißt
    „nicht mitgeschickt“. Die Detailseite schickt beim Speichern immer beide;
    ein **unverändert** mitgeschickter Wert ändert deshalb nichts.

    - Weicht das Versanddatum vom gespeicherten ab, ist es von Hand gesetzt
      (``shipping_date_auto = False``). Die KW folgt ihm wie bisher.
    - Ein Liefertermin mit ``delivery_date_auto`` folgt einem geänderten
      Versanddatum (Freitag der Folgewoche).
    - Weicht der Liefertermin vom gespeicherten ab, ist er von Hand gesetzt
      (``delivery_date_auto = False``) – es sei denn, er ist genau der Wert,
      den die Automatik aus dem neuen Versanddatum ergäbe. So schlägt die
      Detailseite ihn vor (`frontend/src/utils/liefertermine.js`), und dieser
      Vorschlag soll die Automatik nicht abschalten.
    """
    update: dict = {}
    versand_alt = als_datum(bestand.get("shipping_date"))
    liefer_alt = als_datum(bestand.get("delivery_date"))

    versand_geaendert = None
    if versand_neu is not None:
        update["shipping_date"] = versand_neu
        kw, jahr = kw_aus_datum(versand_neu)
        if kw is not None:
            update["delivery_week"] = kw
            update["delivery_year"] = jahr
        neu = als_datum(versand_neu)
        if neu != versand_alt:
            update["shipping_date_auto"] = False
            versand_geaendert = neu

    # Der Liefertermin, den die Automatik jetzt setzen wuerde - nur wenn sie
    # noch gilt und das Versanddatum sich in diesem Aufruf geaendert hat.
    erwartet = (liefertermin(versand_geaendert)
                if versand_geaendert is not None and bestand.get("delivery_date_auto") is True
                else None)
    if liefer_neu is not None:
        neu = als_datum(liefer_neu)
        if neu != liefer_alt and neu != erwartet:
            update["delivery_date"] = liefer_neu
            update["delivery_date_auto"] = False
            return update
    if erwartet is not None:
        update["delivery_date"] = als_speicherdatum(erwartet)
    elif liefer_neu is not None:
        update["delivery_date"] = liefer_neu
    return update


def termine_bei_bestellt(bestand: dict, jetzt: datetime) -> dict:
    """Neuberechnung bei „Bestellt“ – nur für Felder, deren ``*_auto`` noch steht.

    Das Versanddatum rechnet mit dem jetzigen Zeitpunkt neu (samt KW), wenn
    ``shipping_date_auto`` gilt und eine Position eine Lieferzeit trägt. Ein
    Liefertermin mit ``delivery_date_auto`` folgt danach dem gültigen
    Versanddatum, auch einem von Hand gesetzten. Ohne Lieferzeit bleibt das
    Versanddatum, wie es ist.
    """
    update: dict = {}
    versand = als_datum(bestand.get("shipping_date"))
    if bestand.get("shipping_date_auto") is True:
        termine = termine_der_bestellung(bestand.get("items") or [], jetzt)
        if termine is not None:
            update["shipping_date"] = termine["shipping_date"]
            update["delivery_week"] = termine["delivery_week"]
            update["delivery_year"] = termine["delivery_year"]
            versand = als_datum(termine["shipping_date"])
    if bestand.get("delivery_date_auto") is True and versand is not None:
        update["delivery_date"] = als_speicherdatum(liefertermin(versand))
    return update


def termine_bei_kw_verschiebung(bestand: dict, kw: int, jahr: int) -> dict:
    """Was eine KW-Verschiebung an der Bestellung schreibt.

    Versanddatum = Montag der ISO-Woche ``kw``/``jahr``, die Liefer-KW wie
    bisher, und ein automatischer Liefertermin folgt dem neuen Versanddatum.
    Ein von Hand gesetzter Liefertermin bleibt stehen.

    **Warum das Versanddatum mitgeht:** Produktionsplan und Zulauf im
    Lagerbestand lesen zuerst ``shipping_date`` und erst danach die KW
    (`utils/kalenderwoche.liefer_kw`). Seit das Versanddatum aus der
    Lieferzeit kommt, trägt fast jede Bestellung eines; eine Verschiebung, die
    nur die KW schreibt, sähe man dort nicht. Die Verschiebung ist eine
    Entscheidung von Hand, deshalb ``shipping_date_auto = False`` – ein
    späteres „Bestellt“ rechnet das Versanddatum nicht wieder zurück.

    Nur mit gültigen Werten aufrufen; eine KW, die es im Jahr nicht gibt
    (KW 53 in einem Jahr mit 52 Wochen), wirft ``ValueError``.
    """
    montag = date.fromisocalendar(int(jahr), int(kw), 1)
    update = {
        "shipping_date": als_speicherdatum(montag),
        "shipping_date_auto": False,
        "delivery_week": int(kw),
        "delivery_year": int(jahr),
    }
    if bestand.get("delivery_date_auto") is True:
        update["delivery_date"] = als_speicherdatum(liefertermin(montag))
    return update
