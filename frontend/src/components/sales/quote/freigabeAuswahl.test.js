import { describe, expect, it } from 'vitest';
import {
  altfreigabe, auswahlDerZeile, freigabePosition, vorbelegteZeile, waehlbar, zellenwahl,
} from './freigabeAuswahl';
import { preiszeilenDerPosition } from '../../shared/preiszeilenErzeugen';
import { gewaehlteZeileMitStufe } from '../../../utils/preiszeilen';

// Freigabe Material × Druck × Menge (Preis je Kombination, Schritt D).

const ANGEBOTEN = {
  material: 'ldpe', material_thickness: 50, material_look: 'transparent', compound_materials: [],
  print_sides: 'one_sided', color_count: '1', print_motif: null,
};

/** LDPE 50 transparent (+ Optik matt) und HDPE 30 × 1-farbig und 2-farbig ×
 *  10.000/20.000; HDPE × 2-farbig nicht angeboten, LDPE matt × 2-farbig ×
 *  10.000 ohne VK. */
const position = () => {
  const p = {
    id: 'p1', position_number: 1, quantity: 10000,
    staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
    ...ANGEBOTEN,
    material_alternatives: [
      { material: 'hdpe', material_thickness: 30 },
      { material: 'ldpe', material_thickness: 50, material_look: 'matt' },
    ],
    print_alternatives: [{ print_sides: 'one_sided', color_count: '2' }],
    template_values: { griff: { primary: 'a', alternatives: ['b'] }, farbe: 'rot' },
  };
  const zeilen = preiszeilenDerPosition(p, []);
  zeilen.forEach((z, i) => {
    z.selected_vk_per_1000 = 100 + i;
    z.purchase_price_per_1000 = 50 + i;
    if (z.material === 'hdpe' && z.color_count === '2') z.is_offered = false;
    if (z.material_look === 'matt' && z.color_count === '2' && z.quantity === 10000) z.selected_vk_per_1000 = null;
  });
  return { ...p, variants: zeilen };
};

const finde = (p, pruefen) => p.variants.findIndex(pruefen);

describe('freigabeAuswahl – Zellen', () => {
  it('Zellenwahl nur mit Zeilen voller Identität', () => {
    expect(zellenwahl(position())).toBe(true);
    expect(zellenwahl({ variants: [] })).toBe(false);
    const alt = position();
    alt.variants[0] = { ...alt.variants[0], key_version: 1 };
    expect(zellenwahl(alt)).toBe(false);
    expect(zellenwahl({ ...position(), is_stock_item: true })).toBe(false);
  });

  it('wählbar sind nur angebotene Zeilen mit VK und Menge', () => {
    const p = position();
    const hdpe2 = finde(p, (z) => z.material === 'hdpe' && z.color_count === '2');
    const ohneVk = finde(p, (z) => z.material_look === 'matt' && z.color_count === '2' && z.quantity === 10000);
    const ok = finde(p, (z) => z.material === 'hdpe' && z.color_count === '1' && z.quantity === 20000);
    expect(waehlbar(p, hdpe2)).toBe(false);
    expect(waehlbar(p, ohneVk)).toBe(false);
    expect(waehlbar(p, ok)).toBe(true);
    expect(waehlbar(p, 99)).toBe(false);
  });

  it('Auswahl aus einer Zeile: Stellen der Alternativen über die Schlüssel', () => {
    const p = position();
    const i = finde(p, (z) => z.material === 'ldpe' && z.material_look === 'matt' && z.color_count === '2'
      && z.quantity === 20000);
    const a = auswahlDerZeile(p, i);
    expect(a).toMatchObject({ materialAlt: 1, druckAlt: 0, menge: 20000 });
    expect(a.spezifikation).toMatchObject({ material: 'ldpe', material_look: 'matt', color_count: '2' });
    const basis = finde(p, (z) => z.is_base);
    expect(auswahlDerZeile(p, basis)).toMatchObject({ materialAlt: -1, druckAlt: -1, menge: 10000 });
  });

  it('vorbelegt ist die Basiszeile, bei erneuter Freigabe die bisherige', () => {
    const p = position();
    expect(vorbelegteZeile(p)).toBe(finde(p, (z) => z.is_base));
    const i = finde(p, (z) => z.material === 'hdpe' && z.quantity === 20000 && z.color_count === '1');
    const freigegeben = freigabePosition(p, { zeilenIndex: i });
    expect(vorbelegteZeile(freigegeben)).toBe(i);
  });
});

