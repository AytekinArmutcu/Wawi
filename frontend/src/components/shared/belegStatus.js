/**
 * Wort und Farbe je Belegstatus - die einzige Stelle (seit 2026-10-12).
 *
 * Vorher legte jeder Bildschirm seine Farben selbst fest, an über einem
 * Dutzend Stellen. Derselbe Status sah je nach Seite anders aus: Blau hieß im
 * Verkauf „Versendet" und im Einkauf „Bestellt", die Einkaufsanfragen-Liste
 * färbte jeden Status rot, den sie nicht kannte (auch „Angeboten"), und der
 * Kunden-Belegverlauf zeigte den internen Schlüssel („ordered").
 *
 * **Gleiches Wort, gleiches Aussehen, auf jeder Seite - und jedes Wort sieht
 * anders aus** (seit 2026-12-04). Bis dahin teilten sich 20 Wörter neun
 * Farben: „Versendet", „Angeboten", „Im Angebot" und „Berechnet" waren alle
 * blau und in der Liste der Einkaufsanfragen nicht zu unterscheiden.
 *
 * In der hellen Pillenform lassen sich etwa neun Farbtöne sicher
 * auseinanderhalten. Deshalb zwei Achsen:
 *
 * **Der Farbton ist das Thema:**
 *
 *   grau     noch nichts passiert bzw. abgelegt
 *   gelb     wartet bei uns
 *   blau     ist raus, liegt beim Kunden oder Lieferanten
 *   pink     Angebot
 *   grün     zugesagt, Geld da
 *   petrol   Bestellung
 *   lila     Ware
 *   orange   in einem anderen Beleg aufgegangen
 *   rot      abgelehnt, storniert, überfällig
 *
 * **Die Füllung ist die Stufe im Thema:**
 *
 *   Rahmen   teilweise oder aufgehoben   (Teilgeliefert, Storniert)
 *   hell     läuft
 *   mittel   läuft, einen Schritt weiter (Im Angebot, Berechnet)
 *   kräftig  Endstand                    (Bezahlt, Geliefert, Überfällig ...)
 *
 * Nur echte Endstände sind kräftig - so mit dem Nutzer abgestimmt. Ein neues
 * Wort bekommt einen Platz in dieser Tabelle, keinen zehnten Farbton.
 * `shared/logistikStatus.js` nutzt dieselben Töne für Lager und Logistik.
 *
 * Ein unbekannter Status steht **grau** da, nie rot - Rot heißt „hier stimmt
 * etwas nicht" und darf nicht aus einem fehlenden Eintrag entstehen.
 */

// Der Rahmen ist ein `ring` nach innen, kein `border`: so bleibt die Pille
// genau so groß wie die anderen.
export const TON = {
  grau: 'bg-gray-100 text-gray-800',
  grau_voll: 'bg-gray-600 text-gray-50',
  gelb: 'bg-yellow-100 text-yellow-800',
  gelb_mittel: 'bg-yellow-300 text-yellow-900',
  blau: 'bg-blue-100 text-blue-800',
  blau_mittel: 'bg-blue-300 text-blue-900',
  pink: 'bg-pink-100 text-pink-800',
  pink_mittel: 'bg-pink-300 text-pink-900',
  gruen: 'bg-green-100 text-green-800',
  gruen_voll: 'bg-green-700 text-green-50',
  petrol: 'bg-teal-100 text-teal-800',
  petrol_voll: 'bg-teal-700 text-teal-50',
  lila_rahmen: 'bg-white text-purple-800 ring-1 ring-inset ring-purple-400',
  lila: 'bg-purple-100 text-purple-800',
  lila_voll: 'bg-purple-600 text-purple-50',
  orange: 'bg-orange-100 text-orange-800',
  orange_voll: 'bg-orange-600 text-orange-50',
  rot_rahmen: 'bg-white text-red-800 ring-1 ring-inset ring-red-400',
  rot: 'bg-red-100 text-red-800',
  rot_voll: 'bg-red-600 text-red-50',
};

