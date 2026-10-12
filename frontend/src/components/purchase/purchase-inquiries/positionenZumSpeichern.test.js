import { describe, expect, it } from 'vitest';
import {
  positionenZumSpeichern, positionsMenge, staffelnBereinigt, staffelnFuersFormular,
} from './positionenZumSpeichern';

describe('positionsMenge', () => {
  it('die erste Staffel ist die Menge', () => {
    expect(positionsMenge({ quantity: 500, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }] })).toBe(10000);
  });

  it('ohne Staffeln bleibt das Feld quantity', () => {
    expect(positionsMenge({ quantity: '750', staffed_prices: [] })).toBe(750);
    expect(positionsMenge({ quantity: 750 })).toBe(750);
  });

  it('eine leere erste Zeile zählt nicht', () => {
    expect(positionsMenge({ quantity: 0, staffed_prices: [{ quantity: '' }, { quantity: 3000 }] })).toBe(3000);
    expect(positionsMenge({ quantity: '', staffed_prices: [{ quantity: '' }] })).toBe(0);
  });
});

describe('staffelnBereinigt', () => {
  it('parst zu Ganzzahlen, wirft leere Zeilen weg, behält den Staffelpreis', () => {
    expect(staffelnBereinigt([
      { quantity: '10000', _uid: 'x' }, { quantity: '' }, { quantity: 0 },
      { quantity: 20000, price_per_1000: '12.5' },
    ])).toEqual([{ quantity: 10000 }, { quantity: 20000, price_per_1000: 12.5 }]);
  });

  it('ohne Liste eine leere', () => {
    expect(staffelnBereinigt(undefined)).toEqual([]);
  });
});

describe('positionenZumSpeichern', () => {
  const basis = {
    position_number: 1, article_id: 'a1', quantity: '', sales_price_per_1000: '45.5',
    purchase_price_per_1000: '', material_thickness: '50', width: '200', length: '',
    color_count: '', staffed_prices: [{ quantity: 10000 }, { quantity: '' }, { quantity: 25000 }],
    template_values: { stanzung: 'euroloch' },
  };

  it('leitet quantity aus der ersten Staffel ab und schickt bereinigte Staffeln', () => {
    const [p] = positionenZumSpeichern([basis]);
    expect(p.quantity).toBe(10000);
    expect(p.staffed_prices).toEqual([{ quantity: 10000 }, { quantity: 25000 }]);
  });

  it('parst Preise und Maße wie bisher, Farbanzahl bleibt Text', () => {
    const [p] = positionenZumSpeichern([{ ...basis, color_count: '4+1' }]);
    expect(p.sales_price_per_1000).toBe(45.5);
    expect(p.purchase_price_per_1000).toBeNull();
    expect(p.material_thickness).toBe(50);
    expect(p.width).toBe(200);
    expect(p.length).toBeNull();
    expect(p.color_count).toBe('4+1');
    expect(positionenZumSpeichern([basis])[0].color_count).toBeNull();
  });

  it('übrige Felder gehen unverändert mit', () => {
    const [p] = positionenZumSpeichern([basis]);
    expect(p.template_values).toEqual({ stanzung: 'euroloch' });
    expect(p.position_number).toBe(1);
  });

  it('Positionen ohne Produkt und ohne Menge fallen weg', () => {
    const leer = { position_number: 2, article_id: '', quantity: '', staffed_prices: [{ quantity: '' }] };
    const nurMenge = { position_number: 3, article_id: '', quantity: '', staffed_prices: [{ quantity: 5000 }] };
    const out = positionenZumSpeichern([basis, leer, nurMenge]);
    expect(out.map((p) => p.position_number)).toEqual([1, 3]);
  });

  it('Altbestand ohne Staffeln behält seine Menge', () => {
    const [p] = positionenZumSpeichern([{ ...basis, quantity: 8000, staffed_prices: [] }]);
    expect(p.quantity).toBe(8000);
    expect(p.staffed_prices).toEqual([]);
  });
});

describe('staffelnFuersFormular', () => {
  it('vorhandene Staffeln bleiben', () => {
    const staffeln = [{ quantity: 10000 }];
    expect(staffelnFuersFormular({ quantity: 999, staffed_prices: staffeln })).toBe(staffeln);
  });

  it('Menge ohne Staffeln wird zur ersten Staffel', () => {
    expect(staffelnFuersFormular({ quantity: 15000, staffed_prices: [] })).toEqual([{ quantity: 15000 }]);
    expect(staffelnFuersFormular({ quantity: 15000 })).toEqual([{ quantity: 15000 }]);
  });

  it('ohne Menge eine leere Zeile', () => {
    expect(staffelnFuersFormular({ quantity: 0 })).toEqual([{ quantity: '' }]);
    expect(staffelnFuersFormular({})).toEqual([{ quantity: '' }]);
  });
});

describe('positionenZumSpeichern: Varianten folgen den Staffeln', () => {
  it('beim Bearbeiten fällt die Variante einer gestrichenen Staffel weg, die neue Staffel bekommt eine ohne Preis', () => {
    const [p] = positionenZumSpeichern([{
      position_number: 1, article_id: 'a1', material: 'ldpe', material_thickness: '50',
      quantity: 1000, staffed_prices: [{ quantity: '1000' }, { quantity: '8000' }],
      variants: [
        { id: 'v1', material: 'ldpe', material_thickness: 50, quantity: 1000, supplier_id: 's1', purchase_price_per_1000: 12 },
        { id: 'v2', material: 'ldpe', material_thickness: 50, quantity: 5000, supplier_id: 's1', purchase_price_per_1000: 9 },
      ],
    }]);
    expect(p.variants.map((v) => [v.id, v.quantity, v.supplier_id, v.purchase_price_per_1000]))
      .toEqual([['v1', 1000, 's1', 12], [undefined, 8000, 's1', null]]);
  });

  it('eine neue Position ohne Varianten bekommt keine', () => {
    const [p] = positionenZumSpeichern([{
      position_number: 1, article_id: 'a1', staffed_prices: [{ quantity: '1000' }, { quantity: '5000' }],
    }]);
    expect(p.variants).toBeUndefined();
  });
});
