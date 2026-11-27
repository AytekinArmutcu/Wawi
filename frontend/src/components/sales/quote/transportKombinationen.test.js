import { describe, expect, it } from 'vitest';
import { gewichtAusArtikel, kombinationen } from './transportKombinationen';

const beutel = {
  position_number: 1, article_name: 'Headerbeutel', weight_per_1000: 5.5, quantity: 10000,
  price_per_1000: 18, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
};

describe('kombinationen', () => {
  it('je Staffelmenge eine Kombination, Gewicht in kg', () => {
    expect(kombinationen([beutel]).map((c) => [c.label, c.gewicht_kg, c.wert_eur])).toEqual([
      ['Pos. 1 – Headerbeutel (10.000 Stk)', 55, 180],
      ['Pos. 1 – Headerbeutel (20.000 Stk)', 110, 360],
    ]);
  });

  it('zwei Positionen mit je zwei Mengen ergeben acht, „Alle“ zuerst', () => {
    const folie = {
      position_number: 2, article_name: 'Folie', weight_per_1000: 2,
      variants: [{ quantity: 5000, selected_vk_per_1000: 40 }, { quantity: 8000 }],
    };
    const combos = kombinationen([beutel, folie]);
    expect(combos).toHaveLength(8);
    expect(combos[0]).toMatchObject({ label: 'Alle: Pos. 1 (10.000) + Pos. 2 (5.000)', isAll: true, gewicht_kg: 65, wert_eur: 380 });
    expect(combos.slice(4).every((c) => c.isSingle)).toBe(true);
  });

  it('verändert die Positionen nicht', () => {
    const items = [{ ...beutel }];
    kombinationen(items);
    expect(items[0]).toEqual(beutel);
  });
});

describe('gewichtAusArtikel', () => {
  const artikel = { weight_per_1000: 9, variants: [{ id: 'a' }, { id: 'b', weight_per_1000: 4 }, { id: 'c', weight_per_1000: 7 }] };
  it('eigene Variante, erste mit Gewicht, dann Produkt', () => {
    expect(gewichtAusArtikel({ variant_id: 'c' }, artikel)).toBe(7);
    expect(gewichtAusArtikel({ variant_id: 'a' }, artikel)).toBe(4);
    expect(gewichtAusArtikel({}, { weight_per_1000: 9 })).toBe(9);
    expect(gewichtAusArtikel({ weight_per_1000: 3 }, artikel)).toBe(3);
  });
});

// Preis je Kombination (Schritt C): je Menge die Zeile der Hauptauswahl, nur angebotene.
describe('kombinationen – Hauptauswahl je Menge', () => {
  const z = (material, druck, quantity, vk, extra = {}) => ({
    material, material_thickness: 50, print_sides: druck, color_count: '2', quantity,
    selected_vk_per_1000: vk, key_version: 2, ...extra,
  });
  it('nimmt die Zeile der Hauptauswahl, auch wenn sie nicht vorn steht', () => {
    const pos = {
      position_number: 1, article_name: 'Beutel', weight_per_1000: 0,
      material: 'ldpe', material_thickness: 50, print_sides: 'one_sided', color_count: '2', quantity: 10000,
      print_alternatives: [{ print_sides: 'two_sided', color_count: '2' }],
      variants: [z('ldpe', 'two_sided', 10000, 120), z('ldpe', 'one_sided', 10000, 100),
        z('ldpe', 'one_sided', 20000, 90, { is_offered: false }), z('ldpe', 'two_sided', 20000, 80)],
    };
    expect(kombinationen([pos]).map((c) => [c.label, c.wert_eur])).toEqual([
      ['Pos. 1 – Beutel (10.000 Stk)', 1000],
      ['Pos. 1 – Beutel (20.000 Stk)', 1600],          // Hauptauswahl nicht angeboten: erste angebotene
    ]);
  });
});
