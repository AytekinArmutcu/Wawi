import { describe, expect, it } from 'vitest';
import { bearbeitungsPositionen } from './bearbeitungsPositionen';

const einkaufsposition = (extra = {}) => ({
  id: 'pi-1', position_number: 1, article_id: 'a1', article_name: 'Beutel',
  quantity: 10000, sales_price_per_1000: 40, purchase_price_per_1000: 22,
  supplier_id: 's1', supplier_name: 'Lieferant 1', material: 'ldpe',
  staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
  variants: [{ id: 'v1', quantity: 10000 }],
  template_id: 't1', template_version: 2, template_values: { stanzung: 'euroloch' },
  attachments: [{ file_id: 'f1' }],
  price_calculation: { result: 1 },
  ...extra,
});

const verkaufsposition = (extra = {}) => ({
  id: 'si-1', position_number: 1, article_id: 'a1', quantity: 5000, price_per_1000: 55,
  supplier_id: 's9', supplier_name: 'Verkaufsseitig', cliche_costs: 80,
  delivery_time_min: 3, delivery_time_max: 5,
  rpt_infos: [{ order_number: 'RPT-1' }],
  staffed_prices: [{ quantity: 5000 }],
  template_id: 't0', template_version: 1, template_values: { stanzung: 'keine' },
  ...extra,
});

describe('bearbeitungsPositionen ohne Verkaufsanfrage', () => {
  it('liefert die Positionen der Einkaufsanfrage (vorher: leere Liste)', () => {
    const out = bearbeitungsPositionen({ items: [einkaufsposition()] }, null);
    expect(out).toHaveLength(1);
    const [p] = out;
    expect(p.id).toBe('pi-1');
    expect(p.quantity).toBe(10000);
    expect(p.staffed_prices).toEqual([{ quantity: 10000 }, { quantity: 20000 }]);
    expect(p.variants).toEqual([{ id: 'v1', quantity: 10000 }]);
    expect(p.template_values).toEqual({ stanzung: 'euroloch' });
    expect(p.attachments).toEqual([{ file_id: 'f1' }]);
    expect(p.price_calculation).toEqual({ result: 1 });
    expect(p.material).toBe('ldpe');
  });

  it('der VK kommt aus sales_price_per_1000', () => {
    const [p] = bearbeitungsPositionen({ items: [einkaufsposition()] }, null);
    expect(p.price_per_1000).toBe(40);
  });

  it('ohne Positionen eine leere Liste, ohne Beleg auch', () => {
    expect(bearbeitungsPositionen({ items: [] }, null)).toEqual([]);
    expect(bearbeitungsPositionen(null, null)).toEqual([]);
  });
});

describe('bearbeitungsPositionen mit Verkaufsanfrage', () => {
  it('Einkaufsdaten haben Vorrang: Preis, Lieferant, Varianten, Template, Menge, Staffeln', () => {
    const [p] = bearbeitungsPositionen(
      { items: [einkaufsposition()] }, { items: [verkaufsposition()] });
    expect(p.id).toBe('pi-1');
    expect(p.purchase_price_per_1000).toBe(22);
    expect(p.supplier_id).toBe('s1');
    expect(p.supplier_name).toBe('Lieferant 1');
    expect(p.variants).toEqual([{ id: 'v1', quantity: 10000 }]);
    expect(p.template_id).toBe('t1');
    expect(p.template_version).toBe(2);
    expect(p.template_values).toEqual({ stanzung: 'euroloch' });
    expect(p.quantity).toBe(10000);
    expect(p.staffed_prices).toEqual([{ quantity: 10000 }, { quantity: 20000 }]);
  });

  it('der VK kommt wie bisher aus der Verkaufsanfrage', () => {
    const [p] = bearbeitungsPositionen(
      { items: [einkaufsposition()] }, { items: [verkaufsposition()] });
    expect(p.price_per_1000).toBe(55);
  });

  it('Verkaufsposition füllt nur auf, was fehlt oder leer ist', () => {
    const [p] = bearbeitungsPositionen(
      { items: [einkaufsposition({ supplier_id: null, supplier_name: '', quantity: 0, staffed_prices: [] })] },
      { items: [verkaufsposition()] });
    expect(p.supplier_id).toBe('s9');
    expect(p.supplier_name).toBe('Verkaufsseitig');
    expect(p.quantity).toBe(5000);
    expect(p.staffed_prices).toEqual([{ quantity: 5000 }]);
    expect(p.cliche_costs).toBe(80);
    expect(p.delivery_time_min).toBe(3);
    expect(p.delivery_time_max).toBe(5);
    expect(p.rpt_infos).toEqual([{ order_number: 'RPT-1' }]);
  });

  it('Template-Werte fallen nur bei fehlendem Wert zurück (??)', () => {
    const ohne = einkaufsposition();
    delete ohne.template_values;
    delete ohne.template_id;
    const [p] = bearbeitungsPositionen({ items: [ohne] }, { items: [verkaufsposition()] });
    expect(p.template_values).toEqual({ stanzung: 'keine' });
    expect(p.template_id).toBe('t0');
    const [q] = bearbeitungsPositionen(
      { items: [einkaufsposition({ template_values: {} })] }, { items: [verkaufsposition()] });
    expect(q.template_values).toEqual({});
  });

  it('zugeordnet über position_number, nicht über die Reihenfolge', () => {
    const out = bearbeitungsPositionen(
      { items: [einkaufsposition({ id: 'pi-2', position_number: 2 }), einkaufsposition()] },
      { items: [verkaufsposition(), verkaufsposition({ id: 'si-2', position_number: 2, price_per_1000: 99 })] });
    expect(out.map((p) => p.id)).toEqual(['pi-2', 'pi-1']);
    expect(out.map((p) => p.price_per_1000)).toEqual([99, 55]);
  });

  it('Positionen, die nur in der Verkaufsanfrage stehen, kommen nicht dazu', () => {
    const out = bearbeitungsPositionen(
      { items: [einkaufsposition()] },
      { items: [verkaufsposition(), verkaufsposition({ id: 'si-2', position_number: 2 })] });
    expect(out).toHaveLength(1);
  });
});
