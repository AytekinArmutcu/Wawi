import { describe, expect, it } from 'vitest';
import { waehlbareKunden } from './kundenAuswahl';

// AUDIT.md #95: inaktive Kunden stehen nicht zur Wahl - ein schon gewaehlter
// bleibt aber sichtbar, sonst verloere ein bestehender Beleg beim Bearbeiten
// stumm seinen Kunden.
const KUNDEN = [
  { id: 'a', company: 'Aktiv GmbH', is_active: true },
  { id: 'b', company: 'Gesperrt AG', is_active: false },
  { id: 'c', company: 'Altbestand ohne Feld' },
];

describe('waehlbareKunden', () => {
  it('blendet inaktive Kunden aus', () => {
    expect(waehlbareKunden(KUNDEN).map((k) => k.id)).toEqual(['a', 'c']);
  });

  it('behaelt einen gewaehlten, inzwischen inaktiven Kunden', () => {
    expect(waehlbareKunden(KUNDEN, 'b').map((k) => k.id)).toEqual(['a', 'b', 'c']);
  });

  it('Altbestand ohne is_active gilt als aktiv', () => {
    expect(waehlbareKunden([{ id: 'x' }])).toHaveLength(1);
  });

  it('kommt mit fehlender Liste zurecht', () => {
    expect(waehlbareKunden(undefined)).toEqual([]);
    expect(waehlbareKunden(null, 'a')).toEqual([]);
  });
});
