import {
  AlertTriangle, ArrowDownToLine, CalendarClock, ClipboardCheck, ClipboardList,
  FileCheck, FilePen, FileText, Hourglass, Inbox, Layers, ListChecks, ListTodo,
  PackageCheck, PackageOpen, PhoneCall, Receipt, Scale, ShoppingCart, Truck,
  Upload, Wallet, AlertCircle,
} from 'lucide-react';

/**
 * Wohin eine Zeile „Zu erledigen" führt, und mit welchem Symbol.
 *
 * Schlüssel und Texte kommen vom Server (`GET /dashboard/bereich/<name>`);
 * hier steht nur, welche Liste dazu passt. Ein Filter hängt nur dann an der
 * Adresse, wenn die Zielseite ihn heute schon liest (Logistik: `tab`,
 * `critical`). Lager und Buchhaltung lesen ihren Reiter nicht aus der URL,
 * dort führt die Zeile auf die Seite selbst.
 *
 * Ein unbekannter Schlüssel hat kein Ziel – die Zeile steht dann ohne Link da.
 */
export const ZIELE = {
  // Verkauf
  offene_anfragen: { pfad: '/sales/inquiries', icon: Inbox },
  angebote_entwurf: { pfad: '/sales/quotes', icon: FilePen },
  angebote_nachfassen: { pfad: '/sales/quotes', icon: PhoneCall },
  freigegeben_ohne_ab: { pfad: '/sales/quotes', icon: FileCheck },
  lagerware_nicht_ausgelagert: { pfad: '/sales/order-confirmations', icon: PackageOpen },

  // Einkauf
  anfragen_warten_auf_preis: { pfad: '/purchase/inquiries', icon: Hourglass },
  // Bestellt wird aus dem freigegebenen Angebot („Weiterreichen → Bestellung").
  freigegeben_nicht_bestellt: { pfad: '/sales/quotes', icon: ShoppingCart },
  bestellentwuerfe: { pfad: '/purchase/orders', icon: ClipboardList },
  lieferungen_ueberfaellig: { pfad: '/purchase/production-plan', icon: CalendarClock },
  lagerware_unter_mindestbestand: { pfad: '/logistik?tab=lagerbestand&critical=1', icon: AlertTriangle },

  // Buchhaltung
  versendet_nicht_berechnet: { pfad: '/accounting', icon: Receipt },
  rechnungsentwuerfe: { pfad: '/accounting', icon: FileText },
  ueberfaellige_rechnungen: { pfad: '/accounting', icon: AlertCircle },
  eingangsrechnungen_faellig: { pfad: '/accounting', icon: Wallet },
  nicht_an_datev: { pfad: '/accounting', icon: Upload },

  // Lager & Logistik
  wareneingaenge_diese_woche: { pfad: '/stock', icon: ArrowDownToLine },
  erfasst_nicht_an_logistik: { pfad: '/stock', icon: ClipboardCheck },
  in_kommissionierung: { pfad: '/stock', icon: PackageCheck },
  bereit_zur_abholung: { pfad: '/stock', icon: Truck },
  offene_musterauftraege: { pfad: '/stock', icon: Layers },
  toleranzabweichungen: { pfad: '/stock', icon: Scale },
  offene_pickliste: { pfad: '/logistik?tab=packliste', icon: ListChecks },
};

/** Ziel einer Zeile, oder `null` für einen unbekannten Schlüssel. */
export const zielFuer = (schluessel) => ZIELE[schluessel]?.pfad || null;

/** Symbol einer Zeile; ein unbekannter Schlüssel bekommt ein neutrales. */
export const iconFuer = (schluessel) => ZIELE[schluessel]?.icon || ListTodo;
