/**
 * Freigabe einer Angebotsposition (Preis je Kombination, Schritt D,
 * CLAUDE.md §5.1/§5.4) – ohne React, von `ApprovalModal` aufgerufen.
 *
 * Ausgangspunkt ist immer das **Angebotene**: `utils/preiszeilen
 * .angeboteneSpezifikation` (`offered_spec` über den Hauptfeldern). „Original“
 * heißt die angebotene Hauptauswahl, auch bei einer erneuten Freigabe.
 *
 * Zwei Arten zu wählen:
 * - **Zellenwahl** (`zellenwahl(position)`): die Position hat Preiszeilen, alle
 *   mit voller Identität (`key_version` 2). Gewählt wird eine Zelle der Maske –
 *   eine angebotene Zeile mit VK und Menge (`waehlbar`); daraus ergeben sich
 *   Material, Optik, Verbund, Druck und Menge (`auswahlDerZeile`).
 * - **Auswahllisten** (alles andere: keine Zeilen, Altbestand mit Zeilen ohne
 *   volle Identität, Freigaben vor Schritt D mit gewählter Alternative ohne
 *   `offered_spec`): Material- und Druck-Alternative als Stelle in
 *   `material_alternatives`/`print_alternatives` (-1 = Original) und die Menge
 *   – wie bisher.
 *
 * `freigabePosition(position, auswahl)` baut daraus die Position, die
 * gespeichert wird:
 * - freigegeben: die gewählte Spezifikation in den Hauptfeldern (AB,
 *   Bestellung, Rechnung, Laufzettel, Artikel und Klischee-Faktor lesen sie
 *   dort), `selected_quantity`, `selected_material_alt`, `selected_print_alt`
 *   (Stelle der Alternative über die Schlüssel aus `utils/preiszeilen`, -1 =
 *   Original) und **einmalig** `offered_spec` = die Hauptauswahl vor dem
 *   Überschreiben. Steht schon eines, bleibt es. Nicht geschrieben wird es,
 *   wo die angebotene Hauptauswahl nicht mehr bekannt ist (Freigabe vor
 *   Schritt D mit Alternative) oder Altzeilen (`key_version` 1) es später in
 *   den Abgleich der Detailseite brächten (`quote/zeilenAbgleich`): dort
 *   entstünden für die gewählte Alternative neue Zeilen ohne Preis.
 * - abgewählt (`freigeben: false`): kein `offered_spec`, keine überschriebenen
 *   Hauptfelder; trägt die Position schon ein `offered_spec`, kommt die
 *   angebotene Hauptauswahl zurück (Alternativen -1).
 * - Template-Alternativen werden wie bisher aufgelöst (`templateWerte`, sonst
 *   `primary`).
 */
import {
  DRUCKTEIL, SPEZ_FELDER, angeboteneSpezifikation, angebotsbasis, druckSchluessel,
  freigegebeneMenge, gewaehlteZeileMitStufe, istAngeboten, kombiDerZeile, kombinationen,
  materialSchluessel, mengenSchluessel, optikSchluessel, volleIdentitaet, zeilen,
} from '../../../utils/preiszeilen';

const istObjekt = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

const stelle = (wert) => (Number.isInteger(wert) ? wert : -1);

const vk = (zeile) => {
  const n = Number(zeile?.selected_vk_per_1000);
  return Number.isFinite(n) ? n : 0;
};

/** Die sieben Spezifikationsfelder, Verbund immer als Liste. */
const spezifikation = (quelle) => {
  const spez = Object.fromEntries(SPEZ_FELDER.map((f) => [f, quelle?.[f] ?? null]));
  if (!Array.isArray(spez.compound_materials)) spez.compound_materials = [];
  return spez;
};

/** Freigabe vor Schritt D mit gewählter Alternative, ohne `offered_spec`:
 *  die angebotene Hauptauswahl steht nirgends mehr. */
