import { describe, expect, it } from 'vitest';
import { kuerzelZuNutzer, vertreterKuerzel } from './vertreterKuerzel';

describe('vertreterKuerzel', () => {
  it('nimmt zwei Buchstaben des Vornamens und einen des Nachnamens', () => {
    expect(vertreterKuerzel({ first_name: 'Torben', last_name: 'Andreas' })).toBe('TOA');
  });

  it('schreibt groß und ignoriert Leerraum außen', () => {
    expect(vertreterKuerzel({ first_name: '  torben ', last_name: ' andreas\t' })).toBe('TOA');
  });

  it('nimmt ohne Nachnamen drei Buchstaben des Vornamens', () => {
    expect(vertreterKuerzel({ first_name: 'Torben', last_name: '   ' })).toBe('TOR');
  });

  it('nimmt ohne Namen die ersten drei Zeichen vor dem @', () => {
    expect(vertreterKuerzel({ email: 'anna.eckert@firma.de' })).toBe('ANN');
  });

  it('nimmt ohne Vornamen die Adresse, auch wenn ein Nachname da ist', () => {
    // So rechneten alle fünf bisher richtigen Fassungen.
    expect(vertreterKuerzel({ last_name: 'Andreas', email: 'te@firma.de' })).toBe('TE');
  });

  it('gibt ohne alles eine leere Zeichenkette', () => {
    expect(vertreterKuerzel({})).toBe('');
    expect(vertreterKuerzel(null)).toBe('');
    expect(vertreterKuerzel(undefined)).toBe('');
  });

  it('behält Umlaute und schreibt sie groß', () => {
    expect(vertreterKuerzel({ first_name: 'Özlem', last_name: 'Ünal' })).toBe('ÖZÜ');
  });
});

describe('kuerzelZuNutzer', () => {
  const users = [
    { id: 'u1', first_name: 'Torben', last_name: 'Andreas', email: 'anna.eckert@firma.de' },
    { id: 'u2' },
  ];

  it('schlägt den Nutzer über die ID nach', () => {
    expect(kuerzelZuNutzer(users, 'u1')).toBe('TOA');
  });

  it('gibt für eine unbekannte oder fehlende ID „–“', () => {
    expect(kuerzelZuNutzer(users, 'weg')).toBe('–');
    expect(kuerzelZuNutzer(users, null)).toBe('–');
    expect(kuerzelZuNutzer(undefined, 'u1')).toBe('–');
  });

  // Bis 2026-11-26 eine leere Zeichenkette – ein leerer Kreis in der Liste.
  it('gibt für einen bekannten Nutzer ohne Namen und Adresse „–“', () => {
    expect(kuerzelZuNutzer(users, 'u2')).toBe('–');
  });

  it('nimmt das fertige Kürzel der schlanken Liste (GET /users/lookup)', () => {
    const liste = [{ id: 'u1', first_name: 'Torben', last_name: 'Andreas', is_active: true, kuerzel: 'TOA' },
      { id: 'u3', first_name: null, last_name: null, is_active: true, kuerzel: 'ADM' },
      { id: 'u4', first_name: null, last_name: null, is_active: true, kuerzel: '' }];
    expect(kuerzelZuNutzer(liste, 'u1')).toBe('TOA');
    expect(kuerzelZuNutzer(liste, 'u3')).toBe('ADM');
    expect(kuerzelZuNutzer(liste, 'u4')).toBe('–');
  });
});
