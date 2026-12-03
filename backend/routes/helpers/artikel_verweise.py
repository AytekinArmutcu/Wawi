"""Wer zeigt auf einen Artikel oder ein Produkt? (seit 2026-11-12)

Ein Artikel (im Code eine Variante, ``articles.variants[]``) oder ein Produkt
(``articles``) laesst sich nur loeschen, solange **nichts** auf ihn zeigt -
auch kein alter, abgelehnter oder stornierter Beleg: Lieferschein, Gutschrift
und Storno holen Artikel- und Warennummer beim Drucken aus dem Produkt
(CLAUDE.md 5.1a). Vorher loeschte ``PUT /articles/{id}`` ohne die Variante
und ``DELETE /articles/{id}`` ohne jede Pruefung.

Die Fundstellen stehen hier **einmal als Daten** (``FUNDSTELLEN``), nicht als
Code an jeder Loeschstelle. ``tests/test_artikel_loeschen.py`` haelt sie mit
einem Sucher gegen alle Sammlungen, die der Code anspricht: wer eine neue
Sammlung mit ``article_id``/``variant_id`` anlegt, traegt sie hier ein (oder
begruendet im Test, warum nicht).

**Nicht sperrend**, sondern beim Loeschen mit abgeraeumt: die gemerkten
Kunden-Artikelnummern (``customer_article_numbers``, CLAUDE.md 5.15) - die
sind nur Komfort (``gemerkte_nummern_entfernen``).

Je Sammlung **ein** Zugriff, nicht einer je Variante oder je Produkt.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Fundstelle:
    """Eine Sammlung, deren Dokumente (oder deren Positionen) auf einen
    Artikel zeigen koennen.

    ``pfade``: je ein Paar ``(Produktpfad, Variantenpfad)``. Ein Pfad mit
    Punkt (``items.article_id``) meint die Positionen eines Belegs - Produkt
    und Variante muessen dann an **derselben** Position stehen. Ohne Punkt
    ist es ein Feld am Dokument selbst.

    ``nummernfelder``: Felder neben dem Produktpfad, die statt einer
    ``variant_id`` die Artikelnummer tragen (``article_number_7``). Rechnung
    und Gutschrift fuehren die ``variant_id`` nicht im Modell, wohl aber die
    Nummer.

    ``einzahl``/``mehrzahl``: Textbausteine der Meldung, ``{n}`` ist die
    Anzahl der Dokumente ("3 Angeboten", "Lagerbestand (2 Positionen)").
    """
    sammlung: str
    name: str
    pfade: tuple
    einzahl: str
    mehrzahl: str
    nummernfelder: tuple = field(default=())


def _items(produkt="article_id", variante="variant_id"):
    return ((f"items.{produkt}", f"items.{variante}"),)


#: Die Reihenfolge ist die der Meldung: Belege in Ablauf-Reihenfolge, dann
#: Lager und Stammsaetze.
FUNDSTELLEN = (
    Fundstelle("sales_inquiries", "Verkaufsanfragen", _items(),
               "1 Verkaufsanfrage", "{n} Verkaufsanfragen"),
    Fundstelle("purchase_inquiries", "Einkaufsanfragen", _items(),
               "1 Einkaufsanfrage", "{n} Einkaufsanfragen"),
    Fundstelle("sales_quotes", "Angebote", _items(),
               "1 Angebot", "{n} Angeboten"),
    Fundstelle("order_confirmations", "Auftragsbestätigungen", _items(),
               "1 Auftragsbestätigung", "{n} Auftragsbestätigungen"),
    Fundstelle("purchase_orders", "Bestellungen", _items(),
               "1 Bestellung", "{n} Bestellungen"),
    Fundstelle("invoices", "Rechnungen", _items(),
               "1 Rechnung", "{n} Rechnungen",
               nummernfelder=("variant_number", "article_number")),
    Fundstelle("credit_notes", "Gutschriften", _items(),
               "1 Gutschrift", "{n} Gutschriften",
               nummernfelder=("variant_number", "article_number")),
    # Die Zeilen tragen heute nur Name und Nummer (`DeliveryNoteItem`), der
    # Bezug laeuft ueber die Verpackungsposition - vorsorglich, wie in
    # `scripts/repair_standard_artikel.VERWEISE`.
    Fundstelle("delivery_notes", "Lieferscheine", _items(),
               "1 Lieferschein", "{n} Lieferscheinen"),
    # Der alte Produktionsplan (nur noch Altbestand) - vorsorglich in beiden
    # Formen.
    Fundstelle("production_plan", "alter Produktionsplan",
               (("article_id", "variant_id"),) + _items(),
               "1 Eintrag im alten Produktionsplan",
               "{n} Einträgen im alten Produktionsplan"),
    Fundstelle("packing_items", "Pickliste/Lagerbestand", (("article_id", "variant_id"),),
               "Pickliste/Lagerbestand (1 Position)",
               "Pickliste/Lagerbestand ({n} Positionen)"),
    Fundstelle("stock_articles", "Lagerware", (("article_id", "variant_id"),),
               "Lagerware (Stammsatz)", "Lagerware ({n} Stammsätze)"),
    Fundstelle("sample_articles", "Musterlager", (("article_id", "variant_id"),),
               "Musterlager (1 Muster)", "Musterlager ({n} Muster)"),
    Fundstelle("decorated_articles", "Schmückungen", (("article_id", "variant_id"),),
               "1 Schmückung", "{n} Schmückungen"),
)

_NACH_NAME = {f.name: f for f in FUNDSTELLEN}

#: Gemerkte Kunden-Artikelnummern - sperren nicht, gehen mit.
GEMERKTE_NUMMERN = "customer_article_numbers"


def _teile(pfad: str) -> tuple[str, str]:
    """``"items.article_id"`` -> ``("items", "article_id")``, ``"article_id"``
    -> ``("", "article_id")``."""
    if "." in pfad:
        vorne, hinten = pfad.split(".", 1)
        return vorne, hinten
    return "", pfad


def _text(wert) -> str:
    return wert if isinstance(wert, str) else ""


# ---------------------------------------------------------------------------
# Varianten eines Produkts
# ---------------------------------------------------------------------------

def _varianten_bedingung(f: Fundstelle, article_id: str, ids: list, nummern: list) -> dict:
    zweige = []
    for produkt, variante in f.pfade:
        prefix, pfeld = _teile(produkt)
        _, vfeld = _teile(variante)
        oder = [{vfeld: {"$in": ids}}]
        if nummern:
            oder += [{nf: {"$in": nummern}} for nf in f.nummernfelder]
        innen = {pfeld: article_id, "$or": oder}
        zweige.append({prefix: {"$elemMatch": innen}} if prefix else innen)
    return zweige[0] if len(zweige) == 1 else {"$or": zweige}


def _projektion(f: Fundstelle) -> dict:
    felder = {"_id": 0}
    for produkt, variante in f.pfade:
        prefix, pfeld = _teile(produkt)
        if prefix:
            felder[prefix] = 1
        else:
            felder[pfeld] = 1
            felder[_teile(variante)[1]] = 1
    return felder


def _treffer_im_dokument(f: Fundstelle, dok: dict, article_id: str, ids: set,
                         nummer_zu_id: dict) -> set:
    """Welche der gesuchten Varianten dieses Dokument nennt."""
    gefunden = set()
    for produkt, variante in f.pfade:
        prefix, pfeld = _teile(produkt)
        vfeld = _teile(variante)[1]
        if prefix:
            eintraege = dok.get(prefix)
            eintraege = [e for e in eintraege if isinstance(e, dict)] \
                if isinstance(eintraege, list) else []
        else:
            eintraege = [dok]
        for e in eintraege:
            if e.get(pfeld) != article_id:
                continue
            vid = e.get(vfeld)
            if isinstance(vid, str) and vid in ids:
                gefunden.add(vid)
                continue
            for nf in f.nummernfelder:
                nummer = _text(e.get(nf))
                if nummer and nummer in nummer_zu_id:
                    gefunden.add(nummer_zu_id[nummer])
                    break
    return gefunden


async def verweise_auf_varianten(db, article_id: str, variant_ids, varianten=None) -> dict:
    """``{variant_id: {Name der Fundstelle: Anzahl}}`` - nur Varianten mit
    mindestens einem Verweis.

    ``varianten`` (die gespeicherten ``article.variants``) liefert die
    Artikelnummern fuer Fundstellen mit ``nummernfelder``; ohne sie zaehlen
    dort nur ``variant_id``.
    """
    ids = sorted({v for v in (variant_ids or []) if isinstance(v, str) and v})
    if not article_id or not ids:
        return {}
    nummer_zu_id = {}
    for v in varianten or []:
        if isinstance(v, dict) and v.get("id") in ids and _text(v.get("article_number_7")).strip():
            nummer_zu_id[v["article_number_7"]] = v["id"]
    nummern = sorted(nummer_zu_id)
    menge = set(ids)

    ergebnis: dict = {}
    for f in FUNDSTELLEN:
        filter_ = _varianten_bedingung(f, article_id, ids, nummern if f.nummernfelder else [])
        async for dok in db[f.sammlung].find(filter_, _projektion(f)):
            for vid in _treffer_im_dokument(f, dok, article_id, menge, nummer_zu_id):
                zaehler = ergebnis.setdefault(vid, {})
                zaehler[f.name] = zaehler.get(f.name, 0) + 1
    return ergebnis


# ---------------------------------------------------------------------------
# Produkte
# ---------------------------------------------------------------------------

def _produkte_im_dokument(f: Fundstelle, dok: dict, ids: set) -> set:
    gefunden = set()
    for produkt, _ in f.pfade:
        prefix, pfeld = _teile(produkt)
        if prefix:
            eintraege = dok.get(prefix)
            eintraege = [e for e in eintraege if isinstance(e, dict)] \
                if isinstance(eintraege, list) else []
        else:
            eintraege = [dok]
        for e in eintraege:
            wert = e.get(pfeld)
            if isinstance(wert, str) and wert in ids:
                gefunden.add(wert)
    return gefunden


async def verweise_auf_produkte(db, article_ids) -> dict:
    """``{article_id: {Name der Fundstelle: Anzahl}}`` fuer mehrere Produkte -
    alles mit dieser ``article_id``, mit oder ohne Variante. Nur Produkte mit
    mindestens einem Verweis."""
    ids = sorted({a for a in (article_ids or []) if isinstance(a, str) and a})
    if not ids:
        return {}
    menge = set(ids)
    ergebnis: dict = {}
    for f in FUNDSTELLEN:
        zweige = [{produkt: {"$in": ids}} for produkt, _ in f.pfade]
        filter_ = zweige[0] if len(zweige) == 1 else {"$or": zweige}
        projektion = {"_id": 0}
        for produkt, _ in f.pfade:
            prefix, pfeld = _teile(produkt)
            projektion[f"{prefix}.{pfeld}" if prefix else pfeld] = 1
        async for dok in db[f.sammlung].find(filter_, projektion):
            for aid in _produkte_im_dokument(f, dok, menge):
                zaehler = ergebnis.setdefault(aid, {})
                zaehler[f.name] = zaehler.get(f.name, 0) + 1
    return ergebnis


async def verweise_auf_produkt(db, article_id: str) -> dict:
    """``{Name der Fundstelle: Anzahl}`` fuer ein Produkt, leer ohne Verweis."""
    return (await verweise_auf_produkte(db, [article_id])).get(article_id, {})


# ---------------------------------------------------------------------------
# Meldung und Aufraeumen
# ---------------------------------------------------------------------------

def verweise_text(zaehler: dict) -> str:
    """``{"Angebote": 3, "Bestellungen": 1}`` -> "3 Angeboten, 1 Bestellung" -
    in der Reihenfolge von ``FUNDSTELLEN``."""
    teile = []
    for f in FUNDSTELLEN:
        n = (zaehler or {}).get(f.name)
        if n:
            teile.append(f.einzahl if n == 1 else f.mehrzahl.format(n=n))
    return ", ".join(teile)


def artikel_bezeichnung(variante: dict) -> str:
    """Wie die Meldung einen Artikel nennt: seine Artikelnummer, sonst der Name."""
    variante = variante or {}
    return (_text(variante.get("article_number_7")).strip()
            or _text(variante.get("name")).strip() or "ohne Nummer")


async def gemerkte_nummern_entfernen(db, article_id: str, variant_ids=None) -> int:
    """Gemerkte Kunden-Artikelnummern zu geloeschten Artikeln (``variant_ids``)
    bzw. zum ganzen Produkt (``variant_ids=None``) entfernen."""
    if not article_id:
        return 0
    filter_ = {"article_id": article_id}
    if variant_ids is not None:
        ids = [v for v in variant_ids if isinstance(v, str) and v]
        if not ids:
            return 0
        filter_["variant_id"] = {"$in": ids}
    ergebnis = await db[GEMERKTE_NUMMERN].delete_many(filter_)
    return ergebnis.deleted_count