export const altfreigabe = (position) => istObjekt(position)
  && freigegebeneMenge(position) !== null && !istObjekt(position.offered_spec)
  && (stelle(position.selected_material_alt) >= 0 || stelle(position.selected_print_alt) >= 0);

/** Wird diese Position in der Maske gewählt (statt über Auswahllisten)? */
export const zellenwahl = (position) => {
  if (!istObjekt(position) || position.is_stock_item) return false;
  const zs = zeilen(position);
  return zs.length > 0 && zs.every(volleIdentitaet) && !altfreigabe(position);
};

const zeileAn = (position, index) => (
  Array.isArray(position?.variants) ? position.variants[index] : undefined);

/** Ist die Zeile an `index` wählbar? Angeboten, mit Menge, mit VK > 0 und
 *  einer Kombination der Position zugeordnet. */
export const waehlbar = (position, index) => {
  const zeile = zeileAn(position, index);
  if (!istObjekt(zeile) || !istAngeboten(zeile)) return false;
  if (mengenSchluessel(zeile.quantity) === null || !(vk(zeile) > 0)) return false;
  return kombiDerZeile(zeile, kombinationen(position)) >= 0;
};

/**
 * Die vorbelegte Zelle (Stelle in `variants`) oder `null`: bei einer
 * erneuten Freigabe die bisher gewählte Zeile (nur, wenn sie genau passt),
 * sonst die Basiszeile des Angebots (`angebotsbasis`), sonst die erste
 * wählbare.
 */
export const vorbelegteZeile = (position) => {
  if (!zellenwahl(position)) return null;
  const kandidaten = [];
  if (freigegebeneMenge(position) !== null) {
    const [stufe, zeile] = gewaehlteZeileMitStufe(position);
    if (stufe === 'genau') kandidaten.push(zeile);
  }
  kandidaten.push(angebotsbasis(position));
  for (const zeile of kandidaten) {
    const i = zeile ? position.variants.indexOf(zeile) : -1;
    if (i >= 0 && waehlbar(position, i)) return i;
  }
  const i = position.variants.findIndex((_, k) => waehlbar(position, k));
  return i >= 0 ? i : null;
};

const alternativeStelle = (liste, passt) => (Array.isArray(liste) ? liste : [])
  .findIndex((a) => istObjekt(a) && passt(a));

/**
 * Was die Zeile an `index` auswählt: `{ materialAlt, druckAlt, menge,
 * spezifikation }` – Stellen der Alternativen (-1 = Original), Menge der
 * Zeile, die sieben Felder ihrer Kombination. `null`, wenn die Zeile keiner
 * Kombination zugeordnet ist.
 */
export const auswahlDerZeile = (position, index) => {
  const zeile = zeileAn(position, index);
  if (!istObjekt(zeile)) return null;
  const kombis = kombinationen(position);
  const kombi = kombis[kombiDerZeile(zeile, kombis)];
  if (!kombi) return null;
  const materialAlt = kombi.ist_hauptmaterial ? -1 : alternativeStelle(
    position.material_alternatives,
    (a) => materialSchluessel(a) === materialSchluessel(kombi) && optikSchluessel(a) === optikSchluessel(kombi),
  );
  const druckAlt = kombi.ist_hauptdruck ? -1 : alternativeStelle(
    position.print_alternatives, (a) => druckSchluessel(a) === druckSchluessel(kombi),
  );
  return { materialAlt, druckAlt, menge: mengenSchluessel(zeile.quantity), spezifikation: spezifikation(kombi) };
};

/** Die Spezifikation aus den Auswahllisten: das Angebotene, darüber die
 *  gesetzten Felder der gewählten Alternativen (wie bis 2026-11-27). */
