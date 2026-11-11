import { describe, expect, it } from 'vitest';
import {
  klischeeEkMeldung, klischeeEkOffen, klischeeEkRueckfrage, klischeeGeprueft,
} from './klischeeEk';

// Klischee-Einkauf an der Bestellung (2026-11-11, CLAUDE.md §5.4).

describe('klischeeEk', () => {
  it('zählt die Positionen mit dem Hinweis', () => {
    expect(klischeeEkOffen([{ cliche_ek_pruefen: true }, { cliche_ek_pruefen: false }, {}, null]))
      .toBe(1);
    expect(klischeeEkOffen(undefined)).toBe(0);
  });

  it('setzt das Kennzeichen nach einer Änderung am Klischeefeld zurück', () => {
    const pos = { id: 'p1', cliche_costs: 0, cliche_ek_pruefen: true };
    expect(klischeeGeprueft(pos)).toEqual({ id: 'p1', cliche_costs: 0, cliche_ek_pruefen: false });
    expect(pos.cliche_ek_pruefen).toBe(true);
    const ohne = { id: 'p2', cliche_costs: 5 };
    expect(klischeeGeprueft(ohne)).toBe(ohne);
  });

  it('meldet offene Positionen nach dem Erzeugen der Bestellung', () => {
    expect(klischeeEkMeldung({ order_number: 'BEST-1' })).toBe('');
    expect(klischeeEkMeldung({ cliche_ek_offen: [] })).toBe('');
    expect(klischeeEkMeldung({ cliche_ek_offen: [{}, {}] })).toBe(
      'Klischee-Einkauf prüfen: bei 2 Position(en) ist der Einkaufsbetrag nicht bekannt. '
      + 'Bitte in der Bestellung eintragen.');
  });

  it('ergänzt die Rückfrage vor „Bestellt“', () => {
    expect(klischeeEkRueckfrage([{}])).toBe('');
    expect(klischeeEkRueckfrage([{ cliche_ek_pruefen: true }, {}]))
      .toBe('Bei 1 Position(en) ist der Klischee-Einkauf nicht geprüft.');
  });
});
