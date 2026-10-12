/**
 * Wort und Farbe je Belegstatus - die einzige Stelle (seit 2026-10-12).
 *
 * Vorher legte jeder Bildschirm seine Farben selbst fest, an über einem
 * Dutzend Stellen. Derselbe Status sah je nach Seite anders aus: Blau hieß im
 * Verkauf „Versendet" und im Einkauf „Bestellt", die Einkaufsanfragen-Liste
 * färbte jeden Status rot, den sie nicht kannte (auch „Angeboten"), und der
 * Kunden-Belegverlauf zeigte den internen Schlüssel („ordered").
 *
 * **Die Farbe sagt, wie weit der Vorgang ist - nicht, welche Belegart.**
 * Gleicher Status, gleiche Farbe, auf jeder Seite:
 *
 *   entwurf           grau          noch nicht raus
 *   offen             gelb          wartet bei uns
 *   unterwegs         blau          liegt beim Kunden oder Lieferanten
 *   zugesagt          hellgrün      freigegeben, bestätigt, angenommen
 *   bestellt          petrol        beim Lieferanten bestellt
 *   geliefert         lila          Ware ist da bzw. raus
 *   erledigt          kräftig grün  abgeschlossen, bezahlt, weitergeführt
 *   zusammengefuehrt  orange        in einem anderen Beleg aufgegangen
 *   abgebrochen       rot           abgelehnt, storniert, überfällig
 *
 * Ein unbekannter Status steht **grau** da, nie rot - Rot heißt „hier stimmt
 * etwas nicht" und darf nicht aus einem fehlenden Eintrag entstehen.
 */

export const TON = {
  entwurf: 'bg-gray-100 text-gray-800',
  offen: 'bg-yellow-100 text-yellow-800',
  unterwegs: 'bg-blue-100 text-blue-800',
  zugesagt: 'bg-green-100 text-green-800',
  bestellt: 'bg-teal-100 text-teal-800',
  geliefert: 'bg-purple-100 text-purple-800',
  erledigt: 'bg-green-700 text-green-50',
  zusammengefuehrt: 'bg-orange-100 text-orange-800',
  abgebrochen: 'bg-red-100 text-red-800',
};

/** Dieselben Töne als Punkt - für den Vorgangsstand neben dem Belegstatus. */
export const PUNKT = {
  entwurf: 'bg-gray-400',
  offen: 'bg-yellow-400',
  unterwegs: 'bg-blue-500',
  zugesagt: 'bg-green-400',
  bestellt: 'bg-teal-500',
  geliefert: 'bg-purple-500',
  erledigt: 'bg-green-700',
  zusammengefuehrt: 'bg-orange-400',
  abgebrochen: 'bg-red-500',
};

/**
 * Status -> [Wort, Ton]. Die Schlüssel sind die Werte aus der Datenbank;
 * dieselben gelten für alle Belegarten. „pending" heißt überall „Offen".
 */
export const STATUS = {
  draft: ['Entwurf', 'entwurf'],
  pending: ['Offen', 'offen'],
  in_review: ['In Prüfung', 'offen'],
  sent: ['Versendet', 'unterwegs'],
  in_purchase: ['Im Einkauf', 'unterwegs'],
  quoted: ['Angeboten', 'unterwegs'],
  approved: ['Freigegeben', 'zugesagt'],
  accepted: ['Angenommen', 'zugesagt'],
  confirmed: ['Bestätigt', 'zugesagt'],
  ordered: ['Bestellt', 'bestellt'],
  partially_delivered: ['Teilgeliefert', 'geliefert'],
  delivered: ['Geliefert', 'geliefert'],
  completed: ['Abgeschlossen', 'erledigt'],
  converted: ['Konvertiert', 'erledigt'],
  closed: ['Geschlossen', 'erledigt'],
  paid: ['Bezahlt', 'erledigt'],
  merged: ['Zusammengeführt', 'zusammengefuehrt'],
  rejected: ['Abgelehnt', 'abgebrochen'],
  cancelled: ['Storniert', 'abgebrochen'],
  storniert: ['Storniert', 'abgebrochen'],
  overdue: ['Überfällig', 'abgebrochen'],
};

/**
 * Vorgangsstand -> [Wort, Ton]. Gespiegelt aus `routes/helpers/vorgang.STUFEN`;
 * `tests/test_vorgang.py` hält beide Listen aneinander.
 */
export const VORGANG = {
  angefragt: ['Angefragt', 'offen'],
  angeboten: ['Angeboten', 'unterwegs'],
  freigegeben: ['Freigegeben', 'zugesagt'],
  bestellt: ['Bestellt', 'bestellt'],
  teilgeliefert: ['Teilgeliefert', 'geliefert'],
  geliefert: ['Geliefert', 'geliefert'],
  berechnet: ['Berechnet', 'unterwegs'],
  ueberfaellig: ['Überfällig', 'abgebrochen'],
  bezahlt: ['Bezahlt', 'erledigt'],
  abgelehnt: ['Abgelehnt', 'abgebrochen'],
  zusammengefuehrt: ['Zusammengeführt', 'zusammengefuehrt'],
};

/** Anzeigewort eines Status; ein unbekannter bleibt, wie er ist. */
export function statusLabel(status) {
  return STATUS[status]?.[0] ?? (status || '');
}

/** Tailwind-Klassen für Hintergrund und Schrift eines Status. */
export function statusKlasse(status) {
  return TON[STATUS[status]?.[1]] ?? TON.entwurf;
}

export function vorgangLabel(stufe) {
  return VORGANG[stufe]?.[0] ?? '';
}

export function vorgangPunkt(stufe) {
  return PUNKT[VORGANG[stufe]?.[1]] ?? PUNKT.entwurf;
}

/** Auswahllisten (Filter, Statuswechsel): `[{ value, label }]` in der übergebenen Reihenfolge. */
export function statusOptionen(werte) {
  return werte.map((value) => ({ value, label: statusLabel(value) }));
}
