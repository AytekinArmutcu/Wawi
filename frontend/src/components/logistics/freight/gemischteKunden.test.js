import { describe, expect, it } from 'vitest';
import { gemischteFrachtFrage, gemischteKundenDerFracht, kundenDerFracht } from './gemischteKunden';

const A = { customer_id: 'k-a', customer_name: 'Alpha GmbH' };
const B = { customer_id: 'k-b', customer_name: 'Beta AG' };

describe('gemischte Fracht', () => {
  it('ein Kunde: keine Rückfrage', () => {
    expect(gemischteFrachtFrage([A, A], A)).toBeNull();
    expect(gemischteFrachtFrage([A], null)).toBeNull();
    expect(gemischteFrachtFrage([], A)).toBeNull();
  });

  it('zwei Kunden: Rückfrage mit beiden Namen und dem Empfänger', () => {
    expect(gemischteFrachtFrage([A, B], A)).toBe(
      'Diese Fracht enthält Ware von mehreren Kunden: Alpha GmbH, Beta AG. '
      + 'Lieferschein und Rechnung gehen an Alpha GmbH. Trotzdem anmelden?');
  });

  it('Ware nur von B, Fracht an A: auch gemischt', () => {
    expect(kundenDerFracht([B], A)).toEqual(['Alpha GmbH', 'Beta AG']);
    expect(gemischteFrachtFrage([B], A)).toContain('gehen an Alpha GmbH');
  });

  it('Kennzeichen aus der gespeicherten Fracht', () => {
    expect(gemischteKundenDerFracht({ mixed_customers: ['Alpha GmbH', 'Beta AG'] })).toEqual(['Alpha GmbH', 'Beta AG']);
    expect(gemischteKundenDerFracht({ mixed_customers: null })).toEqual([]);
    expect(gemischteKundenDerFracht({})).toEqual([]);
  });
});
