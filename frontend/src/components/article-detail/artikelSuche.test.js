import { describe, expect, it } from 'vitest';
import {
  druckText, filterArtikel, masseText, materialText, merkmale, merkmaleKurz, schemaSchluessel, suchtext, zahl,
} from './artikelSuche';

// Reiter „Artikel“ am Produkt (2026-10-12): Suche im Klartext über Nummer,
// Maße, Material, Druck und die Template-Werte.

const SCHEMA = {
  id: 'T1', name: 'Beutel', version: 2,
  fields: [
    { key: 'stanzung', label: 'Stanzung', type: 'select', order: 0,
      options: [{ value: 'euroloch_rund', label: 'Euroloch rund' }, { value: 'ohne', label: 'Ohne' }] },
    { key: 'klebeverschluss', label: 'Klebeverschluss', type: 'toggle', order: 1 },
    { key: 'griffloch', label: 'Griffloch', type: 'select', order: 2, allow_multiple: true,
      options: [{ value: 'rund', label: 'Rund' }, { value: 'oval', label: 'Oval' }] },
    { key: 'durchmesser', label: 'Durchmesser', type: 'number', order: 3,
      condition: { field_key: 'griffloch', values: ['rund'] } },
    { key: 'farbe', label: 'Folienfarbe', type: 'select', order: 4, allow_alternatives: true,
      options: [{ value: 'weiss', label: 'Weiß' }, { value: 'natur', label: 'Natur' }] },
  ],
};

const MIT_EUROLOCH = {
  id: 'v1', article_number_7: '1234567', width: 200, length: 300, material: 'ldpe',
  material_thickness: 50, weight_per_1000: 12.5, print_sides: 'ds1', color_count: 'fz2',
  template_id: 'T1', template_version: 2,
  template_values: { stanzung: 'euroloch_rund', klebeverschluss: true },
};
const OHNE_STANZUNG = {
  id: 'v2', article_number_7: '7654321', width: 200, length: 300, material: 'ldpe',
  material_thickness: 50, template_id: 'T1', template_version: 2,
  template_values: { stanzung: 'ohne', klebeverschluss: false },
};
const KLEIN = {
  id: 'v3', article_number_7: 'SONDER-12', width: 12.5, length: 80, material: 'pet',
  material_thickness: 12, compound_materials: [{ material: 'pe', thickness: 40 }],
};

const ALLE = [MIT_EUROLOCH, OHNE_STANZUNG, KLEIN];
const AUFGELOEST = { ldpe: 'LDPE', pet: 'PET', pe: 'PE', ds1: '1-seitig', fz2: '2 Farben' };
const resolveProperty = (wert) => AUFGELOEST[wert] || wert;
const kontext = { schemaFuer: (v) => (v.template_id ? SCHEMA : null), resolveProperty };
const nummern = (liste) => liste.map(({ variant }) => variant.article_number_7);

describe('merkmale', () => {
  it('zeigt Feldnamen und Optionen im Klartext, in der Reihenfolge des Templates', () => {
    expect(merkmale(MIT_EUROLOCH, SCHEMA)).toEqual([
      { key: 'stanzung', label: 'Stanzung', text: 'Euroloch rund' },
      { key: 'klebeverschluss', label: 'Klebeverschluss', text: 'Ja' },
    ]);
    expect(merkmaleKurz(OHNE_STANZUNG, SCHEMA)).toBe('Stanzung: Ohne · Klebeverschluss: Nein');
  });

  it('Mehrfachfelder je Instanz, mit den sichtbaren Kindern', () => {
    const v = { template_values: { griffloch: [
      { griffloch: 'rund', children: { durchmesser: 8 } },
      { griffloch: 'oval', children: { durchmesser: 9 } },
    ] } };
    // Bei „Oval“ ist der Durchmesser ausgeblendet, wie in Maske und PDF.
    expect(merkmaleKurz(v, SCHEMA)).toBe('Griffloch: Rund (Durchmesser: 8); Oval');
  });

  it('Alternativen stehen hinter dem Hauptwert', () => {
    const v = { template_values: { farbe: { primary: 'weiss', alternatives: ['natur'] } } };
    expect(merkmaleKurz(v, SCHEMA)).toBe('Folienfarbe: Weiß (Alt: Natur)');
  });

  it('ohne Schema der Schlüssel als Name, nie „[object Object]“ oder „true“', () => {
    const v = { template_values: {
      stanzung: 'euroloch_rund', klebeverschluss: true,
      griffloch: [{ griffloch: 'rund', children: { durchmesser: 8 } }],
    } };
    const kurz = merkmaleKurz(v, null);
    expect(kurz).toBe('stanzung: euroloch_rund · klebeverschluss: Ja · griffloch: rund, 8');
    expect(kurz).not.toMatch(/object|true/);
  });

  it('ohne Template-Werte nichts', () => {
    expect(merkmale(KLEIN, null)).toEqual([]);
    expect(merkmale({ template_values: { leer: '' } }, null)).toEqual([]);
  });
});

