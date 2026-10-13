/**
 * Bewegungen des Lagerbestands, je Entnahme zusammengefasst (CLAUDE.md §5.5a).
 *
 * Eine Auslagerung nimmt per FIFO aus mehreren Losen und bucht je Los einen
 * Abgang (`logistics_service._consume_from_lot`). Gebucht bleibt das so; für
 * die Anzeige ist es **eine** Entnahme: eine Zeile mit der Summe, aufklappbar
 * in die Anteile je Los.
 *
 * Regel:
 * - gleiche `entnahme_id` → eine Gruppe (seit 2026-10-13 vom Server gesetzt);
 * - **Rückfall für Altbestand** ohne `entnahme_id`: Abgänge (`type === 'out'`)
 *   mit identischem Zeitstempel (`created_at`) und identischem `text` sind eine
 *   Entnahme — `perform_lager_pick` schreibt beides je Aufruf einmal;
 * - alles andere (Zugang, Korrektur) bleibt eine eigene Gruppe.
 *
 * Die Reihenfolge bleibt die des Servers (neueste zuerst); eine Gruppe steht
 * dort, wo ihre erste Bewegung stand.
 */
const gruppenSchluessel = (m) => {
  if (m.entnahme_id) return `e:${m.entnahme_id}`;
  if (m.type === 'out' && !m.entnahme_id) return `alt:${m.created_at ?? ''}|${m.text ?? ''}`;
  return null;
};

export const gruppiereBewegungen = (movements) => {
  const gruppen = [];
  const nachSchluessel = new Map();
  for (const m of movements || []) {
    const schluessel = gruppenSchluessel(m);
    const vorhanden = schluessel ? nachSchluessel.get(schluessel) : undefined;
    if (vorhanden) {
      vorhanden.anteile.push(m);
      vorhanden.quantity += Number(m.quantity) || 0;
      continue;
    }
    const gruppe = { ...m, quantity: Number(m.quantity) || 0, anteile: [m] };
    gruppen.push(gruppe);
    if (schluessel) nachSchluessel.set(schluessel, gruppe);
  }
  return gruppen;
};

const datum = (value) => {
  if (!value) return null;
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
};

/** Herkunft eines Anteils: „aus BEST-…“, sonst „aus Los vom 25.09.2026“. */
export const losText = (anteil) => {
  if (anteil.lot_order_number) return `aus ${anteil.lot_order_number}`;
  const tag = datum(anteil.lot_created_at);
  return tag ? `aus Los vom ${tag}` : 'aus einem Los';
};
