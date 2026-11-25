import { describe, expect, it } from 'vitest';
import { matchArticles, sucheProdukte } from './articleSearch';

// `sucheProdukte` (seit 2026-11-24, CLAUDE.md §5.10): Namenstreffer aus der
// schlanken Produktauswahl, Artikeltreffer von `GET /articles/variant-search`,
// in derselben Form wie `matchArticles`.
const PRODUKTE = [
  { id: 'a', name: 'Bodenbeutel', is_active: true, variant_count: 3 },
  { id: 'b', name: 'Flachbeutel', is_active: true, variant_count: 1 },
  { id: 'c', name: 'Folie', is_active: true, variant_count: 0 },
];
const SERVER = [
  { article: { id: 'b', name: 'Flachbeutel', is_active: true },
    variants: [{ id: 'vb1', article_number_7: '4711001', name: '' }] },
  { article: { id: 'x', name: 'Altprodukt', is_active: false },
    variants: [{ id: 'vx1', article_number_7: '4711999' }] },
];

describe('sucheProdukte', () => {
  it('ohne Begriff alle Produkte ohne Artikelzeilen', () => {
    expect(sucheProdukte(PRODUKTE, '  ', SERVER))
      .toEqual(PRODUKTE.map((article) => ({ article, variants: [] })));
  });

  it('Namenstreffer aus der Auswahl', () => {
    expect(sucheProdukte(PRODUKTE, 'beutel', []).map((t) => t.article.id)).toEqual(['a', 'b']);
  });

  it('Artikeltreffer vom Server, über die ID ans Produkt der Auswahl gehängt', () => {
    const ergebnis = sucheProdukte(PRODUKTE, '4711', SERVER);
    expect(ergebnis).toHaveLength(1);
    expect(ergebnis[0].article).toBe(PRODUKTE[1]);
    expect(ergebnis[0].variants.map((v) => v.id)).toEqual(['vb1']);
  });

  it('Namen- und Artikeltreffer zusammen, in der Reihenfolge der Auswahl', () => {
    const server = [{ article: { id: 'c' }, variants: [{ id: 'vc1', name: 'Folie lang' }] }];
    const ergebnis = sucheProdukte(PRODUKTE, 'fol', server);
    expect(ergebnis.map((t) => [t.article.id, t.variants.map((v) => v.id)])).toEqual([['c', ['vc1']]]);
    const beides = sucheProdukte(PRODUKTE, 'beutel', [{ article: { id: 'a' }, variants: [{ id: 'va', name: 'Beutel klein' }] }]);
    expect(beides.map((t) => [t.article.id, t.variants.length])).toEqual([['a', 1], ['b', 0]]);
  });

  it('ein Artikeltreffer eines Produkts außerhalb der Auswahl (inaktiv) erscheint nicht', () => {
    expect(sucheProdukte(PRODUKTE, '4711999', SERVER)).toEqual([]);
  });

  it('eine veraltete Serverantwort zeigt nur, was zum aktuellen Begriff passt', () => {
    const veraltet = [{ article: { id: 'b' }, variants: [
      { id: '1', article_number_7: '4711001' }, { id: '2', article_number_7: '4712000' }] }];
    expect(sucheProdukte(PRODUKTE, '4711', veraltet)[0].variants.map((v) => v.id)).toEqual(['1']);
  });

  it('durchsucht nicht die Artikel eines schon geladenen Produkts – das ist Sache des Servers', () => {
    const voll = [{ ...PRODUKTE[0], variants: [{ id: 'v', article_number_7: '999' }] }];
    expect(sucheProdukte(voll, '999', [])).toEqual([]);
  });
});

describe('matchArticles bleibt unverändert (Produktliste)', () => {
  const VOLL = [
    { id: 'a', name: 'Bodenbeutel', variants: [{ id: 'v1', article_number_7: '1234567', name: 'klein' }] },
    { id: 'b', name: 'Folie', variants: [{ id: 'v2', article_number_7: '7654321' }] },
  ];

  it('sucht über Name und Artikel der geladenen Produkte', () => {
    expect(matchArticles(VOLL, '123')).toEqual([{ article: VOLL[0], variants: [VOLL[0].variants[0]] }]);
    expect(matchArticles(VOLL, 'folie')).toEqual([{ article: VOLL[1], variants: [] }]);
    expect(matchArticles(VOLL, '')).toEqual(VOLL.map((article) => ({ article, variants: [] })));
  });
});
