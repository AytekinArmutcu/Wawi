/**
 * Aufbau der Preiszeilen-Maske (`shared/PreiszeilenTabelle`), ohne React.
 *
 * `preiszeilenGruppen(position, zeilen, { preisFeld })` ordnet die Preiszeilen
 * einer Position (den abgeglichenen Satz aus `preiszeilenErzeugen`) so, wie
 * die Maske sie zeigt:
 * - **Spalten** sind die Mengen der Position, aufsteigend; ohne Menge eine
 *   Spalte `null` („ohne Menge“). Steht eine Zeile auf einer Menge, die die
 *   Position nicht (mehr) hat, bekommt sie ihre Spalte dazu – verloren geht
 *   nichts.
 * - **Blöcke** je Druck in der Reihenfolge von `kombinationen` (Hauptdruck
 *   zuerst). Eine Altzeile (Joker) steht im Block des Hauptdrucks.
 * - **Tabellenzeilen** je Material (+ Optik) und je Lieferant, Lieferzeit
 *   von/bis und „Anbieten“: haben alle Mengen einer Kombination dieselben
 *   Angaben, ist es eine Zeile; weichen sie ab (Bestandsdaten), entstehen
 *   mehrere Zeilen desselben Materials, jede mit ihren Mengen. Zwei
 *   Preiszeilen derselben Gruppe und Menge (zwei Lieferanten mit gleichen
 *   Angaben gibt es nicht, aber doppelte Zeilen schon) stehen in getrennten
 *   Tabellenzeilen.
 * - Je Block die Zähler für den Kopf: `angeboten` von `gesamt`
 *   Tabellenzeilen, `preise` = angebotene Preiszeilen mit Preis (`preisFeld`,
 *   in der Einkaufsanfrage der EK).
 * - **Nicht zugeordnete Zeilen** (passen zu keiner Kombination, siehe
 *   `preiszeilenErzeugen`) stehen in einem eigenen **letzten** Block
 *   `{ ohneZuordnung: true, zeilen: [{ index, zeile }] }` - ohne Mengen-
 *   Spalten, nicht in den Zählern der Druck-Blöcke und ohne eigene Spalten.
 *
 * `fehlendHinweis(block, zeilen, …)`: der Hinweis unter einem Block, je
 * **Tabellenzeile** verdichtet (Zählregel dort).
 *
 * `fehlendeAngaben(position)`: je **angebotener** Preiszeile von
 * `position.variants`, der EK, Lieferant oder Lieferzeit fehlen, ein Eintrag
 * `{ index, zeile, felder }` (`felder` aus `'EK'`, `'Lieferant'`,
 * `'Lieferzeit'`). Dieselbe Regel wie die Pflichtprüfung „Angebot erstellen“
 * (Detailseite und `routes/purchase.py`, `utils/preiszeilen_pflicht.py`).
 */
import {
  druckSchluessel, istAngeboten, kombinationen, materialSchluessel, mengenSchluessel,
  optikSchluessel, volleIdentitaet,
} from '../../utils/preiszeilen';
import { druckText, kombiDerZeile, materialText, mengenText, staffelMengen } from './preiszeilenErzeugen';

const istObjekt = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

/** Schlüssel einer Mengen-Spalte (für Zellen und `data-testid`). */
export const spaltenSchluessel = (menge) => (menge === null ? 'ohne' : String(menge));

const zahl = (wert) => {
  const n = typeof wert === 'number' ? wert : Number(String(wert ?? '').replace(',', '.'));
  return Number.isFinite(n) ? n : null;
};

/** Ist der Preis gesetzt (über 0)? */
export const hatPreis = (wert) => (zahl(wert) || 0) > 0;

/** Was einer Preiszeile für „Angebot erstellen“ fehlt. */
export const fehlendeFelder = (zeile) => {
  const felder = [];
  if (!hatPreis(zeile?.purchase_price_per_1000)) felder.push('EK');
  if (!zeile?.supplier_id) felder.push('Lieferant');
  if (!zeile?.delivery_time_min && !zeile?.delivery_time_max) felder.push('Lieferzeit');
  return felder;
};

/** Je angebotener Preiszeile mit Lücken `{ index, zeile, felder }` (Regel oben). */
export const fehlendeAngaben = (position) => {
  const zeilen = Array.isArray(position?.variants) ? position.variants : [];
  const aus = [];
  zeilen.forEach((zeile, index) => {
    if (!istObjekt(zeile) || !istAngeboten(zeile)) return;
    const felder = fehlendeFelder(zeile);
    if (felder.length) aus.push({ index, zeile, felder });
  });
  return aus;
};

/** Hat die Position Zeilen, aber keine davon angeboten? */
export const keineAngeboten = (position) => {
  const zeilen = (Array.isArray(position?.variants) ? position.variants : []).filter(istObjekt);
  return zeilen.length > 0 && !zeilen.some(istAngeboten);
};

