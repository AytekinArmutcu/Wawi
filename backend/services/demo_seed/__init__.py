"""
Demodaten "einmal fuer das ganze Programm": ein realistischer Bestand auf einer
**leeren** Datenbank, mit dem sich jede Seite vorfuehren laesst.

Aufruf
======

* Skript: ``python -m scripts.seed_demo`` (Probelauf) bzw. ``--apply``
  (``backend/scripts/seed_demo.py``), im Container auf Server und Dev.
* Aus dem laufenden Backend (DB-Reset, spaeter): ``await seed_demo(db,
  admin_id=current_user.id, passwort=os.environ.get("DEMO_PASSWORD") or None)``
  - dieselbe Funktion, dieselbe Datenbankverbindung, nach dem Leeren.

Zugaenge ohne Passwort (Entscheidung)
=====================================

Ohne ``DEMO_PASSWORD`` (nur auf dem Reset-Weg moeglich; das Skript verlangt
es) werden die vier Demo-Zugaenge trotzdem angelegt - mit einem zufaelligen
Passwort, das nirgends steht -, fuer die Vorgaenge benutzt und am Ende
**deaktiviert**. Ausgelassen werden sie nicht: Angebot, Bestellung und
Rechnung zeigen ihren Bearbeiter im Kopf (Name, Durchwahl, E-Mail, §5.5i),
und Verlauf, Freigabe und Versandprotokoll tragen ihre ID. Ohne sie stuende
ueberall der Admin, der den Reset ausgeloest hat. Wer sie benutzen will,
setzt unter Einstellungen -> Mitarbeiter ein Passwort und aktiviert sie.

Ablauf (`seed_demo`)
====================

1. **Pruefen, ohne zu schreiben** (`pruefen`): die Datenbank enthaelt keine
   Geschaeftsdaten (`GESCHAEFTSDATEN` - Kunden ausser dem Lager-Kunden,
   Lieferanten, Produkte, Handelsvertreter, Lagerware, irgendein Beleg, eine
   fruehere Demo-Marke); es gibt einen aktiven Administrator, als der der
   Lauf die Einstellungen schreibt; ein mitgegebenes Passwort taugt
   (`routes.auth.passwort_fehler`: 12 Zeichen, hoechstens 72 Byte). Sonst
   `DemoAbbruch`, und es ist **nichts** geschrieben.
2. Marke ``demo_seed`` mit ``status: "begonnen"``.
3. Stammdaten (`stammdaten.anlegen`), dann die Vorgaenge
   (`vorgaenge.anlegen` + `Motor.zeitplan_ausfuehren`), dann der Abschluss
   (`stammdaten.abschluss`: inaktive Kunden, Zugaenge ohne Passwort).
4. Marke auf ``status: "fertig"`` mit den Mengen.

Scheitert ein Schritt, bleibt die Marke auf "begonnen" stehen: die Datenbank
ist dann nicht mehr leer, ein zweiter Lauf bricht ab. Geloescht wird nie -
aufraeumen ist Sache des DB-Resets.

Die Marke
=========

Sammlung ``demo_seed``, genau ein Dokument (``id: "demo_seed"``): Version,
Laufdatum, Beginn/Ende, Status und die Mengen - **ohne** Personenbezug (kein
Nutzer, keine Adresse). Der DB-Reset leert sie mit den Geschaeftsdaten
(`routes/settings.reset_database`).

Architektur und Rueckdatierung: siehe `motor`. Die Stammdaten: `stammdaten`.
Die Vorgaenge: `vorgaenge` (Uebersicht und Aufbau), gebaut aus `bausteine`,
verteilt auf `auftraege`, `verkauf`, `lager` und `buchhaltung`.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from . import stammdaten, vorgaenge
from .motor import KOPFDATEN, SEED, Motor, Register, SeedFehler, baue_app, ist_demo_adresse

__all__ = ["seed_demo", "pruefen", "DemoAbbruch", "Motor", "Register", "SeedFehler",
           "KOPFDATEN", "SEED", "DEMO_VERSION", "GESCHAEFTSDATEN", "baue_app",
           "ist_demo_adresse"]

#: Fassung der Demodaten - steht in der Marke.
DEMO_VERSION = "1"

#: Woran eine Datenbank als "nicht leer" gilt: ``(Sammlung, Filter, Wort)``.
#: Einstellungen, Zugaenge, Templates und Zaehler zaehlen nicht - sie
#: ueberleben auch den DB-Reset.
GESCHAEFTSDATEN = (
    ("customers", {"is_internal_warehouse": {"$ne": True}}, "Kunden"),
    ("suppliers", {}, "Lieferanten"),
    ("articles", {}, "Produkte"),
    ("commission_partners", {}, "Handelsvertreter"),
    ("stock_articles", {}, "Lagerware"),
    ("sales_inquiries", {}, "Verkaufsanfragen"),
    ("sales_quotes", {}, "Angebote"),
    ("order_confirmations", {}, "Auftragsbestaetigungen"),
    ("purchase_inquiries", {}, "Einkaufsanfragen"),
    ("purchase_orders", {}, "Bestellungen"),
    ("production_plan", {}, "Produktionsplan"),
    ("running_sheets", {}, "Laufzettel"),
    ("packing_items", {}, "Picklisten-/Lagerpositionen"),
    ("registered_freight", {}, "Frachten"),
    ("delivery_notes", {}, "Lieferscheine"),
    ("invoices", {}, "Rechnungen"),
    ("credit_notes", {}, "Gutschriften"),
    ("incoming_invoices", {}, "Eingangsrechnungen"),
    ("dunning_processes", {}, "Mahnungen"),
    ("dunning_runs", {}, "Mahnlaeufe"),
    ("commissions", {}, "Provisionen"),
    ("sample_articles", {}, "Muster"),
    ("decorated_articles", {}, "Schmueckungen"),
    ("customer_files", {}, "Kundendateien"),
    ("sent_emails", {}, "Versandprotokoll"),
    ("demo_seed", {}, "Demo-Marke (schon einmal geseedet)"),
)


class DemoAbbruch(RuntimeError):
    """Die Demodaten werden nicht angelegt - es wurde nichts geschrieben.

    ``gruende`` nennt jeden Grund einzeln.
    """

    def __init__(self, gruende: list[str]):
        super().__init__("; ".join(gruende))
        self.gruende = gruende


async def geschaeftsdaten(db) -> dict[str, int]:
    """``{Wort: Anzahl}`` fuer jede nicht leere Sammlung aus `GESCHAEFTSDATEN`."""
    gefunden = {}
    for sammlung, filter_, wort in GESCHAEFTSDATEN:
        anzahl = await db[sammlung].count_documents(filter_, limit=1000)
        if anzahl:
            gefunden[wort] = anzahl
    return gefunden


async def ausfuehrender_admin(db, admin_id: str | None = None) -> dict | None:
    """Der Admin, als der der Lauf schreibt: ``admin_id`` oder der aelteste
    aktive, nicht pseudonymisierte Admin."""
    filter_ = {"role": "admin", "is_active": {"$ne": False}, "geloescht_am": None}
    if admin_id:
        filter_["id"] = admin_id
    return await db.users.find_one(filter_, {"_id": 0, "id": 1, "email": 1},
                                   sort=[("created_at", 1)])


async def pruefen(db, *, passwort: str | None = None, passwort_pflicht: bool = False,
                  admin_id: str | None = None) -> dict:
    """Ob die Demodaten angelegt werden duerfen - ohne zu schreiben.

    Liefert ``{"gruende": [...], "admin": {...} | None, "daten": {...}}``;
    ``gruende`` leer heisst: es kann losgehen.
    """
    from routes.auth import passwort_fehler

    gruende = []
    daten = await geschaeftsdaten(db)
    if daten:
        gruende.append("Die Datenbank ist nicht leer ("
                       + ", ".join(f"{n} {w}" for w, n in daten.items()) + ")")
    admin = await ausfuehrender_admin(db, admin_id)
    if not admin:
        gruende.append("Kein aktiver Admin - zuerst `python -m scripts.create_admin` ausfuehren"
                       if not admin_id else "Der ausfuehrende Admin ist unbekannt oder inaktiv")
    if passwort is None:
        if passwort_pflicht:
            gruende.append("DEMO_PASSWORD ist nicht gesetzt")
    else:
        fehler = passwort_fehler(passwort)
        if fehler:
            gruende.append(f"DEMO_PASSWORD taugt nicht: {fehler}")
    return {"gruende": gruende, "admin": admin, "daten": daten}


async def seed_demo(db, *, passwort: str | None = None, admin_id: str | None = None,
                    ausgabe: Callable[[str], Any] = print, app=None,
                    laufdatum: datetime | None = None) -> dict:
    """Die Demodaten in eine leere Datenbank schreiben.

    ``passwort``: Passwort der vier Demo-Zugaenge (das Skript liest es aus
    ``DEMO_PASSWORD``). ``None``: die Zugaenge werden mit unbekanntem
    Passwort angelegt und am Ende deaktiviert. ``admin_id``: als wer
    geschrieben wird (sonst der aelteste aktive Admin). ``app``: die
    ASGI-App (sonst baut der Motor sie aus den Routern). ``laufdatum``:
    Bezugstag der Rueckdatierung (sonst jetzt).

    Wirft `DemoAbbruch`, bevor irgendetwas geschrieben ist, wenn
    `pruefen` Gruende findet. Liefert eine Zusammenfassung (Mengen,
    Meldungen) - nie das Passwort.
    """
    befund = await pruefen(db, passwort=passwort, admin_id=admin_id)
    if befund["gruende"]:
        raise DemoAbbruch(befund["gruende"])

    beginn = datetime.now(timezone.utc)
    await db.demo_seed.insert_one({
        "id": "demo_seed", "version": DEMO_VERSION, "status": "begonnen",
        "begonnen_am": beginn, "laufdatum": laufdatum or beginn,
        "zugaenge_aktiv": passwort is not None})

    async with Motor(db, admin_id=befund["admin"]["id"], app=app, laufdatum=laufdatum,
                     ausgabe=ausgabe) as m:
        ausgabe("Stammdaten …")
        meldungen = await stammdaten.anlegen(m, passwort=passwort)
        for meldung in meldungen:
            ausgabe(f"  {meldung}")
        ausgabe("Vorgaenge …")
        ergebnisse = vorgaenge.anlegen(m)
        schritte = await m.zeitplan_ausfuehren()
        ausgabe("Abschluss …")
        for meldung in await stammdaten.abschluss(m):
            ausgabe(f"  {meldung}")
        mengen = {art: n for art, n in m.stamm.anzahl().items() if art != "nutzer"}
        mengen["nutzer"] = len(m.zugang_ende)
        zusammenfassung = {
            "version": DEMO_VERSION, "mengen": mengen, "schritte": schritte,
            "aufrufe": m.aufrufe, "meldungen": meldungen,
            "zugaenge": {email: aktiv for aktiv, email in m.zugang_ende.values()},
            "vorgaenge": {name: {k: (w.get("id") if isinstance(w, dict) else w)
                                 for k, w in v.items()} for name, v in ergebnisse.items()},
        }

    await db.demo_seed.update_one({"id": "demo_seed"}, {"$set": {
        "status": "fertig", "fertig_am": datetime.now(timezone.utc),
        "mengen": zusammenfassung["mengen"], "schritte": schritte}})
    return zusammenfassung
