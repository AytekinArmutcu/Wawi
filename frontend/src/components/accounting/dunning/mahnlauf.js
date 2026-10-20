/**
 * Mahnwesen: Mahnlauf je Kunde (CLAUDE.md §5.6c) – reine Helfer.
 *
 * Ein Mahnlauf ist **ein** Brief an einen Kunden über alle Rechnungen, die
 * gemahnt werden. Die Regeln (welche Stufe, welche Frist, welche Rechnung
 * mahnbar ist) stehen im Server; hier wird nur gruppiert und angezeigt.
 */

export const LEVEL_LABELS = {
  zahlungserinnerung: 'Zahlungserinnerung',
  first_reminder: '1. Mahnung',
  second_reminder: '2. Mahnung',
  final_notice: 'Letzte Mahnung',
  legal_action: 'Rechtliche Schritte',
};

export const LEVEL_COLORS = {
  zahlungserinnerung: 'bg-blue-100 text-blue-800',
  first_reminder: 'bg-yellow-100 text-yellow-800',
  second_reminder: 'bg-orange-100 text-orange-800',
  final_notice: 'bg-red-100 text-red-800',
  legal_action: 'bg-red-200 text-red-900',
};

/** Eine Rechnung, für die der Server noch eine Stufe vorschlägt. */
export const mahnbar = (rechnung) => Boolean(rechnung?.suggested_next_level);

const kundenSchluessel = (eintrag) => eintrag.customer_id || `ohne:${eintrag.customer_name || ''}`;

/**
 * Überfällige Rechnungen nach Kunde gruppieren.
 *
 * Die Reihenfolge kommt aus der (sortierten) Liste: eine Gruppe steht dort,
 * wo ihre erste Rechnung landet, und behält die Reihenfolge ihrer Zeilen –
 * dieselbe Regel wie bei den Teilbestellungen (CLAUDE.md §5.1a).
 */
export const gruppiereNachKunde = (rechnungen) => {
  const gruppen = [];
  const index = new Map();
  for (const r of rechnungen || []) {
    const schluessel = kundenSchluessel(r);
    if (!index.has(schluessel)) {
      index.set(schluessel, gruppen.length);
      gruppen.push({
        schluessel,
        customer_id: r.customer_id || null,
        customer_name: r.customer_name || '',
        rechnungen: [],
      });
    }
    gruppen[index.get(schluessel)].rechnungen.push(r);
  }
  return gruppen.map((g) => ({
    ...g,
    offen: g.rechnungen.reduce((summe, r) => summe + (Number(r.due_amount) || 0), 0),
    mahnbar: g.rechnungen.filter(mahnbar),
  }));
};

/**
 * Rechnungen, deren letzte Mahnung jünger ist als die Frist (der Server
 * schlägt die nächste Stufe erst ab `next_dunning_date` vor). Ein Mahnlauf
 * nimmt sie trotzdem auf – der Dialog fragt vorher nach.
 */
export const nochInFrist = (rechnungen) =>
  (rechnungen || []).filter((r) => mahnbar(r) && !r.can_create_dunning && r.next_dunning_date);

/** Mahnläufe nach Kunde gruppieren; die Reihenfolge der Liste (neueste zuerst) bleibt. */
export const laeufeNachKunde = (laeufe) => {
  const gruppen = [];
  const index = new Map();
  for (const lauf of laeufe || []) {
    const schluessel = kundenSchluessel(lauf);
    if (!index.has(schluessel)) {
      index.set(schluessel, gruppen.length);
      gruppen.push({ schluessel, customer_name: lauf.customer_name || '', laeufe: [] });
    }
    gruppen[index.get(schluessel)].laeufe.push(lauf);
  }
  return gruppen;
};

/** TT.MM.JJJJ; leer bleibt „-". */
export const datumText = (wert) => {
  if (!wert) return '-';
  const d = new Date(wert);
  if (Number.isNaN(d.getTime())) return '-';
  return d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
};

export const betragText = (wert) =>
  (Number(wert) || 0).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
