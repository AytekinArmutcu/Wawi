/**
 * Preiszeilen einer Position erzeugen und abgleichen (Preis je Kombination,
 * Schritt B, CLAUDE.md §5.1b/§5.4). Ohne React, ohne Datenbank.
 *
 * Eine Preiszeile (`item.variants[i]`) gilt für **Material × Druck × Menge**:
 * Hauptauswahl und `material_alternatives` × Hauptdruck und
 * `print_alternatives` (`utils/preiszeilen.kombinationen`, eine Stelle) ×
 * Mengen (`quantity` und `staffed_prices`). Template-Alternativen erzeugen
 * keine Zeilen. Bis 2026-11-27 bauten `generateVariants` und
 * `variantenZuStaffeln` je eine eigene Fassung – nur Material × Menge, mit
 * eigenen Schlüsseln aus Material und Stärke; eine Druck-Alternative bekam nie
 * eine Zeile, eine neue Material-Alternative keine, sobald schon Zeilen
 * gespeichert waren.
 *
 * `preiszeilenDerPosition(position, bestand, resolveProperty, optionen)`:
 * - **Zeilensatz** = Kombinationen (in Anzeigereihenfolge) × Mengen (in der
 *   Reihenfolge `quantity`, dann Staffeln). Ohne Menge je Kombination **eine**
 *   Zeile mit `quantity: null`.
 * - **Wiedererkennen**: eine Bestandszeile gehört zu der Kombination, zu der
 *   sie nach `utils/preiszeilen` passt. Eine Altzeile (`key_version` 1, Optik
 *   und Druck als Joker) gehört zur **Hauptauswahl** für Optik und Druck ihres
 *   Materials (der ersten Kombination mit ihrem Materialschlüssel).
 * - Eine Bestandszeile **ohne passende Kombination** (entfernte Alternative,
 *   geänderte Stärke, Kalkulationsnamen aus Altdaten) geht nicht verloren: sie
 *   bleibt **unverändert** (Identität, Preise, `key_version`, `id`, `label`)
 *   am Ende des Satzes, mit `is_offered: false` und `is_base: false` - eine
 *   „nicht zugeordnete“ Zeile. Die Maske zeigt sie in einem eigenen Block, wo
 *   man sie entfernen kann (`istZugeordnet`). Das Angebotsformular
 *   (`generateVariants`, `nichtZugeordnete: false`) lässt sie weg: sein
 *   Bestand ist ein Cache aller je gesehenen Zeilen.
 * - Je Kombination bilden die Bestandszeilen **Lieferanten-Gruppen** (je
 *   `supplier_id`, Reihenfolge des ersten Auftretens; mehrere Lieferanten
 *   derselben Kombination und Menge bleiben alle erhalten). Je Gruppe und
 *   Menge bleiben die Zeilen der Menge – mit EK, Lieferant, Lieferzeit, VK,
 *   Kalkulation, `is_offered`, `id`, Transportzeiten. Fehlt die Menge, entsteht
 *   eine Zeile **ohne Preis**, die Lieferant, Lieferzeit und `is_offered` der
 *   Gruppe übernimmt (die Maske führt sie je Tabellenzeile einmal, §1 Punkt 6
 *   des Plans); EK, VK, Kalkulation und Transportzeiten nie.
 * - **Erste Mengen** (seit Schritt C, gilt für Einkaufsanfrage und Angebot):
 *   Hat eine Gruppe eine Zeile **ohne Menge** und bekommt die Position
 *   Mengen, geht diese Zeile mit **allen** Werten (EK, VK, Kalkulation,
 *   Lieferant, Lieferzeit, Transportzeiten, `is_offered`, `id`) auf die Zeile
 *   der **Basismenge** (`quantity` der Position, sonst die erste Staffel)
 *   derselben Kombination über – sofern es dort noch keine Zeile gibt. Die
 *   übrigen Mengen erben wie oben nur Lieferant, Lieferzeit und
 *   `is_offered`. Die Zeile ohne Menge entfällt. Anlass: ein Angebot aus
 *   einer Einkaufsanfrage ohne Menge trägt Zeilen ohne Menge mit EK und VK;
 *   die Menge wird erst im Angebot eingetragen, und dabei durfte der Preis
 *   nicht verloren gehen.
 * - Behaltene Zeilen werden auf `key_version: 2` gehoben: Material, Stärke,
 *   Optik, Verbund und Druck der Kombination stehen an der Zeile.
 * - `is_base` genau an der ersten Zeile Hauptmaterial × Hauptdruck ×
 *   Basismenge (ohne Menge: der Hauptkombination), `label` über
 *   `variantenLabel`.
 * - **Wann es Zeilen gibt**: sobald es mehr als eine Kombination **oder** mehr
 *   als eine Menge gibt. Eine einzelne Kombination mit höchstens einer Menge
 *   bleibt ohne Zeilen (flache Positionsfelder) – außer, es gibt schon
 *   Bestandszeilen und `optionen.nurMitAuswahl` ist nicht gesetzt: dann
 *   bleibt (wie bis 2026-11-27 beim Streichen der Staffeln) die Zeile der
 *   verbliebenen Menge stehen. `generateVariants` (Angebotsformular,
 *   Vorschau) setzt `nurMitAuswahl`.
 *
 * Schlüssel kommen ausschließlich aus `utils/preiszeilen` – keine eigene
 * Schlüsselbildung (Sucher `tests/test_preiszeilen_erzeugen_sucher.py`).
 */
