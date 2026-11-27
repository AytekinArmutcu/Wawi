import { describe, expect, it } from 'vitest';
import { angebotsMengen, materialSchluessel, staffelnOhnePreis } from './pdfStaffeln';

// Hinweis an der Angebotsposition (CLAUDE.md §5.5i): welche Stückzahlen im
// Angebots-PDF ohne VK stünden. Die Regel steht im Server
// (`pdf_service._angebot_materialien`); hier nur ihr Spiegel für den Hinweis.

const basis = { material: 'hdpe', material_thickness: 78, quantity: 10000, price_per_1000: 19 };

describe('angebotsMengen', () => {
  it('nimmt Menge, Staffeln und Varianten, aufsteigend, ohne Doppelte', () => {
    expect(angebotsMengen({
      quantity: 20000,
      staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }, null],
      variants: [{ quantity: '50000' }, { quantity: 'viel' }],
    })).toEqual([10000, 20000, 50000]);
  });
});

describe('materialSchluessel', () => {
  it('fasst Material, Stärke und Verbund zusammen, ohne Optik', () => {
    expect(materialSchluessel({ material: 'HDPE ', material_thickness: '78', material_look: 'matt' }))
      .toBe(materialSchluessel({ material: 'hdpe', material_thickness: 78 }));
    expect(materialSchluessel({ material: 'pet', material_thickness: 12, compound_materials: [{ material: 'ldpe', thickness: 50 }] }))
      .not.toBe(materialSchluessel({ material: 'pet', material_thickness: 12 }));
  });
});

describe('staffelnOhnePreis', () => {
  it('ohne bepreiste Varianten: Staffeln ohne eigenen Preis, die Basismenge mit dem Positionspreis', () => {
    const item = { ...basis, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }, { quantity: 30000, price_per_1000: 16 }] };
    expect(staffelnOhnePreis(item)).toEqual([{ menge: 20000, material: null }]);
  });

  it('der Verkaufspreis zählt vor dem flachen Feld', () => {
    expect(staffelnOhnePreis({ ...basis, price_per_1000: 0, sales_price_per_1000: 20 })).toEqual([]);
    expect(staffelnOhnePreis({ ...basis, price_per_1000: 0 })).toEqual([{ menge: 10000, material: null }]);
  });

  it('mit bepreisten Varianten je Material, mit Materialnamen', () => {
    const item = {
      ...basis,
      material_alternatives: [{ material: 'ldpe', material_thickness: 80 }, { material: 'pet', material_thickness: 12 }],
      variants: [
        { material: 'hdpe', material_thickness: 78, quantity: 10000, selected_vk_per_1000: 24 },
        { material: 'hdpe', material_thickness: 78, quantity: 20000, selected_vk_per_1000: 22 },
        { material: 'ldpe', material_thickness: 80, quantity: 10000, selected_vk_per_1000: 25 },
        { material: 'ldpe', material_thickness: 80, quantity: 20000 },
        { material: 'pet', material_thickness: 12, quantity: 10000 },
      ],
    };
    const namen = { hdpe: 'HDPE', ldpe: 'LDPE' };
    // PET ohne jeden VK ist eine Text-Alternative und hat keine Preiszeile.
    expect(staffelnOhnePreis(item, (v) => namen[v])).toEqual([{ menge: 20000, material: 'LDPE 80 µ' }]);
  });

  it('das Hauptmaterial ohne eigenen VK nimmt Staffeln und Basispreis', () => {
    const item = {
      ...basis,
      staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
      variants: [{ material: 'ldpe', material_thickness: 80, quantity: 10000, selected_vk_per_1000: 25 },
        { material: 'ldpe', material_thickness: 80, quantity: 20000, selected_vk_per_1000: 23 }],
    };
    expect(staffelnOhnePreis(item)).toEqual([{ menge: 20000, material: 'hdpe 78 µ' }]);
  });

  it('alles bepreist: kein Hinweis', () => {
    expect(staffelnOhnePreis(basis)).toEqual([]);
    expect(staffelnOhnePreis({})).toEqual([]);
  });
});

// Preis je Kombination (Schritt C): Block je Druck wie im PDF, nur angebotene Zeilen.
describe('staffelnOhnePreis – Zeilen mit voller Identität', () => {
  const z = (material, druck, quantity, vk, extra = {}) => ({
    material, material_thickness: 50, print_sides: druck, color_count: druck === 'none' ? null : '2',
    quantity, selected_vk_per_1000: vk, key_version: 2, ...extra,
  });
  const position = (zeilen) => ({
    material: 'ldpe', material_thickness: 50, print_sides: 'one_sided', color_count: '2', quantity: 10000,
    staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
    material_alternatives: [{ material: 'hdpe', material_thickness: 50 }],
    print_alternatives: [{ print_sides: 'none' }], variants: zeilen,
  });

  it('mehrere Drucke: je Block und Material die Mengen ohne VK, mit Druck', () => {
    const zeilen = [z('ldpe', 'one_sided', 10000, 100), z('ldpe', 'one_sided', 20000, 90),
      z('ldpe', 'none', 10000, 80), z('ldpe', 'none', 20000, null),
      z('hdpe', 'one_sided', 10000, null, { is_offered: false }), z('hdpe', 'one_sided', 20000, null, { is_offered: false }),
      z('hdpe', 'none', 10000, 70), z('hdpe', 'none', 20000, 60)];
    expect(staffelnOhnePreis(position(zeilen), (v) => v.toUpperCase(),
      (v, feld) => (feld === 'print_sides' ? '1-seitig' : v)))
      .toEqual([{ menge: 20000, material: 'LDPE 50 µ', druck: 'unbedruckt' }]);
  });

  it('ein Druck angeboten: Aufbau wie bisher, nicht angebotene Materialien zählen nicht', () => {
    const zeilen = [z('ldpe', 'one_sided', 10000, 100), z('ldpe', 'one_sided', 20000, null),
      z('ldpe', 'none', 10000, null, { is_offered: false }), z('ldpe', 'none', 20000, null, { is_offered: false }),
      z('hdpe', 'one_sided', 10000, null, { is_offered: false }), z('hdpe', 'one_sided', 20000, null, { is_offered: false }),
      z('hdpe', 'none', 10000, null, { is_offered: false }), z('hdpe', 'none', 20000, null, { is_offered: false })];
    expect(staffelnOhnePreis(position(zeilen), (v) => v.toUpperCase()))
      .toEqual([{ menge: 20000, material: 'LDPE 50 µ' }]);
  });
});
