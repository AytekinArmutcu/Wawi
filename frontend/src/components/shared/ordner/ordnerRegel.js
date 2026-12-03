/**
 * In welchem Ordner steht ein Beleg? - die einzige Stelle der Regel
 * (seit 2026-12-02).
 *
 * Ein Ordner kann eine **Regel** tragen (`regel_art` „status" oder „vorgang",
 * `regel_werte`) und **ausgeblendet** sein (`ausblenden`). Ausgewertet wird
 * beim Anzeigen, gespeichert wird am Beleg nichts:
 *
 * 1. Von Hand gewählt geht vor: steht `folder_id` am Beleg und ist der Ordner
 *    für diesen Nutzer sichtbar (in der geladenen Liste), ist es dieser.
 * 2. Sonst der **erste** Ordner in Leistenreihenfolge, dessen Regel passt -
 *    `status`: der Belegstatus steht in den Werten; `vorgang`: der
 *    Vorgangsstand des Projekts (`vorgaenge[project_number]`) steht darin.
 * 3. Sonst keiner („Ohne Ordner").
 *
 * Ein manueller Ordner, den der Nutzer nicht sieht (privater Ordner eines
 * Kollegen), zählt wie keiner - die Regeln dürfen dann greifen.
 *
 * Altbestand ohne die neuen Felder: keine Regel, nicht ausgeblendet.
 */

/** Passt die Regel dieses Ordners auf den Beleg? */
export function regelPasst(ordner, beleg, vorgaenge) {
  const werte = Array.isArray(ordner?.regel_werte) ? ordner.regel_werte : [];
  if (!werte.length || !beleg) return false;
  if (ordner.regel_art === 'status') return werte.includes(beleg.status);
  if (ordner.regel_art === 'vorgang') {
    const stufe = beleg.project_number ? vorgaenge?.[beleg.project_number] : undefined;
    return Boolean(stufe) && werte.includes(stufe);
  }
  return false;
}

/**
 * Der wirksame Ordner eines Belegs: `{ ordner, automatisch }` oder `null`.
 * `ordnerListe` in Leistenreihenfolge (wie der Server sie liefert).
 */
export function wirksamerOrdner(beleg, ordnerListe, vorgaenge) {
  const liste = ordnerListe || [];
  if (beleg?.folder_id) {
    const manuell = liste.find((o) => o.id === beleg.folder_id);
    if (manuell) return { ordner: manuell, automatisch: false };
  }
  const passend = liste.find((o) => regelPasst(o, beleg, vorgaenge));
  return passend ? { ordner: passend, automatisch: true } : null;
}

/** Wirksamer Ordner je Beleg-ID: `Map<id, {ordner, automatisch} | null>`. */
export function ordnerZuordnung(belege, ordnerListe, vorgaenge) {
  const zuordnung = new Map();
  (belege || []).forEach((b) => zuordnung.set(b.id, wirksamerOrdner(b, ordnerListe, vorgaenge)));
  return zuordnung;
}

/** Liegt der Beleg (über seinen wirksamen Ordner) in einem ausgeblendeten Ordner? */
export const istAusgeblendet = (eintrag) => Boolean(eintrag?.ordner?.ausblenden);

const eintragVon = (zuordnung, beleg) => (zuordnung.has(beleg.id)
  ? zuordnung.get(beleg.id) : null);

/**
 * Gehört der Beleg in die gewählte Ansicht?
 *
 * `filter`: `'all'`, `'none'` oder eine Ordner-ID. Unter „Alle" fehlen Belege
 * aus ausgeblendeten Ordnern - außer der Nutzer blendet sie ein
 * (`ausgeblendeteZeigen`) oder sucht (`suche` nicht leer): eine Suche soll
 * alles finden. Über den Ordner selbst bleiben sie immer sichtbar.
 */
export function imFilter(eintrag, filter, { ausgeblendeteZeigen = false, suche = '' } = {}) {
  if (filter === 'none') return !eintrag;
  if (filter && filter !== 'all') return eintrag?.ordner?.id === filter;
  if (!istAusgeblendet(eintrag)) return true;
  return ausgeblendeteZeigen || Boolean(String(suche || '').trim());
}

/**
 * Zähler der Leiste über `belege` - die Seite reicht dafür ihre Liste nach
 * **allen** Filtern außer der Suche und außer dem Ordnerfilter (Status,
 * Ersteller …; `useOrdner` → `zaehlBelege`). So passt die Zahl am Chip zur
 * Liste darunter; die Suche zählt bewusst nicht mit. `zuordnung` stammt
 * dabei aus der ganzen geladenen Liste.
 *
 * `all` ist, was „Alle" ohne Suche zeigt - ohne die ausgeblendeten, solange
 * sie nicht eingeblendet sind. `je[id]` zählt nach dem wirksamen Ordner.
 */
export function ordnerZaehler(belege, zuordnung, ordnerListe, { ausgeblendeteZeigen = false } = {}) {
  const je = {};
  (ordnerListe || []).forEach((o) => { je[o.id] = 0; });
  let none = 0;
  let ausgeblendet = 0;
  (belege || []).forEach((b) => {
    const eintrag = eintragVon(zuordnung, b);
    if (!eintrag) { none += 1; return; }
    je[eintrag.ordner.id] = (je[eintrag.ordner.id] || 0) + 1;
    if (istAusgeblendet(eintrag)) ausgeblendet += 1;
  });
  const gesamt = (belege || []).length;
  return { all: ausgeblendeteZeigen ? gesamt : gesamt - ausgeblendet, none, je, ausgeblendet };
}

/**
 * Den Ordnerfilter auf eine (schon anders gefilterte) Liste anwenden.
 *
 * `ausgeblendet` ist die Zahl der Belege dieser Liste, die unter „Alle" wegen
 * eines ausgeblendeten Ordners fehlen bzw. (eingeblendet) fehlen würden -
 * nur unter „Alle" und ohne Suche, sonst 0: dort gibt es nichts zu melden.
 */
export function ordnerFiltern(liste, zuordnung, filter, { ausgeblendeteZeigen = false, suche = '' } = {}) {
  const sichtbar = [];
  let ausgeblendet = 0;
  const mitSuche = Boolean(String(suche || '').trim());
  (liste || []).forEach((b) => {
    const eintrag = eintragVon(zuordnung, b);
    if ((filter === 'all' || !filter) && !mitSuche && istAusgeblendet(eintrag)) ausgeblendet += 1;
    if (imFilter(eintrag, filter, { ausgeblendeteZeigen, suche })) sichtbar.push(b);
  });
  return { sichtbar, ausgeblendet };
}
