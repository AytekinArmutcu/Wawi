import { describe, expect, it } from 'vitest';
import { anfrageImFilter, anfrageTrifftSuche } from './anfrageFilter';

// Suche und übrige Filter der Verkaufsanfragen getrennt (2026-12-02): die
// Ordner-Chips zählen ohne Suche, die Tabelle mit.
describe('anfrageFilter', () => {
  const anfrage = { inquiry_number: 'VA-2026-00001', customer_name: 'Muster GmbH', status: 'draft', created_by: 'u1' };

  it('Suche über Nummer und Kunde, leer trifft alles', () => {
    expect(anfrageTrifftSuche(anfrage, '')).toBe(true);
    expect(anfrageTrifftSuche(anfrage, 'va-2026')).toBe(true);
    expect(anfrageTrifftSuche(anfrage, 'muster')).toBe(true);
    expect(anfrageTrifftSuche(anfrage, 'xyz')).toBe(false);
  });

  it('Status über das Wort der Pille, Ersteller über die Auswahl', () => {
    expect(anfrageImFilter(anfrage)).toBe(true);
    expect(anfrageImFilter(anfrage, { statusFilter: 'Entwurf' })).toBe(true);
    expect(anfrageImFilter(anfrage, { statusFilter: 'Im Angebot' })).toBe(false);
    expect(anfrageImFilter(anfrage, { statusFilter: 'Im Angebot', vorgaenge: {} })).toBe(false);
    expect(anfrageImFilter(anfrage, { creatorFilters: ['u2'] })).toBe(false);
    expect(anfrageImFilter(anfrage, { creatorFilters: ['u1'] })).toBe(true);
  });
});