/**
 * Status -> [Wort, Ton]. Die Schlüssel sind die Werte aus der Datenbank;
 * dieselben gelten für alle Belegarten. „pending" heißt überall „Entwurf":
 * es kommt nur bei Einkaufsanfrage, Bestellung und AB vor und heißt dort
 * „angelegt, noch nicht raus" - dasselbe wie `draft` (seit 2026-12-01).
 */
export const STATUS = {
  draft: ['Entwurf', 'grau'],
  pending: ['Entwurf', 'grau'],
  // Kommt im Bestand kaum vor; wartet bei uns wie „Im Einkauf".
  in_review: ['In Prüfung', 'gelb'],
  sent: ['Versendet', 'blau'],
  // Gelb wie die Vorgangsstufe „Im Einkauf": wartet bei uns im Einkauf.
  in_purchase: ['Im Einkauf', 'gelb'],
  quoted: ['Angeboten', 'pink'],
  // Dieselbe Aussage an drei Belegen (Angebot, Altstatus, AB): zugesagt.
  approved: ['Freigegeben', 'gruen'],
  accepted: ['Angenommen', 'gruen'],
  confirmed: ['Bestätigt', 'gruen'],
  ordered: ['Bestellt', 'petrol'],
  partially_delivered: ['Teilgeliefert', 'lila_rahmen'],
  // Nur bei der Bestellung: die Ware ist vom Lieferanten bei uns angekommen.
  // „Geliefert" ist die Vorgangsstufe - die Ware ist beim Kunden.
  delivered: ['Angeliefert', 'lila'],
  completed: ['Abgeschlossen', 'petrol_voll'],
  converted: ['Konvertiert', 'orange_voll'],
  closed: ['Geschlossen', 'grau_voll'],
  paid: ['Bezahlt', 'gruen_voll'],
  merged: ['Zusammengeführt', 'orange'],
  rejected: ['Abgelehnt', 'rot'],
  cancelled: ['Storniert', 'rot_rahmen'],
  storniert: ['Storniert', 'rot_rahmen'],
  overdue: ['Überfällig', 'rot_voll'],
};

/**
 * Vorgangsstand -> [Wort, Ton]. Gespiegelt aus `routes/helpers/vorgang.STUFEN`;
 * `tests/test_vorgang.py` hält beide Listen aneinander.
 *
 * **Die Reihenfolge der Schlüssel ist die Treppe** - von der Anfrage bis zur
 * Zahlung, dahinter die beiden Ausgänge. Die Stufen vorne sagen, **welcher
 * Beleg** der vorderste ist (seit 2026-12-01); wie weit er selbst ist, zeigt
 * sein eigener Status (`belegAnzeige`).
 */
export const VORGANG = {
  angefragt: ['Entwurf', 'grau'],
  // Gelb: wartet bei uns im Einkauf.
  im_einkauf: ['Im Einkauf', 'gelb'],
  // Mittel, nicht kräftig: kein Endstand, aber von „Angeboten" (Status der
  // Einkaufsanfrage, hell) und „Versendet" zu unterscheiden.
  im_angebot: ['Im Angebot', 'pink_mittel'],
  in_bestellung: ['In Bestellung', 'petrol'],
  teilgeliefert: ['Teilgeliefert', 'lila_rahmen'],
  geliefert: ['Geliefert', 'lila_voll'],
  berechnet: ['Berechnet', 'blau_mittel'],
  ueberfaellig: ['Überfällig', 'rot_voll'],
  bezahlt: ['Bezahlt', 'gruen_voll'],
  abgelehnt: ['Abgelehnt', 'rot'],
  zusammengefuehrt: ['Zusammengeführt', 'orange'],
};

/** Anzeigewort eines Status; ein unbekannter bleibt, wie er ist. */
export function statusLabel(status) {
  return STATUS[status]?.[0] ?? (status || '');
}

