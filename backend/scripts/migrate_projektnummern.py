"""
Migration: Projektnummer fuer Einkaufsbelege ohne Vorgang (2026-10-13).

Context:
    Der Vorgangsstand (CLAUDE.md 5.14) haengt an der Projektnummer. Bis
    2026-10-13 vergab sie nur der Verkauf (Verkaufsanfrage, Angebot direkt,
    Sammelangebot). Ohne Nummer blieben:

    * die direkt angelegte Einkaufsanfrage (`POST /purchase-inquiries`),
    * die Schnellanlage `POST /purchase-orders/quick-create` (Produktionsplan,
      "Nachbestellen" aus dem Lagerbestand) samt Schatten-Angebot und AB,
    * alles, was aus einer solchen Anfrage entstand (Angebot, Bestellung) -
      die Konvertierungen kopierten das `None` weiter.

    Seither ziehen diese Wege selbst eine Nummer, und die Konvertierungen
    tragen sie an einer Anfrage ohne Nummer nach
    (`routes/helpers/projekt.projektnummer_der_anfrage`). Dieses Skript zieht
    den Altbestand nach.

This repair:
    Je Beleg ohne `project_number` (fehlt, `None` oder `""`), in dieser
    Reihenfolge - der erste verknuepfte Beleg mit Nummer gewinnt:

    ======================  ===============================================
    Beleg                   Nummer aus
    ======================  ===============================================
    Einkaufsanfrage         Verkaufsanfrage (`sales_inquiry_id`), Angebot
                            mit `purchase_inquiry_id`, Bestellung mit
                            `purchase_inquiry_id`, sonst **neu**
    Angebot                 Einkaufsanfrage (`purchase_inquiry_id`),
                            Verkaufsanfrage (`inquiry_id`, im Modell
                            `sales_inquiry_id`), Bestellung mit
                            `sales_quote_id` bzw. die im Feld
                            `purchase_order_id` (Schnellanlage), sonst
                            **neu**
    Bestellung              Angebot (`sales_quote_id`), Einkaufsanfrage
                            (`purchase_inquiry_id`), Sammelbestellung
                            (`merged_into`) bzw. deren Quellen
                            (`merged_from`), sonst **neu** - eine
                            Nachbestellung aufs Lager ist ein eigener Vorgang
    Auftragsbestaetigung    Bestellung (`purchase_order_id`), Angebot
                            (`sales_quote_id`), sonst **nichts**: eine AB
                            ohne beides ist nicht zuzuordnen und wird gemeldet
    ======================  ===============================================

    Ablauf in Runden: erst alles aufloesen, was ueber eine Verknuepfung
    geht; dann **einem** Beleg eine neue Nummer geben (vorn in der Kette
    zuerst: Einkaufsanfrage, Angebot, Bestellung) und wieder aufloesen. So
    landen Anfrage, Angebot, Bestellung und AB eines Vorgangs in einem Lauf
    auf derselben Nummer, statt je eine eigene zu ziehen.

    Geschrieben wird bedingt (`project_number` im Filter noch leer); hat
    jemand inzwischen eine gesetzt, gilt die. Verkaufsanfragen fasst das
    Skript nicht an - sie bekommen ihre Nummer seit jeher beim Anlegen. Ein
    zweiter Lauf meldet "nichts zu tun".

    **Neue Nummern** zieht `routes.helpers.numbering.generate_project_number`,
    derselbe Zaehler wie in der Anwendung (CLAUDE.md 5.3). Der Generator holt
    seine Datenbank ueber `routes.helpers._state.get_db()`; das Skript setzt
    sie dafuer mit `set_database(db)` fuer die Dauer des Laufs und stellt den
    vorherigen Wert danach wieder her. Der Probelauf zieht **keine** Nummer -
    das Hochzaehlen waere schon ein Schreiben - und zeigt dort "(neu)".

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.migrate_projektnummern
    docker exec wawi_backend python -m scripts.migrate_projektnummern --apply
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

# Derselbe Zaehler wie in der Anwendung, dieselbe Lesart einer leeren Nummer.
from routes.helpers import _state  # noqa: E402
from routes.helpers.numbering import (  # noqa: E402
    generate_project_number,
    invalidate_number_sequence_cache,
)
from routes.helpers.projekt import gesetzte_projektnummer  # noqa: E402

#: Sammlung -> (Feld mit der Belegnummer, Bezeichnung). Die Reihenfolge ist
#: die der Kette: wer weiter vorn steht, bekommt zuerst eine neue Nummer.
SAMMLUNGEN = {
    "purchase_inquiries": ("inquiry_number", "Einkaufsanfrage"),
    "sales_quotes": ("quote_number", "Angebot"),
    "purchase_orders": ("order_number", "Bestellung"),
    "order_confirmations": ("confirmation_number", "Auftragsbestaetigung"),
}

#: Diese Belege bekommen ohne Verknuepfung eine neue Nummer; die AB nicht.
NEU_ERLAUBT = ("purchase_inquiries", "sales_quotes", "purchase_orders")

#: Nummernfeld der Quellen, die selbst nicht repariert werden.
NUMMERNFELD = {**{s: f for s, (f, _) in SAMMLUNGEN.items()},
               "sales_inquiries": "inquiry_number"}

OHNE_NUMMER = {"project_number": {"$in": [None, ""]}}

#: Platzhalter im Probelauf, wo der Echtlauf eine neue Nummer zoege.
NEU_PLATZHALTER = "(neu)"


def _text(wert):
    """Eine ID oder Belegnummer als Text, sonst ``None`` (kein Operator in der Query)."""
    return wert if isinstance(wert, str) and wert else None


class _Lauf:
    def __init__(self, db, anwenden, ausgabe):
        self.db, self.anwenden, self.ausgabe = db, anwenden, ausgabe
        #: (sammlung, id) -> Nummer, die dieser Lauf gesetzt hat. Im Probelauf
        #: die einzige Stelle, an der sie steht - so loesen sich Ketten auch
        #: dort in einem Durchgang auf.
        self.gesetzt = {}
        self.zaehler = 0

    async def nummer_aus(self, sammlung, filter_):
        """``(nummer, quelle)`` des ersten passenden Belegs mit Nummer."""
        feld = NUMMERNFELD[sammlung]
        docs = await self.db[sammlung].find(
            filter_, {"_id": 0, "id": 1, feld: 1, "project_number": 1}).to_list(None)
        for d in sorted(docs, key=lambda d: str(d.get(feld) or d.get("id") or "")):
            nummer = (self.gesetzt.get((sammlung, d.get("id")))
                      or gesetzte_projektnummer(d.get("project_number")))
            if nummer:
                return nummer, f"aus {d.get(feld) or d.get('id')}"
        return None, None

    async def zuordnen(self, sammlung, doc):
        """Die Nummer eines verknuepften Belegs - die Regeln aus dem Docstring."""
        wege = []
        if sammlung == "purchase_inquiries":
            if _text(doc.get("sales_inquiry_id")):
                wege.append(("sales_inquiries", {"id": doc["sales_inquiry_id"]}))
            wege += [("sales_quotes", {"purchase_inquiry_id": doc["id"]}),
                     ("purchase_orders", {"purchase_inquiry_id": doc["id"]})]
        elif sammlung == "sales_quotes":
            if _text(doc.get("purchase_inquiry_id")):
                wege.append(("purchase_inquiries", {"id": doc["purchase_inquiry_id"]}))
            for feld in ("inquiry_id", "sales_inquiry_id"):
                if _text(doc.get(feld)):
                    wege.append(("sales_inquiries", {"id": doc[feld]}))
            wege.append(("purchase_orders", {"sales_quote_id": doc["id"]}))
            if _text(doc.get("purchase_order_id")):
                wege.append(("purchase_orders", {"id": doc["purchase_order_id"]}))
        elif sammlung == "purchase_orders":
            if _text(doc.get("sales_quote_id")):
                wege.append(("sales_quotes", {"id": doc["sales_quote_id"]}))
            if _text(doc.get("purchase_inquiry_id")):
                wege.append(("purchase_inquiries", {"id": doc["purchase_inquiry_id"]}))
            if _text(doc.get("merged_into")):
                wege.append(("purchase_orders", {"order_number": doc["merged_into"]}))
            quellen = [q for q in (doc.get("merged_from") or []) if _text(q)]
            if quellen:
                wege.append(("purchase_orders", {"order_number": {"$in": quellen}}))
        elif sammlung == "order_confirmations":
            if _text(doc.get("purchase_order_id")):
                wege.append(("purchase_orders", {"id": doc["purchase_order_id"]}))
            if _text(doc.get("sales_quote_id")):
                wege.append(("sales_quotes", {"id": doc["sales_quote_id"]}))
        for quelle_sammlung, filter_ in wege:
            nummer, quelle = await self.nummer_aus(quelle_sammlung, filter_)
            if nummer:
                return nummer, quelle
        return None, None

    async def setzen(self, sammlung, doc, nummer, quelle, art):
        """Bedingt schreiben; hat jemand inzwischen eine Nummer gesetzt, gilt die."""
        feld, bezeichnung = SAMMLUNGEN[sammlung]
        if self.anwenden:
            erg = await self.db[sammlung].update_one(
                {"id": doc["id"], **OHNE_NUMMER}, {"$set": {"project_number": nummer}})
            if not erg.modified_count:
                aktuell = await self.db[sammlung].find_one(
                    {"id": doc["id"]}, {"_id": 0, "project_number": 1})
                vorhanden = gesetzte_projektnummer((aktuell or {}).get("project_number"))
                if vorhanden:
                    nummer, quelle, art = vorhanden, "inzwischen gesetzt", "vorhanden"
        self.gesetzt[(sammlung, doc["id"])] = nummer
        name = doc.get(feld) or doc["id"]
        # Bewusst "->" statt eines Pfeils: die Windows-Konsole laeuft in cp1252.
        self.ausgabe(f"  ~ {bezeichnung} {name} -> {nummer} ({quelle})")
        return (name, nummer, quelle, art)


async def reparieren(db, *, anwenden: bool = False, ausgabe=print) -> dict:
    """Je Sammlung ``{"aus_bezug": [...], "neu": [...], "offen": [...]}``. Auch vom Test benutzt.

    ``aus_bezug`` und ``neu`` enthalten ``(belegnummer, projektnummer, quelle)``,
    ``offen`` die Belegnummern, die sich nicht zuordnen lassen (nur ABs).
    """
    vorher = _state.get_db()
    _state.set_database(db)
    # Die Nummernkreis-Konfiguration ist je Prozess zwischengespeichert; aus
    # einer anderen Datenbank darf sie nicht stammen.
    invalidate_number_sequence_cache()
    try:
        lauf = _Lauf(db, anwenden, ausgabe)
        offen = {s: await db[s].find(OHNE_NUMMER, {"_id": 0}).sort(f, 1).to_list(None)
                 for s, (f, _) in SAMMLUNGEN.items()}
        ergebnis = {s: {"aus_bezug": [], "neu": [], "offen": []} for s in SAMMLUNGEN}

        def _eintrag(e):
            return (e[0], e[1], e[2])

        while True:
            # 1. Alles aufloesen, was ueber eine Verknuepfung geht - so lange,
            #    bis eine Runde nichts mehr findet (Ketten ueber mehrere Belege).
            weiter = True
            while weiter:
                weiter = False
                for sammlung in SAMMLUNGEN:
                    rest = []
                    for doc in offen[sammlung]:
                        nummer, quelle = await lauf.zuordnen(sammlung, doc)
                        if not nummer:
                            rest.append(doc)
                            continue
                        e = await lauf.setzen(sammlung, doc, nummer, quelle, "bezug")
                        ziel = "neu" if e[3] == "neu" else "aus_bezug"
                        ergebnis[sammlung][ziel].append(_eintrag(e))
                        weiter = True
                    offen[sammlung] = rest

            # 2. Einem Beleg eine neue Nummer - vorn in der Kette zuerst -, dann
            #    wieder aufloesen: sein Vorgang soll sie mitnehmen.
            kandidat = next(((s, offen[s][0]) for s in NEU_ERLAUBT if offen[s]), None)
            if kandidat is None:
                break
            sammlung, doc = kandidat
            offen[sammlung] = offen[sammlung][1:]
            if anwenden:
                nummer = await generate_project_number()
            else:
                lauf.zaehler += 1
                nummer = f"{NEU_PLATZHALTER} #{lauf.zaehler}"
            e = await lauf.setzen(sammlung, doc, nummer, "neu", "neu")
            ziel = "neu" if e[3] == "neu" else "aus_bezug"
            ergebnis[sammlung][ziel].append(_eintrag(e))

        # 3. Was bleibt, ist nicht zuzuordnen (ABs ohne Bestellung und Angebot).
        for sammlung, (feld, bezeichnung) in SAMMLUNGEN.items():
            for doc in offen[sammlung]:
                name = doc.get(feld) or doc["id"]
                ausgabe(f"  ! {bezeichnung} {name}: weder Bestellung noch Angebot "
                        "mit Projektnummer - nicht zuzuordnen, bitte von Hand pruefen")
                ergebnis[sammlung]["offen"].append(name)
        return ergebnis
    finally:
        _state.set_database(vorher)
        invalidate_number_sequence_cache()


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true",
                        help="wirklich schreiben (ohne: nur anzeigen)")
    args = parser.parse_args()

    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        if not args.apply:
            print("Probelauf - es wird nichts geschrieben. Schreiben mit --apply.\n")
        ergebnis = await reparieren(db, anwenden=args.apply)
        bezug = sum(len(e["aus_bezug"]) for e in ergebnis.values())
        neu = sum(len(e["neu"]) for e in ergebnis.values())
        offen = sum(len(e["offen"]) for e in ergebnis.values())
        if not bezug and not neu and not offen:
            print("Jeder Einkaufsbeleg traegt eine Projektnummer - nichts zu tun.")
            return
        print()
        for sammlung, (_, bezeichnung) in SAMMLUNGEN.items():
            e = ergebnis[sammlung]
            if e["aus_bezug"] or e["neu"] or e["offen"]:
                print(f"{bezeichnung}: {len(e['aus_bezug'])} aus Bezug, "
                      f"{len(e['neu'])} neu, {len(e['offen'])} nicht zuzuordnen")
        verb = "gesetzt" if args.apply else "zu setzen"
        print(f"\n{bezug + neu} Projektnummer(n) {verb}, {offen} Beleg(e) nicht zuzuordnen.")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
