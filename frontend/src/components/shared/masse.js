/**
 * Breite und Länge als Text, ohne Strich als Ersatz (seit 2026-11-26,
 * CLAUDE.md §5.1a, §7).
 *
 * - beide da: „400 x 300 mm“
 * - nur die Breite (Meterware, Folie auf Rolle): „Breite 400 mm“
 * - nur die Länge: „Länge 300 mm“
 * - keins: leer
 *
 * Vorher stand „400 x - mm“. Gespiegelt in `backend/utils/format.masse_text`
 * (dort auch Englisch und Türkisch für die Belege); beide liefern für dieselben
 * Eingaben denselben deutschen Text, `backend/tests/test_masse_text.py` ruft
 * beide Seiten auf. Ohne Importe, damit Node die Datei direkt laden kann.
 */

/** Eine Dezimalzahl, wie Pythons `float()` sie aus einem Text liest. */
const DEZIMALZAHL = /^\s*[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?\s*$/;

const alsZahl = (wert) => {
  if (typeof wert === 'number') return wert;
  if (typeof wert === 'boolean') return wert ? 1 : 0;
  if (typeof wert === 'string' && DEZIMALZAHL.test(wert)) return Number(wert);
  return null;
};

/**
 * Wie `utils/format.masszahl`: „89.0“ → „89“, 12.5 → „12,5“, höchstens drei
 * Nachkommastellen; Text, der keine Zahl ist, bleibt; null und '' werden leer.
 * Ein exakter Gleichstand in der vierten Stelle geht wie in Python zur geraden
 * Ziffer (0,0625 → „0,062“).
 */
export const masszahl = (wert) => {
  if (wert === null || wert === undefined || wert === '') return '';
  const zahl = alsZahl(wert);
  if (zahl === null || !Number.isFinite(zahl)) return String(wert);
  if (Number.isInteger(zahl)) return String(zahl);
  let text = zahl.toFixed(3);
  const n4 = Math.round(zahl * 10000);
  // Exakt darstellbar ist N/10000 nur, wenn N durch 5^4 teilbar ist.
  if (n4 % 625 === 0 && Math.abs(n4) % 10 === 5 && n4 / 10000 === zahl) {
    const vorzeichen = Math.sign(n4);
    let n3 = (n4 - 5 * vorzeichen) / 10;
    if (n3 % 2 !== 0) n3 += vorzeichen;
    text = (n3 / 1000).toFixed(3);
  }
  return text.replace(/0+$/, '').replace(/\.$/, '').replace('.', ',');
};

/** Kein Maß: null/undefined, leerer oder leerer Text, 0. */
export const massFehlt = (wert) => {
  if (wert === null || wert === undefined) return true;
  if (typeof wert === 'string' && !wert.trim()) return true;
  const zahl = alsZahl(wert);
  return zahl !== null && zahl === 0;
};

/**
 * „400 x 300 mm“, „Breite 400 mm“, „Länge 300 mm“ oder ''.
 * Optionen: `trenner` (Vorgabe ' x '; einige Übersichten zeigen ' × '),
 * `einheit` (Vorgabe 'mm'; '' lässt sie weg), `zahl` (Vorgabe `masszahl`).
 */
export const masseText = (breite, laenge, { trenner = ' x ', einheit = 'mm', zahl = masszahl } = {}) => {
  const hatBreite = !massFehlt(breite);
  const hatLaenge = !massFehlt(laenge);
  let text;
  if (hatBreite && hatLaenge) text = `${zahl(breite)}${trenner}${zahl(laenge)}`;
  else if (hatBreite) text = `Breite ${zahl(breite)}`;
  else if (hatLaenge) text = `Länge ${zahl(laenge)}`;
  else return '';
  return einheit ? `${text} ${einheit}` : text;
};