/** Tailwind-Klassen für Hintergrund und Schrift eines Status. */
export function statusKlasse(status) {
  return TON[STATUS[status]?.[1]] ?? TON.grau;
}

/** Anzeigewort einer Vorgangsstufe; eine unbekannte bleibt, wie sie ist (wie beim Status). */
export function vorgangLabel(stufe) {
  return VORGANG[stufe]?.[0] ?? (stufe || '');
}

/** Tailwind-Klassen einer Vorgangsstufe - dieselben Töne wie beim Belegstatus. */
export function vorgangKlasse(stufe) {
  return TON[VORGANG[stufe]?.[1]] ?? TON.grau;
}

const STUFEN = Object.keys(VORGANG);

/** Platz einer Stufe auf der Treppe (0 = angefragt); unbekannt oder ohne Stufe `null`. */
export function vorgangRang(stufe) {
  const rang = STUFEN.indexOf(stufe);
  return rang === -1 ? null : rang;
}

// ---------------------------------------------------------------------------
// Eine Pille je Beleg (seit 2026-12-01)
// ---------------------------------------------------------------------------

/**
 * Rang der Belegart in der Kette. Die Werte sind die `belegart`, die die
 * Aufrufer übergeben; Bestellung und AB stehen gleichauf.
 */
export const BELEGART_RANG = {
  Anfrage: 0, Einkaufsanfrage: 1, Angebot: 2, Bestellung: 3, AB: 3,
};

/**
 * Ebene einer Vorgangsstufe: welcher Beleg vorne steht. Liegt sie **über** dem
 * Rang der Belegart, ist der Vorgang über diesen Beleg hinaus, und die Pille
 * zeigt die Stufe. Abgelehnt und zusammengeführt stehen auf der Ebene des
 * Angebots - die Anfragen davor zeigen sie, das Angebot selbst seinen Status.
 */
export const STUFEN_EBENE = {
  angefragt: 0,
  im_einkauf: 1,
  im_angebot: 2,
  abgelehnt: 2,
  zusammengefuehrt: 2,
  in_bestellung: 3,
  teilgeliefert: 4,
  geliefert: 4,
  berechnet: 5,
  ueberfaellig: 5,
  bezahlt: 6,
};

/** Eigene Endstände: sie gewinnen immer, auch gegen einen weiteren Vorgang. */
const ENDSTAENDE = ['rejected', 'cancelled', 'storniert', 'merged'];

/**
 * Was die Pille eines Belegs zeigt - **die einzige Stelle der Regel**.
 *
 * 1. Ohne Status und ohne Stufe: `null`.
 * 2. Ein eigener Endstand (abgelehnt, storniert, zusammengeführt) gewinnt immer.
 * 3. Liegt die Stufe über der Belegart (`STUFEN_EBENE` > `BELEGART_RANG`), ist
 *    der Vorgang weiter als dieser Beleg: Wort und Farbe der Stufe.
 * 4. Sonst der eigene Status (`pending` heißt wie `draft` „Entwurf", siehe
 *    `STATUS`).
 * 5. Ohne Status (Projektfenster): die Stufe.
 *
 * Eine unbekannte Belegart oder Stufe zeigt den eigenen Status.
 *
 * @returns {{label: string, klasse: string, vomVorgang: boolean, schluessel: string} | null}
 *          `schluessel` ist der Status- bzw. Stufenschlüssel hinter dem Wort.
 */
export function belegAnzeige(belegart, status, stufe) {
  if (!status && !stufe) return null;
  const vomVorgang = () => ({
    label: vorgangLabel(stufe), klasse: vorgangKlasse(stufe), vomVorgang: true, schluessel: stufe,
  });
  if (!status) return vomVorgang();
  const eigener = {
    label: statusLabel(status), klasse: statusKlasse(status), vomVorgang: false, schluessel: status,
  };
  if (ENDSTAENDE.includes(status) || !stufe) return eigener;
  const rang = BELEGART_RANG[belegart];
  const ebene = STUFEN_EBENE[stufe];
  if (rang !== undefined && ebene !== undefined && ebene > rang) return vomVorgang();
  return eigener;
}

