import { describe, expect, it } from 'vitest';
import { feldTexte, feldTextePayload } from './feldTexte';

describe('feldTexte – Entwurf im Formular', () => {
  it('füllt fehlende Angaben auf, auch bei Altbestand mit null', () => {
    expect(feldTexte(null)).toEqual({ translations: {}, unit: '', unit_translations: {} });
    expect(feldTexte({ label: 'Karton', translations: null, unit: null, unit_translations: null }))
      .toEqual({ translations: {}, unit: '', unit_translations: {} });
  });

  it('übernimmt vorhandene Angaben als Kopie', () => {
    const feld = { translations: { en: 'Carton' }, unit: 'Stück', unit_translations: { en: 'pcs' } };
    const entwurf = feldTexte(feld);
    expect(entwurf).toEqual(feld);
    entwurf.translations.en = 'x';
    expect(feld.translations.en).toBe('Carton');
  });
});

describe('feldTextePayload – was an den Server geht', () => {
  it('bereinigt außen und lässt leere Übersetzungen weg', () => {
    expect(feldTextePayload({
      type: 'number',
      translations: { en: ' Carton ', tr: '  ' },
      unit: ' Stück ',
      unit_translations: { en: 'pcs', tr: '' },
    })).toEqual({ translations: { en: 'Carton' }, unit: 'Stück', unit_translations: { en: 'pcs' } });
  });

  it('schickt eine Einheit nur am Zahlenfeld', () => {
    const text = feldTextePayload({
      type: 'text', translations: { en: 'Note' }, unit: 'Stück', unit_translations: { en: 'pcs' },
    });
    expect(text).toEqual({ translations: { en: 'Note' }, unit: null, unit_translations: {} });
  });

  it('ohne Einheit auch keine Übersetzung der Einheit', () => {
    expect(feldTextePayload({ type: 'number', unit: '  ', unit_translations: { en: 'pcs' } }))
      .toEqual({ translations: {}, unit: null, unit_translations: {} });
  });

  it('ein Feld ohne die neuen Angaben geht leer hinaus', () => {
    expect(feldTextePayload({ type: 'select', label: 'Stanzung' }))
      .toEqual({ translations: {}, unit: null, unit_translations: {} });
  });
});
