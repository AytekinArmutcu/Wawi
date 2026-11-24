"""Kundenauswahl und Kundennamen an Belegen (seit 2026-11-24, CLAUDE.md §5.10).

Zwei Dinge, die vorher im Browser aus der vollen Kundenliste entstanden:

* **Die Auswahl** in Anfrage, Angebot, Rechnung … braucht von jedem Kunden nur
  ein paar Felder, aber von **allen** Kunden. ``auswahl_zeile`` macht aus dem
  Kundensatz genau diese Zeile, ``sortierschluessel`` ordnet sie.
* **Der Name zu einem Beleg** (Buchhaltung, Provisionen) kommt vom Server:
  ``mit_kundennamen`` legt ihn beim Lesen daneben, wie ``nutzer.mit_namen``.
  Vorher suchte das Frontend ihn in der Kundenliste und las dabei
  ``company_name`` - das Feld hat nur die eigene Firma (§5.6b).
"""
import unicodedata

from utils.format import kunden_anzeige

#: Felder der Kundenauswahl, als Projektion fuer `find`. Die Adressen werden
#: nur gelesen, um `has_email` zu bilden - sie gehen nicht mit hinaus.
AUSWAHL_PROJEKTION = {
    "_id": 0, "id": 1, "customer_number": 1, "company": 1,
    "first_name": 1, "last_name": 1,
    "billing_address.city": 1, "billing_address.postal_code": 1,
    "customer_type": 1, "is_active": 1, "is_internal_warehouse": 1,
    "is_vat_free": 1, "language": 1,
    "email_order_confirmation": 1, "email_invoices": 1, "contacts.email": 1,
}

#: Die Stammfelder mit einer Adresse, dazu die Ansprechpartner.
ADRESS_FELDER = ("email_order_confirmation", "email_invoices")


def sortierschluessel(text) -> str:
    """Deutsch sortieren, ohne `locale` vorauszusetzen.

    Gross-/Kleinschreibung zaehlt nicht (`casefold`, dabei wird „ß“ zu „ss“),
    ein Umlaut oder Akzent steht bei seinem Grundbuchstaben: „Äpfel“ bei A,
    „Élan“ bei E. Das ist die Regel des Telefonbuchs (DIN 5007-1), nicht die
    der Duden-Variante 2 (ä = ae) - fuer eine Auswahlliste ist die erste die
    erwartete.
    """
    zerlegt = unicodedata.normalize("NFKD", str(text or "").casefold())
    return "".join(z for z in zerlegt if not unicodedata.combining(z)).strip()


def hat_adresse(kunde: dict) -> bool:
    """Ob der Kunde irgendeine Adresse fuer den Mailversand traegt."""
    if any((kunde.get(feld) or "").strip() for feld in ADRESS_FELDER
           if isinstance(kunde.get(feld), str)):
        return True
    return any(isinstance(k, dict) and isinstance(k.get("email"), str) and k["email"].strip()
               for k in kunde.get("contacts") or [])


def auswahl_zeile(kunde: dict) -> dict:
    """Ein Kunde, wie die Auswahlfelder ihn brauchen - ohne Adressen,
    Ansprechpartner und Notizen."""
    rechnung = kunde.get("billing_address") or {}
    if not isinstance(rechnung, dict):
        rechnung = {}
    return {
        "id": kunde.get("id"),
        "customer_number": kunde.get("customer_number"),
        "name": kunden_anzeige(kunde),
        "company": kunde.get("company"),
        "first_name": kunde.get("first_name"),
        "last_name": kunde.get("last_name"),
        "city": rechnung.get("city"),
        "postal_code": rechnung.get("postal_code"),
        "customer_type": kunde.get("customer_type") or "kunde",
        # Altbestand ohne Feld gilt als aktiv - wie `waehlbareKunden`.
        "is_active": kunde.get("is_active") is not False,
        "is_internal_warehouse": bool(kunde.get("is_internal_warehouse")),
        "is_vat_free": bool(kunde.get("is_vat_free")),
        "language": kunde.get("language"),
        "has_email": hat_adresse(kunde),
    }


def auswahl_sortiert(zeilen: list) -> list:
    """Nach Anzeigename; ein Kunde ohne Namen steht unten (§5.1a: leere Werte
    immer unten), bei gleichem Namen entscheidet die Kundennummer."""
    return sorted(zeilen, key=lambda z: (not z["name"], sortierschluessel(z["name"]),
                                         str(z.get("customer_number") or "")))


async def mit_kundennamen(db, dokumente):
    """Belege um ``customer_name`` aus dem Kundenstamm ergaenzen.

    * **Additiv und nie gespeichert** - wie ``nutzer.mit_namen``. Ein am Beleg
      gespeicherter ``customer_name`` bleibt: so stand er auf dem
      verschickten Beleg.
    * **Ein Zugriff** fuer alle Dokumente, nicht einer je Beleg.
    * Pseudonymisierte Kunden werden mit aufgeloest: ihr Firmenname bleibt am
      Stammsatz stehen (§5.12a), alte Belege behalten so ihren Namen.
    * Eine unbekannte ``customer_id`` laesst das Dokument, wie es ist - die
      Oberflaeche zeigt dann ihren Rueckfall („Unbekannt“).

    ``dokumente`` darf ein einzelnes Dokument oder eine Liste sein; der
    Rueckgabewert hat dieselbe Form.
    """
    einzeln = isinstance(dokumente, dict)
    liste = [dokumente] if einzeln else list(dokumente or [])
    offen = [d for d in liste
             if isinstance(d, dict) and d.get("customer_id") and not d.get("customer_name")]
    ids = sorted({d["customer_id"] for d in offen if isinstance(d["customer_id"], str)})
    if ids:
        namen = {}
        async for kunde in db.customers.find(
                {"id": {"$in": ids}},
                {"_id": 0, "id": 1, "company": 1, "first_name": 1, "last_name": 1}):
            namen[kunde["id"]] = kunden_anzeige(kunde)
        for dok in offen:
            name = namen.get(dok["customer_id"])
            if name:
                dok["customer_name"] = name
    return liste[0] if einzeln else liste
