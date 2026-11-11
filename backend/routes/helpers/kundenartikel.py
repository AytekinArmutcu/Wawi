"""Gemerkte Kunden-Artikelnummern je Kunde und Artikel (seit 2026-11-11).

Die Kunden-Artikelnummer (`customer_article_number`, CLAUDE.md 5.15) haengt an
der einzelnen Angebotsposition. Damit sie nicht bei jedem neuen Angebot
desselben Kunden neu eingetippt werden muss, merkt sich das System die zuletzt
gespeicherte Nummer je ``(customer_id, article_id, variant_id)`` in der
Sammlung ``customer_article_numbers`` - ohne eigene Pflegemaske.

Zwei Regeln, beide nur hier:

* :func:`merke_kunden_artikelnummern` - bei jedem Speichern einer Angebots-
  oder AB-Position **mit** Nummer: der letzte Stand gewinnt. Eine leere Nummer
  loescht nichts.
* :func:`ergaenze_kunden_artikelnummern` - nur beim **Entstehen** einer
  Angebotsposition: Positionen ohne Nummer bekommen die gemerkte. Nicht beim
  ``PUT`` - wer die Nummer dort leert, will sie an diesem Beleg nicht.

Die Nummer gilt **je Artikel** im Sinne der UI, also je Variante (eigene
Artikelnummer) - Entscheidung des Betreibers. Positionen ohne echtes Produkt
(``article_id`` leer oder ``"unknown"``), **ohne Variante** (``variant_id``
leer oder ``None``, `normalize_variant_id`) und Belege ohne Kunden werden nie
gemerkt und nie ergaenzt. Ohne Variante teilten sich sonst alle Groessen
eines Produkts beim selben Kunden eine Nummer: ein Beutel in anderer Groesse
bekaeme still die Nummer des ersten, und die stuende falsch auf Lieferschein
und Gutschrift. Keine Nummer ist der harmlose Fall, eine falsche nicht.

Eine begruendete Ausnahme im ``PUT`` des Angebots (seit 2026-11-12):

* :func:`nummern_nach_artikelwechsel` - wechselt eine Position beim Speichern
  ihren Artikel, weil ihre Spezifikation geaendert wurde
  (``sales._artikel_folgt_spezifikation``), gehoert eine **unveraendert**
  mitgeschickte Nummer zum alten Artikel: sie wird durch die fuer den neuen
  Artikel gemerkte ersetzt, sonst geleert. Eine im selben Speichern
  geaenderte Nummer bleibt. Andere Positionen fasst die Funktion nicht an -
  ein allgemeines Ergaenzen im ``PUT`` gibt es weiter nicht.

Beides darf das Speichern eines Belegs nie scheitern lassen: Fehler werden
protokolliert, der Beleg bleibt gespeichert.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from models.sales import kunden_artikelnummer
from models.stock_article import normalize_variant_id

logger = logging.getLogger(__name__)

SAMMLUNG = "customer_article_numbers"

#: So steht eine Position ohne Produkt im Angebot (`sales.build_quote_item`).
KEIN_ARTIKEL = ("", None, "unknown")


def positionsschluessel(item) -> tuple | None:
    """``(article_id, variant_id)`` einer Position, ``None`` ohne echtes
    Produkt oder ohne Variante (siehe Modul-Docstring)."""
    if not isinstance(item, dict):
        return None
    article_id = item.get("article_id")
    if not isinstance(article_id, str) or article_id.strip() in KEIN_ARTIKEL:
        return None
    variant_id = normalize_variant_id(item.get("variant_id"))
    if not isinstance(variant_id, str) or not variant_id.strip():
        return None
    return article_id, variant_id


def positionsnummer(item) -> str:
    """Die Nummer der Position nach der Regel des Modells
    (`models.sales.kunden_artikelnummer`), leer bei keiner oder einer
    ungueltigen - nicht jeder Weg prueft sie vorher (`quick-create`)."""
    wert = item.get("customer_article_number") if isinstance(item, dict) else None
    try:
        return kunden_artikelnummer(wert) or ""
    except ValueError:
        return ""


def _hat_nummer(item) -> bool:
    """Steht ueberhaupt etwas im Feld? Dann wird nicht ergaenzt - auch nicht
    ueber einen Wert, den erst die Modellpruefung ablehnt."""
    wert = item.get("customer_article_number")
    return wert is not None and str(wert).strip() != ""


def _kunde(customer_id) -> str | None:
    return customer_id if isinstance(customer_id, str) and customer_id else None


async def merke_kunden_artikelnummern(db, customer_id, items, user_id) -> int:
    """Die Nummern der Positionen fuer diesen Kunden merken.

    Je Artikel ein Upsert, geschrieben wird nur bei einer anderen Nummer.
    Tragen zwei Positionen desselben Artikels verschiedene Nummern, gilt die
    letzte. Liefert die Zahl der geschriebenen Eintraege; ein Fehler wird
    protokolliert und ergibt 0.
    """
    kunde = _kunde(customer_id)
    if not kunde or not items:
        return 0
    gewuenscht: dict = {}
    for item in items:
        schluessel = positionsschluessel(item)
        nummer = positionsnummer(item)
        if schluessel and nummer:
            gewuenscht[schluessel] = nummer
    if not gewuenscht:
        return 0

    try:
        vorhanden = {}
        async for dok in db[SAMMLUNG].find(
                {"customer_id": kunde,
                 "article_id": {"$in": sorted({a for a, _ in gewuenscht})}},
                {"_id": 0, "article_id": 1, "variant_id": 1, "number": 1}):
            vorhanden[(dok.get("article_id"), normalize_variant_id(dok.get("variant_id")))] = dok.get("number")

        geschrieben = 0
        for (article_id, variant_id), nummer in gewuenscht.items():
            if vorhanden.get((article_id, variant_id)) == nummer:
                continue
            filter_ = {"customer_id": kunde, "article_id": article_id, "variant_id": variant_id}
            setzen = {"number": nummer, "updated_at": datetime.now(timezone.utc),
                      "updated_by": user_id}
            try:
                await db[SAMMLUNG].update_one(
                    filter_,
                    {"$set": setzen,
                     "$setOnInsert": {"id": str(uuid.uuid4()), "customer_id": kunde,
                                      "article_id": article_id, "variant_id": variant_id}},
                    upsert=True)
            except DuplicateKeyError:
                # Gleichzeitige Erstanlage: der andere Aufruf hat den Eintrag
                # eben angelegt - jetzt ist es ein gewoehnliches Update.
                await db[SAMMLUNG].update_one(filter_, {"$set": setzen})
            geschrieben += 1
        return geschrieben
    except Exception:
        logger.exception("Kunden-Artikelnummern fuer Kunde %s nicht gemerkt", kunde)
        return 0


async def ergaenze_kunden_artikelnummern(db, customer_id, items) -> int:
    """In Positionen **ohne** Nummer die gemerkte eintragen.

    Ein Zugriff fuer alle Positionen. Positionen mit Nummer bleiben, wie sie
    sind. Liefert die Zahl der ergaenzten Positionen; ein Fehler wird
    protokolliert und laesst die Positionen unveraendert.
    """
    kunde = _kunde(customer_id)
    if not kunde or not items:
        return 0
    offen = []
    for item in items:
        schluessel = positionsschluessel(item)
        if schluessel and not _hat_nummer(item):
            offen.append((item, schluessel))
    if not offen:
        return 0

    try:
        gemerkt = {}
        async for dok in db[SAMMLUNG].find(
                {"customer_id": kunde,
                 "article_id": {"$in": sorted({a for _, (a, _v) in offen})}},
                {"_id": 0, "article_id": 1, "variant_id": 1, "number": 1}):
            if dok.get("number"):
                gemerkt[(dok.get("article_id"), normalize_variant_id(dok.get("variant_id")))] = dok["number"]
    except Exception:
        logger.exception("Gemerkte Kunden-Artikelnummern fuer Kunde %s nicht gelesen", kunde)
        return 0

    ergaenzt = 0
    for item, schluessel in offen:
        nummer = gemerkt.get(schluessel)
        if nummer:
            item["customer_article_number"] = nummer
            ergaenzt += 1
    return ergaenzt


async def nummern_nach_artikelwechsel(db, customer_id, wechsel) -> int:
    """Die Nummer folgt dem Artikel (``PUT`` des Angebots, seit 2026-11-12).

    ``wechsel`` ist eine Liste ``(position, gespeicherte_position)`` - nur
    Positionen, deren Artikel dieses Speichern gewechselt hat. Wurde die
    Nummer dabei nicht geaendert (gleich der gespeicherten, nach der Regel des
    Modells verglichen), gehoert sie zum alten Artikel: ersetzt durch die fuer
    den neuen Artikel gemerkte, sonst geleert. Eine geaenderte Nummer bleibt.

    Ein Zugriff fuer alle Positionen. Kann die gemerkte nicht gelesen werden,
    wird geleert - keine Nummer ist der harmlose Fall, die des alten Artikels
    nicht. Liefert die Zahl der umgesetzten Positionen.
    """
    betroffen = [item for item, alt in wechsel or []
                 if isinstance(item, dict) and isinstance(alt, dict)
                 and positionsnummer(item) == positionsnummer(alt)]
    if not betroffen:
        return 0

    kunde = _kunde(customer_id)
    schluessel = {id(item): positionsschluessel(item) for item in betroffen}
    artikel = sorted({s[0] for s in schluessel.values() if s})
    gemerkt = {}
    if kunde and artikel:
        try:
            async for dok in db[SAMMLUNG].find(
                    {"customer_id": kunde, "article_id": {"$in": artikel}},
                    {"_id": 0, "article_id": 1, "variant_id": 1, "number": 1}):
                if dok.get("number"):
                    gemerkt[(dok.get("article_id"), normalize_variant_id(dok.get("variant_id")))] = dok["number"]
        except Exception:
            logger.exception("Gemerkte Kunden-Artikelnummern fuer Kunde %s nicht gelesen", kunde)
            gemerkt = {}

    for item in betroffen:
        item["customer_article_number"] = gemerkt.get(schluessel[id(item)]) or None
    return len(betroffen)