import {
  kombiDerZeile, kombinationen, materialSchluessel, mengenSchluessel, optikSchluessel,
  druckSchluessel,
} from '../../utils/preiszeilen';

const istObjekt = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

const PUNKTZAHL = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/;

/** Mengen der Position als Zahlen: `quantity` zuerst, dann die Staffeln,
 *  ohne Dubletten und ohne Werte ≤ 0. */
export const staffelMengen = (position) => {
  const mengen = [];
  const dazu = (wert) => {
    const n = mengenSchluessel(wert);
    if (n !== null && n > 0 && !mengen.includes(n)) mengen.push(n);
  };
  dazu(position?.quantity);
  (position?.staffed_prices || []).forEach((sp) => dazu(sp?.quantity));
  return mengen;
};

// ── Werte an der Zeile ────────────────────────────────────────────────────
// Leer wird `null`; eine Stärke als Punktzahl-Text wird Zahl (der Schlüssel
// liest beides gleich), alles andere bleibt, wie es an der Position steht -
// sonst passte die Zeile beim nächsten Abgleich nicht mehr zu ihr.

const leerAlsNull = (wert) => (wert === undefined || wert === null
  || (typeof wert === 'string' && !wert.trim()) ? null : wert);

const staerke = (wert) => {
  const w = leerAlsNull(wert);
  if (typeof w === 'string' && PUNKTZAHL.test(w.trim())) return Number(w.trim());
  return w;
};

// Die Farbanzahl ist im Modell Text (`ItemVariant.color_count: str`).
const text = (wert) => {
  const w = leerAlsNull(wert);
  return w === null ? null : String(w);
};

/** Die Identität einer Kombination, wie sie an der Zeile steht. */
const identitaet = (kombi) => ({
  material: leerAlsNull(kombi.material),
  material_thickness: staerke(kombi.material_thickness),
  material_look: leerAlsNull(kombi.material_look),
  compound_materials: Array.isArray(kombi.compound_materials) ? kombi.compound_materials : [],
  print_sides: leerAlsNull(kombi.print_sides),
  color_count: text(kombi.color_count),
  print_motif: leerAlsNull(kombi.print_motif),
});

// ── Beschriftung ──────────────────────────────────────────────────────────

const ohneAufloesen = (v) => v;

const istZahl = (n) => typeof n === 'number' && Number.isFinite(n);

/** „LDPE 50 µ“, mit Optik „LDPE 50 µ / transparent“, Verbund „ / PET 12 µ“. */
export const materialText = (quelle, resolveProperty = ohneAufloesen, { mitOptik = true } = {}) => {
  const q = istObjekt(quelle) ? quelle : {};
  const name = q.material ? (resolveProperty(q.material, 'material') || '') : '';
  const dicke = q.material_thickness ? ` ${q.material_thickness} µ` : '';
  const basis = `${name}${dicke}`.trim();
  const optik = mitOptik && q.material_look ? resolveProperty(q.material_look, 'material_look') : '';
  const verbund = (Array.isArray(q.compound_materials) ? q.compound_materials : [])
    .filter((cm) => istObjekt(cm) && cm.material && cm.thickness)
    .map((cm) => `${resolveProperty(cm.material, 'material')} ${cm.thickness} µ`);
  return [basis, optik, ...verbund].filter(Boolean).join(' / ');
};

