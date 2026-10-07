"""
Die 7-stellige Artikelnummer eines Artikels (`articles.variants[].article_number_7`).

Vergeben wird sie automatisch (`numbering.generate_variant_article_number`),
seit 2026-10-07 lässt sie sich im Produktstamm ändern
(`PUT /articles/{id}/variants/{variant_id}/number`). Zwei Regeln:

* **Genau 7 Ziffern**, wie die vergebenen Nummern.
* **Jede Nummer gibt es einmal**, über alle Produkte. Geprüft wird vor dem
  Schreiben und noch einmal danach — ein Unique-Index geht nicht, weil die
  Nummer in einem Array steckt und Altbestand ohne Nummer `null` trägt.

`POST`/`PUT /articles` und `add-variant` nehmen eine Nummer nur für einen
**neuen** Artikel an und prüfen sie genauso; die Nummer eines bestehenden
Artikels bleibt dort, wie sie gespeichert ist. Sonst ginge das Umbenennen
samt Doppelprüfung über das Produktformular einfach vorbei.
"""
import re

from fastapi import HTTPException

# [0-9] statt \d: \d nähme auch andere Ziffernschriften („١٢٣…“).
FORMAT = re.compile(r"[0-9]{7}")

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


def pruefe_format(nummer) -> str:
    text = str(nummer if nummer is not None else "").strip()
    if not FORMAT.fullmatch(text):
        raise HTTPException(status_code=422,
                            detail="Die Artikelnummer muss genau 7 Ziffern haben.")
    return text


async def vergeben_an(db, nummer: str, ausser_variante: str | None = None) -> dict | None:
    """Wer die Nummer schon trägt - ohne den Artikel `ausser_variante`."""
    async for produkt in db.articles.find(
        {"variants.article_number_7": nummer},
        {"_id": 0, "id": 1, "name": 1, "variants.id": 1, "variants.article_number_7": 1},
    ):
        for v in produkt.get("variants") or []:
            if v.get("article_number_7") == nummer and v.get("id") != ausser_variante:
                return {"article_id": produkt.get("id"), "article_name": produkt.get("name"),
                        "variant_id": v.get("id")}
    return None


def _belegt(nummer: str, treffer: dict) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail=f"Die Artikelnummer {nummer} ist schon vergeben "
               f"(Produkt „{treffer.get('article_name') or '?'}“).",
    )


async def assert_frei(db, nummer: str, ausser_variante: str | None = None) -> None:
    treffer = await vergeben_an(db, nummer, ausser_variante)
    if treffer:
        raise _belegt(nummer, treffer)


async def nummern_absichern(db, varianten: list, bestand: list | None = None) -> None:
    """Für `POST`/`PUT /articles` und `add-variant`, ändert `varianten` in place.

    Ein Artikel, den es schon gibt (gleiche `id` in `bestand`), behält seine
    gespeicherte Nummer. Ein neuer darf eine mitbringen; dann muss sie das
    Format haben und frei sein, auch innerhalb der Liste.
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
        if nummer in neue or any(a.get("article_number_7") == nummer for a in alt.values()):
            raise HTTPException(status_code=409,
                                detail=f"Die Artikelnummer {nummer} steht in diesem Produkt schon.")
        await assert_frei(db, nummer, ausser_variante=v.get("id"))
        neue.add(nummer)
