import { describe, it, expect } from 'vitest';
import { gruppiereBewegungen, losText } from './bewegungenGruppiert';

const out = (over) => ({
  item_id: 'los1', type: 'out', quantity: -3000, text: 'Auslagerung an „Van den Berg"',
  created_at: '2026-10-13T08:00:00+00:00', user: 'u1', ...over,
});

describe('gruppiereBewegungen', () => {
  it('fasst eine Entnahme über zwei Lose zu einer Gruppe mit Summe zusammen', () => {
    const g = gruppiereBewegungen([
      out({ entnahme_id: 'e1', item_id: 'los1', quantity: -3000 }),
      out({ entnahme_id: 'e1', item_id: 'los2', quantity: -7000 }),
      { item_id: 'los2', type: 'in', quantity: 9000, text: 'Zugang ins Lager', created_at: '2026-09-25T08:00:00+00:00' },
    ]);
    expect(g).toHaveLength(2);
    expect(g[0].quantity).toBe(-10000);
    expect(g[0].anteile.map((a) => a.item_id)).toEqual(['los1', 'los2']);
    expect(g[1].type).toBe('in');
    expect(g[1].anteile).toHaveLength(1);
  });

  it('Rückfall für Altbestand: gleicher Zeitstempel und Text sind eine Entnahme', () => {
    const g = gruppiereBewegungen([
      out({ item_id: 'los1', quantity: -3000 }),
      out({ item_id: 'los2', quantity: -7000 }),
    ]);
    expect(g).toHaveLength(1);
    expect(g[0].quantity).toBe(-10000);
    expect(g[0].anteile).toHaveLength(2);
  });

  it('eine Korrektur bleibt einzeln, auch mit gleichem Zeitstempel und Text', () => {
    const k = { item_id: 'los1', type: 'correction', quantity: -500, text: 'Inventur', created_at: '2026-10-13T08:00:00+00:00' };
    const g = gruppiereBewegungen([k, { ...k, item_id: 'los2' }]);
    expect(g).toHaveLength(2);
    expect(g.every((x) => x.anteile.length === 1)).toBe(true);
  });

  it('zwei verschiedene Entnahmen bleiben getrennt', () => {
    const g = gruppiereBewegungen([
      out({ entnahme_id: 'e2', quantity: -2000, created_at: '2026-10-13T09:00:00+00:00' }),
      out({ entnahme_id: 'e1', quantity: -1000 }),
      // Altbestand, anderer Zeitstempel
      out({ quantity: -500, created_at: '2026-10-01T09:00:00+00:00' }),
      out({ quantity: -400, created_at: '2026-10-02T09:00:00+00:00' }),
    ]);
    expect(g.map((x) => x.quantity)).toEqual([-2000, -1000, -500, -400]);
  });

  it('eine Bewegung mit Kennung verschmilzt nicht mit Altbestand gleicher Zeit', () => {
    const g = gruppiereBewegungen([out({ entnahme_id: 'e1' }), out({})]);
    expect(g).toHaveLength(2);
  });

  it('leere Eingabe', () => {
    expect(gruppiereBewegungen(undefined)).toEqual([]);
  });
});

describe('losText', () => {
  it('Bestellnummer vor Datum', () => {
    expect(losText({ lot_order_number: 'BEST-2026-00005', lot_created_at: '2026-09-25T10:00:00' }))
      .toBe('aus BEST-2026-00005');
  });
  it('sonst das Datum des Loses', () => {
    expect(losText({ lot_created_at: '2026-09-25T10:00:00' })).toBe('aus Los vom 25.09.2026');
  });
  it('ohne Angaben', () => expect(losText({})).toBe('aus einem Los'));
});
