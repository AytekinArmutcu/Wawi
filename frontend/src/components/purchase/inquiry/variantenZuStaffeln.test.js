import { describe, expect, it } from 'vitest';
import { generateVariants } from './VariantsTable';
import { staffelMengen, variantenZuStaffeln } from './variantenZuStaffeln';

const aufloesen = (wert) => ({ ldpe: 'LDPE', hdpe: 'HDPE' }[wert] || wert);

/** Position mit Basismaterial LDPE 50 µ und Alternative HDPE 30 µ. */
const position = (staffeln, extra = {}) => ({
  material: 'ldpe', material_thickness: 50, compound_materials: [],
  material_alternatives: [{ material: 'hdpe', material_thickness: 30 }],
  quantity: staffeln[0], staffed_prices: staffeln.map((quantity) => ({ quantity })),
  ...extra,
});

/** Varianten wie aus `generateVariants`, mit Lieferant und Preisen je Menge. */
const mitPreisen = (pos) => generateVariants(pos, aufloesen, []).map((v) => ({
  ...v,
  id: `${v.material}-${v.quantity}`,
  supplier_id: v.material === 'ldpe' ? 'lief-a' : 'lief-b',
  supplier_name: v.material === 'ldpe' ? 'Lieferant A' : 'Lieferant B',
  purchase_price_per_1000: v.quantity / 100,
  delivery_time_min: 4, delivery_time_max: 6,
  price_calculation: { result: { ek: v.quantity / 100 } },
}));

const mengenUndMaterial = (variants) => variants.map((v) => `${v.material}:${v.quantity}`);

describe('staffelMengen', () => {
  it('quantity zuerst, dann die Staffeln, ohne Dubletten und Leerwerte', () => {
    expect(staffelMengen({ quantity: 1000, staffed_prices: [{ quantity: '1000' }, { quantity: '' }, { quantity: 5000 }] }))
      .toEqual([1000, 5000]);
  });
});

