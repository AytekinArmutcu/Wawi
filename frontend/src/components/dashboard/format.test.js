import { describe, expect, it } from 'vitest';
import {
  formatAnzahl, formatEuro, formatProzent, formatStueck, formatTage, formatTausend, formatWert,
  monatKurz, veraenderungProzent, vorjahrVergleich,
} from './format';

describe('Formatierer des Dashboards', () => {
  it('Tage mit hoechstens einer Nachkommastelle, genau eins in der Einzahl', () => {
    expect(formatTage(2.4)).toBe('2,4 Tage');
    expect(formatTage(12)).toBe('12 Tage');
    expect(formatTage(1)).toBe('1 Tag');
    expect(formatTage(0)).toBe('0 Tage');
    expect(formatTage(null)).toBe('–');
    expect(formatWert(23.44, 'tage')).toBe('23,4 Tage');
  });

  it('Euro ganz, ab einer Million in Mio', () => {
    expect(formatEuro(84300)).toBe('84.300 €');
    expect(formatEuro(84300.6)).toBe('84.301 €');
    expect(formatEuro(0)).toBe('0 €');
    expect(formatEuro(-1250)).toBe('-1.250 €');
    expect(formatEuro(1_020_000)).toBe('1,02 Mio €');
    expect(formatEuro(999_999)).toBe('999.999 €');
    expect(formatEuro(null)).toBe('–');
    expect(formatEuro(undefined)).toBe('–');
  });

  it('Stück, Prozent und Anzahl', () => {
    expect(formatStueck(412000)).toBe('412.000 Stk.');
    expect(formatProzent(42)).toBe('42 %');
    expect(formatProzent(42.54)).toBe('42,5 %');
    expect(formatAnzahl(1204)).toBe('1.204');
    expect(formatStueck(null)).toBe('–');
    expect(formatProzent(null)).toBe('–');
    expect(formatAnzahl(null)).toBe('–');
  });

  it('formatWert nach Einheit, unbekannte Einheit wie Anzahl', () => {
    expect(formatWert(84300, 'eur')).toBe('84.300 €');
    expect(formatWert(412000, 'stueck')).toBe('412.000 Stk.');
    expect(formatWert(42, 'prozent')).toBe('42 %');
    expect(formatWert(7, 'anzahl')).toBe('7');
    expect(formatWert(7, 'irgendwas')).toBe('7');
    expect(formatWert(null, 'eur')).toBe('–');
  });

  it('Veränderung zum Vorjahr', () => {
    expect(veraenderungProzent(110, 100)).toBeCloseTo(10);
    expect(veraenderungProzent(90, 100)).toBeCloseTo(-10);
    expect(veraenderungProzent(50, 0)).toBeNull();
    expect(veraenderungProzent(50, null)).toBeNull();
    expect(veraenderungProzent(null, 100)).toBeNull();
  });

  it('Vorjahresvergleich: Plus, Minus, gleich, ohne Vorjahr', () => {
    expect(vorjahrVergleich(112, 100)).toEqual({ text: '+12 % zum Vorjahr', richtung: 'plus' });
    expect(vorjahrVergleich(92, 100)).toEqual({ text: '−8 % zum Vorjahr', richtung: 'minus' });
    expect(vorjahrVergleich(100, 100)).toEqual({ text: '±0 % zum Vorjahr', richtung: 'gleich' });
    expect(vorjahrVergleich(100, 0)).toEqual({ text: 'Vorjahr: –', richtung: 'keine' });
    expect(vorjahrVergleich(100, null)).toBeNull();
    // Ein negatives Vorjahr: die Richtung folgt der Verbesserung.
    expect(vorjahrVergleich(-50, -100).richtung).toBe('plus');
    // Fehlt der aktuelle Wert, steht der Vorjahreswert selbst da.
    expect(vorjahrVergleich(null, 5000, 'eur')).toEqual({ text: 'Vorjahr: 5.000 €', richtung: 'keine' });
    // Ohne Feld kein Vergleich.
    expect(vorjahrVergleich(100, undefined)).toBeNull();
  });

  it('Monate kurz und Tausender', () => {
    expect(monatKurz('2026-01')).toBe('Jan');
    expect(monatKurz('2026-03')).toBe('Mär');
    expect(monatKurz('2026-12')).toBe('Dez');
    expect(monatKurz('kaputt')).toBe('kaputt');
    expect(formatTausend(84300)).toBe('84');
    expect(formatTausend(500)).toBe('0,5');
    expect(formatTausend(0)).toBe('0');
    expect(formatTausend(null)).toBe('–');
  });
});
