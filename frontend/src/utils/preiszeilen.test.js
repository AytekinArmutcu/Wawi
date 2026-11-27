import { describe, expect, it } from 'vitest';
import {
  angeboteneSpezifikation, basiszeile, druckPasst, druckSchluessel, gewaehlteZeile, hauptzeileJeMenge,
  kombiSchluessel, kombinationen, materialSchluessel, menge, mengenSchluessel, optikSchluessel,
  zeilePasst, zeilenSchluessel,
} from './preiszeilen';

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

// Preis je Kombination – Fundament (Schritt A). Python ↔ JS vergleicht
// backend/tests/test_preiszeilen_gespiegelt.py; hier nur das Lesbare.
describe('Schlüssel', () => {
  it('Druck: leer = "none" bzw. "0", Text getrimmt und klein', () => {
    expect(druckSchluessel({ print_sides: 'none', color_count: '0' })).toBe(druckSchluessel({}));
    expect(JSON.parse(druckSchluessel({ print_sides: 'two_sided', color_count: 4, print_motif: ' Logo ' })))
      .toEqual(['two_sided', '4', 'logo']);
  });

  it('Optik gehört zur Kombination, nicht zum Material', () => {
    const a = { material: 'pe', material_thickness: 50, material_look: 'matt' };
    const b = { ...a, material_look: 'Glanz' };
    expect(materialSchluessel(a)).toBe(materialSchluessel(b));
    expect(optikSchluessel(b)).toBe('glanz');
    expect(kombiSchluessel(a)).not.toBe(kombiSchluessel(b));
  });

  it('Menge: null, 0 und Unlesbares sind „ohne Menge“', () => {
    expect(mengenSchluessel(0)).toBeNull();
    expect(mengenSchluessel(null)).toBeNull();
    expect(mengenSchluessel('20000')).toBe(20000);
    expect(zeilenSchluessel({ material: 'pe', quantity: 0 })).toBe(zeilenSchluessel({ material: 'pe' }));
  });
});

describe('zeilePasst', () => {
  const spez = { material: 'pe', material_thickness: 50, print_sides: 'two_sided' };
  it('Altzeile (key_version 1) ist Joker für Optik und Druck', () => {
    expect(zeilePasst({ material: 'pe', material_thickness: 50, quantity: 5000 }, spez, 5000)).toBe(true);
  });
  it('volle Zeile (key_version 2) braucht denselben Druck', () => {
    expect(zeilePasst({ material: 'pe', material_thickness: 50, quantity: 5000, key_version: 2 }, spez, 5000))
      .toBe(false);
  });
  it('ohne Menge passt zu ohne Menge', () => {
    expect(zeilePasst({ material: 'pe', material_thickness: 50, quantity: null }, spez, 0)).toBe(true);
  });
});

describe('kombinationen', () => {
  const position = {
    material: 'ldpe', material_thickness: 50, print_sides: 'one_sided', color_count: '2',
    material_alternatives: [{ material: 'hdpe', material_thickness: 30 }, { material: '' }],
    print_alternatives: [{ print_sides: 'two_sided', color_count: '4' }, {}],
  };
  const kurz = (ks) => ks.map((k) => `${k.material}/${k.print_sides}`);

  it('Material × Druck, Hauptmaterial und Hauptdruck zuerst, leere Alternativen fallen weg', () => {
    const ks = kombinationen(position);
    expect(kurz(ks)).toEqual(['ldpe/one_sided', 'ldpe/two_sided', 'hdpe/one_sided', 'hdpe/two_sided']);
    expect(ks[0]).toMatchObject({ ist_hauptmaterial: true, ist_hauptdruck: true });
    expect(ks[3]).toMatchObject({ ist_hauptmaterial: false, ist_hauptdruck: false });
  });

  it('nach der Freigabe zählt offered_spec – Reihenfolge wie angeboten, ohne Dubletten', () => {
    const freigegeben = {
      ...position, material: 'hdpe', material_thickness: 30, print_sides: 'two_sided', color_count: '4',
      offered_spec: { material: 'ldpe', material_thickness: 50, print_sides: 'one_sided', color_count: '2' },
    };
    expect(kurz(kombinationen(freigegeben))).toEqual(kurz(kombinationen(position)));
    expect(angeboteneSpezifikation(freigegeben).material).toBe('ldpe');
    // ohne offered_spec (Altbestand): die Hauptfelder, die Alternative = Hauptauswahl nur einmal
    expect(kurz(kombinationen({ ...freigegeben, offered_spec: null })))
      .toEqual(['hdpe/two_sided']);
  });
});

describe('gewaehlteZeile mit Druck und is_offered', () => {
  const z = (nr, material, druck, menge, extra = {}) => ({
    nr, material, material_thickness: 50, print_sides: druck, quantity: menge, key_version: 2, ...extra,
  });
  const zeilen = [z(0, 'pe', 'one_sided', 5000, { is_base: true }), z(1, 'pe', 'two_sided', 5000)];

  it('freigegebene Druck-Alternative trifft ihre Zeile', () => {
    expect(gewaehlteZeile({ material: 'pe', material_thickness: 50, print_sides: 'two_sided',
      selected_quantity: 5000, variants: zeilen }).nr).toBe(1);
  });

  it('nicht angebotene Zeilen zählen nicht, auch nicht als Basis', () => {
    const vs = [{ ...zeilen[0], is_offered: false }, zeilen[1]];
    expect(gewaehlteZeile({ variants: vs }).nr).toBe(1);
  });

  it('hauptzeileJeMenge: je Menge die Zeile der Hauptauswahl', () => {
    const position = { material: 'pe', material_thickness: 50, print_sides: 'one_sided',
      variants: [zeilen[1], zeilen[0], z(2, 'pe', 'two_sided', 10000)] };
    expect(hauptzeileJeMenge(position).map(([m, v]) => [m, v.nr])).toEqual([[5000, 0], [10000, 2]]);
  });
});