const spezifikationAusListen = (position, materialAlt, druckAlt) => {
  const spez = spezifikation(angeboteneSpezifikation(position));
  const mat = (position.material_alternatives || [])[materialAlt];
  if (materialAlt >= 0 && istObjekt(mat)) {
    ['material', 'material_thickness', 'material_look'].forEach((f) => {
      if (mat[f] !== undefined) spez[f] = mat[f];
    });
    if (Array.isArray(mat.compound_materials)) spez.compound_materials = mat.compound_materials;
  }
  const druck = (position.print_alternatives || [])[druckAlt];
  if (druckAlt >= 0 && istObjekt(druck)) {
    DRUCKTEIL.forEach((f) => { if (druck[f] !== undefined) spez[f] = druck[f]; });
  }
  return spez;
};

/** Wird `offered_spec` bei dieser Freigabe geschrieben? (Regel oben) */
const sichertAngebot = (position) => !istObjekt(position.offered_spec)
  && !altfreigabe(position) && !zeilen(position).some((z) => !volleIdentitaet(z));

const templateAufgeloest = (position, templateWerte) => {
  const aus = {};
  Object.entries(position.template_values || {}).forEach(([k, v]) => {
    aus[k] = istObjekt(v) && 'primary' in v
      ? (templateWerte?.[k] !== undefined ? templateWerte[k] : v.primary)
      : v;
  });
  return aus;
};

/**
 * Die Position, wie sie mit der Freigabe gespeichert wird (Regeln oben).
 *
 * @param {object} position  die Angebotsposition
 * @param {object} auswahl   `{ freigeben = true, zeilenIndex, materialAlt = -1,
 *   druckAlt = -1, menge, templateWerte = {} }` – mit `zeilenIndex` (Zellenwahl)
 *   zählen Alternativen und Menge der Zeile, nicht die übergebenen.
 * @returns {object} neue Position (die übergebene bleibt unverändert)
 *
 * @example
 * // LDPE 50 / 2-farbig angeboten, Zelle HDPE 30 × 1-farbig × 20.000 gewählt
 * freigabePosition(position, { zeilenIndex: 7 })
 * // -> { ...position, material: 'hdpe', material_thickness: 30, color_count: '1', …,
 * //      approved: true, selected_quantity: 20000, selected_material_alt: 0,
 * //      selected_print_alt: 0, offered_spec: { material: 'ldpe', material_thickness: 50,
 * //      color_count: '2', … } }
 */
export const freigabePosition = (position, auswahl = {}) => {
  const { freigeben = true, zeilenIndex = null, templateWerte = {} } = auswahl;
  let materialAlt = stelle(auswahl.materialAlt);
  let druckAlt = stelle(auswahl.druckAlt);
  let { menge } = auswahl;
  const template_values = templateAufgeloest(position, templateWerte);
  const vorgabeMenge = position.selected_quantity || position.quantity;

  if (!freigeben) {
    const angeboten = istObjekt(position.offered_spec);
    return {
      ...position,
      ...(angeboten ? spezifikation(angeboteneSpezifikation(position)) : {}),
      approved: false,
      selected_quantity: menge ?? vorgabeMenge,
      selected_material_alt: angeboten ? -1 : stelle(position.selected_material_alt),
      selected_print_alt: angeboten ? -1 : stelle(position.selected_print_alt),
      template_values,
    };
  }

  let spez = null;
  if (zeilenIndex !== null && zeilenIndex !== undefined) {
    const ausZeile = auswahlDerZeile(position, zeilenIndex);
    if (ausZeile) {
      ({ materialAlt, druckAlt, menge, spezifikation: spez } = ausZeile);
    }
  }
  if (!spez) spez = spezifikationAusListen(position, materialAlt, druckAlt);

  return {
    ...position,
    ...(sichertAngebot(position) ? { offered_spec: spezifikation(position) } : {}),
    ...spez,
    approved: true,
    selected_quantity: menge ?? vorgabeMenge,
    selected_material_alt: materialAlt,
    selected_print_alt: druckAlt,
    template_values,
  };
};

export default freigabePosition;
