import { describe, expect, it } from 'vitest';
import {
  differenzVorschlag, ganzeMenge, gutschriftNutzlast, gutschriftPosition, rechnungspositionZu,
} from './gutschriftPositionen';

// Gutschriftspositionen aus der Rechnung (CLAUDE.md §5.6d).

const FELDER = ['article_id', 'article_name', 'article_number', 'quantity', 'price_per_1000',
  'total_price', 'tax_rate', 'cliche_costs', 'color_count', 'width', 'template_values',
  'customer_article_number'];

const rechnungsposition = {
  id: 'rp-1', article_id: 'art-1', article_name: 'Headerbeutel', article_number: 'SB100',
  quantity: 47600, price_per_1000: 116.03, total_price: 5523.03, tax_rate: 19,
  cliche_costs: 0, color_count: 'fz2', width: 100, template_values: { buendelung: '100' },
  customer_article_number: '189580', price_missing: false,
};

describe('gutschriftPosition', () => {
  it('übernimmt die Felder der Rechnungsposition, den Verweis und die Liefermengen', () => {
    const pos = gutschriftPosition(rechnungsposition, FELDER);
    expect(pos.article_id).toBe('art-1');
    expect(pos.customer_article_number).toBe('189580');
    expect(pos.template_values).toEqual({ buendelung: '100' });
    expect(pos.quantity).toBe(47600);
    expect(pos.invoice_item_id).toBe('rp-1');
    expect(pos.invoiced_quantity).toBe(47600);
    expect(pos.actual_quantity).toBe('');
    expect(pos).not.toHaveProperty('price_missing');
  });

  it('lässt leere Felder weg und belegt eine Kommamenge nicht vor', () => {
    const pos = gutschriftPosition({ ...rechnungsposition, customer_article_number: null, quantity: 12.5 }, FELDER);
    expect(pos).not.toHaveProperty('customer_article_number');
    expect(pos.invoiced_quantity).toBe('');
  });
});

describe('differenzVorschlag', () => {
  it('schlägt die Differenz vor, sobald beide Mengen gefüllt sind', () => {
    expect(differenzVorschlag({ invoiced_quantity: 47600, actual_quantity: '47400' })).toBe(200);
    expect(differenzVorschlag({ invoiced_quantity: 47600, actual_quantity: '' })).toBeNull();
    expect(differenzVorschlag({ invoiced_quantity: '', actual_quantity: 100 })).toBeNull();
  });

  it('wird nie negativ', () => {
    expect(differenzVorschlag({ invoiced_quantity: 100, actual_quantity: 150 })).toBe(0);
  });
});

describe('ganzeMenge und Nutzlast', () => {
  it('liest nur ganze Zahlen ab 0', () => {
    expect(ganzeMenge('200')).toBe(200);
    expect(ganzeMenge(0)).toBe(0);
    expect(ganzeMenge('')).toBeNull();
    expect(ganzeMenge('-1')).toBeNull();
    expect(ganzeMenge('1.5')).toBeNull();
  });

  it('schickt leere Liefermengen als null', () => {
    const nutzlast = gutschriftNutzlast({
      reason: 'return',
      items: [{ quantity: 200, invoiced_quantity: '47600', actual_quantity: '' }],
    });
    expect(nutzlast.reason).toBe('return');
    expect(nutzlast.items[0]).toMatchObject({ quantity: 200, invoiced_quantity: 47600, actual_quantity: null });
  });
});

describe('rechnungspositionZu', () => {
  const liste = [{ id: 'a', quantity: 1 }, { id: 'b', quantity: 2 }];
  it('findet über den Verweis, sonst über die Stelle', () => {
    expect(rechnungspositionZu({ invoice_item_id: 'b' }, liste, 0)).toEqual(liste[1]);
    expect(rechnungspositionZu({ invoice_item_id: 'x' }, liste, 0)).toBeNull();
    expect(rechnungspositionZu({}, liste, 1)).toEqual(liste[1]);
  });
});
