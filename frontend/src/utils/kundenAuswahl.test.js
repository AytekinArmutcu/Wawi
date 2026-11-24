import { describe, expect, it, vi } from 'vitest';
import { kundenName, kundeTrifft, ladeKunde, waehlbareKunden } from './kundenAuswahl';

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

// Kundenauswahl (seit 2026-11-24): der Anzeigename an einer Stelle, Suche
// über Ort/PLZ, voller Satz nur für den gewählten Kunden.

describe('kundenName', () => {
  it('nimmt den Namen der Auswahl, sonst Firma, sonst die Person', () => {
    expect(kundenName({ name: 'Vom Server', company: 'Firma' })).toBe('Vom Server');
    expect(kundenName({ company: 'Firma GmbH', first_name: 'Erika', last_name: 'Muster' })).toBe('Firma GmbH');
    expect(kundenName({ first_name: 'Erika', last_name: 'Muster' })).toBe('Erika Muster');
    expect(kundenName({ last_name: 'Muster' })).toBe('Muster');
  });

  it('liest kein company_name – das Feld gibt es am Kunden nicht', () => {
    expect(kundenName({ company_name: 'Falsch', first_name: 'Max', last_name: 'Meier' })).toBe('Max Meier');
  });

  it('kommt mit nichts zurecht', () => {
    expect(kundenName(null)).toBe('');
    expect(kundenName({})).toBe('');
  });
});

describe('kundeTrifft', () => {
  const k = { name: 'Muster GmbH', customer_number: 'K-2026-00007', city: 'Köln', postal_code: '50667' };
  it('findet über Name, Nummer, Ort und PLZ, ohne Groß-/Kleinschreibung', () => {
    expect(kundeTrifft(k, 'muster')).toBe(true);
    expect(kundeTrifft(k, '00007')).toBe(true);
    expect(kundeTrifft(k, 'KÖLN')).toBe(true);
    expect(kundeTrifft(k, '506')).toBe(true);
    expect(kundeTrifft(k, 'Berlin')).toBe(false);
  });
  it('ein leerer Begriff passt immer', () => {
    expect(kundeTrifft(k, '  ')).toBe(true);
  });
});

describe('ladeKunde', () => {
  it('lädt genau den einen Kunden', async () => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: { id: 'k-1', vat_id: 'DE1' } })) };
    await expect(ladeKunde(apiClient, 'k-1')).resolves.toEqual({ id: 'k-1', vat_id: 'DE1' });
    expect(apiClient.get).toHaveBeenCalledWith('/customers/k-1');
  });
  it('ohne ID kein Aufruf', async () => {
    const apiClient = { get: vi.fn() };
    await expect(ladeKunde(apiClient, '')).resolves.toBeNull();
    expect(apiClient.get).not.toHaveBeenCalled();
  });
  it('ein Fehler geht an den Aufrufer', async () => {
    const apiClient = { get: vi.fn(() => Promise.reject(new Error('404'))) };
    await expect(ladeKunde(apiClient, 'x')).rejects.toThrow('404');
  });
});