/** Die Pille eines Belegs in einer Übersicht (Stufe über die Projektnummer). */
export function belegAnzeigeVon(vorgaenge, beleg, belegart) {
  return belegAnzeige(belegart, beleg?.status, vorgaenge?.[beleg?.project_number]);
}

/** Das Wort der Pille, leer ohne Pille - dagegen filtern die Übersichten. */
export function anzeigeWort(vorgaenge, beleg, belegart) {
  return belegAnzeigeVon(vorgaenge, beleg, belegart)?.label || '';
}

// Sortierreihenfolge der Pillen: erst die eigenen Status (Reihenfolge von
// STATUS), dann die Vorgangsstufen (Treppe), am Ende die Endstände.
const ENDE_WORTE = ['Abgelehnt', 'Storniert', 'Zusammengeführt'];
const STATUS_REIHE = Object.keys(STATUS).filter((s) => !ENDSTAENDE.includes(s));
const STUFEN_REIHE = STUFEN.filter((s) => !['abgelehnt', 'zusammengefuehrt'].includes(s));
const STUFEN_AB = 100;
const ENDE_AB = 1000;

function anzeigeRang(anzeige) {
  const ende = ENDE_WORTE.indexOf(anzeige.label);
  if (ende !== -1 && (anzeige.vomVorgang || ENDSTAENDE.includes(anzeige.schluessel))) {
    return ENDE_AB + ende;
  }
  if (anzeige.vomVorgang) {
    const i = STUFEN_REIHE.indexOf(anzeige.schluessel);
    return STUFEN_AB + (i === -1 ? STUFEN_REIHE.length : i);
  }
  const i = STATUS_REIHE.indexOf(anzeige.schluessel);
  return i === -1 ? STATUS_REIHE.length : i;
}

/**
 * Sortierwert der Statusspalte in den Übersichten - über die **angezeigte**
 * Pille: erst die eigenen Status (Reihenfolge von `STATUS`), dann die
 * Vorgangsstufen in Treppenreihenfolge, am Ende Abgelehnt, Storniert,
 * Zusammengeführt; bei gleichem Rang das Wort.
 *
 * Als Liste für `useTableSort`: ohne Pille sind beide Schlüssel leer, die
 * Zeile steht damit in beiden Richtungen unten.
 */
export function statusSortwert(vorgaenge, beleg, belegart) {
  const anzeige = belegAnzeigeVon(vorgaenge, beleg, belegart);
  if (!anzeige) return [null, ''];
  return [anzeigeRang(anzeige), anzeige.label];
}

/**
 * Optionen des Statusfilters einer Übersicht: die Wörter der Pillen, die in
 * der Liste vorkommen, in Sortierreihenfolge und ohne Dubletten. Ein schon
 * `gewaehlt`er Wert, der nicht mehr vorkommt, bleibt hinten stehen - sonst
 * zeigte das Auswahlfeld etwas anderes, als gefiltert wird.
 */
export function anzeigeOptionen(belege, belegart, vorgaenge, gewaehlt) {
  const anzeigen = (belege || [])
    .map((b) => belegAnzeigeVon(vorgaenge, b, belegart))
    .filter(Boolean)
    .map((a) => [anzeigeRang(a), a.label])
    .sort((x, y) => x[0] - y[0] || x[1].localeCompare(y[1], 'de'));
  const worte = [...new Set(anzeigen.map(([, label]) => label))];
  if (gewaehlt && gewaehlt !== 'all' && !worte.includes(gewaehlt)) worte.push(gewaehlt);
  return worte;
}

/** Auswahllisten (Filter, Statuswechsel): `[{ value, label }]` in der übergebenen Reihenfolge. */
export function statusOptionen(werte) {
  return werte.map((value) => ({ value, label: statusLabel(value) }));
}