describe('variantenZuStaffeln', () => {
  it('passt alles, kommt die Position unverändert zurück', () => {
    const alt = position([1000, 5000]);
    const pos = { ...alt, variants: mitPreisen(alt) };
    expect(variantenZuStaffeln(pos, aufloesen)).toBe(pos);
  });

  it('eine gestrichene Staffel nimmt ihre Varianten mit', () => {
    const alt = position([1000, 5000, 10000]);
    const pos = { ...position([1000, 10000]), variants: mitPreisen(alt) };
    const { variants } = variantenZuStaffeln(pos, aufloesen);
    expect(mengenUndMaterial(variants)).toEqual(['ldpe:1000', 'ldpe:10000', 'hdpe:1000', 'hdpe:10000']);
  });

  it('unveränderte Varianten behalten Preise, Lieferzeit, Kalkulation und ID', () => {
    const alt = position([1000, 5000, 10000]);
    const vorher = mitPreisen(alt);
    const pos = { ...position([1000, 10000]), variants: vorher };
    const { variants } = variantenZuStaffeln(pos, aufloesen);
    const ldpe1000 = variants.find((v) => v.material === 'ldpe' && v.quantity === 1000);
    const original = vorher.find((v) => v.material === 'ldpe' && v.quantity === 1000);
    expect(ldpe1000).toMatchObject({
      id: original.id, purchase_price_per_1000: 10, delivery_time_min: 4, delivery_time_max: 6,
      price_calculation: original.price_calculation, supplier_id: 'lief-a',
    });
  });

  it('eine neue Staffel bekommt Varianten je Kombination, mit Lieferant und Lieferzeit, ohne Preis', () => {
    const alt = position([1000, 5000]);
    const pos = { ...position([1000, 5000, 20000]), variants: mitPreisen(alt) };
    const { variants } = variantenZuStaffeln(pos, aufloesen);
    expect(mengenUndMaterial(variants))
      .toEqual(['ldpe:1000', 'ldpe:5000', 'ldpe:20000', 'hdpe:1000', 'hdpe:5000', 'hdpe:20000']);
    const neu = variants.filter((v) => v.quantity === 20000);
    expect(neu).toHaveLength(2);
    neu.forEach((v) => {
      expect(v.id).toBeUndefined();
      expect(v.purchase_price_per_1000).toBeNull();
      expect(v.selected_vk_per_1000).toBeNull();
      // Lieferzeit gilt seit 2026-11-27 je Zeile der Maske (Material × Druck),
      // also für alle Mengen: die neue Menge übernimmt sie.
      expect(v.delivery_time_min).toBe(4);
      expect(v.delivery_time_max).toBe(6);
      expect(v.price_calculation).toBeNull();
      expect(v.key_version).toBe(2);
    });
    expect(neu.map((v) => [v.material, v.material_thickness, v.supplier_id]))
      .toEqual([['ldpe', 50, 'lief-a'], ['hdpe', 30, 'lief-b']]);
  });

  it('beschriftet wie generateVariants und setzt die Basis auf die erste Staffel', () => {
    const alt = position([1000, 5000]);
    const neu = position([1000, 5000, 20000]);
    const { variants } = variantenZuStaffeln({ ...neu, variants: mitPreisen(alt) }, aufloesen);
    const frisch = generateVariants(neu, aufloesen, []);
    expect(variants.map((v) => [v.label, v.is_base])).toEqual(frisch.map((v) => [v.label, v.is_base]));
  });

  it('ein Lieferant je Material und Menge: mehrere Lieferanten desselben Materials bleiben getrennt', () => {
    const pos = {
      material: 'ldpe', material_thickness: 50, quantity: 1000,
      staffed_prices: [{ quantity: 1000 }, { quantity: 2000 }],
      variants: [
        { material: 'ldpe', material_thickness: 50, quantity: 1000, supplier_id: 'lief-a', purchase_price_per_1000: 10 },
        { material: 'ldpe', material_thickness: 50, quantity: 1000, supplier_id: 'lief-b', purchase_price_per_1000: 11 },
      ],
    };
    const { variants } = variantenZuStaffeln(pos, aufloesen);
    expect(variants.map((v) => `${v.supplier_id}:${v.quantity}:${v.purchase_price_per_1000}`))
      .toEqual(['lief-a:1000:10', 'lief-a:2000:null', 'lief-b:1000:11', 'lief-b:2000:null']);
  });

  it('ohne Varianten entstehen keine', () => {
    const pos = { ...position([1000, 5000, 20000]), variants: [] };
    expect(variantenZuStaffeln(pos, aufloesen)).toBe(pos);
    const ohneFeld = position([1000, 5000]);
    expect(variantenZuStaffeln(ohneFeld, aufloesen)).toBe(ohneFeld);
  });

  it('quantity zählt als erste Staffel mit, auch ohne Eintrag in staffed_prices', () => {
    const alt = position([1000, 5000]);
    const pos = { ...position([1000, 5000]), staffed_prices: [{ quantity: 5000 }], variants: mitPreisen(alt) };
    const ergebnis = variantenZuStaffeln(pos, aufloesen);
    expect(ergebnis).toBe(pos);
  });

  it('Mengen als Text (aus der Kalkulation) werden wiedererkannt und als Zahl gespeichert', () => {
    const alt = position([1000, 5000]);
    const variants = mitPreisen(alt).map((v) => ({ ...v, quantity: String(v.quantity) }));
    const pos = { ...alt, variants };
    const ergebnis = variantenZuStaffeln(pos, aufloesen);
    expect(ergebnis.variants.map((v) => [v.id, v.quantity, v.purchase_price_per_1000]))
      .toEqual(mitPreisen(alt).map((v) => [v.id, v.quantity, v.purchase_price_per_1000]));
  });

  it('eine komplett ersetzte Staffelliste bekommt Varianten für dieselben Kombinationen', () => {
    const alt = position([1000, 5000]);
    const pos = { ...position([7000]), variants: mitPreisen(alt) };
    const { variants } = variantenZuStaffeln(pos, aufloesen);
    expect(mengenUndMaterial(variants)).toEqual(['ldpe:7000', 'hdpe:7000']);
    expect(variants.every((v) => v.purchase_price_per_1000 === null)).toBe(true);
    expect(variants.map((v) => v.label)).toEqual(['LDPE 50 µ', 'HDPE 30 µ']);
  });
});