/** „2-seitig / 4 Farben / Motiv: …“, ohne Druck „unbedruckt“. */
export const druckText = (quelle, resolveProperty = ohneAufloesen) => {
  const q = istObjekt(quelle) ? quelle : {};
  const seiten = q.print_sides && q.print_sides !== 'none' ? q.print_sides : null;
  if (!seiten && String(q.print_sides || '') === 'none') return 'unbedruckt';
  const farben = q.color_count !== null && q.color_count !== undefined
    && String(q.color_count).trim() && String(q.color_count) !== '0' ? q.color_count : null;
  const teile = [
    seiten ? resolveProperty(seiten, 'print_sides') : null,
    farben ? resolveProperty(String(farben), 'color_count') : null,
    q.print_motif ? `Motiv: ${resolveProperty(q.print_motif, 'print_motif')}` : null,
  ].filter(Boolean);
  return teile.length ? teile.join(' / ') : 'unbedruckt';
};

/** „10.000 Stk“, ohne Menge „ohne Menge“. */
export const mengenText = (menge) => (istZahl(menge) && menge > 0
  ? `${menge.toLocaleString('de-DE')} Stk` : 'ohne Menge');

/** Woran sich die Kombinationen und Mengen einer Position unterscheiden. */
export const unterscheidung = (kombis, mengen) => {
  const materialien = new Set(kombis.map(materialSchluessel));
  const materialOptik = new Set(kombis.map((k) => JSON.stringify([materialSchluessel(k), optikSchluessel(k)])));
  return {
    material: materialien.size > 1,
    optik: materialOptik.size > materialien.size,
    druck: new Set(kombis.map(druckSchluessel)).size > 1,
    menge: mengen.length > 1,
  };
};

/**
 * Beschriftung einer Preiszeile: Material samt Stärke und Verbund, wenn es
 * mehrere Materialien gibt (mit Optik, wenn die Optik Kombinationen
 * unterscheidet), der Druck, wenn es mehrere Drucke gibt, die Menge, wenn es
 * mehrere Mengen gibt; Teile mit „ – “ verbunden. Unterscheidet nichts, leer.
 *
 * @param {object} zeile          Kombination oder Preiszeile
 * @param {number|null} menge     die Menge der Zeile
 * @param {object} unterschiede   `unterscheidung(...)`
 */
export const variantenLabel = (zeile, menge, unterschiede, resolveProperty = ohneAufloesen) => {
  const u = unterschiede || {};
  const teile = [];
  if (u.material || u.optik) teile.push(materialText(zeile, resolveProperty, { mitOptik: !!u.optik }));
  if (u.druck) teile.push(druckText(zeile, resolveProperty));
  if (u.menge) teile.push(mengenText(menge));
  return teile.filter(Boolean).join(' – ');
};

// ── Abgleich ──────────────────────────────────────────────────────────────

/** Zu welcher Kombination gehört eine Bestandszeile? Stelle oder -1.
 *  Eine Altzeile (Joker) gehört zur Hauptauswahl ihres Materials, also zur
 *  ersten Kombination mit ihrem Materialschlüssel – die Regel steht in
 *  `utils/preiszeilen.kombiDerZeile` (Spiegel von `kombi_der_zeile`). */
export { kombiDerZeile };

/** Passt die Zeile zu einer Kombination der Position? */
export const istZugeordnet = (zeile, position) => kombiDerZeile(zeile, kombinationen(position)) >= 0;

const LEERE_PREISE = {
  purchase_price_per_1000: null,
  selected_vk_per_1000: null,
  supplier_delivery_time_min: null,
  supplier_delivery_time_max: null,
  price_calculation: null,
};

const neueZeile = (kombi, menge, vorlage) => ({
  id: undefined,
  ...identitaet(kombi),
  quantity: menge,
  is_base: false,
  label: '',
  is_offered: vorlage ? vorlage.is_offered !== false : true,
  key_version: 2,
  supplier_id: vorlage?.supplier_id || null,
  supplier_name: vorlage?.supplier_name || null,
  delivery_time_min: vorlage?.delivery_time_min ?? null,
  delivery_time_max: vorlage?.delivery_time_max ?? null,
  ...LEERE_PREISE,
});

const behalteneZeile = (zeile, kombi, menge) => ({
  ...zeile,
  ...identitaet(kombi),
  quantity: menge,
  is_offered: zeile.is_offered !== false,
  key_version: 2,
});

