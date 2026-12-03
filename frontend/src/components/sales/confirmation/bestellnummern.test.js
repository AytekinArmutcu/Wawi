import { describe, expect, it } from 'vitest';
import { bestellnummern, bestellnummernText } from './bestellnummern';

describe('bestellnummern einer AB', () => {
  it('alle Bestellungen der Liste', () => {
    expect(bestellnummernText({ order_number: 'BEST-1-1', order_numbers: ['BEST-1-1', 'BEST-1-2'] }))
      .toBe('BEST-1-1, BEST-1-2');
  });
  it('Bestand ohne Liste: die eine', () => {
    expect(bestellnummern({ order_number: 'BEST-7' })).toEqual(['BEST-7']);
    expect(bestellnummern({ purchase_order_number: 'BEST-8', order_numbers: [] })).toEqual(['BEST-8']);
  });
  it('ohne Bestellung leer', () => {
    expect(bestellnummernText({})).toBe('');
    expect(bestellnummernText(null)).toBe('');
  });
});
