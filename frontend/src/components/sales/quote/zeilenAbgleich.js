/**
 * Preiszeilen eines bestehenden Angebots beim Speichern der Detailseite
 * abgleichen (Preis je Kombination, Schritt C, CLAUDE.md §5.1b/§5.4).
 *
 * Bis 2026-11-27 blieben die Zeilen einer gespeicherten Angebotsposition, wie
 * sie waren. Ein Angebot aus einer Einkaufsanfrage **ohne Menge** trägt aber
 * Zeilen ohne Menge; die Menge wird erst im Angebot eingetragen, und dann
 * müssen die Zeilen folgen. Deshalb läuft beim Speichern jede Position mit
 * Zeilen durch `shared/preiszeilenErzeugen.preiszeilenDerPosition` – dieselbe
 * Stelle wie Einkaufsanfrage und Angebotsformular. Bekommt eine Position ihre
 * ersten Mengen, geht die Zeile ohne Menge mit allen Werten (EK, VK, …) auf
 * die Zeile der Basismenge über; nicht zugeordnete Zeilen bleiben (nicht
 * angeboten) erhalten.
 *
 * Ausgenommen:
 * - Lagerware (hat keine Zeilen, CLAUDE.md §5.5c);
 * - Positionen ohne Zeilen (sie bekommen auf der Detailseite keine: dort
 *   lassen sich weder Alternativen noch Staffeln ändern);
 * - **freigegebene** Positionen ohne `offered_spec`: die Freigabe hat die
 *   gewählte Alternative in die Hauptfelder geschrieben, die angebotene
 *   Hauptauswahl steht dann nirgends mehr. Ein Abgleich ordnete die Zeilen
 *   des ursprünglichen Hauptmaterials keiner Kombination mehr zu und nähme
 *   sie aus dem Angebot. `offered_spec` schreibt die Freigabe seit Schritt D
 *   (`quote/freigabeAuswahl`); mit ihm wird gegen das Angebotene abgeglichen.
 */
import {
  DRUCKTEIL, MATERIALFELDER, druckSchluessel, freigegebeneMenge, istAngeboten, kombiDerZeile,
  kombinationen, materialSchluessel, optikSchluessel, volleIdentitaet,
} from '../../../utils/preiszeilen';
import { gleicheZeilen, preiszeilenDerPosition } from '../../shared/preiszeilenErzeugen';

/** Wird diese Position beim Speichern abgeglichen? (Regel oben) */
export const wirdAbgeglichen = (position) => {
  if (!position || typeof position !== 'object' || position.is_stock_item) return false;
  if (!Array.isArray(position.variants) || position.variants.length === 0) return false;
  return freigegebeneMenge(position) === null || Boolean(position.offered_spec);
};

/**
 * Die Positionen mit abgeglichenen Zeilen. Unveränderte Positionen bleiben
 * dasselbe Objekt; `geaendert` sagt, ob sich irgendwo etwas getan hat.
 *
 * @returns {{ items: object[], geaendert: boolean }}
 */
export const positionenAbgleichen = (items, resolveProperty = (v) => v) => {
  let geaendert = false;
  const neu = (Array.isArray(items) ? items : []).map((position) => {
    if (!wirdAbgeglichen(position)) return position;
    const zeilen = preiszeilenDerPosition(position, position.variants, resolveProperty);
    if (gleicheZeilen(zeilen, position.variants)) return position;
    geaendert = true;
    return { ...position, variants: zeilen };
  });
  return { items: neu, geaendert };
};

const felder = (quelle, liste) => Object.fromEntries(liste.map((f) => [f, quelle[f] ?? null]));

/**
 * Die Position, wie die Maske (`shared/PreiszeilenTabelle`) sie für die
 * Gruppierung sehen soll – nur zur **Anzeige**, gespeichert wird sie nie.
 *
 * Nach einer Freigabe ohne `offered_spec` (Freigaben vor Schritt D) stehen
 * die gewählten Werte in den Hauptfeldern; das ursprüngliche Hauptmaterial
 * und der ursprüngliche Hauptdruck stehen dann nirgends mehr, und ihre
 * angebotenen Zeilen fielen in der Maske unter „Nicht zugeordnete
 * Preiszeilen … werden nicht angeboten“ – das stimmte nicht. Für die Anzeige
 * kommen Material und Druck solcher Zeilen deshalb als Alternativen dazu.
 * Sonst bleibt die Position, wie sie ist.
 */
export const maskenPosition = (position, zeilen) => {
  const p = { ...(position || {}), variants: Array.isArray(zeilen) ? zeilen : [] };
  if (freigegebeneMenge(p) === null || p.offered_spec) return p;
  const kombis = kombinationen(p);
  const materialien = [];
  const drucke = [];
  p.variants.forEach((z) => {
    if (!z || typeof z !== 'object' || !istAngeboten(z) || kombiDerZeile(z, kombis) >= 0) return;
    const mat = felder(z, MATERIALFELDER);
    const mk = JSON.stringify([materialSchluessel(mat), volleIdentitaet(z) ? optikSchluessel(mat) : null]);
    if (!materialien.some((m) => m.k === mk)) materialien.push({ k: mk, mat });
    if (volleIdentitaet(z)) {
      const druck = felder(z, DRUCKTEIL);
      if (!drucke.some((d) => druckSchluessel(d) === druckSchluessel(druck))) drucke.push(druck);
    }
  });
  if (!materialien.length && !drucke.length) return p;
  return {
    ...p,
    material_alternatives: [...(p.material_alternatives || []), ...materialien.map((m) => m.mat)],
    print_alternatives: [...(p.print_alternatives || []), ...drucke],
  };
};

export default positionenAbgleichen;
