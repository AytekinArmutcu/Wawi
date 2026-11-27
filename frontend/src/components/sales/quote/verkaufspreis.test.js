import { describe, expect, it } from 'vitest';
import { effektiveMenge, ohneMenge } from './verkaufspreis';

// Spiegel von utils/pricing.ohne_menge / effective_quantity; den Vergleich
// beider Seiten macht backend/tests/test_preiszeilen_gespiegelt.py.
describe('ohneMenge', () => {
  it('wirksame Menge nicht über 0', () => {
    expect(ohneMenge({ quantity: 5000 })).toBe(false);
    expect(ohneMenge({ quantity: 0 })).toBe(true);
    expect(ohneMenge({ quantity: null })).toBe(true);
    expect(ohneMenge({ quantity: 0, selected_quantity: 5000 })).toBe(false);
    expect(ohneMenge({ quantity: 5000, selected_quantity: 0 })).toBe(true);
  });

  it('abgewählte Positionen zählen nicht', () => {
    expect(ohneMenge({ quantity: 0, approved: false })).toBe(false);
    expect(ohneMenge(null)).toBe(false);
  });

  it('liest die Menge wie Pythons int()', () => {
    expect(effektiveMenge({ quantity: ' 1_000 ' })).toBe(1000);
    expect(effektiveMenge({ quantity: '20000.0' })).toBe(0);
    expect(effektiveMenge({ quantity: 5000, selected_quantity: 'abc' })).toBe(5000);
  });
});
