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

/**
 * Status -> [Wort, Ton]. Die Schlüssel sind die Werte aus der Datenbank;
 * dieselben gelten für alle Belegarten. „pending" heißt überall „Offen".
 */
export const STATUS = {
  draft: ['Entwurf', 'entwurf'],
  pending: ['Offen', 'offen'],
  in_review: ['In Prüfung', 'offen'],
  sent: ['Versendet', 'unterwegs'],
  // Gelb wie die Vorgangsstufe „Im Einkauf": wartet bei uns im Einkauf.
  in_purchase: ['Im Einkauf', 'offen'],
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
 *
 * **Die Reihenfolge der Schlüssel ist die Treppe** - von der Anfrage bis zur
 * Zahlung, dahinter die beiden Ausgänge. Die Stufen vorne sagen, **welcher
 * Beleg** der vorderste ist (seit 2026-12-01); wie weit er selbst ist, zeigt
 * sein eigener Status (`belegAnzeige`).
 */
export const VORGANG = {
  angefragt: ['Entwurf', 'entwurf'],
  // Gelb: wartet bei uns im Einkauf.
  im_einkauf: ['Im Einkauf', 'offen'],
  im_angebot: ['Im Angebot', 'unterwegs'],
  in_bestellung: ['In Bestellung', 'bestellt'],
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

/** Anzeigewort einer Vorgangsstufe; eine unbekannte bleibt, wie sie ist (wie beim Status). */
export function vorgangLabel(stufe) {
  return VORGANG[stufe]?.[0] ?? (stufe || '');
}

/** Tailwind-Klassen einer Vorgangsstufe - dieselben Töne wie beim Belegstatus. */
export function vorgangKlasse(stufe) {
  return TON[VORGANG[stufe]?.[1]] ?? TON.entwurf;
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

/** Der eigene Status in der Pille: `pending` steht dort wie `draft` als „Entwurf". */
const pillenStatus = (status) => (status === 'pending' ? 'draft' : status);

/**
 * Was die Pille eines Belegs zeigt - **die einzige Stelle der Regel**.
 *
 * 1. Ohne Status und ohne Stufe: `null`.
 * 2. Ein eigener Endstand (abgelehnt, storniert, zusammengeführt) gewinnt immer.
 * 3. Liegt die Stufe über der Belegart (`STUFEN_EBENE` > `BELEGART_RANG`), ist
 *    der Vorgang weiter als dieser Beleg: Wort und Farbe der Stufe.
 * 4. Sonst der eigene Status; `pending` dabei als „Entwurf" (eine frisch
 *    angelegte Einkaufsanfrage steht auf `pending`). `STATUS.pending` bleibt
 *    „Offen" - nur diese Pille sagt „Entwurf".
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
  const eigen = pillenStatus(status);
  const eigener = {
    label: statusLabel(eigen), klasse: statusKlasse(eigen), vomVorgang: false, schluessel: eigen,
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