describe('freigabeAuswahl – freigabePosition', () => {
  it('Alternative × Druck-Alternative × zweite Menge', () => {
    const p = position();
    const i = finde(p, (z) => z.material === 'ldpe' && z.material_look === 'matt' && z.color_count === '2'
      && z.quantity === 20000);
    const neu = freigabePosition(p, { zeilenIndex: i, templateWerte: { griff: 'b' } });
    expect(neu).toMatchObject({
      material: 'ldpe', material_thickness: 50, material_look: 'matt', color_count: '2',
      print_sides: 'one_sided', approved: true, selected_quantity: 20000,
      selected_material_alt: 1, selected_print_alt: 0,
      template_values: { griff: 'b', farbe: 'rot' },
    });
    expect(neu.offered_spec).toEqual(ANGEBOTEN);
    expect(gewaehlteZeileMitStufe(neu)).toEqual(['genau', neu.variants[i]]);
    expect(p.material_look).toBe('transparent');                       // unverändert
  });

  it('erneute Freigabe startet vom Original, „Original“ stellt es wieder her', () => {
    const p = position();
    const i = finde(p, (z) => z.material === 'hdpe' && z.color_count === '1' && z.quantity === 20000);
    const erst = freigabePosition(p, { zeilenIndex: i });
    expect(erst.material).toBe('hdpe');
    // Zurück auf Entwurf, neue Wahl: das gespeicherte offered_spec bleibt
    const basis = finde(erst, (z) => z.is_base);
    const zweit = freigabePosition(erst, { zeilenIndex: basis });
    expect(zweit.offered_spec).toBe(erst.offered_spec);
    expect(zweit).toMatchObject({ ...ANGEBOTEN, selected_material_alt: -1, selected_print_alt: -1,
      selected_quantity: 10000 });
    // Auswahllisten: „Original“ = offered_spec, nicht die Hauptfelder
    const liste = freigabePosition({ ...erst, variants: [] }, { materialAlt: -1, druckAlt: -1, menge: 10000 });
    expect(liste).toMatchObject(ANGEBOTEN);
  });

  it('abgewählt: kein offered_spec, Hauptfelder bleiben', () => {
    const p = position();
    const aus = freigabePosition(p, { freigeben: false, zeilenIndex: 3 });
    expect(aus.approved).toBe(false);
    expect(aus.offered_spec).toBeUndefined();
    expect(aus.material).toBe('ldpe');
    expect(aus.selected_material_alt).toBe(-1);
    // mit offered_spec: zurück zum Angebotenen
    const erst = freigabePosition(p, { zeilenIndex: finde(p, (z) => z.material === 'hdpe' && z.color_count === '1') });
    const wieder = freigabePosition(erst, { freigeben: false });
    expect(wieder).toMatchObject({ ...ANGEBOTEN, approved: false, selected_material_alt: -1 });
  });

  it('ohne Zeilen: Auswahllisten wie bisher, offered_spec einmalig', () => {
    const p = { ...position(), variants: [] };
    const neu = freigabePosition(p, { materialAlt: 0, druckAlt: 0, menge: 20000 });
    expect(neu).toMatchObject({ material: 'hdpe', material_thickness: 30, material_look: 'transparent',
      color_count: '2', selected_quantity: 20000, selected_material_alt: 0, selected_print_alt: 0 });
    expect(neu.offered_spec).toEqual(ANGEBOTEN);
  });

  it('Altbestand mit Altzeilen: kein offered_spec (sonst neue leere Zeilen beim Abgleich)', () => {
    const p = { ...position(), variants: [{ material: 'ldpe', material_thickness: 50, quantity: 10000,
      selected_vk_per_1000: 90 }] };
    expect(zellenwahl(p)).toBe(false);
    const neu = freigabePosition(p, { druckAlt: 0, menge: 10000 });
    expect(neu.color_count).toBe('2');
    expect(neu.offered_spec).toBeUndefined();
  });

  it('Freigabe vor Schritt D mit Alternative: Auswahllisten, kein offered_spec', () => {
    const p = { ...position(), material: 'hdpe', material_thickness: 30, selected_quantity: 10000,
      selected_material_alt: 0 };
    expect(altfreigabe(p)).toBe(true);
    expect(zellenwahl(p)).toBe(false);
    expect(freigabePosition(p, { materialAlt: 0, menge: 10000 }).offered_spec).toBeUndefined();
  });

  it('Verbund bleibt eine Liste', () => {
    const p = { ...position(), compound_materials: undefined, variants: [] };
    const neu = freigabePosition(p, {});
    expect(neu.compound_materials).toEqual([]);
    expect(neu.offered_spec.compound_materials).toEqual([]);
  });
});
