import { describe, expect, it } from 'vitest';
import {
  MAX_BOX_ZEILEN, boxZeileGueltig, boxZeileText, boxenAnzahl, boxenAnzahlText, boxenNutzlast,
  boxenRechnung, boxenSumme, boxenText, ganzeZahl,
} from './boxen';

// Boxen je Lieferung (CLAUDE.md §5.5): Summe und Schreibweise wie
// `backend/utils/boxen.py` – die Menge selbst rechnet der Server.

const ZWEI = [{ count: 10, per_box: 1000 }, { count: 1, per_box: 300 }];

describe('boxen', () => {
  it('rechnet Stück und Boxen', () => {
    expect(boxenSumme(ZWEI)).toBe(10300);
    expect(boxenAnzahl(ZWEI)).toBe(11);
    expect(boxenSumme([])).toBe(0);
    expect(boxenSumme(undefined)).toBe(0);
  });

  it('schreibt wie das Pickliste-PDF', () => {
    expect(boxZeileText(ZWEI[0])).toBe('10 × 1.000');
    expect(boxenText(ZWEI)).toBe('10 × 1.000, 1 × 300');
    expect(boxenRechnung(ZWEI)).toBe('10 × 1.000 + 1 × 300 = 10.300');
    expect(boxenAnzahlText(11)).toBe('11 Boxen');
    expect(boxenAnzahlText(1)).toBe('1 Box');
    expect(boxenAnzahlText(0)).toBe('');
    expect(boxenText([])).toBe('');
    expect(boxenRechnung([])).toBe('');
  });

  it('nimmt nur ganze Zahlen ab 1 aus den Eingabefeldern', () => {
    expect(ganzeZahl('12')).toBe(12);
    expect(ganzeZahl(' 7 ')).toBe(7);
    for (const wert of ['', '0', '-1', '1.5', '1,5', 'zehn', null, undefined]) {
      expect(ganzeZahl(wert)).toBeNull();
    }
    expect(boxZeileGueltig({ count: '2', per_box: '500' })).toBe(true);
    expect(boxZeileGueltig({ count: '2', per_box: '' })).toBe(false);
    // Unvollständige Zeilen zählen nicht mit
    expect(boxenSumme([...ZWEI, { count: '3', per_box: '' }])).toBe(10300);
  });

  it('schickt nur Anzahl und Stück je Box als Zahl', () => {
    expect(boxenNutzlast([{ _uid: 'a', count: '10', per_box: '1000' }]))
      .toEqual([{ count: 10, per_box: 1000 }]);
    expect(MAX_BOX_ZEILEN).toBe(20);
  });
});