/**
 * Wie eine Preiszeile in Meldungen heißt: Material (immer), Druck (wenn die
 * Position mehrere hat), Menge („ohne Menge“) – „LDPE 50 µ, 2-seitig, 10.000 Stk“.
 */
export const zeilenText = (zeile, { mitDruck = false, mitMaterial = true } = {}, resolveProperty = (v) => v) => [
  mitMaterial ? (materialText(zeile, resolveProperty) || 'ohne Material') : null,
  mitDruck ? druckText(zeile, resolveProperty) : null,
  mengenText(mengenSchluessel(zeile?.quantity)),
].filter(Boolean).join(', ');

/** Gibt es an der Position mehr als einen Druck? */
export const mehrereDrucke = (position) => new Set(kombinationen(position).map(druckSchluessel)).size > 1;

const druckFelder = (quelle) => ({
  print_sides: quelle?.print_sides ?? null,
  color_count: quelle?.color_count ?? null,
  print_motif: quelle?.print_motif ?? null,
});

/**
 * Die Maske einer Position (Regeln oben).
 *
 * @returns {{ mengen: Array<number|null>, bloecke: Array<{
 *   schluessel: string, druck: object, istHauptdruck: boolean,
 *   zeilen: Array<{ schluessel: string, material: object, zellen: Object<string, number>,
 *     indizes: number[], supplier_id, supplier_name, delivery_time_min, delivery_time_max,
 *     angeboten: boolean, istBasis: boolean }>,
 *   angeboten: number, gesamt: number, preise: number }> }}
 *
 * @example
 * // LDPE und HDPE × 1-seitig und unbedruckt × 10.000/20.000 (8 Preiszeilen)
 * preiszeilenGruppen(position, zeilen)
 * // -> { mengen: [10000, 20000], bloecke: [
 * //      { druck: {print_sides: 'one_sided', …}, zeilen: [LDPE {10000: 0, 20000: 1}, HDPE {…: 4, …: 5}], … },
 * //      { druck: {print_sides: 'none', …},      zeilen: [LDPE {…: 2, …: 3},          HDPE {…: 6, …: 7}], … } ] }
 */
export const preiszeilenGruppen = (position, zeilen, { preisFeld = 'purchase_price_per_1000' } = {}) => {
  const kombis = kombinationen(position);
  const hauptdruck = kombis.find((k) => k.ist_hauptdruck) || kombis[0] || {};
  const liste = Array.isArray(zeilen) ? zeilen : [];
  const zugeordnet = liste.map((z) => istObjekt(z) && kombiDerZeile(z, kombis) >= 0);

  // Spalten: die Mengen der Position aufsteigend, dazu verirrte Zeilenmengen
  // (nur zugeordneter Zeilen).
  const mengen = staffelMengen(position);
  liste.forEach((z, i) => {
    const m = zugeordnet[i] ? mengenSchluessel(z?.quantity) : null;
    if (m !== null && !mengen.includes(m)) mengen.push(m);
  });
  mengen.sort((a, b) => a - b);
  if (!mengen.length || liste.some((z, i) => zugeordnet[i] && mengenSchluessel(z?.quantity) === null)) {
    mengen.push(null);
  }

  // Blöcke in der Reihenfolge der Drucke der Kombinationen.
  const bloecke = [];
  const blockFuer = (schluessel, druck) => {
    let block = bloecke.find((b) => b.schluessel === schluessel);
    if (!block) {
      block = {
        schluessel, druck: druckFelder(druck),
        istHauptdruck: schluessel === druckSchluessel(hauptdruck),
        zeilen: [], angeboten: 0, gesamt: 0, preise: 0,
      };
      bloecke.push(block);
    }
    return block;
  };
  kombis.forEach((k) => blockFuer(druckSchluessel(k), k));

  const ohneZuordnung = [];
  liste.forEach((zeile, index) => {
    if (!istObjekt(zeile)) return;
    if (!zugeordnet[index]) {
      ohneZuordnung.push({ index, zeile });
      return;
    }
    const joker = !volleIdentitaet(zeile);
    const block = joker ? blockFuer(druckSchluessel(hauptdruck), hauptdruck)
      : blockFuer(druckSchluessel(zeile), zeile);
    const optik = joker ? optikSchluessel(hauptdruck) : optikSchluessel(zeile);
    const gruppe = JSON.stringify([
      materialSchluessel(zeile), optik, zeile.supplier_id || null,
      zeile.delivery_time_min ?? null, zeile.delivery_time_max ?? null, istAngeboten(zeile),
    ]);
    const spalte = spaltenSchluessel(mengenSchluessel(zeile.quantity));
    let tz = block.zeilen.find((t) => t.gruppe === gruppe && !(spalte in t.zellen));
    if (!tz) {
      tz = {
        gruppe,
        schluessel: `${gruppe}#${block.zeilen.filter((t) => t.gruppe === gruppe).length}`,
        material: {
          material: zeile.material ?? null,
          material_thickness: zeile.material_thickness ?? null,
          material_look: joker ? (hauptdruck.material_look ?? null) : (zeile.material_look ?? null),
          compound_materials: zeile.compound_materials || [],
        },
        zellen: {},
        indizes: [],
        supplier_id: zeile.supplier_id || null,
        supplier_name: zeile.supplier_name || null,
        delivery_time_min: zeile.delivery_time_min ?? null,
        delivery_time_max: zeile.delivery_time_max ?? null,
        angeboten: istAngeboten(zeile),
        istBasis: false,
      };
      block.zeilen.push(tz);
    }
    tz.zellen[spalte] = index;
    tz.indizes.push(index);
    if (zeile.is_base) tz.istBasis = true;
    if (istAngeboten(zeile) && hatPreis(zeile[preisFeld])) block.preise += 1;
  });

  // Blöcke ohne Zeilen (eine Position ohne Zeilen) fallen weg.
  const mitZeilen = bloecke.filter((b) => b.zeilen.length > 0);
  mitZeilen.forEach((b) => {
    b.gesamt = b.zeilen.length;
    b.angeboten = b.zeilen.filter((t) => t.angeboten).length;
  });
  if (ohneZuordnung.length) {
    mitZeilen.push({ schluessel: 'ohne-zuordnung', ohneZuordnung: true, zeilen: ohneZuordnung });
  }
  return { mengen, bloecke: mitZeilen };
};

