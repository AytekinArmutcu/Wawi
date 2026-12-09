import { describe, expect, it } from 'vitest';
import {
  bestellnummern, druckText, eintraege, ersterUndRest, farbenText, kundenNamen,
  lieferantenNamen, masseSortwert, materialText, motivText, optikText, suchtext,
} from './musterAnzeige';

// Wie ein Muster in Tabelle, Filter und Suche heißt (seit 2026-12-09).
const resolve = (wert, feld) => ({
  material: { ldpe: 'LDPE', pet: 'PET' },
  print_sides: { one_sided: '1-seitig' },
  color_count: { fz: 'Flexodruck Zusatz', 4: '4 Farben' },
  print_motif: { voll: 'Vollflächig' },
  material_look: { transparent: 'Transparent' },
}[feld]?.[wert] ?? wert);

describe('Farbanzahl', () => {
  it('zeigt ein Kürzel aus den Produkteinstellungen', () => {
    // Vorher: parseInt('fz') ist NaN, die Farbanzahl fiel still weg.
    expect(farbenText({ color_count: 'fz' }, resolve)).toBe('Flexodruck Zusatz');
    expect(farbenText({ color_count: 'sonder' }, resolve)).toBe('sonder');
  });

  it('nimmt die Bezeichnung der Einstellungen, auch bei einer Zahl', () => {
    expect(farbenText({ color_count: '4' }, resolve)).toBe('4 Farben');
    expect(farbenText({ color_count: 4 }, resolve)).toBe('4 Farben');
  });

  it('hängt an eine blanke Zahl „-farbig“', () => {
    expect(farbenText({ color_count: '2' }, resolve)).toBe('2-farbig');
  });

  it('zeigt nichts ohne Druck', () => {
    expect(farbenText({ color_count: '0' }, resolve)).toBe('');
    expect(farbenText({ color_count: 0 }, resolve)).toBe('');
    expect(farbenText({ color_count: null }, resolve)).toBe('');
    expect(farbenText({}, resolve)).toBe('');
  });
});

describe('Druck, Motiv, Material', () => {
  it('nennt Seiten und Farben, das Motiv eigens', () => {
    const muster = { print_sides: 'one_sided', color_count: 'fz', print_motif: 'voll' };
    expect(druckText(muster, resolve)).toBe('1-seitig, Flexodruck Zusatz');
    expect(motivText(muster, resolve)).toBe('Vollflächig');
  });

  it('bleibt leer ohne Druck und ohne Motiv', () => {
    expect(druckText({ print_sides: 'none', color_count: '0' }, resolve)).toBe('');
    expect(motivText({}, resolve)).toBe('');
    expect(motivText({ print_motif: 'none' }, resolve)).toBe('');
  });

  it('zeigt Material samt Verbund und die Optik', () => {
    const muster = {
      material: 'ldpe',
      material_thickness: 50,
      material_look: 'transparent',
      compound_materials: [{ material: 'pet', thickness: 12 }],
    };
    expect(materialText(muster, resolve).replace(/ /g, ' ')).toBe('LDPE 50 µ / PET 12 µ');
    expect(optikText(muster, resolve)).toBe('Transparent');
    expect(optikText({}, resolve)).toBe('');
  });
});

describe('Kunden, Lieferanten, Bestellungen', () => {
  it('nennt alle Kunden, den der ersten Buchung zuerst', () => {
    const muster = {
      customer_name: 'Alpha GmbH',
      customers: [{ id: 'k-1', name: 'Alpha GmbH' }, { id: 'k-2', name: 'Beta KG' }],
    };
    expect(kundenNamen(muster)).toEqual(['Alpha GmbH', 'Beta KG']);
  });

  it('fällt ohne Liste auf den gespeicherten Namen zurück', () => {
    // Antwort eines älteren Servers oder ein Muster ganz ohne ID.
    expect(kundenNamen({ customer_name: 'Alpha GmbH' })).toEqual(['Alpha GmbH']);
    expect(lieferantenNamen({ supplier_name: 'Folien AG', suppliers: [] })).toEqual(['Folien AG']);
    expect(kundenNamen({})).toEqual([]);
  });

  it('überspringt Einträge ohne Namen', () => {
    expect(kundenNamen({ customers: [{ id: 'k-1', name: '' }, { id: 'k-2', name: 'Beta KG' }] }))
      .toEqual(['Beta KG']);
  });

  it('kürzt eine Liste auf den ersten Eintrag und die Zahl der übrigen', () => {
    expect(ersterUndRest(['BEST-1', 'BEST-2', 'BEST-3'])).toEqual({
      erster: 'BEST-1', rest: 2, alle: 'BEST-1, BEST-2, BEST-3',
    });
    expect(ersterUndRest(['BEST-1'])).toEqual({ erster: 'BEST-1', rest: 0, alle: 'BEST-1' });
    expect(ersterUndRest([])).toEqual({ erster: '', rest: 0, alle: '' });
  });

  it('liest die Bestellnummern', () => {
    expect(bestellnummern({ source_order_numbers: ['BEST-1', '', null, 'BEST-2'] })).toEqual(['BEST-1', 'BEST-2']);
    expect(bestellnummern({})).toEqual([]);
  });
});

describe('Suche und Sortierung', () => {
  const muster = {
    article_name: 'Flachbeutel',
    variant_number: '5009163',
    dimensions: '200 x 300 + 40 mm',
    width: 200,
    length: 300,
    material: 'ldpe',
    material_thickness: 50,
    print_sides: 'one_sided',
    color_count: 'fz',
    print_motif: 'voll',
    customers: [{ id: 'k-1', name: 'Alpha GmbH' }, { id: 'k-2', name: 'Beta KG' }],
    suppliers: [{ id: 'l-1', name: 'Folien AG' }],
    source_order_numbers: ['BEST-2026-00001'],
    location: 'Regal B',
    notes: 'Messe',
  };

  it('findet alles, was die Zeile zeigt', () => {
    const text = suchtext(muster, resolve);
    ['flachbeutel', '5009163', '200 x 300', 'ldpe', '1-seitig', 'flexodruck zusatz',
      'vollflächig', 'alpha gmbh', 'beta kg', 'folien ag', 'best-2026-00001', 'regal b', 'messe']
      .forEach((wort) => expect(text).toContain(wort));
  });

  it('sortiert die Maße über die Zahlen', () => {
    expect(masseSortwert({ width: 90, length: 1200 })).toEqual([90, 1200]);
    // „90“ stünde als Text hinter „200“.
    expect(masseSortwert({ width: null, length: undefined })).toEqual([null, null]);
  });
});

describe('Einträge', () => {
  it('schreibt Einzahl und Mehrzahl aus', () => {
    // Vorher „3 Eintrag(e)“.
    expect(eintraege(1)).toBe('1 Eintrag');
    expect(eintraege(0)).toBe('0 Einträge');
    expect(eintraege(3)).toBe('3 Einträge');
    expect(eintraege(1200)).toBe('1.200 Einträge');
  });
});
