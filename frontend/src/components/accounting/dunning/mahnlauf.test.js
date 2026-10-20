import { describe, expect, it } from 'vitest';
import { gruppiereNachKunde, laeufeNachKunde, mahnbar, nochInFrist } from './mahnlauf';

// Mahnlauf je Kunde (CLAUDE.md §5.6c): die Arbeitsliste nach Kunde gruppiert.

const r = (id, kunde, felder = {}) => ({
  invoice_id: id, invoice_number: `AR-${id}`, customer_id: kunde, customer_name: `Kunde ${kunde}`,
  due_amount: 100, suggested_next_level: 'zahlungserinnerung', can_create_dunning: true, ...felder,
});

describe('gruppiereNachKunde', () => {
  it('stellt die Gruppe dorthin, wo ihre erste Rechnung steht, und behält die Zeilenfolge', () => {
    const gruppen = gruppiereNachKunde([r('1', 'b'), r('2', 'a'), r('3', 'b'), r('4', 'a')]);
    expect(gruppen.map((g) => g.customer_id)).toEqual(['b', 'a']);
    expect(gruppen[0].rechnungen.map((x) => x.invoice_id)).toEqual(['1', '3']);
    expect(gruppen[1].rechnungen.map((x) => x.invoice_id)).toEqual(['2', '4']);
  });

  it('summiert den offenen Betrag und kennt die mahnbaren Rechnungen', () => {
    const [g] = gruppiereNachKunde([
      r('1', 'a', { due_amount: 1190.5 }),
      r('2', 'a', { due_amount: 595, suggested_next_level: null, all_levels_exhausted: true }),
    ]);
    expect(g.offen).toBeCloseTo(1785.5);
    expect(g.mahnbar.map((x) => x.invoice_id)).toEqual(['1']);
  });

  it('hält Rechnungen ohne Kunden-ID getrennt nach Namen', () => {
    const gruppen = gruppiereNachKunde([
      { invoice_id: '1', customer_name: 'X' }, { invoice_id: '2', customer_name: 'Y' },
    ]);
    expect(gruppen).toHaveLength(2);
    expect(gruppen[0].customer_id).toBeNull();
  });
});

describe('nochInFrist und mahnbar', () => {
  it('meldet nur mahnbare Rechnungen, deren letzte Frist noch läuft', () => {
    const liste = [
      r('1', 'a'),
      r('2', 'a', { can_create_dunning: false, next_dunning_date: '2026-10-26T00:00:00+00:00' }),
      r('3', 'a', { suggested_next_level: null, can_create_dunning: false, next_dunning_date: 'x' }),
    ];
    expect(nochInFrist(liste).map((x) => x.invoice_id)).toEqual(['2']);
    expect(mahnbar(liste[2])).toBe(false);
  });
});

describe('laeufeNachKunde', () => {
  it('gruppiert die Mahnläufe und lässt die Reihenfolge (neueste zuerst) stehen', () => {
    const gruppen = laeufeNachKunde([
      { id: 'l3', customer_id: 'a', customer_name: 'A' },
      { id: 'l2', customer_id: 'b', customer_name: 'B' },
      { id: 'l1', customer_id: 'a', customer_name: 'A' },
    ]);
    expect(gruppen.map((g) => g.customer_name)).toEqual(['A', 'B']);
    expect(gruppen[0].laeufe.map((l) => l.id)).toEqual(['l3', 'l1']);
  });
});
