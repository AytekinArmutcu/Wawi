import { describe, expect, it } from 'vitest';
import { feldTexte, feldTextePayload, nameInDerMail } from './feldTexte';

describe('feldTexte – Entwurf im Formular', () => {
  it('füllt fehlende Angaben auf, auch bei Altbestand mit null', () => {
    expect(feldTexte(null)).toEqual({ translations: {}, unit: '', unit_translations: {}, show_label_in_mail: true });
    expect(feldTexte({ label: 'Karton', translations: null, unit: null, unit_translations: null }))
      .toEqual({ translations: {}, unit: '', unit_translations: {}, show_label_in_mail: true });
  });

  it('übernimmt vorhandene Angaben als Kopie', () => {
    const feld = { translations: { en: 'Carton' }, unit: 'Stück', unit_translations: { en: 'pcs' } };
    const entwurf = feldTexte(feld);
    expect(entwurf).toEqual({ ...feld, show_label_in_mail: true });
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
    })).toEqual({ translations: { en: 'Carton' }, unit: 'Stück', unit_translations: { en: 'pcs' }, show_label_in_mail: true });
  });

  it('schickt eine Einheit nur am Zahlenfeld', () => {
    const text = feldTextePayload({
      type: 'text', translations: { en: 'Note' }, unit: 'Stück', unit_translations: { en: 'pcs' },
    });
    expect(text).toEqual({ translations: { en: 'Note' }, unit: null, unit_translations: {}, show_label_in_mail: true });
  });

  it('ohne Einheit auch keine Übersetzung der Einheit', () => {
    expect(feldTextePayload({ type: 'number', unit: '  ', unit_translations: { en: 'pcs' } }))
      .toEqual({ translations: {}, unit: null, unit_translations: {}, show_label_in_mail: true });
  });

  it('ein Feld ohne die neuen Angaben geht leer hinaus', () => {
    expect(feldTextePayload({ type: 'select', label: 'Stanzung' }))
      .toEqual({ translations: {}, unit: null, unit_translations: {}, show_label_in_mail: true });
  });
});

describe('Bezeichnung in der Mail zeigen', () => {
  it('ist an, solange nichts anderes gespeichert ist', () => {
    expect(nameInDerMail({ type: 'number' })).toBe(true);
    expect(nameInDerMail({ type: 'number', show_label_in_mail: null })).toBe(true);
    expect(nameInDerMail({ type: 'number', show_label_in_mail: false })).toBe(false);
    expect(feldTexte({ show_label_in_mail: false }).show_label_in_mail).toBe(false);
  });

  it('ein Ja/Nein-Feld zeigt seinen Namen immer', () => {
    expect(nameInDerMail({ type: 'toggle', show_label_in_mail: false })).toBe(true);
    expect(feldTextePayload({ type: 'toggle', show_label_in_mail: false }).show_label_in_mail).toBe(true);
  });

  it('geht abgeschaltet so an den Server, auch bei Zahl und Datum', () => {
    expect(feldTextePayload({ type: 'select', show_label_in_mail: false }).show_label_in_mail).toBe(false);
    expect(feldTextePayload({ type: 'number', show_label_in_mail: false }).show_label_in_mail).toBe(false);
    expect(feldTextePayload({ type: 'date', show_label_in_mail: false }).show_label_in_mail).toBe(false);
  });
});
