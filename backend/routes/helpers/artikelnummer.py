"""
Die Artikelnummer eines Artikels (`articles.variants[].article_number_7`).

Vergeben wird sie automatisch als 7 Ziffern
(`numbering.generate_variant_article_number`), seit 2026-10-07 lässt sie sich
im Produktstamm ändern (`PUT /articles/{id}/variants/{variant_id}/number`).
Zwei Regeln:

* **Frei wählbar** (seit 2026-10-12): Buchstaben, Ziffern, Zeichen und
  Leerzeichen, höchstens `MAX_LAENGE` Zeichen, nicht leer. Abgelehnt werden
  nur Steuer- und unsichtbare Zeichen (Unicode-Kategorie C, Zeilentrenner) -
  ein Tab oder ein Leerzeichen der Breite null sähe aus wie eine andere
  Nummer. Vorher galten genau 7 Ziffern. Der Feldname bleibt.
* **Jede Nummer gibt es einmal**, über alle Produkte und **ohne Rücksicht
  auf Groß-/Kleinschreibung**: „AB-100“ und „ab-100“ sind dieselbe Nummer,
  gespeichert wird sie wie eingegeben. Geprüft wird vor dem Schreiben und
  noch einmal danach — ein Unique-Index geht nicht, weil die Nummer in einem
  Array steckt und Altbestand ohne Nummer `null` trägt.

`POST`/`PUT /articles` und `add-variant` nehmen eine Nummer nur für einen
**neuen** Artikel an und prüfen sie genauso; die Nummer eines bestehenden
Artikels bleibt dort, wie sie gespeichert ist. Sonst ginge das Umbenennen
samt Doppelprüfung über das Produktformular einfach vorbei.
"""
import re
import unicodedata

from fastapi import HTTPException

#: Höchstlänge, damit Belege und PDF-Tabellen nicht aus dem Layout laufen.
MAX_LAENGE = 40

#: Belege, deren Kopie (`items[].variant_number`) beim Umbenennen nachgezogen
#: wird - nur solange sie noch offen sind. Bestellt, bestätigt, geliefert oder
#: berechnet bleibt die alte Nummer: so wurde der Beleg gedruckt und verschickt.
OFFENE_BELEGE = {
    "sales_inquiries": {"status": {"$ne": "converted"}},
    "purchase_inquiries": {"status": {"$in": ["pending", "sent"]}},
    "sales_quotes": {"status": {"$in": ["draft", "sent"]}},
}

#: Stammsätze mit der Nummer als Anzeigekopie (`variant_number` am Satz) -
#: immer nachgezogen, sie sind kein Beleg.
STAMM_KOPIEN = ("stock_articles", "sample_articles", "decorated_articles")


def _unzulaessig(zeichen: str) -> bool:
    kategorie = unicodedata.category(zeichen)
    return kategorie.startswith("C") or kategorie in ("Zl", "Zp")


def pruefe_format(nummer) -> str:
    """Die bereinigte Nummer (ohne Leerraum außen) oder 422."""
    if isinstance(nummer, bool) or not isinstance(nummer, (str, int)):
        raise HTTPException(status_code=422, detail="Die Artikelnummer fehlt.")
    text = str(nummer).strip()
    if not text:
        raise HTTPException(status_code=422, detail="Die Artikelnummer darf nicht leer sein.")
    if len(text) > MAX_LAENGE:
        raise HTTPException(
            status_code=422,
            detail=f"Die Artikelnummer darf höchstens {MAX_LAENGE} Zeichen haben.")
    if any(_unzulaessig(z) for z in text):
        raise HTTPException(
            status_code=422,
            detail="Die Artikelnummer darf keine Steuer- oder unsichtbaren Zeichen "
                   "(Tab, Zeilenumbruch …) enthalten.")
    return text


def schluessel(nummer) -> str:
    """Vergleichsform: dieselbe Nummer in anderer Schreibweise ist dieselbe."""
    return str(nummer or "").strip().lower()


async def vergeben_an(db, nummer: str, ausser_variante: str | None = None) -> dict | None:
    """Wer die Nummer schon trägt - ohne den Artikel `ausser_variante`.

    MongoDB sucht ohne Groß-/Kleinschreibung (Regex, Sonderzeichen
    maskiert), entschieden wird über `schluessel`.

    Eine Nummer ohne Buchstaben mit Groß-/Kleinschreibung (die üblichen
    Ziffern, „2026-001“) sucht MongoDB auf Gleichheit (seit 2026-11-24): dann
    trifft der Index `articles_variants_article_number_7` gezielt. Der Regex
    ohne Groß-/Kleinschreibung läuft dagegen durch alle Schlüssel des Index -
    gemessen bei 100.000 Artikeln 65–110 ms statt etwa 1 ms."""
    gesucht = schluessel(nummer)
    text = str(nummer).strip()
    if text.lower() == text.upper():
        muster = text
    else:
        muster = {"$regex": f"^{re.escape(text)}$", "$options": "i"}
    async for produkt in db.articles.find(
        {"variants.article_number_7": muster},
        {"_id": 0, "id": 1, "name": 1, "variants.id": 1, "variants.article_number_7": 1},
    ):
        for v in produkt.get("variants") or []:
            if (v.get("article_number_7") and schluessel(v["article_number_7"]) == gesucht
                    and v.get("id") != ausser_variante):
                return {"article_id": produkt.get("id"), "article_name": produkt.get("name"),
                        "variant_id": v.get("id"), "nummer": v.get("article_number_7")}
    return None


def _belegt(nummer: str, treffer: dict) -> HTTPException:
    vorhanden = treffer.get("nummer")
    schreibweise = f" als {vorhanden}" if vorhanden and vorhanden != nummer else ""
    return HTTPException(
        status_code=409,
        detail=f"Die Artikelnummer {nummer} ist schon vergeben{schreibweise} "
               f"(Produkt „{treffer.get('article_name') or '?'}“).",
    )


async def assert_frei(db, nummer: str, ausser_variante: str | None = None) -> None:
    treffer = await vergeben_an(db, nummer, ausser_variante)
    if treffer:
        raise _belegt(nummer, treffer)


async def nummern_absichern(db, varianten: list, bestand: list | None = None) -> None:
    """Für `POST`/`PUT /articles` und `add-variant`, ändert `varianten` in place.

    Ein Artikel, den es schon gibt (gleiche `id` in `bestand`), behält seine
    gespeicherte Nummer. Ein neuer darf eine mitbringen; dann muss sie gültig
    und frei sein, auch innerhalb der Liste.
    """
    alt = {v.get("id"): v for v in (bestand or []) if v.get("id")}
    neue = set()
    for v in varianten:
        if v.get("id") in alt:
            v["article_number_7"] = alt[v["id"]].get("article_number_7")
            continue
        if not v.get("article_number_7"):
            continue
        nummer = pruefe_format(v["article_number_7"])
        v["article_number_7"] = nummer
        if schluessel(nummer) in neue or any(
                schluessel(a.get("article_number_7")) == schluessel(nummer) for a in alt.values()):
            raise HTTPException(status_code=409,
                                detail=f"Die Artikelnummer {nummer} steht in diesem Produkt schon.")
        await assert_frei(db, nummer, ausser_variante=v.get("id"))
        neue.add(schluessel(nummer))
