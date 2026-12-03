import { describe, expect, it } from 'vitest';
import { STATUS, TON, statusKlasse, vorgangKlasse } from './belegStatus';
import {
  FRACHT, LIEFERSCHEIN, PICKLISTE, WARENAUSGANG, logistikKachel, logistikKlasse, logistikLabel,
} from './logistikStatus';

// Lager und Logistik nutzen dieselben Töne wie die Belege (2026-12-04).
// Vorher legte jede Seite ihre Farben selbst fest: „Abgeholt" war im
// Warenausgang grün und in der Fracht blau.

const SAETZE = { PICKLISTE, WARENAUSGANG, FRACHT, LIEFERSCHEIN };

describe('logistikStatus', () => {
  it('jeder Status hat ein Wort und einen bekannten Ton', () => {
    for (const satz of Object.values(SAETZE)) {
      for (const [wort, ton] of Object.values(satz)) {
        expect(wort).toBeTruthy();
        expect(TON[ton]).toBeTruthy();
      }
    }
  });

  it('innerhalb einer Liste sieht jeder Status anders aus', () => {
    for (const [name, satz] of Object.entries(SAETZE)) {
      const toene = Object.values(satz).map(([, ton]) => ton);
      expect([name, new Set(toene).size]).toEqual([name, toene.length]);
    }
  });

  it('gleiches Wort, gleiche Farbe - auch über die Bereiche hinweg', () => {
    expect(logistikKlasse(PICKLISTE, 'versendet')).toBe(statusKlasse('sent'));
    expect(logistikKlasse(LIEFERSCHEIN, 'entwurf')).toBe(statusKlasse('draft'));
    // „Abgeholt" gibt es im Warenausgang und in der Fracht.
    expect(logistikLabel(WARENAUSGANG, 'picked_up')).toBe(logistikLabel(FRACHT, 'abgeholt'));
    expect(logistikKlasse(WARENAUSGANG, 'picked_up')).toBe(logistikKlasse(FRACHT, 'abgeholt'));
    // Zugestellt ist dasselbe wie die Vorgangsstufe „Geliefert".
    expect(logistikKlasse(FRACHT, 'zugestellt')).toBe(vorgangKlasse('geliefert'));
  });

  it('die Wörter eines Belegstatus haben auch hier dessen Ton', () => {
    const belegTon = Object.fromEntries(Object.values(STATUS));
    for (const satz of Object.values(SAETZE)) {
      for (const [wort, ton] of Object.values(satz)) {
        if (belegTon[wort]) expect([wort, ton]).toEqual([wort, belegTon[wort]]);
      }
    }
  });

  it('ein unbekannter Status ist grau und behält sein Wort', () => {
    expect(logistikKlasse(FRACHT, 'irgendwas')).toBe(TON.grau);
    expect(logistikLabel(FRACHT, 'irgendwas')).toBe('irgendwas');
    expect(logistikLabel(FRACHT, undefined)).toBe('');
    expect(logistikKachel(PICKLISTE, 'irgendwas').flaeche).toBe('bg-gray-100');
  });

  it('jede Kachel hat alle Farben ihres Tons', () => {
    for (const satz of Object.values(SAETZE)) {
      for (const status of Object.keys(satz)) {
        const k = logistikKachel(satz, status);
        expect(Object.keys(k).sort()).toEqual(['flaeche', 'punkt', 'symbol', 'wort', 'zahl']);
      }
    }
  });
});
