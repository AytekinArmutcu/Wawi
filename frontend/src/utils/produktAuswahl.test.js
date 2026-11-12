import { describe, expect, it } from 'vitest';
import { mehrfachLoeschenText, waehlbareProdukte } from './produktAuswahl';

// CLAUDE.md §5.1a (2026-11-12): stillgelegte Produkte stehen in keiner Auswahl
// für neue Positionen – ein schon gewähltes bleibt sichtbar.

const PRODUKTE = [
  { id: 'a', name: 'Aktiv', is_active: true },
  { id: 'b', name: 'Stillgelegt', is_active: false },
  { id: 'c', name: 'Altbestand ohne Feld' },
];

describe('waehlbareProdukte', () => {
  it('blendet inaktive Produkte aus, Altbestand ohne Feld gilt als aktiv', () => {
    expect(waehlbareProdukte(PRODUKTE).map((p) => p.id)).toEqual(['a', 'c']);
  });

  it('lässt ein schon gewähltes inaktives Produkt stehen', () => {
    expect(waehlbareProdukte(PRODUKTE, 'b').map((p) => p.id)).toEqual(['a', 'b', 'c']);
  });

  it('eine fremde gewählte ID holt kein anderes inaktives zurück', () => {
    expect(waehlbareProdukte(PRODUKTE, 'x').map((p) => p.id)).toEqual(['a', 'c']);
  });

  it('kommt mit fehlender Liste zurecht', () => {
    expect(waehlbareProdukte(undefined)).toEqual([]);
    expect(waehlbareProdukte(null, 'a')).toEqual([]);
  });
});

describe('mehrfachLoeschenText', () => {
  it('ohne Absagen nur die Zahl', () => {
    expect(mehrfachLoeschenText({ deleted_count: 2, nicht_geloescht: [] }))
      .toEqual({ text: '2 Produkte gelöscht.', teilweise: false });
  });

  it('nennt höchstens drei, dann „und N weitere“', () => {
    const nicht = ['A', 'B', 'C', 'D', 'E'].map((n) => ({ id: n, name: n, grund: 'kommt vor in: 1 Angebot' }));
    const { text, teilweise } = mehrfachLoeschenText({ deleted_count: 1, nicht_geloescht: nicht });
    expect(teilweise).toBe(true);
    expect(text).toContain('1 Produkt gelöscht.');
    expect(text).toContain('C (kommt vor in: 1 Angebot) und 2 weitere');
    expect(text).not.toContain('D (');
  });
});
