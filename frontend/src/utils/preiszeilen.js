/**
 * Welche Preiszeile gilt (seit 2026-11-27, CLAUDE.md §5.4).
 *
 * Spiegel von `backend/utils/preiszeilen.py` – die Regel steht dort im
 * Modul-Docstring, `backend/tests/test_preiszeilen_gespiegelt.py` schickt
 * dieselben Fälle durch beide Seiten. Änderungen immer beidseitig.
 *
 * Kurz:
 * - `materialSchluessel`: Material (klein, getrimmt) + Stärke als Zahl
 *   (Text nur, wenn keine Zahl; leer/0 = keine) + Verbund in Reihenfolge,
 *   ohne Optik. Als JSON-Text, damit er sich vergleichen lässt.
 * - `gewaehlteZeile`: ohne Freigabe die Basiszeile (`is_base`, sonst die
 *   erste); mit Freigabe unter den Zeilen der Menge `selected_quantity`
 *   (als Zahl verglichen) zuerst die mit dem Materialschlüssel der Position,
 *   sonst die mit gleichem Materialnamen, sonst alle; darin die erste mit
 *   passendem Druck (Zeile ohne Druckfelder passt immer), sonst die erste.
 *   Keine Zeile der Menge: `null`.
 *
 * Keine Importe: die Spiegeltests laden die Datei direkt in Node.
 */

// Eine Dezimalzahl als Text – dieselbe Lesart wie `utils/pricing.stueckzahl`.
const DEZIMALZAHL = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;

/** Die Druckfelder einer Zeile, die die Auswahl kennt. */
export const DRUCKFELDER = ['print_sides', 'color_count'];

const zahl = (wert) => {
  let n;
  if (typeof wert === 'number') n = wert;
  else if (typeof wert === 'string' && DEZIMALZAHL.test(wert.trim())) n = Number(wert.trim());
  else return null;
  return Number.isFinite(n) ? n : null;
};

const dicke = (wert) => {
  const n = zahl(wert);
  if (n != null) return n || null;
  return wert == null ? null : (String(wert).trim() || null);
};

const name = (wert) => String(wert || '').trim().toLowerCase();

const istObjekt = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

/** Material + Stärke + Verbund als vergleichbarer Text. */
export const materialSchluessel = (quelle) => {
  const q = istObjekt(quelle) ? quelle : {};
  return JSON.stringify([
    name(q.material),
    dicke(q.material_thickness),
    (Array.isArray(q.compound_materials) ? q.compound_materials : [])
      .filter((v) => istObjekt(v) && v.material && v.thickness)
      .map((v) => [name(v.material), dicke(v.thickness)]),
  ]);
};

/** Eine Menge als ganze Zahl (abgeschnitten); unlesbar: `null`, 0 bleibt 0. */
export const menge = (wert) => {
  const n = zahl(wert);
  return n == null ? null : (Math.trunc(n) || 0);
};

/** Die Preiszeilen einer Position (nur Objekte). */
export const zeilen = (position) => (
  istObjekt(position) && Array.isArray(position.variants)
    ? position.variants.filter(istObjekt) : []
);

/** Die Basiszeile (`is_base`), sonst die erste; `null` ohne Zeilen. */
export const basiszeile = (varianten) => {
  const vs = (Array.isArray(varianten) ? varianten : []).filter(istObjekt);
  if (!vs.length) return null;
  return vs.find((v) => v.is_base) || vs[0];
};

/** `selected_quantity` als Menge – `null`, wenn leer oder keine Zahl. */
export const freigegebeneMenge = (position) => {
  if (!istObjekt(position)) return null;
  const roh = position.selected_quantity;
  if (roh === null || roh === undefined || roh === '') return null;
  return menge(roh);
};

const druckText = (wert) => {
  if (wert === null || wert === undefined) return null;
  const text = String(wert).trim();
  return text || null;
};

/** Passt der Druck der Zeile zur Position? Ohne Druckfelder immer. */
export const druckPasst = (zeile, position) => DRUCKFELDER.every((feld) => {
  const wert = druckText(zeile[feld]);
  return wert === null || wert === druckText(position[feld]);
});

/** Die geltende Preiszeile der Position (Regel oben), sonst `null`. */
export const gewaehlteZeile = (position) => {
  const vs = zeilen(position);
  if (!vs.length) return null;
  const ziel = freigegebeneMenge(position);
  if (ziel === null) return basiszeile(vs);

  const passend = vs.filter((v) => menge(v.quantity) === ziel);
  if (!passend.length) return null;

  const schluessel = materialSchluessel(position);
  let stufe = passend.filter((v) => materialSchluessel(v) === schluessel);
  if (!stufe.length) {
    const n = name(position.material);
    stufe = passend.filter((v) => n && name(v.material) === n);
  }
  if (!stufe.length) stufe = passend;
  return stufe.find((v) => druckPasst(v, position)) || stufe[0];
};
