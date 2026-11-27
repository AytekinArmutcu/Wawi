/**
 * Welche Preiszeile gilt (seit 2026-11-27, CLAUDE.md §5.4).
 *
 * Spiegel von `backend/utils/preiszeilen.py` – die Regeln stehen dort im
 * Modul-Docstring, `backend/tests/test_preiszeilen_gespiegelt.py` schickt
 * dieselben Fälle durch beide Seiten. Änderungen immer beidseitig.
 *
 * Kurz:
 * - Schlüssel als JSON-Text (vergleichbar), Textteile getrimmt und klein,
 *   eine ganze Zahl als Zahl wie ihr Text ("2"):
 *   `materialSchluessel` (Material + Stärke als Zahl + Verbund, ohne Optik),
 *   `optikSchluessel` (reiner Text), `druckSchluessel` (Seiten – leer =
 *   "none" –, Farbanzahl – leer = "0" –, Motiv), `kombiSchluessel`
 *   (Material + Optik + Druck), `zeilenSchluessel` (dazu die Menge,
 *   `mengenSchluessel`: null, 0 und Unlesbares = „ohne Menge“ = null).
 * - `zeilePasst`: Material gleich; Optik und Druck gleich oder die Zeile ist
 *   `key_version` 1 (Joker); Menge gleich.
 * - `angeboteneSpezifikation`: `offered_spec` über den Hauptfeldern.
 * - `kombinationen`: Material × Druck in Anzeigereihenfolge aus der
 *   angebotenen Spezifikation, ohne Dubletten.
 * - `gewaehlteZeile`: nur angebotene Zeilen (`is_offered` nicht false); ohne
 *   Freigabe die Basiszeile (`is_base`, sonst die erste); mit Freigabe unter
 *   den Zeilen der Menge `selected_quantity` zuerst die nach `zeilePasst`
 *   passenden, sonst die mit gleichem Materialnamen, sonst alle; darin die
 *   erste mit passendem Druck (`key_version` 2: Optik und Druck gleich,
 *   Altzeile: `druckPasst`), sonst die erste. Keine Zeile der Menge: `null`.
 *   `gewaehlteZeileMitStufe` nennt dazu die Stufe ('basis', 'genau',
 *   'material', 'menge').
 * - `hauptzeileJeMenge`: `[[menge, zeile], …]`, je Menge die Zeile der
 *   Hauptauswahl, sonst die erste angebotene der Menge.
 * - `kombiDerZeile`: Stelle der Kombination einer Zeile (volle Identität:
 *   gleicher Kombischlüssel; Altzeile: erste Kombination ihres Materials),
 *   sonst -1.
 * - `angebotsbasis`: vor der Freigabe – unter den angebotenen Zeilen die mit
 *   `is_base`, sonst die der Hauptauswahl mit der Basismenge, sonst die erste.
 *
 * Keine Importe: die Spiegeltests laden die Datei direkt in Node.
 */

// Eine Dezimalzahl als Text – dieselbe Lesart wie `utils/pricing.stueckzahl`.
const DEZIMALZAHL = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;

/** Die Druckfelder, die die **alte** Rangfolge (`druckPasst`) kennt. */
export const DRUCKFELDER = ['print_sides', 'color_count'];

/** Materialteil, Druckteil und alle sieben Spezifikationsfelder. */
export const MATERIALFELDER = ['material', 'material_thickness', 'material_look', 'compound_materials'];
export const DRUCKTEIL = ['print_sides', 'color_count', 'print_motif'];
export const SPEZ_FELDER = [...MATERIALFELDER, ...DRUCKTEIL];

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

const objekt = (v) => (istObjekt(v) ? v : {});

const leer = (wert) => wert === null || wert === undefined
  || (typeof wert === 'string' && !wert.trim());

const hat = (o, feld) => Object.prototype.hasOwnProperty.call(o, feld);

// Ein Teil von Optik- oder Druckschlüssel: getrimmt, klein, null -> "".
const schluesseltext = (wert) => {
  if (wert === null || wert === undefined) return '';
  return String(wert).trim().toLowerCase();
};

const materialTeile = (quelle) => {
  const q = objekt(quelle);
  return [
    name(q.material),
    dicke(q.material_thickness),
    (Array.isArray(q.compound_materials) ? q.compound_materials : [])
      .filter((v) => istObjekt(v) && v.material && v.thickness)
      .map((v) => [name(v.material), dicke(v.thickness)]),
  ];
};

