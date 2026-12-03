"""
Die Vorgaenge der Demo: rund 30 Geschaeftsvorfaelle ueber die letzten
knapp drei Monate, so verteilt, dass jede Seite etwas zeigt und jede
Belegart in ihren wesentlichen Status vorkommt.

Aufbau
======

Ein Vorgang ist eine Funktion ``vorgang(m, alle) -> dict``. Sie meldet ihre
Schritte nur beim Zeitplan an (`Motor.schritt`); `seed_demo` fuehrt die
Schritte **aller** Vorgaenge nach Datum sortiert aus, so steigen
Belegnummern und Daten gemeinsam. Das Ergebnis-``dict`` fuellt sich erst
beim Ausfuehren; ``alle`` (``{Name: Ergebnis}``) erlaubt einem spaeteren
Schritt, auf einen anderen Vorgang zu greifen (RPT-Angabe, Mahnlauf,
Sammelbestellung).

Jeder Schritt ist ein Endpunktaufruf in der Rolle, die ihn im Betrieb
ausfuehrt (`bausteine`), danach rueckdatiert. Direkt geschrieben wird nur,
wo der Betrieb ein aeusseres Ereignis braucht - jeweils am Baustein bzw.
Vorgang begruendet:

* Rueckdatierung und Versand ohne Mail (`motor`);
* ``days_overdue`` eines zurueckliegenden Mahnlaufs (`buchhaltung.mahnlaeufe`);
* die Auszahlung einer Provision (`buchhaltung.provisionen`) - dafuer gibt
  es im Programm keinen Weg, die Ueberweisung ist ein Ereignis ausserhalb.

Die Vorgaenge stehen nach Bereichen in eigenen Modulen:

* `verkauf` - Anfragen, Einkaufsanfrage (Hauptweg), Angebote in allen
  Status, Sammelangebot, Kopie, Transportkalkulation;
* `auftraege` - die Vorgaenge mit Bestellung bis Rechnung (Wareneingang,
  Nachproduktion, Ueberlieferung, Kommissionierung, Fracht, Warenausgang,
  Teil- und Sammelbestellung, Schnellanlage, Vorkasse, Storno);
* `lager` - Lagerware, Verkauf aus dem Lager, geplante Auslagerung;
* `buchhaltung` - Zahlungen, Gutschriften, Mahnlaeufe, Provisionen,
  Eingangsrechnungen, Ordner, Kundenhistorie.

Die Liste der Vorgaenge mit Kunde und Endstand steht in `UEBERSICHT`.
"""
from __future__ import annotations

from . import auftraege, buchhaltung, lager, verkauf
from .motor import Motor

MODULE = (auftraege, verkauf, lager, buchhaltung)

#: Kurzbeschreibung je Vorgang (Kunde, Inhalt, Endstand) - fuer Bericht und
#: Probelauf.
UEBERSICHT: dict[str, str] = {}
for _modul in MODULE:
    UEBERSICHT.update(_modul.UEBERSICHT)


def anlegen(m: Motor) -> dict:
    """Alle Vorgaenge der Demo beim Zeitplan anmelden. Liefert je Vorgang
    sein Ergebnis-``dict`` (gefuellt nach `Motor.zeitplan_ausfuehren`)."""
    alle: dict = {}
    for modul in MODULE:
        modul.anlegen(m, alle)
    return alle
