"""
Auskunft nach Art. 15 DSGVO (AUDIT.md #39).

Bis hierher gab es keinen Weg, alle Daten einer Person auszugeben. Vorhanden
waren nur Teilansichten je Kunde (Umsatz, Produkte, Belegzeitachse) und die
DATEV-Debitorenliste. Ein Auskunftsbegehren war damit **Mongo-Handarbeit ueber
rund 25 Sammlungen** - und wer dabei eine vergisst, hat die Auskunft nicht
erteilt, sondern nur so ausgesehen.

**Warum eine Tabelle und keine Sammlung von Endpunkten.** Die Fundstellen einer
Person stehen hier einmal als Daten (:class:`Fundstelle`), nicht als Code an
vier Stellen. Wer eine Sammlung ergaenzt, traegt sie hier ein; der Test
``test_auskunft.py`` haelt dagegen, dass keine Sammlung mit einem
Personenbezug fehlt. Ohne das waere die Auskunft genau so lange vollstaendig,
bis jemand die naechste Sammlung anlegt.

**Was bewusst nicht mitgeht.**

* ``customer_files.file_data`` - der Base64-Inhalt der Druckdaten. Die Auskunft
  benennt jede Datei mit Name, Groesse und Datum; die Inhalte selbst gibt es
  ueber ``GET /customer-files/{id}/download``. Sie hier einzubetten machte aus
  einer JSON-Antwort einen Speicherabzug von hunderten Megabyte.
* Passwort-Hashes. Sie sind zwar personenbezogen, aber ihre Herausgabe schafft
  nur ein Risiko und keine Auskunft (Art. 15 Abs. 4).

**Was diese Auskunft nicht finden kann** - und deshalb selbst ausweist
(``nicht_erfasst``): einen Namen, den jemand in ein Freitextfeld geschrieben
hat (Notizen, Bemerkungen, E-Mail-Texte). Danach laesst sich nicht zuverlaessig
suchen, ohne halb Deutschland zu treffen. Die Auskunft sagt das, statt
Vollstaendigkeit zu behaupten.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any

#: Felder, die aus **jedem** ausgegebenen Dokument verschwinden - auf jeder
#: Schachtelungstiefe. Eine Projektion allein genuegt nicht: Base64-Inhalte
#: stecken nicht nur oben in ``customer_files.file_data``, sondern koennen auch
#: tief in ``items[].attachments[].file_data`` eines Altbelegs liegen
#: (``helpers/attachments.adopt_inline_attachments`` schreibt sie erst beim
#: naechsten Speichern in die zentrale Ablage um). Eine Auskunft von hundert
#: Megabyte ist keine.
#: ``password_enc``: das verschluesselte Passwort des eigenen Postfachs
#: (``users.smtp.password_enc``, CLAUDE.md 5.9a) - geht nie mit, auch nicht
#: verschluesselt. Benutzername und Absenderadresse duerfen mit.
IMMER_OHNE = ("file_data", "password_hash", "password", "password_enc")

#: Obergrenze je Fundstelle. Hoch genug, dass sie im Alltag nicht greift; wird
#: sie doch erreicht, steht das in der Auskunft (``unvollstaendig``) - eine
#: stillschweigend gekappte Auskunft waere schlimmer als gar keine.
MAX_TREFFER = 5000


@dataclass(frozen=True)
class Fundstelle:
    """Eine Stelle, an der Daten einer Person liegen koennen."""

    #: Mongo-Sammlung
    sammlung: str
    #: Felder, die auf die Person zeigen. Mehrere ergeben ein ``$or``.
    felder: tuple
    #: Was das fachlich ist - steht so in der Auskunft.
    bezeichnung: str
    #: Felder, die **nie** mitgehen (Base64-Inhalte, Hashes).
    ohne: tuple = ()
    #: Nur diese Felder ausgeben. Leer = alles ausser ``_id`` und ``ohne``.
    nur: tuple = ()
    #: Felder, die aus dieser Fundstelle auf **jeder** Tiefe verschwinden, weil
    #: sie nichts ueber die betroffene Person aussagen (Einkaufspreise,
    #: Lieferantennamen). Siehe :data:`INTERN_IM_KUNDENEXPORT`.
    intern: tuple = ()
    #: Sortierfeld fuer eine nachvollziehbare Reihenfolge.
    sortierung: str = "created_at"
    #: **Nur ein Verweis, kein Beleg**: die Fundstelle gehoert in die
    #: Auskunft, haelt die Person aber nicht fest und wird beim Loeschen nicht
    #: bereinigt (`loeschen.referenzen`, `belege_bereinigen` ueberspringen sie).
    #: Den Verweis raeumt der Loesch-Endpunkt selbst ab.
    verweis: bool = False


# ---------------------------------------------------------------------------
# Kunde und Interessent
# ---------------------------------------------------------------------------
#
# Die Reihenfolge ist die des Geschaeftsvorgangs: Stammsatz, was am Kunden
# selbst haengt, dann die Belegkette von der Anfrage bis zur Mahnung. Wer die
# Auskunft liest, soll sie lesen koennen.

#: Einkaufsseitige Angaben, die in einer **Kunden**auskunft nichts zu suchen
#: haben. Zum Auftrag eines Kunden gehoert eine Einkaufsanfrage und eine
#: Bestellung - die tragen aber den Lieferanten und den Einkaufspreis, und
#: damit die Marge.
#:
#: Das ist keine Kosmetik: die Auskunft ist dazu da, **herausgegeben** zu
#: werden. Wer sie ungeprueft weiterreicht, legte sonst offen, bei wem er
#: kauft und was er verdient. Ueber die betroffene Person sagt beides nichts
#: aus; Art. 15 Abs. 4 nimmt die Rechte anderer ausdruecklich aus.
INTERN_IM_KUNDENEXPORT = (
    "purchase_price_per_1000", "purchase_price", "calculated_price",
    # RPT-Angaben: fruehere Bestellungen beim Lieferanten samt Einkaufspreis
    # (CLAUDE.md 5.5g). Bis 2026-11-26 stand ein an der Einkaufsanfrage
    # geaenderter Preis in `rpt_purchase_prices` (schon hier ausgenommen),
    # seitdem in `rpt_infos` - deshalb gehen auch die nicht mehr mit.
    "rpt_purchase_prices", "rpt_infos", "supplier_id", "supplier_name",
    "supplier_delivery_time_min", "supplier_delivery_time_max",
    "internal_notes",
)

#: Angaben ueber **eigene Mitarbeiter**, die in Kunden- und Lieferantenbelegen
#: stehen (AUDIT.md #116): `user_email` in Alt-Eintraegen der Aenderungshistorie,
#: `sales_representative` als Freitext „zustaendiger Vertrieb" am Kunden. Die
#: Auskunft geht an den Kunden bzw. Lieferanten hinaus - das sind Daten anderer
#: Personen (Art. 15 Abs. 4). Sie verschwinden auf jeder Tiefe und aus jeder
#: Fundstelle der beiden Tabellen (siehe `_ohne_mitarbeiter` unten).
#: `created_by_name` steht nur noch in Alt-Eintraegen der Schmueckungen
#: (`decorated_articles`, AUDIT.md #117) - der Klarname des Anlegenden.
#: `reply_to`/`sender_address` am Versandprotokoll (seit 2026-11-26, CLAUDE.md
#: 5.9a): Antwort- und ggf. Absenderadresse des versendenden Mitarbeiters.
MITARBEITERANGABEN = ("user_email", "sales_representative", "sales_representative_name",
                      "created_by_name", "reply_to", "sender_address")

#: Was an einer Provision nicht in die **Kunden**auskunft gehoert (AUDIT.md
#: #115): Satz und Betrag sind eine Angabe ueber den Handelsvertreter und
#: zugleich eine Kalkulationsgroesse - dieselbe Ueberlegung wie beim
#: Einkaufspreis. Uebrig bleibt, dass zu der Rechnung eine Provision berechnet
#: wurde; die Rechnung selbst steht ohnehin in der Auskunft.
INTERN_PROVISION_IM_KUNDENEXPORT = (
    "commission_rate", "commission_amount", "partner_id", "partner_name",
)

#: Was die Auskunft von einem **Muster** nennt (Entscheidung des Nutzers,
#: 2026-12-09): die Ware und ihren Bestand. Nicht den Lagerplatz, nicht die
#: interne Notiz - und vor allem keine Namen und Kennungen: ein Muster waechst
#: ueber die Ware mehrerer Kunden zusammen, ``customer_name`` ist der der
#: **ersten** Buchung und damit oft der eines anderen. Eine Positivliste,
#: damit ein neues Feld am Muster nicht von selbst in die Auskunft geraet.
MUSTER_IN_DER_AUSKUNFT = (
    "id", "article_name", "variant_number", "width", "length", "bottom_width",
    "bottom_fold", "header_size", "side_pocket", "folds", "flap", "material",
    "material_thickness", "material_look", "compound_materials", "print_sides",
    "color_count", "print_motif", "template_values", "quantity", "created_at",
    "updated_at",
)

#: Ebenso von einer Muster-Bewegung: Art, Menge, Bestand danach, Datum und
#: die Bestellnummer. Ohne Notiz (interner Freitext), ohne Namen.
MUSTERBEWEGUNG_IN_DER_AUSKUNFT = (
    "id", "sample_id", "movement_type", "quantity", "quantity_after",
    "source_order_number", "created_at",
)

KUNDE: tuple = (
    Fundstelle("customers", ("id",), "Stammsatz"),
    Fundstelle("customer_history", ("customer_id",), "Kontakthistorie",
               sortierung="timestamp"),
    Fundstelle("customer_files", ("customer_id",), "Hinterlegte Dateien",
               ohne=("file_data",)),

    # Seit 2026-11-25 hat auch die Anfrage interne Notizen (CLAUDE.md 5.1d);
    # die gehoeren dem Betreiber wie bei jedem anderen Beleg.
    Fundstelle("sales_inquiries", ("customer_id",), "Verkaufsanfragen",
               intern=("internal_notes",)),
    Fundstelle("order_confirmations", ("customer_id",), "Auftragsbestaetigungen",
               intern=INTERN_IM_KUNDENEXPORT),
    Fundstelle("purchase_inquiries", ("customer_id",), "Einkaufsanfragen zum Auftrag",
               intern=INTERN_IM_KUNDENEXPORT),
    Fundstelle("purchase_orders", ("customer_id",), "Bestellungen zum Auftrag",
               intern=INTERN_IM_KUNDENEXPORT),
    # Auch das Angebot traegt je Position den EK und den Lieferanten
    # (`build_quote_item` spiegelt beides auf die Position, CLAUDE.md 5.1b).
    Fundstelle("sales_quotes", ("customer_id",), "Angebote",
               intern=INTERN_IM_KUNDENEXPORT),

    # Der Laufzettel kennt keine `customer_id`, nur die Kundennummer.
    Fundstelle("running_sheets", ("customer_number",), "Laufzettel"),
    # Kundenspezifische Zusatztexte je Artikel (AUDIT.md #117). Ohne
    # Belegfunktion - sie gehen beim Loeschen ganz (`loeschen.GANZ_WEG`); die
    # Belege tragen ihre Schmueckung selbst (`item.decorations`).
    Fundstelle("decorated_articles", ("customer_id",), "Kundenspezifische Schmueckungen"),
    # Die zuletzt verwendete Kunden-Artikelnummer je Artikel (seit 2026-11-11,
    # `helpers/kundenartikel`). Ohne Belegfunktion - geht beim Loeschen ganz.
    Fundstelle("customer_article_numbers", ("customer_id",),
               "Gemerkte Kunden-Artikelnummern", sortierung="updated_at"),
    # Altbestand: der Produktionsplan wird heute aus den Bestellungen
    # berechnet, die alte Sammlung aber noch gelesen - mit Kundenname und
    # -nummer je Eintrag (AUDIT.md #117).
    Fundstelle("production_plan", ("customer_id", "customer_number"),
               "Produktionsplan (Altbestand)", sortierung="delivery_week"),

    # Ein Lagerlos traegt bis zu drei Kundenbezuege: den aktuellen, die
    # Herkunft (CLAUDE.md 5.5a) und den fuer eine geplante Auslagerung.
    Fundstelle("packing_items",
               ("customer_id", "origin_customer_id", "planned_customer_id"),
               "Kommissionierung und Lagerbestand"),
    Fundstelle("registered_freight", ("customer_id",), "Angemeldete Fracht"),
    Fundstelle("delivery_notes", ("customer_id",), "Lieferscheine"),

    # Das Musterlager (seit 2026-12-09; bis dahin fehlte es hier, obwohl am
    # Muster Name und Kennung des Kunden stehen). **Nur ein Verweis**: ein
    # Muster haelt den Kunden nicht fest; beim Loeschen leert
    # `sample_service.herkunft_entfernen` Name und Kennung, das Muster bleibt.
    Fundstelle("sample_articles", ("customer_id", "customer_ids"),
               "Muster aus Ware dieses Kunden",
               nur=MUSTER_IN_DER_AUSKUNFT, verweis=True),
    # `customer_id`: ein Muster ging an ihn. `origin_customer_id`: aus seiner
    # Ware wurde zugebucht.
    Fundstelle("sample_movements", ("customer_id", "origin_customer_id"),
               "Muster: Zubuchungen aus seiner Ware und Entnahmen an ihn",
               nur=MUSTERBEWEGUNG_IN_DER_AUSKUNFT, verweis=True),
    # `packing_lists` wird nur noch gelesen (Belegzeitachse des Kunden,
    # `customers.py::get_customer_documents`); geschrieben hat sie zuletzt eine
    # aeltere Fassung. Sie steht hier, weil eine Auskunft nicht davon abhaengen
    # darf, ob eine Sammlung noch befuellt wird - Altbestand ist auch Bestand.
    Fundstelle("packing_lists", ("customer_id",), "Picklisten (Altbestand)"),

    Fundstelle("invoices", ("customer_id",), "Rechnungen"),
    Fundstelle("credit_notes", ("customer_id",), "Gutschriften"),
    Fundstelle("dunning_processes", ("customer_id",), "Mahnungen"),
    Fundstelle("dunning_runs", ("customer_id",), "Mahnlaeufe (Mahnbriefe)"),
    Fundstelle("commissions", ("customer_id",), "Provisionen zu diesem Kunden",
               intern=INTERN_PROVISION_IM_KUNDENEXPORT),

    # Wer wann welchen Beleg an welche Adresse geschickt hat (AUDIT.md #7).
    # Eine Angabe ueber den Empfaenger - und die einzige Stelle, an der noch
    # steht, dass ueberhaupt Post an ihn ging.
    Fundstelle("sent_emails", ("customer_id",), "Versendete E-Mails",
               sortierung="sent_at"),
)


# ---------------------------------------------------------------------------
# Lieferant
# ---------------------------------------------------------------------------

#: Was in einer **Lieferanten**auskunft nichts zu suchen hat: der Endkunde
#: (eine andere Person - dieselbe Ueberlegung wie umgekehrt) und die
#: Verkaufspreise, aus denen sich die Marge des Betreibers ergibt.
#: ``rpt_infos`` (RPT-Angaben der Position, CLAUDE.md 5.5g) nennen fruehere
#: Bestellungen auch bei **anderen** Lieferanten - samt deren Namen.
INTERN_IM_LIEFERANTENEXPORT = (
    "customer_id", "customer_name", "customer_number",
    "sales_price_per_1000", "price_per_1000", "internal_notes",
    "rpt_infos",
)

LIEFERANT: tuple = (
    Fundstelle("suppliers", ("id",), "Stammsatz"),
    Fundstelle("purchase_inquiries", ("supplier_id",), "Einkaufsanfragen",
               intern=INTERN_IM_LIEFERANTENEXPORT),
    Fundstelle("purchase_orders", ("supplier_id",), "Bestellungen",
               intern=INTERN_IM_LIEFERANTENEXPORT),
    Fundstelle("incoming_invoices", ("supplier_id",), "Eingangsrechnungen",
               ohne=("file_data",)),
    Fundstelle("invoices", ("supplier_id",), "Eingangsrechnungen (Buchhaltung)"),
    Fundstelle("articles", ("supplier_id",), "Produkte mit diesem Lieferanten"),
    # Das Musterlager, spiegelbildlich zum Kunden - ohne den Kunden, ohne
    # Lagerplatz und Notiz. Nur ein Verweis (siehe `KUNDE`).
    Fundstelle("sample_articles", ("supplier_id", "supplier_ids"),
               "Muster aus Ware dieses Lieferanten",
               nur=MUSTER_IN_DER_AUSKUNFT, verweis=True),
    Fundstelle("sample_movements", ("supplier_id",),
               "Muster: Zubuchungen aus seinen Lieferungen",
               nur=MUSTERBEWEGUNG_IN_DER_AUSKUNFT, verweis=True),
    Fundstelle("sent_emails", ("supplier_id",), "Versendete E-Mails",
               sortierung="sent_at"),
)


def _ohne_mitarbeiter(tabelle: tuple) -> tuple:
    """Jede Fundstelle zusaetzlich ohne :data:`MITARBEITERANGABEN`."""
    return tuple(replace(f, intern=f.intern + MITARBEITERANGABEN) for f in tabelle)


KUNDE = _ohne_mitarbeiter(KUNDE)
LIEFERANT = _ohne_mitarbeiter(LIEFERANT)


# ---------------------------------------------------------------------------
# Handelsvertreter
# ---------------------------------------------------------------------------

PARTNER: tuple = (
    Fundstelle("commission_partners", ("id",), "Stammsatz"),
    Fundstelle("commissions", ("partner_id",), "Abgerechnete Provisionen"),
    # Welche Kunden er betreut (`customers.sales_representative`, seit
    # 2026-09-25 die Partner-ID). Das ist eine Angabe ueber ihn; vom Kunden
    # geht nur Nummer und Firma mit - Name und Anschrift eines Privatkunden
    # sind Daten eines Dritten (Art. 15 Abs. 4). Ein Verweis, kein Beleg: der
    # Partner wird davon nicht gesperrt, `DELETE /commission-partners` leert
    # das Feld beim Kunden selbst.
    Fundstelle("customers", ("sales_representative",), "Betreute Kunden",
               nur=("customer_number", "company"), sortierung="customer_number",
               verweis=True),
)


# ---------------------------------------------------------------------------
# Mitarbeiter
# ---------------------------------------------------------------------------
#
# Hier ist die Suche zweigleisig: manche Stellen legen die **ID** ab, andere
# die **E-Mail-Adresse** (`purchase.py` bei `created_by`/`updated_by`, die
# Eingangsrechnung bei `uploaded_by`, das Musterlager bei
# `requested_by_email`). Genau das ist Befund #35 - solange es so ist, muss die
# Auskunft beides suchen, sonst faende sie die Haelfte nicht.

#: Fuer die Mitarbeiterauskunft wird der Beleg **nicht** ausgegeben, nur sein
#: Kopf. Die Angabe ueber die Person ist „diese Person hat Beleg X am Tag Y
#: angelegt" - nicht der Inhalt des Belegs. Wer den ganzen Beleg mitgaebe,
#: haendigte mit der Selbstauskunft eines Mitarbeiters die halbe
#: Geschaeftsdatenbank aus, samt Kundennamen und Preisen.
NUR_BELEGKOPF = (
    "id", "created_at", "updated_at", "status",
    "created_by", "updated_by", "approved_by", "approved_at",
    "uploaded_by", "picked_by", "created_by_email",
    # Verkaeufer an Angebot und AB (seit 2026-11-26, CLAUDE.md 5.11).
    "seller_id",
    # die fachliche Nummer, je nach Beleg anders benannt
    "inquiry_number", "quote_number", "confirmation_number", "order_number",
    "invoice_number", "credit_note_number", "dunning_number",
    "delivery_note_number", "project_number", "filename", "name",
)

MITARBEITER: tuple = (
    Fundstelle("users", ("id",), "Zugang",
               ohne=("password_hash", "password", "smtp.password_enc")),

    Fundstelle("sales_inquiries", ("created_by",), "Von dieser Person angelegt: Verkaufsanfragen",
               nur=NUR_BELEGKOPF),
    # `seller_id`: Verkaeufer, seit 2026-11-26 (CLAUDE.md 5.11).
    Fundstelle("sales_quotes", ("created_by", "approved_by", "seller_id"),
               "Von dieser Person angelegt, freigegeben oder verkauft: Angebote",
               nur=NUR_BELEGKOPF),
    # `audit_log.user_id` schreibt der Code seit AUDIT.md #35, `user_email`
    # steht nur noch in Altbelegen (#90). Beide gehoeren gesucht.
    # `items.stock_picks.picked_by`: wer ausgelagert hat, seit AUDIT.md #141
    # als ID (vorher der Klarname, den niemand fand).
    Fundstelle("order_confirmations", ("created_by", "audit_log.user_email",
                                       "audit_log.user_id", "items.stock_picks.picked_by",
                                       "seller_id"),
               "Von dieser Person angelegt, geaendert oder verkauft: Auftragsbestaetigungen",
               nur=NUR_BELEGKOPF),
    Fundstelle("purchase_inquiries", ("created_by",), "Von dieser Person angelegt: Einkaufsanfragen",
               nur=NUR_BELEGKOPF),
    Fundstelle("purchase_orders", ("created_by", "updated_by", "audit_log.user_email",
                                   "audit_log.user_id"),
               "Von dieser Person angelegt oder geaendert: Bestellungen",
               nur=NUR_BELEGKOPF),

    Fundstelle("packing_items", ("created_by", "picked_by", "stock_movements.user"),
               "Von dieser Person bearbeitet: Kommissionierung",
               nur=NUR_BELEGKOPF),
    Fundstelle("delivery_notes", ("created_by",), "Von dieser Person angelegt: Lieferscheine",
               nur=NUR_BELEGKOPF),
    Fundstelle("registered_freight", ("created_by", "outgoing_status_history.changed_by"),
               "Von dieser Person angelegt oder im Warenausgang bewegt: Fracht",
               nur=NUR_BELEGKOPF),

    Fundstelle("invoices", ("created_by",), "Von dieser Person angelegt: Rechnungen",
               nur=NUR_BELEGKOPF),
    Fundstelle("incoming_invoices", ("uploaded_by",),
               "Von dieser Person hochgeladen: Eingangsrechnungen",
               nur=NUR_BELEGKOPF),
    Fundstelle("credit_notes", ("created_by",), "Von dieser Person angelegt: Gutschriften",
               nur=NUR_BELEGKOPF),
    Fundstelle("dunning_processes", ("created_by",), "Von dieser Person angelegt: Mahnungen",
               nur=NUR_BELEGKOPF),
    Fundstelle("dunning_runs", ("created_by",), "Von dieser Person angelegt: Mahnlaeufe",
               nur=NUR_BELEGKOPF),

    Fundstelle("customer_files", ("uploaded_by",),
               "Von dieser Person hochgeladen: Dateien", nur=NUR_BELEGKOPF),
    # Auch hier nur der Kopf: was in der Kontakthistorie steht, ist eine
    # Angabe ueber den **Kunden**, nicht ueber den Mitarbeiter, der sie
    # erfasst hat.
    Fundstelle("customer_history", ("created_by",),
               "Von dieser Person erfasst: Kontakthistorie",
               nur=NUR_BELEGKOPF, sortierung="timestamp"),
    Fundstelle("sample_articles", ("created_by",), "Von dieser Person gebucht: Muster",
               nur=NUR_BELEGKOPF),
    Fundstelle("sample_movements", ("created_by", "created_by_email"),
               "Von dieser Person gebucht: Musterbewegungen",
               nur=NUR_BELEGKOPF),
    Fundstelle("product_templates", ("created_by",), "Von dieser Person angelegt: Produkt-Templates",
               nur=NUR_BELEGKOPF),
    Fundstelle("decorated_articles", ("created_by",), "Von dieser Person angelegt: Schmueckungen",
               nur=NUR_BELEGKOPF),
    Fundstelle("customer_article_numbers", ("updated_by",),
               "Von dieser Person zuletzt gespeichert: Kunden-Artikelnummern",
               nur=NUR_BELEGKOPF, sortierung="updated_at"),

    # Derselbe Gedanke wie bei NUR_BELEGKOPF, eine Stufe schaerfer: die Angabe
    # ueber den Mitarbeiter ist „hat Beleg X am Tag Y verschickt". **Wer** ihn
    # bekommen hat, ist die Angabe ueber eine andere Person und gehoert in
    # deren Auskunft, nicht in diese - `recipient` bleibt deshalb draussen.
    # Seit 2026-11-26 steht seine Adresse auch als Antwortadresse (und bei
    # Weg B als Absender) im Protokoll (CLAUDE.md 5.9a) - gesucht und beim
    # Loeschen durch die Kennung ersetzt wie `sent_by`.
    Fundstelle("sent_emails", ("sent_by", "reply_to", "sender_address"),
               "Von dieser Person versendet: E-Mails",
               nur=("id", "sent_at", "sent_by", "document_type", "document_number",
                    "reply_to", "sender_address"),
               sortierung="sent_at"),
)


# ---------------------------------------------------------------------------
# Sammeln
# ---------------------------------------------------------------------------

def ohne_blobs(wert: Any, verbotene: tuple = IMMER_OHNE) -> Any:
    """Entfernt die Felder aus :data:`IMMER_OHNE` auf jeder Tiefe.

    Ein tatsaechlich vorhandener Inhalt wird nicht stillschweigend geloescht,
    sondern durch einen Hinweis ersetzt - wer die Auskunft liest, soll sehen,
    dass dort etwas stand und wo es zu bekommen ist.
    """
    if isinstance(wert, dict):
        sauber = {}
        for schluessel, inhalt in wert.items():
            if schluessel in verbotene:
                if inhalt not in (None, ""):
                    sauber[schluessel] = (
                        "<Inhalt nicht Teil der Auskunft, "
                        "siehe hinweise.nicht_erfasst>")
                continue
            sauber[schluessel] = ohne_blobs(inhalt, verbotene)
        return sauber
    if isinstance(wert, list):
        return [ohne_blobs(v, verbotene) for v in wert]
    return wert


def _projektion(fundstelle: Fundstelle) -> dict:
    if fundstelle.nur:
        p = {"_id": 0}
        p.update({f: 1 for f in fundstelle.nur})
        return p
    p = {"_id": 0}
    p.update({f: 0 for f in fundstelle.ohne})
    return p


def _filter(fundstelle: Fundstelle, werte: list) -> dict:
    """``{feld: {"$in": werte}}`` je Feld, mehrere Felder als ``$or``.

    ``$in`` statt Gleichheit, weil eine Person mehrere Merkmale haben kann -
    ein Mitarbeiter seine ID **und** seine E-Mail-Adresse (siehe oben).
    """
    bedingungen = [{f: {"$in": werte}} for f in fundstelle.felder]
    return bedingungen[0] if len(bedingungen) == 1 else {"$or": bedingungen}


async def sammle(db, fundstellen: tuple, werte: list) -> tuple:
    """Alle Treffer zu einer Person: ``(daten, unvollstaendig)``.

    ``werte`` sind die Merkmale, unter denen die Person abgelegt sein kann -
    bei einem Kunden seine ID und seine Kundennummer, bei einem Mitarbeiter
    seine ID und seine E-Mail-Adresse.

    ``unvollstaendig`` nennt die Fundstellen, die auf ``MAX_TREFFER`` gelaufen
    sind. Eine gekappte Auskunft, die sich fuer vollstaendig ausgibt, waere
    schlimmer als gar keine.
    """
    werte = [w for w in werte if w]
    if not werte:
        return {}, []

    daten: dict = {}
    unvollstaendig: list = []
    for fundstelle in fundstellen:
        treffer = await (
            db[fundstelle.sammlung]
            .find(_filter(fundstelle, werte), _projektion(fundstelle))
            .sort(fundstelle.sortierung, 1)
            .limit(MAX_TREFFER)
            .to_list(MAX_TREFFER)
        )
        if not treffer:
            continue
        eintrag = daten.setdefault(fundstelle.sammlung, {
            "bezeichnung": fundstelle.bezeichnung,
            "gefunden_ueber": [],
            "anzahl": 0,
            "eintraege": [],
        })
        # Dieselbe Sammlung kann in mehreren Fundstellen stehen (ein Beleg ist
        # „angelegt von" *und* „geaendert von"). Die Treffer werden vereinigt,
        # nicht doppelt gezaehlt.
        vorhandene = {e.get("id") for e in eintrag["eintraege"] if e.get("id")}
        for t in treffer:
            if t.get("id") and t["id"] in vorhandene:
                continue
            vorhandene.add(t.get("id"))
            eintrag["eintraege"].append(
                ohne_blobs(t, IMMER_OHNE + fundstelle.intern))
        eintrag["gefunden_ueber"] = sorted(
            set(eintrag["gefunden_ueber"]) | set(fundstelle.felder))
        eintrag["anzahl"] = len(eintrag["eintraege"])
        if len(treffer) >= MAX_TREFFER:
            unvollstaendig.append(f"{fundstelle.sammlung} ({fundstelle.bezeichnung})")

    return daten, unvollstaendig


# ---------------------------------------------------------------------------
# Die Angaben, die zur Auskunft gehoeren
# ---------------------------------------------------------------------------
#
# Art. 15 verlangt mehr als die Daten selbst: Zwecke, Kategorien, Empfaenger,
# Speicherdauer und die Rechte der Person. Was davon aus der Anwendung
# ablesbar ist, steht hier - und ist als solches gekennzeichnet. Die
# rechtliche Bewertung bleibt beim Betreiber; eine Anwendung kann sie nicht
# treffen, und so zu tun waere schlimmer als die Luecke zu benennen.

#: Auch die Datenschutzerklaerung liest diese Liste (``routes/oeffentlich.py``,
#: AUDIT.md #121) - die Texte sind deshalb fuer Aussenstehende geschrieben,
#: mit echten Umlauten.
EMPFAENGER = [
    {
        "dienst": "Resend",
        "sitz": "USA",
        "zweck": "Versand der Belege per E-Mail (Angebot, Auftragsbestätigung, "
                 "Bestellung, Rechnung, Mahnung)",
        "uebermittelt": "Empfängeradresse, Betreff, Belegtext und die angehängten PDF-Dateien",
        "aktiv_wenn": "RESEND_API_KEY gesetzt",
    },
    {
        "dienst": "Make.com",
        "sitz": "EU (Tschechien)",
        "zweck": "Transport- und Preiskalkulation",
        "uebermittelt": "Lieferanschrift, Mengen und Produktangaben der Anfrage",
        "aktiv_wenn": "MAKE_TRANSPORT_WEBHOOK_URL bzw. MAKE_PRICECALC_WEBHOOK_URL gesetzt",
    },
    {
        "dienst": "Steuerberatung (DATEV)",
        "sitz": "Deutschland",
        "zweck": "Übergabe des Buchungsstapels",
        "uebermittelt": "Name, Rechnungsanschrift, Debitorenkonto und die Rechnungsbeträge",
        "aktiv_wenn": "bei jedem DATEV-Export",
    },
]

#: Woran die Anwendung erkennt, ob ein Empfaenger eingerichtet ist: die
#: Umgebungsvariablen aus ``aktiv_wenn``, maschinenlesbar. Ein Dienst ohne
#: Variable gilt immer. Die Datenschutzerklaerung nennt nur eingerichtete
#: Dienste; ``test_oeffentliche_angaben.py`` haelt beide Listen aneinander.
EMPFAENGER_SCHALTER = {
    "Resend": ("RESEND_API_KEY",),
    "Make.com": ("MAKE_TRANSPORT_WEBHOOK_URL", "MAKE_PRICECALC_WEBHOOK_URL"),
    "Steuerberatung (DATEV)": (),
}

SPEICHERDAUER = (
    "Belege (Angebot, Auftragsbestaetigung, Rechnung, Gutschrift, Lieferschein) "
    "werden aufbewahrt, solange die handels- und steuerrechtliche "
    "Aufbewahrungspflicht laeuft - deshalb bleiben sie auch dann stehen, wenn "
    "der Stammsatz geloescht wird. Die konkrete Frist und ihre Rechtsgrundlage "
    "gehoeren in die Datenschutzerklaerung des Betreibers; diese Anwendung "
    "loescht Belege von sich aus nicht."
)

NICHT_ERFASST = [
    "Freitexte, in denen ein Name genannt sein kann (Notizen, Bemerkungen, "
    "Belegtexte) - danach laesst sich nicht zuverlaessig suchen.",
    "Der Inhalt hinterlegter Dateien. Die Auskunft nennt jede Datei mit Name, "
    "Groesse und Datum; die Datei selbst gibt es ueber ihren Download.",
    "Versandprotokolle des E-Mail-Dienstleisters - die liegen bei ihm, nicht "
    "in dieser Anwendung.",
    "In einer Kundenauskunft: Einkaufspreise und Lieferantennamen an den "
    "Belegen. Sie sagen nichts ueber die betroffene Person aus und gehoeren "
    "zum Geschaeftsgeheimnis (Art. 15 Abs. 4 DSGVO).",
]


def _jsonfaehig(wert: Any) -> Any:
    """``datetime``/``date`` nach ISO, alles andere unveraendert.

    Mongo liefert je nach Erzeuger ein BSON-Date oder eine ISO-Zeichenkette
    (CLAUDE.md 5.5a). ``json.dumps`` kann mit dem ersten nichts anfangen.
    """
    if isinstance(wert, (datetime, date)):
        return wert.isoformat()
    if isinstance(wert, dict):
        return {k: _jsonfaehig(v) for k, v in wert.items()}
    if isinstance(wert, list):
        return [_jsonfaehig(v) for v in wert]
    return wert


def auskunft(*, betroffener: dict, art: str, daten: dict,
             unvollstaendig: list, gesucht_nach: list) -> dict:
    """Die fertige Auskunft - Daten plus die Angaben nach Art. 15."""
    return _jsonfaehig({
        "auskunft_nach": "Art. 15 DSGVO",
        "erstellt_am": datetime.now().astimezone().isoformat(),
        "betroffene_person": {"art": art, **betroffener},
        "gesucht_nach": gesucht_nach,
        "daten": daten,
        "hinweise": {
            "empfaenger": EMPFAENGER,
            "speicherdauer": SPEICHERDAUER,
            "nicht_erfasst": NICHT_ERFASST,
            "unvollstaendig": unvollstaendig or None,
            "herkunft": (
                "Maschinell erzeugt aus dieser Anwendung. Die Angaben zu "
                "Empfaengern und Speicherdauer beschreiben, was die Anwendung "
                "tut; die rechtliche Einordnung nimmt der Betreiber vor."
            ),
        },
    })


def als_download(inhalt: dict, dateiname: str):
    """Die Auskunft als JSON-Datei zum Herunterladen.

    ``attachment``, nicht ``inline``: das ist ein echter Dateidownload wie der
    DATEV-Stapel, keine Beleganzeige (CLAUDE.md 7). Der Dateiname wird auf
    ASCII reduziert, damit der Header keine Umlaute traegt - dieselbe
    Konvention wie in ``responses.inline_pdf``.
    """
    import json

    from fastapi import Response

    ascii_name = dateiname.encode("ascii", "replace").decode("ascii")
    return Response(
        content=json.dumps(inhalt, ensure_ascii=False, indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{ascii_name}"'},
    )


def dateiname(art: str, kennung: str) -> str:
    """``Auskunft_kunde_K-2026-00042_20260909.json`` - ohne Sonderzeichen.

    Die Kennung ist die fachliche Nummer bzw. die E-Mail-Adresse. Beides kann
    Zeichen enthalten, die in einem Dateinamen nichts zu suchen haben.
    """
    sauber = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(kennung))[:60]
    return f"Auskunft_{art}_{sauber}_{datetime.now():%Y%m%d}.json"
