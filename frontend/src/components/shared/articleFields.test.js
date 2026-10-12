import { describe, expect, it } from 'vitest';
import { neuePosition, staffelnBereinigt } from './articleFields';
import { generateVariants } from '../purchase/inquiry/VariantsTable';

const BEUTEL = { id: 'a1', name: 'Flachbeutel', has_material: true, has_printing: true };
const FORM = { width: '200', length: '300', material: 'pe', material_thickness: '50' };

describe('staffelnBereinigt', () => {
  it('nimmt ganze Mengen über 0, jede einmal, mit optionalem VK', () => {
    expect(staffelnBereinigt([
      { quantity: '10000', price_per_1000: '52,5' },
      { quantity: '' },
      { quantity: '10000', price_per_1000: '99' },
      { quantity: '20000', price_per_1000: '' },
    ])).toEqual([
      { quantity: 10000, price_per_1000: 52.5 },
      { quantity: 20000, price_per_1000: null },
    ]);
  });
});

describe('neuePosition mit Staffeln', () => {
  const staffeln = [
    { quantity: '10000', price_per_1000: '52,5' },
    { quantity: '20000', price_per_1000: '48' },
  ];

  it('baut dieselben Varianten wie das Neuanlage-Formular, dazu den VK', () => {
    const pos = neuePosition({ id: 'p', positionNumber: 1, article: BEUTEL, form: FORM, staffeln });
    const vergleich = generateVariants(pos, (v) => v, []).map((v) => {
      const { id, ...rest } = v;
      return rest;
    });
    expect(pos.variants.map((v) => ({ ...v, selected_vk_per_1000: null }))).toEqual(vergleich);
    expect(pos.variants.map((v) => v.selected_vk_per_1000)).toEqual([52.5, 48]);
    expect(pos.staffed_prices).toEqual([{ quantity: 10000 }, { quantity: 20000 }]);
  });

  it('eine Menge bleibt ohne Staffeln und Varianten', () => {
    const pos = neuePosition({ id: 'p', positionNumber: 1, article: BEUTEL, form: FORM, staffeln: [staffeln[0]] });
    expect(pos.quantity).toBe(10000);
    expect(pos.price_per_1000).toBe(52.5);
    expect(pos.staffed_prices).toEqual([]);
    expect(pos.variants).toBeUndefined();
  });
});