describe('Spalten', () => {
  it('Zahlen wie auf dem Beleg', () => {
    expect(zahl(200.0)).toBe('200');
    expect(zahl(12.5)).toBe('12,5');
    expect(zahl(0)).toBe('');
    expect(zahl(null)).toBe('');
    expect(masseText(KLEIN)).toBe('12,5 × 80');
    // Ein einzelnes Maß nennt seinen Namen (Meterware, seit 2026-11-26).
    expect(masseText({ width: 100 })).toBe('Breite 100');
    expect(masseText({ width: 0, length: 300 })).toBe('Länge 300');
    expect(masseText({})).toBe('');
  });

  it('Material samt Verbund, Druck aufgelöst', () => {
    expect(materialText(KLEIN, resolveProperty)).toBe('PET\u00a012\u00a0µ / PE\u00a040\u00a0µ');
    expect(druckText(MIT_EUROLOCH, resolveProperty)).toBe('1-seitig, 2 Farben');
    expect(druckText({ print_sides: 'none', color_count: '0' }, resolveProperty)).toBe('');
  });

  it('Schlüssel des Schemas mit Version', () => {
    expect(schemaSchluessel(MIT_EUROLOCH)).toBe('T1:2');
    expect(schemaSchluessel({ template_id: 'T1' })).toBe('T1:latest');
    expect(schemaSchluessel(KLEIN)).toBeNull();
  });
});

describe('filterArtikel', () => {
  it('ohne Suchbegriff alle, mit ihrer Stelle im Produkt', () => {
    expect(filterArtikel(ALLE, '  ', kontext).map((t) => t.index)).toEqual([0, 1, 2]);
  });

  it('findet über den Klartext eines Template-Werts', () => {
    expect(nummern(filterArtikel(ALLE, 'euroloch', kontext))).toEqual(['1234567']);
    expect(nummern(filterArtikel(ALLE, 'klebeverschluss: nein', kontext))).toEqual(['7654321']);
  });

  it('jedes Wort muss vorkommen, die Reihenfolge ist egal', () => {
    expect(nummern(filterArtikel(ALLE, '200x300 ldpe', kontext))).toEqual(['1234567', '7654321']);
    expect(nummern(filterArtikel(ALLE, 'LDPE 200×300', kontext))).toEqual(['1234567', '7654321']);
    expect(nummern(filterArtikel(ALLE, 'ldpe euroloch', kontext))).toEqual(['1234567']);
    expect(filterArtikel(ALLE, 'ldpe pet', kontext)).toEqual([]);
  });

  it('Kommazahl in beiden Schreibweisen, Stärke mit und ohne Leerzeichen', () => {
    expect(nummern(filterArtikel(ALLE, '12,5', kontext))).toEqual(['1234567', 'SONDER-12']);
    expect(nummern(filterArtikel(ALLE, '12.5 x 80', kontext))).toEqual(['SONDER-12']);
    expect(nummern(filterArtikel(ALLE, '50µ', kontext))).toEqual(['1234567', '7654321']);
  });

  it('Nummer, Verbund und Druck', () => {
    expect(nummern(filterArtikel(ALLE, 'sonder', kontext))).toEqual(['SONDER-12']);
    expect(nummern(filterArtikel(ALLE, '765', kontext))).toEqual(['7654321']);
    expect(nummern(filterArtikel(ALLE, 'pe 40', kontext))).toEqual(['SONDER-12']);
    expect(nummern(filterArtikel(ALLE, '2 farben', kontext))).toEqual(['1234567']);
  });

  it('die Stelle bleibt die im Produkt, nicht die in der Trefferliste', () => {
    expect(filterArtikel(ALLE, 'sonder', kontext)).toEqual([{ variant: KLEIN, index: 2 }]);
  });

  it('mit Schema der Klartext, ohne Schema (Template gelöscht) der gespeicherte Schlüssel', () => {
    expect(suchtext(MIT_EUROLOCH, { schema: SCHEMA })).toContain('stanzung: euroloch rund');
    expect(filterArtikel(ALLE, 'euroloch_rund', kontext)).toEqual([]);
    expect(nummern(filterArtikel(ALLE, 'euroloch_rund', { resolveProperty }))).toEqual(['1234567']);
  });
});