const mengenListe = (mengen) => mengen
  .map((m) => (m === null ? 'ohne Menge' : m.toLocaleString('de-DE'))).join(', ');

/**
 * Der Hinweis unter einem Druck-Block, je Tabellenzeile verdichtet:
 * „10 Angaben fehlen – ldpe 40 µ: EK (10.000, 25.000, 50.000), Lieferant,
 * Lieferzeit · opp 35 µ: EK (…), Lieferant, Lieferzeit“.
 *
 * **Zählregel**: je angebotener Tabellenzeile jeder fehlende EK einer Menge
 * einzeln, Lieferant und Lieferzeit je **einmal** (sie werden je Zeile einmal
 * eingegeben). Beispiel: zwei Zeilen mit je drei Mengen ohne EK, ohne
 * Lieferant und Lieferzeit = 2 × (3 + 1 + 1) = 10. Ab `max` + 1 betroffenen
 * Tabellenzeilen stehen die ersten `max` da, dann „… und n weitere Zeilen“.
 * `fehlendeAngaben` (Pflichtprüfung) bleibt die vollständige Liste je
 * Preiszeile.
 *
 * Im Angebot (`preisName: 'VK'`, `mitLieferant: false`) zählt nur der fehlende
 * Verkaufspreis: Lieferant und Lieferzeit sind dort keine Pflicht.
 *
 * @returns {{ anzahl: number, text: string } | null} `null`, wenn nichts fehlt
 */
export const fehlendHinweis = (block, zeilen, resolveProperty = (v) => v,
  { max = 3, preisFeld = 'purchase_price_per_1000', preisName = 'EK', mitLieferant = true } = {}) => {
  if (!block || block.ohneZuordnung) return null;
  const liste = Array.isArray(zeilen) ? zeilen : [];
  let anzahl = 0;
  const teile = [];
  block.zeilen.forEach((tz) => {
    if (!tz.angeboten) return;
    const ohneEk = tz.indizes
      .filter((i) => istObjekt(liste[i]) && istAngeboten(liste[i]) && !hatPreis(liste[i][preisFeld]))
      .map((i) => mengenSchluessel(liste[i].quantity))
      .sort((a, b) => (a === null) - (b === null) || (a || 0) - (b || 0));
    const felder = [];
    if (ohneEk.length) felder.push(`${preisName} (${mengenListe(ohneEk)})`);
    if (mitLieferant && !tz.supplier_id) felder.push('Lieferant');
    if (mitLieferant && !tz.delivery_time_min && !tz.delivery_time_max) felder.push('Lieferzeit');
    if (!felder.length) return;
    anzahl += ohneEk.length + felder.length - (ohneEk.length ? 1 : 0);
    teile.push(`${materialText(tz.material, resolveProperty) || 'ohne Material'}: ${felder.join(', ')}`);
  });
  if (!anzahl) return null;
  const sichtbar = teile.slice(0, max).join(' · ');
  const rest = teile.length - max;
  const weitere = rest > 0 ? ` … und ${rest} weitere ${rest === 1 ? 'Zeile' : 'Zeilen'}` : '';
  return {
    anzahl,
    text: `${anzahl} ${anzahl === 1 ? 'Angabe fehlt' : 'Angaben fehlen'} – ${sichtbar}${weitere}`,
  };
};

/** Die Werte einer Tabellenzeile in alle ihre Preiszeilen schreiben. */
export const aufTabellenzeile = (zeilen, tabellenzeile, aenderung) => zeilen.map((z, i) => (
  tabellenzeile.indizes.includes(i) ? { ...z, ...aenderung } : z
));

export default preiszeilenGruppen;