const druckTeile = (quelle) => {
  const q = objekt(quelle);
  const seiten = schluesseltext(q.print_sides);
  // Ausdrücklich „kein Druck“ ist ein Druck: stehengebliebene Farbanzahl und
  // Motiv zählen dann nicht (wie `druck_schluessel` im Backend).
  if (seiten === 'none') return ['', '', ''];
  const farben = schluesseltext(q.color_count);
  return [seiten, farben === '0' ? '' : farben, schluesseltext(q.print_motif)];
};

/** Material + Stärke + Verbund als vergleichbarer Text. */
export const materialSchluessel = (quelle) => JSON.stringify(materialTeile(quelle));

/** Die Optik (`material_look`) als Text, leer = "". */
export const optikSchluessel = (quelle) => schluesseltext(objekt(quelle).material_look);

/** `[druckseiten, farbanzahl, motiv]` als Text; "none" und "0" wie leer. */
export const druckSchluessel = (quelle) => JSON.stringify(druckTeile(quelle));

const kombiTeile = (quelle) => [materialTeile(quelle), optikSchluessel(quelle), druckTeile(quelle)];

/** Material + Optik + Druck, ohne Menge. */
export const kombiSchluessel = (quelle) => JSON.stringify(kombiTeile(quelle));

/** Eine Menge als ganze Zahl (abgeschnitten); unlesbar: `null`, 0 bleibt 0. */
export const menge = (wert) => {
  const n = zahl(wert);
  return n == null ? null : (Math.trunc(n) || 0);
};

/** Menge für den Zeilenschlüssel: null, 0 und Unlesbares = „ohne Menge“ (null). */
export const mengenSchluessel = (wert) => menge(wert) || null;

/** Kombination + Menge. */
export const zeilenSchluessel = (zeile) => JSON.stringify(
  [...kombiTeile(zeile), mengenSchluessel(objekt(zeile).quantity)],
);

/** `key_version` 2 und mehr: Optik und Druck sind verbindlich, sonst Joker. */
export const volleIdentitaet = (zeile) => (zahl(objekt(zeile).key_version) || 0) >= 2;

/** Nur ausdrücklich `is_offered: false` heißt „nicht angeboten“. */
export const istAngeboten = (zeile) => objekt(zeile).is_offered !== false;

/** Passt die Zeile zu Spezifikation und Menge? */
export const zeilePasst = (zeile, spezifikation, stueckzahl = null) => {
  if (!istObjekt(zeile)) return false;
  const spez = objekt(spezifikation);
  if (materialSchluessel(zeile) !== materialSchluessel(spez)) return false;
  if (volleIdentitaet(zeile) && (optikSchluessel(zeile) !== optikSchluessel(spez)
      || druckSchluessel(zeile) !== druckSchluessel(spez))) return false;
  return mengenSchluessel(zeile.quantity) === mengenSchluessel(stueckzahl);
};

/** Die sieben Spezifikationsfelder, wie angeboten: `offered_spec` über den Hauptfeldern. */
export const angeboteneSpezifikation = (position) => {
  const p = objekt(position);
  const angebot = objekt(p.offered_spec);
  return Object.fromEntries(SPEZ_FELDER.map((feld) => [
    feld, hat(angebot, feld) ? (angebot[feld] ?? null) : (p[feld] ?? null),
  ]));
};

const auswahl = (quelle, felder) => Object.fromEntries(felder.map((f) => [f, quelle[f] ?? null]));

/** Material × Druck der Position in Anzeigereihenfolge (Regel oben). */
export const kombinationen = (position) => {
  const p = objekt(position);
  const spez = angeboteneSpezifikation(p);

  const materialien = [[auswahl(spez, MATERIALFELDER), true]];
  (Array.isArray(p.material_alternatives) ? p.material_alternatives : []).forEach((alt) => {
    if (istObjekt(alt) && !leer(alt.material)) materialien.push([auswahl(alt, MATERIALFELDER), false]);
  });

  const drucke = [[auswahl(spez, DRUCKTEIL), true]];
  (Array.isArray(p.print_alternatives) ? p.print_alternatives : []).forEach((alt) => {
    if (istObjekt(alt) && !DRUCKTEIL.every((f) => leer(alt[f]))) drucke.push([auswahl(alt, DRUCKTEIL), false]);
  });

  const aus = [];
  const gesehen = new Set();
  materialien.forEach(([material, istHauptmaterial]) => {
    drucke.forEach(([druck, istHauptdruck]) => {
      const kombi = { ...material, ...druck };
      const schluessel = kombiSchluessel(kombi);
      if (gesehen.has(schluessel)) return;
      gesehen.add(schluessel);
      aus.push({ ...kombi, ist_hauptmaterial: istHauptmaterial, ist_hauptdruck: istHauptdruck });
    });
  });
  return aus;
};

