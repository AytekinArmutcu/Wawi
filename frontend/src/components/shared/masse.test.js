import { describe, expect, it } from 'vitest';
import { massFehlt, masseText, masszahl } from './masse';

// Gespiegelt in backend/utils/format.masse_text; dieselben Fälle prüft
// backend/tests/test_masse_text.py gegen beide Seiten.
describe('masseText', () => {
  it('beide Maße wie bisher', () => {
    expect(masseText(400, 300)).toBe('400 x 300 mm');
    expect(masseText('89.0', 67.5)).toBe('89 x 67,5 mm');
  });

  it('ohne Länge die Breite mit Namen (Meterware)', () => {
    expect(masseText(400, null)).toBe('Breite 400 mm');
    expect(masseText(400, '')).toBe('Breite 400 mm');
    expect(masseText(400, 0)).toBe('Breite 400 mm');
    expect(masseText(12.5, undefined)).toBe('Breite 12,5 mm');
  });

  it('ohne Breite die Länge mit Namen', () => {
    expect(masseText(null, 300)).toBe('Länge 300 mm');
    expect(masseText('0', '300')).toBe('Länge 300 mm');
  });

  it('ohne beide leer, nie ein Strich', () => {
    expect(masseText(null, null)).toBe('');
    expect(masseText('', 0)).toBe('');
    expect(masseText(' ', undefined)).toBe('');
  });

  it('Trenner, Einheit und Zahlformat lassen sich wählen', () => {
    expect(masseText(200, 300, { trenner: ' × ' })).toBe('200 × 300 mm');
    expect(masseText(400, null, { einheit: '' })).toBe('Breite 400');
    expect(masseText(400, 300, { einheit: 'cm', trenner: 'x' })).toBe('400x300 cm');
    expect(masseText(1.5, null, { zahl: String })).toBe('Breite 1.5 mm');
  });
});

describe('masszahl und massFehlt', () => {
  it('wie utils/format.masszahl', () => {
    expect(masszahl(89.0)).toBe('89');
    expect(masszahl('12.5')).toBe('12,5');
    expect(masszahl(1.23456)).toBe('1,235');
    expect(masszahl(0.0625)).toBe('0,062');
    expect(masszahl(0.1875)).toBe('0,188');
    expect(masszahl('abc')).toBe('abc');
    expect(masszahl(null)).toBe('');
    expect(masszahl('')).toBe('');
  });

  it('kein Maß: leer, Leerraum, 0', () => {
    expect(massFehlt(null)).toBe(true);
    expect(massFehlt('')).toBe(true);
    expect(massFehlt('  ')).toBe(true);
    expect(massFehlt(0)).toBe(true);
    expect(massFehlt('0.0')).toBe(true);
    expect(massFehlt('abc')).toBe(false);
    expect(massFehlt(5)).toBe(false);
  });
});
