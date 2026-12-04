import { describe, expect, it } from 'vitest';
import { buildCalcPayload, buildItemCalcDefaults, massFelder, positionsKalkulation } from './calcUtils';

// Kalkulationswerte der Position (2026-12-04): die Maße mit Haken sind die
// eine Quelle für `masse_…`, und der Dialog merkt sich, was geschickt wurde.

const OHNE_REGELN = { materialMappings: [], druckMappings: [], folientypMappings: [] };
const vorgaben = (item, calc, printCosts = []) => buildItemCalcDefaults(item, null, calc, OHNE_REGELN, printCosts, false, {});

describe('Maße mit Haken', () => {
  it('ohne Kalkulation kommen Haken und Zahl aus dem Produkt, auch die Klappe', () => {
    const v = vorgaben({ side_pocket: 80, flap: 30, width: 100 }, null);
    expect([v.seitentasche, v.seitentasche_wert]).toEqual([true, '80']);
    expect([v.klappe, v.klappe_wert]).toEqual([true, '30']);
    expect([v.falten, v.falten_wert]).toEqual([false, '']);
    // kein zweites, verstecktes Maßfeld mehr im Formular
    expect(v).not.toHaveProperty('masse_seitentasche');
    expect(v).not.toHaveProperty('masse_klappe');
    expect(v.masse_breite).toBe(100);
  });

  it('ein abgewählter Haken bleibt beim nächsten Öffnen abgewählt', () => {
    const v = vorgaben({ side_pocket: 80 }, { folientyp: 'FLACHBEUTEL', seitentasche: false, seitentasche_wert: '',
      falten: true, falten_wert: '40' });
    expect(v.seitentasche).toBe(false);
    // die Zahl bleibt als Vorschlag stehen, falls der Haken wieder gesetzt wird
    expect(v.seitentasche_wert).toBe('80');
    expect([v.falten, v.falten_wert]).toEqual([true, '40']);
  });

  it('eine alte Kalkulation ohne Klappe nimmt sie aus dem Produkt', () => {
    const v = vorgaben({ flap: 25 }, { folientyp: 'FLACHBEUTEL', seitentasche: false });
    expect([v.klappe, v.klappe_wert]).toEqual([true, '25']);
  });

  it('masse_… folgt Haken und Zahl, nicht einem alten Wert', () => {
    const calc = { seitentasche: false, seitentasche_wert: '80', masse_seitentasche: 80,
      falten: true, falten_wert: '40', masse_falten: '', klappe: true, klappe_wert: '12.5' };
    expect(massFelder(calc)).toEqual({
      masse_seitentasche: '0', masse_bodenfalte: '0', masse_falten: '40',
      masse_header: '0', masse_breite_unten: '0', masse_klappe: '12,5',
    });
    const payload = buildCalcPayload({ position_number: 1 }, calc);
    expect([payload.masse_seitentasche, payload.masse_falten, payload.masse_klappe]).toEqual(['0', '40', '12,5']);
    expect([payload.seitentasche, payload.seitentasche_wert, payload.falten_wert]).toEqual([false, '0', '40']);
    // die Klappe hat keinen Schalter im Payload - Make kennt nur masse_klappe
    expect(payload).not.toHaveProperty('klappe');
  });
});

describe('Druckkosten', () => {
  const KOSTEN = [{ print_type: 'OHNE', cost: 5 }];
  it('Vorgabe nur, solange nichts gespeichert ist; geleert bleibt geleert', () => {
    expect(vorgaben({}, null, KOSTEN).druckkosten).toBe(5);
    expect(vorgaben({}, { folientyp: 'FLACHBEUTEL', druckkosten: '' }, KOSTEN).druckkosten).toBe('');
    expect(vorgaben({}, { folientyp: 'FLACHBEUTEL', druckkosten: '77' }, KOSTEN).druckkosten).toBe('77');
  });
});

describe('positionsKalkulation – die Werte der Position aus den Zeilen', () => {
  const position = { print_sides: 'one_sided', color_count: '1' };
  const zeile = (id, druck, kalkulation, extra = {}) => ({
    id, material: 'ldpe', material_thickness: 50, quantity: 10000, key_version: 2, print_motif: null,
    ...druck, price_calculation: kalkulation, ...extra });
  const kalk = (werte) => ({ folientyp: 'FLACHBEUTEL', stanzung: 'mit Euroloch', seitentasche: false,
    druck: 'GP-05PP', druckkosten: '33', rpt_druck: 'Ja', material: 'LDPE', menge: 10000,
    eingaben: { material: 'LDPE' }, result: { program: '1' }, _variants: [{}], ...werte });

  it('ohne kalkulierte Zeile nichts', () => {
    expect(positionsKalkulation(position, [])).toBeNull();
    expect(positionsKalkulation(position, [zeile('a', { print_sides: 'one_sided', color_count: '1' }, null)])).toBeNull();
  });

  it('nimmt die Basiszeile mit dem Hauptdruck, ohne Zeilenwerte und Ergebnis', () => {
    const werte = positionsKalkulation(position, [
      zeile('vier', { print_sides: 'two_sided', color_count: '4' }, kalk({ druck: 'AB 2 FARBE', druckkosten: 120 })),
      zeile('haupt', { print_sides: 'one_sided', color_count: '1' }, kalk({}), { is_base: true }),
    ]);
    expect(werte).toEqual({ folientyp: 'FLACHBEUTEL', stanzung: 'mit Euroloch', seitentasche: false,
      druck: 'GP-05PP', druckkosten: '33', rpt_druck: 'Ja' });
  });

  it('nur Zeilen mit eigenem Druck: Druck und Druckkosten kommen nicht von dort', () => {
    const werte = positionsKalkulation(position, [
      zeile('vier', { print_sides: 'two_sided', color_count: '4' }, kalk({ druck: 'AB 2 FARBE', druckkosten: 120 })),
    ]);
    expect(werte).toEqual({ folientyp: 'FLACHBEUTEL', stanzung: 'mit Euroloch', seitentasche: false });
  });

  it('das nächste Öffnen zeigt, was geschickt wurde', () => {
    const zeilen = [zeile('haupt', { print_sides: 'one_sided', color_count: '1' },
      kalk({ masse_breite: '150', falten: true, falten_wert: '40' }), { is_base: true })];
    const v = vorgaben({ side_pocket: 80, width: 100 }, positionsKalkulation(position, zeilen));
    expect([v.stanzung, v.masse_breite, v.seitentasche, v.falten, v.falten_wert])
      .toEqual(['mit Euroloch', '150', false, true, '40']);
  });
});
