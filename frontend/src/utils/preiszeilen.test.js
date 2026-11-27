import { describe, expect, it } from 'vitest';
import { basiszeile, druckPasst, gewaehlteZeile, materialSchluessel, menge } from './preiszeilen';

// Welche Preiszeile gilt (CLAUDE.md §5.4). Spiegel von
// backend/utils/preiszeilen.py; der Vergleich beider Seiten steht in
// backend/tests/test_preiszeilen_gespiegelt.py.

const zeile = (material, material_thickness, quantity, extra = {}) => ({
  material, material_thickness, quantity, ...extra,
});

// Fall aus der Nachstellung: LDPE 50 (Basis) und die Alternative LDPE 30.
const ZEILEN = [
  zeile('ldpe', 50, 10000, { is_base: true, selected_vk_per_1000: 100 }),
  zeile('ldpe', 50, 20000, { selected_vk_per_1000: 90 }),
  zeile('ldpe', 30, 10000, { selected_vk_per_1000: 85 }),
  zeile('ldpe', 30, 20000, { selected_vk_per_1000: 75 }),
];

describe('materialSchluessel', () => {
  it('Name ohne Groß-/Kleinschreibung, Stärke als Zahl, ohne Optik', () => {
    expect(materialSchluessel({ material: ' LDPE ', material_thickness: '50', material_look: 'matt' }))
      .toBe(materialSchluessel({ material: 'ldpe', material_thickness: 50.0 }));
  });

  it('Stärke und Verbund unterscheiden', () => {
    expect(materialSchluessel({ material: 'ldpe', material_thickness: 30 }))
      .not.toBe(materialSchluessel({ material: 'ldpe', material_thickness: 50 }));
    expect(materialSchluessel({ material: 'pet', compound_materials: [{ material: 'pe', thickness: 50 }] }))
      .not.toBe(materialSchluessel({ material: 'pet' }));
  });

  it('leere und 0-Stärke sind dieselbe, Komma bleibt Text', () => {
    expect(materialSchluessel({ material: 'pe', material_thickness: 0 }))
      .toBe(materialSchluessel({ material: 'pe', material_thickness: '' }));
    expect(materialSchluessel({ material: 'pe', material_thickness: '12,5' }))
      .toBe(JSON.stringify(['pe', '12,5', []]));
  });
});

describe('menge', () => {
  it('liest Zahl und Zahlentext, sonst null', () => {
    expect([menge(20000), menge(20000.0), menge('20000'), menge(' 2e4 '), menge('abc'), menge(null), menge(true)])
      .toEqual([20000, 20000, 20000, 20000, null, null, null]);
    expect(menge(0)).toBe(0);
  });
});

describe('gewaehlteZeile', () => {
  it('ohne Freigabe die Basiszeile', () => {
    expect(gewaehlteZeile({ variants: [ZEILEN[1], ZEILEN[0]] })).toBe(ZEILEN[0]);
    expect(basiszeile([ZEILEN[1], ZEILEN[2]])).toBe(ZEILEN[1]);
  });

  it('gleiches Material, andere Stärke: die Zeile der Stärke', () => {
    const position = { material: 'ldpe', material_thickness: 30, selected_quantity: 20000, variants: ZEILEN };
    expect(gewaehlteZeile(position)).toBe(ZEILEN[3]);
  });

  it('Menge als Text, Kommazahl als Menge', () => {
    const position = { material: 'ldpe', material_thickness: 30, selected_quantity: '20000',
      variants: ZEILEN.map((v) => ({ ...v, quantity: String(v.quantity) })) };
    expect(gewaehlteZeile(position).selected_vk_per_1000).toBe(75);
  });

  it('ohne passende Stärke der gleiche Name, sonst die erste der Menge', () => {
    expect(gewaehlteZeile({ material: 'LDPE', material_thickness: 40, selected_quantity: 20000, variants: ZEILEN }))
      .toBe(ZEILEN[1]);
    expect(gewaehlteZeile({ material: 'hdpe', selected_quantity: 20000, variants: ZEILEN })).toBe(ZEILEN[1]);
  });

  it('keine Zeile der Menge: null', () => {
    expect(gewaehlteZeile({ material: 'ldpe', selected_quantity: 15000, variants: ZEILEN })).toBeNull();
    expect(gewaehlteZeile({ selected_quantity: 15000, variants: [] })).toBeNull();
  });

  it('mehrere Lieferanten je Material und Menge: die erste', () => {
    const a = zeile('pe', 50, 5000, { supplier_id: 'A' });
    const b = zeile('pe', 50, 5000, { supplier_id: 'B' });
    expect(gewaehlteZeile({ material: 'pe', material_thickness: 50, selected_quantity: 5000, variants: [a, b] }))
      .toBe(a);
  });

  it('passender Druck vor anderem, Zeile ohne Druck passt immer', () => {
    const anders = zeile('pe', 50, 5000, { print_sides: 'one_sided', color_count: '2' });
    const passend = zeile('pe', 50, 5000, { print_sides: 'two_sided', color_count: 4 });
    const position = { material: 'pe', material_thickness: 50, print_sides: 'two_sided', color_count: '4',
      selected_quantity: 5000 };
    expect(gewaehlteZeile({ ...position, variants: [anders, passend] })).toBe(passend);
    expect(druckPasst(zeile('pe', 50, 5000), position)).toBe(true);
    expect(druckPasst(anders, position)).toBe(false);
  });
});
