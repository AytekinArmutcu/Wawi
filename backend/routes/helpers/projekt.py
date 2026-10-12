"""
Projektnummer eines Vorgangs, wo der Einkauf sie braucht (2026-10-13).

Der Vorgangsstand (CLAUDE.md 5.14) haengt an der Projektnummer. Vergeben
wurde sie bis 2026-10-13 nur im Verkauf; eine direkt angelegte
Einkaufsanfrage trug keine, und Einkaufsanfrage -> Angebot bzw. -> Bestellung
kopierten das ``None`` weiter. Die ganze Kette blieb ohne Vorgang.

Neue Einkaufsanfragen ziehen ihre Nummer seitdem selbst. Fuer den Altbestand
ohne Nummer gibt es :func:`projektnummer_der_anfrage`: die Konvertierung zieht
eine und traegt sie an der Anfrage nach, damit Anfrage und Folgebeleg
denselben Vorgang bilden.
"""
from .numbering import generate_project_number


def gesetzte_projektnummer(wert):
    """Eine gesetzte Projektnummer als Text, sonst ``None``.

    ``None``, ``""`` und alles, was kein Text ist (Altbestand), gelten als
    "keine Nummer" - dieselbe Lesart wie der Filter des Nachtragens.
    """
    if isinstance(wert, str) and wert.strip():
        return wert.strip()
    return None


async def projektnummer_der_anfrage(db, inquiry: dict,
                                    sammlung: str = "purchase_inquiries") -> str:
    """Die Projektnummer der Anfrage - gezogen und nachgetragen, falls sie fehlt.

    Aufrufen **nach** allen Pruefungen des Endpunkts und vor dem Schreiben
    des Folgebelegs: eine neue Nummer verbraucht den Zaehler, und eine Absage
    danach hinterliesse eine unerklaerbare Luecke (CLAUDE.md 5.3, AUDIT.md
    #122). Der Sucher in ``tests/test_nummer_nach_pruefung.py`` sieht nur
    direkte ``generate_*_number``-Aufrufe, diesen hier nicht.

    **Warum nachgetragen.** Der Folgebeleg bekommt die Nummer ohnehin. Stuende
    sie nur dort, haetten Anfrage und Angebot verschiedene Vorgaenge, und die
    naechste Konvertierung derselben Anfrage zoege wieder eine neue.

    **Warum bedingt.** Zwei Konvertierungen derselben Anfrage koennen
    gleichzeitig laufen. Geschrieben wird nur, solange die Anfrage noch keine
    Nummer hat; hat ein anderer Aufruf schon eine gesetzt, gilt dessen Nummer,
    und die eben gezogene bleibt als Luecke stehen - wie ein verlorener
    Wettlauf bei Storno oder Schlussrechnung (CLAUDE.md 5.3). Eine gesetzte
    Nummer wird nie ueberschrieben.

    Trotz des Namens gilt das fuer jeden Beleg mit ``id`` und
    ``project_number`` in ``sammlung`` - so zieht die Nachproduktion aus dem
    Wareneingang die Nummer an der Ursprungsbestellung nach
    (``sammlung="purchase_orders"``).

    ``inquiry`` wird mit der verwendeten Nummer aktualisiert.
    """
    vorhanden = gesetzte_projektnummer(inquiry.get("project_number"))
    if vorhanden:
        return vorhanden

    neu = await generate_project_number()
    erg = await db[sammlung].update_one(
        {"id": inquiry["id"], "project_number": {"$in": [None, ""]}},
        {"$set": {"project_number": neu}},
    )
    if not erg.modified_count:
        # Jemand war schneller - dessen Nummer gilt fuer den ganzen Vorgang.
        aktuell = await db[sammlung].find_one(
            {"id": inquiry["id"]}, {"_id": 0, "project_number": 1})
        neu = gesetzte_projektnummer((aktuell or {}).get("project_number")) or neu
    inquiry["project_number"] = neu
    return neu
