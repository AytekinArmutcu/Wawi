import { describe, it, expect } from 'vitest';
import {
  kwText, zulaufZusammenfassung, zulaufBadgeText, zulaufTooltip,
  nachbestellVorschlag, zulaufHinweis,
} from './zulauf';

const e = (over) => ({
  order_id: 'o1', order_number: 'BEST-2026-00012', supplier_name: 'Folien GmbH',
  position_number: 1, quantity: 20000, delivery_week: 45, delivery_year: 2026,
  im_wareneingang: false, ...over,
});

describe('kwText', () => {
  it('mit Woche und Jahr', () => expect(kwText(45, 2026)).toBe('KW 45/2026'));
  it('ohne Woche', () => {
    expect(kwText(null, 2026)).toBe('KW offen');
    expect(kwText(undefined)).toBe('KW offen');
  });
});

describe('zulaufZusammenfassung', () => {
  it('ein Eintrag', () => {
    expect(zulaufZusammenfassung({ zulauf: [e()], zulauf_menge: 20000 }))
      .toEqual({ menge: 20000, kw: { week: 45, year: 2026 }, anzahl: 1 });
  });
  it('mehrere, unsortiert: früheste KW, verschiedene Bestellungen', () => {
    const g = {
      zulauf: [
        e({ order_id: 'o3', delivery_week: null, delivery_year: null, quantity: 1000 }),
        e({ order_id: 'o2', delivery_week: 2, delivery_year: 2027, quantity: 5000 }),
        e({ order_id: 'o1', delivery_week: 50, delivery_year: 2026, quantity: 10000 }),
        e({ order_id: 'o1', position_number: 2, delivery_week: 47, delivery_year: 2026, quantity: 4000 }),
      ],
    };
    expect(zulaufZusammenfassung(g)).toEqual({ menge: 20000, kw: { week: 47, year: 2026 }, anzahl: 3 });
  });
  it('nur Einträge ohne KW', () => {
    const z = zulaufZusammenfassung({ zulauf: [e({ delivery_week: null })], zulauf_menge: 20000 });
    expect(z.kw).toBeNull();
  });
  it('zulauf_menge hat Vorrang vor der Summe', () => {
    expect(zulaufZusammenfassung({ zulauf: [e()], zulauf_menge: 7 }).menge).toBe(7);
  });
  it('leer und undefined (ältere Antwort)', () => {
    expect(zulaufZusammenfassung({ zulauf: [], zulauf_menge: 0 })).toEqual({ menge: 0, kw: null, anzahl: 0 });
    expect(zulaufZusammenfassung({})).toEqual({ menge: 0, kw: null, anzahl: 0 });
    expect(zulaufZusammenfassung(undefined)).toEqual({ menge: 0, kw: null, anzahl: 0 });
  });
});

describe('zulaufBadgeText', () => {
  it('eine Bestellung', () => {
    expect(zulaufBadgeText({ zulauf: [e()], zulauf_menge: 20000 })).toBe('Zulauf 20.000 Stk · KW 45/2026');
  });
  it('mehrere Bestellungen', () => {
    const g = { zulauf: [e(), e({ order_id: 'o2', quantity: 15000, delivery_week: 48 })], zulauf_menge: 35000 };
    expect(zulaufBadgeText(g)).toBe('Zulauf 35.000 Stk · ab KW 45/2026 · 2 Bestellungen');
  });
  it('ohne KW', () => {
    expect(zulaufBadgeText({ zulauf: [e({ delivery_week: null })], zulauf_menge: 20000 }))
      .toBe('Zulauf 20.000 Stk · KW offen');
  });
});

describe('zulaufTooltip', () => {
  it('eine Zeile je Eintrag, sortiert, mit Wareneingang-Zusatz', () => {
    const g = {
      zulauf: [
        e({ order_id: 'o2', order_number: 'BEST-2026-00013', delivery_week: 48, im_wareneingang: true, supplier_name: 'Y' }),
        e({ supplier_name: 'X' }),
      ],
    };
    expect(zulaufTooltip(g)).toBe(
      'BEST-2026-00012: 20.000 Stk, KW 45/2026, X\n'
      + 'BEST-2026-00013: 20.000 Stk, KW 48/2026, Y (im Wareneingang)',
    );
  });
  it('leer ohne Zulauf', () => expect(zulaufTooltip({})).toBe(''));
});

describe('Nachbestellen', () => {
  it('Vorschlag zieht den Zulauf ab, nie unter 0', () => {
    const base = { offen: 5000, stock_article: { min_stock: 30000 } };
    expect(nachbestellVorschlag(base)).toBe(25000);
    expect(nachbestellVorschlag({ ...base, zulauf: [e()], zulauf_menge: 20000 })).toBe(5000);
    expect(nachbestellVorschlag({ ...base, zulauf: [e({ quantity: 40000 })], zulauf_menge: 40000 })).toBe(0);
  });
  it('Hinweistext', () => {
    expect(zulaufHinweis({ zulauf: [e()], zulauf_menge: 20000 }))
      .toBe('20.000 Stk (BEST-2026-00012, KW 45/2026)');
    expect(zulaufHinweis({})).toBe('');
  });
});