/** Die Preiszeilen einer Position (nur Objekte). */
export const zeilen = (position) => (
  istObjekt(position) && Array.isArray(position.variants)
    ? position.variants.filter(istObjekt) : []
);

/** Die Preiszeilen ohne die ausdrücklich nicht angebotenen. */
export const angeboteneZeilen = (position) => zeilen(position).filter(istAngeboten);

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

/** Die alte Druckregel (nur noch Altzeilen): ohne Druckfelder passt immer. */
export const druckPasst = (zeile, position) => DRUCKFELDER.every((feld) => {
  const wert = druckText(zeile[feld]);
  return wert === null || wert === druckText(position[feld]);
});

const passtBesser = (zeile, position) => (volleIdentitaet(zeile)
  ? optikSchluessel(zeile) === optikSchluessel(position)
    && druckSchluessel(zeile) === druckSchluessel(position)
  : druckPasst(zeile, position));

/**
 * `[stufe, zeile]` – die Zeile wie `gewaehlteZeile`, dazu, wie sie gefunden
 * wurde: 'basis' (ohne Freigabe), 'genau' (passt zu den Hauptfeldern),
 * 'material' (Rückfall gleicher Materialname), 'menge' (Rückfall irgendeine
 * Zeile der Menge); `[null, null]` ohne Zeile. Die Freigabe verlangt bei
 * Zeilen voller Identität 'genau'.
 */
export const gewaehlteZeileMitStufe = (position) => {
  const vs = angeboteneZeilen(position);
  if (!vs.length) return [null, null];
  const ziel = freigegebeneMenge(position);
  if (ziel === null) return ['basis', basiszeile(vs)];

  const passend = vs.filter((v) => menge(v.quantity) === ziel);
  if (!passend.length) return [null, null];

  let art = 'genau';
  let stufe = passend.filter((v) => zeilePasst(v, position, ziel));
  if (!stufe.length) {
    art = 'material';
    const n = name(position.material);
    stufe = passend.filter((v) => n && name(v.material) === n);
  }
  if (!stufe.length) {
    art = 'menge';
    stufe = passend;
  }
  return [art, stufe.find((v) => passtBesser(v, position)) || stufe[0]];
};

/** Die geltende Preiszeile der Position (Regel oben), sonst `null`. */
export const gewaehlteZeile = (position) => gewaehlteZeileMitStufe(position)[1];

/** `[[menge, zeile], …]` – je Menge die Zeile der Hauptauswahl, sonst die erste der Menge. */
export const hauptzeileJeMenge = (position) => {
  const vs = angeboteneZeilen(position);
  const spez = angeboteneSpezifikation(position);
  const mengen = [];
  vs.forEach((v) => {
    const m = mengenSchluessel(v.quantity);
    if (!mengen.includes(m)) mengen.push(m);
  });
  return mengen.map((m) => {
    const derMenge = vs.filter((v) => mengenSchluessel(v.quantity) === m);
    return [m, derMenge.find((v) => zeilePasst(v, spez, m)) || derMenge[0]];
  });
};

/** Stelle der Kombination, zu der die Zeile gehört, sonst -1. */
export const kombiDerZeile = (zeile, kombis) => {
  if (!istObjekt(zeile)) return -1;
  const liste = Array.isArray(kombis) ? kombis : [];
  if (volleIdentitaet(zeile)) {
    const k = kombiSchluessel(zeile);
    return liste.findIndex((kombi) => kombiSchluessel(kombi) === k);
  }
  const m = materialSchluessel(zeile);
  return liste.findIndex((kombi) => materialSchluessel(kombi) === m);
};

/** Die Basiszeile unter den angebotenen Zeilen (Regel oben), sonst `null`. */
export const angebotsbasis = (position) => {
  const vs = angeboteneZeilen(position);
  if (!vs.length) return null;
  const markiert = vs.find((v) => v.is_base);
  if (markiert) return markiert;
  const spez = angeboteneSpezifikation(position);
  const basismenge = mengenSchluessel(objekt(position).quantity);
  return vs.find((v) => zeilePasst(v, spez, basismenge)) || vs[0];
};
