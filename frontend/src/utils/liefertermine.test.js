import { describe, expect, it } from 'vitest';
import { liefertermin, LIEFERTERMIN_TAGE } from './liefertermine';

// Gespiegelt mit backend/utils/liefertermine.py (CLAUDE.md §5.5f); den
// Vergleich beider Seiten macht backend/tests/test_liefertermine.py.
describe('liefertermin', () => {
  it('ist beim Versandmontag 11 Tage später, ein Freitag', () => {
    expect(LIEFERTERMIN_TAGE).toBe(11);
    expect(liefertermin('2026-11-23')).toBe('2026-12-04');
    expect(liefertermin('2026-11-30')).toBe('2026-12-11');
  });

  it('liest ISO mit Uhrzeit, wie der Server ihn liefert', () => {
    expect(liefertermin('2026-11-23T00:00:00')).toBe('2026-12-04');
    expect(liefertermin('2026-11-23T00:00:00+00:00')).toBe('2026-12-04');
  });

  it('nimmt bei einem Tag mitten in der Woche den Freitag der Folgewoche', () => {
    expect(liefertermin('2026-11-25')).toBe('2026-12-04');
    expect(liefertermin('2026-11-29')).toBe('2026-12-04');
  });

  it('geht über Jahreswechsel und Zeitumstellung', () => {
    expect(liefertermin('2026-12-28')).toBe('2027-01-08');
    expect(liefertermin('2026-10-19')).toBe('2026-10-30');
    expect(liefertermin('2026-03-23')).toBe('2026-04-03');
  });

  it('gibt ohne lesbares Datum null', () => {
    expect(liefertermin('')).toBeNull();
    expect(liefertermin(null)).toBeNull();
    expect(liefertermin(undefined)).toBeNull();
    expect(liefertermin('irgendwann')).toBeNull();
    expect(liefertermin('2026-02-30')).toBeNull();
  });
});