/**
 * Der abgeglichene Zeilensatz einer Position (Regeln oben).
 *
 * @param {object} position          Position mit Spezifikation, Alternativen und Mengen
 * @param {Array}  bestand           gespeicherte Zeilen (oder Cache), darf leer sein
 * @param {Function} resolveProperty beschriftet Material, Optik und Druck
 * @param {{nurMitAuswahl?: boolean, nichtZugeordnete?: boolean}} optionen
 * @returns {Array} die Zeilen; `[]`, wenn die Position keine braucht
 *
 * @example
 * preiszeilenDerPosition({
 *   material: 'ldpe', material_thickness: 50, print_sides: 'one_sided', color_count: '2',
 *   material_alternatives: [{ material: 'hdpe', material_thickness: 30 }],
 *   print_alternatives: [{ print_sides: 'none' }],
 *   quantity: 10000, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
 * }, [])
 * // -> 8 Zeilen: LDPE×1-seitig×10.000 (is_base), LDPE×1-seitig×20.000,
 * //    LDPE×unbedruckt×10.000, …, HDPE×unbedruckt×20.000 - alle key_version 2
 */
export const preiszeilenDerPosition = (position, bestand = [], resolveProperty = ohneAufloesen,
  { nurMitAuswahl = false, nichtZugeordnete = true } = {}) => {
  const p = istObjekt(position) ? position : {};
  const kombis = kombinationen(p);
  const mengen = staffelMengen(p);
  const vorhanden = (Array.isArray(bestand) ? bestand : []).filter(istObjekt);

  const ohneAuswahl = kombis.length <= 1 && mengen.length <= 1;
  if (ohneAuswahl && (nurMitAuswahl || vorhanden.length === 0)) return [];

  // Bestandszeilen je Kombination, dort je Lieferant gruppiert.
  const gruppenJeKombi = kombis.map(() => []);
  const ohneZuordnung = [];
  vorhanden.forEach((zeile) => {
    const k = kombiDerZeile(zeile, kombis);
    if (k < 0) {
      ohneZuordnung.push(zeile);
      return;
    }
    const gruppen = gruppenJeKombi[k];
    const lieferant = zeile.supplier_id || '';
    let gruppe = gruppen.find((g) => g.lieferant === lieferant);
    if (!gruppe) {
      gruppe = { lieferant, zeilen: [] };
      gruppen.push(gruppe);
    }
    gruppe.zeilen.push(zeile);
  });

  const spalten = mengen.length ? mengen : [null];
  const u = unterscheidung(kombis, mengen);
  const basisMenge = mengen.length ? mengen[0] : null;
  let basisGesetzt = false;

  const aus = [];
  kombis.forEach((kombi, k) => {
    const gruppen = gruppenJeKombi[k].length ? gruppenJeKombi[k] : [{ lieferant: '', zeilen: [] }];
    gruppen.forEach(({ zeilen }) => {
      // Vorlage für neue Mengen: eine Zeile ohne Menge, sonst die erste.
      const ohneMenge = zeilen.find((z) => mengenSchluessel(z.quantity) === null) || null;
      const vorlage = ohneMenge || zeilen[0] || null;
      spalten.forEach((menge) => {
        const passend = zeilen.filter((z) => mengenSchluessel(z.quantity) === menge);
        let neue;
        if (passend.length) neue = passend.map((z) => behalteneZeile(z, kombi, menge));
        // Erste Mengen: die Zeile ohne Menge wird die Zeile der Basismenge.
        else if (ohneMenge && menge !== null && menge === basisMenge) neue = [behalteneZeile(ohneMenge, kombi, menge)];
        else neue = [neueZeile(kombi, menge, vorlage)];
        neue.forEach((zeile) => {
          const istBasis = !basisGesetzt && kombi.ist_hauptmaterial && kombi.ist_hauptdruck
            && menge === basisMenge;
          if (istBasis) basisGesetzt = true;
          aus.push({
            ...zeile,
            is_base: istBasis,
            label: variantenLabel(zeile, menge, u, resolveProperty),
          });
        });
      });
    });
  });
  // Nicht zugeordnete Zeilen: unverändert ans Ende, nie angeboten.
  if (nichtZugeordnete) {
    ohneZuordnung.forEach((zeile) => aus.push({ ...zeile, is_offered: false, is_base: false }));
  }
  return aus;
};

// ── Vergleich ─────────────────────────────────────────────────────────────

const sortiert = (wert) => {
  if (Array.isArray(wert)) return wert.map(sortiert);
  if (!istObjekt(wert)) return wert === undefined ? null : wert;
  const aus = {};
  Object.keys(wert).sort().forEach((k) => {
    if (wert[k] !== undefined) aus[k] = sortiert(wert[k]);
  });
  return aus;
};

/** Zwei Zeilensätze inhaltlich gleich (Reihenfolge der Schlüssel egal,
 *  `undefined` wie nicht gesetzt)? */
export const gleicheZeilen = (a, b) => JSON.stringify(sortiert(a || [])) === JSON.stringify(sortiert(b || []));

export default preiszeilenDerPosition;
