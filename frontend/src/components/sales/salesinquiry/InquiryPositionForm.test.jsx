import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Positionsformular von Verkaufsanfrage und Angebot mit der schlanken
// Produktauswahl (seit 2026-11-24, CLAUDE.md §5.10): Produkt über den Namen,
// Artikel über die Nummer am Server, die Artikel des gewählten Produkts
// nachgeladen.

vi.mock('../../shared/TemplateFieldsSection', () => ({ default: () => null }));
vi.mock('../../shared/AttachmentUploader', () => ({ default: () => null }));
vi.mock('../../shared/StaffelmengenFeld', () => ({ default: () => null }));
vi.mock('./PositionSpecifications', () => ({
  PositionSpecifications: ({ article }) => (
    <div data-testid="specs">{article ? `Kennzeichen ${article.has_printing ? 'mit' : 'ohne'} Druck` : 'kein Produkt'}</div>
  ),
}));

import { InquiryPositionForm } from './InquiryPositionForm';
import { useProduktAuswahl } from '../../shared/useProduktAuswahl';

const ZEILEN = [
  { id: 'a', name: 'Bodenbeutel', is_active: true, variant_count: 2, has_material: true, has_printing: true },
  { id: 'b', name: 'Flachbeutel', is_active: true, variant_count: 1, has_material: true, has_printing: false },
  { id: 'x', name: 'Altbeutel', is_active: false, variant_count: 1 },
];
const VOLL_A = { ...ZEILEN[0], variants: [
  { id: 'v1', article_number_7: '1000001', name: 'klein' },
  { id: 'v2', article_number_7: '1000002', name: 'groß' },
] };
const ARTIKEL_VB1 = {
  article: { id: 'b', name: 'Flachbeutel', is_active: true },
  variant: { id: 'vb1', article_number_7: '4711001', material: 'LDPE', material_thickness: 50,
    width: 200, length: 300, template_values: { stanzung: 'euroloch' } },
};

const client = ({ produktA } = {}) => ({
  get: vi.fn((pfad, optionen) => {
    if (pfad === '/articles/lookup') return Promise.resolve({ data: ZEILEN });
    if (pfad === '/articles/a') return produktA ? produktA() : Promise.resolve({ data: VOLL_A });
    if (pfad === '/articles/variants/vb1') return Promise.resolve({ data: ARTIKEL_VB1 });
    if (pfad === '/articles/variant-search') {
      const q = optionen?.params?.q || '';
      return Promise.resolve({
        data: q.startsWith('47') ? [
          { article: { id: 'b', name: 'Flachbeutel', is_active: true },
            variants: [{ id: 'vb1', article_number_7: '4711001', material: 'LDPE' }] },
          { article: { id: 'x', name: 'Altbeutel', is_active: false },
            variants: [{ id: 'vx1', article_number_7: '4711999' }] },
        ] : [],
        headers: { 'x-total-count': '2' },
      });
    }
    return Promise.reject({ response: { status: 404 } });
  }),
});

const Formular = ({ apiClient, start = {}, rpt = false }) => {
  const toast = vi.fn();
  const { produkte, mitArtikeln, laedtArtikel } = useProduktAuswahl(apiClient, toast);
  const [position, setPosition] = useState({ position_number: 1, article_id: '', staffed_prices: [], ...start });
  const [produktText, setProduktText] = useState(start.article_name || '');
  const [artikelText, setArtikelText] = useState(start.variant_number || '');
  const [produktListe, setProduktListe] = useState(false);
  const [artikelListe, setArtikelListe] = useState(false);
  return (
    <>
      <InquiryPositionForm
        position={position} posIndex={0} canRemove={false}
        articles={produkte} mitArtikeln={mitArtikeln} laedtArtikel={laedtArtikel}
        suppliers={[]} productSettings={{}} weightRules={null} productTemplates={[]}
        articleSearchTerm={produktText} onArticleSearchTermChange={setProduktText}
        showArticleDropdown={produktListe} onShowArticleDropdown={setProduktListe}
        variantSearchTerm={artikelText} onVariantSearchTermChange={setArtikelText}
        showVariantDropdown={artikelListe} onShowVariantDropdown={setArtikelListe}
        showOrderImport={rpt}
        poSearch={{ term: '', results: [], onSearch: () => {}, onShowDropdown: () => {}, onSelect: () => {} }}
        onUpdateRptInfo={() => {}} onAddRptInfo={() => {}} onRemoveRptInfo={() => {}}
        apiClient={apiClient} toast={toast}
        onUpdate={(feld, wert) => setPosition((p) => ({ ...p, [feld]: wert }))}
        onPatchPosition={(patch) => setPosition((p) => ({ ...p, ...patch }))}
        onAttachmentsChange={() => {}}
      />
      <pre data-testid="position">{JSON.stringify(position)}</pre>
    </>
  );
};

const position = () => JSON.parse(screen.getByTestId('position').textContent);
const pfade = (apiClient) => apiClient.get.mock.calls.map(([p]) => p);

describe('InquiryPositionForm – Produktauswahl ohne alle Artikel', () => {
  it('Produkt über den Namen wählen, dann erscheinen seine Artikel', async () => {
    const apiClient = client();
    render(<Formular apiClient={apiClient} />);
    const produkt = screen.getByTestId('article-search-0');
    fireEvent.focus(produkt);
    fireEvent.change(produkt, { target: { value: 'boden' } });
    fireEvent.click(await screen.findByTestId('article-option-0-a'));
    expect(position()).toMatchObject({ article_id: 'a', article_name: 'Bodenbeutel' });

    const artikel = screen.getByTestId('variant-search-0');
    await waitFor(() => expect(artikel).toHaveAttribute('placeholder', 'Artikel suchen (Nr)...'));
    fireEvent.focus(artikel);
    expect(screen.getByText('1000001')).toBeInTheDocument();
    expect(screen.getByText('1000002')).toBeInTheDocument();
    expect(screen.getByText('Produkt hat 2 Artikel')).toBeInTheDocument();
    expect(pfade(apiClient)).toContain('/articles/lookup');
    expect(pfade(apiClient)).not.toContain('/articles');
  });

  it('Nummer tippen: Treffer vom Server, ein Klick setzt Produkt und Artikel samt Spezifikation', async () => {
    const apiClient = client();
    render(<Formular apiClient={apiClient} />);
    const produkt = screen.getByTestId('article-search-0');
    fireEvent.focus(produkt);
    fireEvent.change(produkt, { target: { value: '4711' } });
    fireEvent.click(await screen.findByTestId('article-variant-option-0-vb1'));
    // Der Treffer eines stillgelegten Produkts steht nicht zur Wahl.
    expect(screen.queryByTestId('article-variant-option-0-vx1')).not.toBeInTheDocument();
    await waitFor(() => expect(position()).toMatchObject({
      article_id: 'b', article_name: 'Flachbeutel', variant_id: 'vb1', variant_number: '4711001',
      material: 'LDPE', material_thickness: 50, width: 200, length: 300,
      template_values: { stanzung: 'euroloch' },
    }));
    expect(screen.getByTestId('variant-search-0')).toHaveValue('4711001');
    expect(pfade(apiClient)).toContain('/articles/variants/vb1');
    const suche = apiClient.get.mock.calls.find(([p]) => p === '/articles/variant-search');
    expect(suche[1]).toEqual({ params: { q: '4711' }, seitenweise: true });
  });

  it('ein einzelnes Zeichen fragt den Server nicht', async () => {
    const apiClient = client();
    render(<Formular apiClient={apiClient} />);
    const produkt = screen.getByTestId('article-search-0');
    fireEvent.focus(produkt);
    fireEvent.change(produkt, { target: { value: '4' } });
    await new Promise((r) => { setTimeout(r, 400); });
    expect(pfade(apiClient)).not.toContain('/articles/variant-search');
  });

  it('bestehenden Beleg öffnen: Kennzeichen sofort, Artikel-Feld nach dem Nachladen gefüllt', async () => {
    let loesen;
    const apiClient = client({ produktA: () => new Promise((r) => { loesen = r; }) });
    render(<Formular apiClient={apiClient}
      start={{ article_id: 'a', article_name: 'Bodenbeutel', variant_id: 'v1', variant_number: '1000001' }} />);
    expect(await screen.findByText('Kennzeichen mit Druck')).toBeInTheDocument();
    const artikel = screen.getByTestId('variant-search-0');
    await waitFor(() => expect(artikel).toHaveAttribute('placeholder', 'Artikel werden geladen…'));
    loesen({ data: VOLL_A });
    await waitFor(() => expect(artikel).not.toBeDisabled());
    fireEvent.change(artikel, { target: { value: '' } });
    fireEvent.focus(artikel);
    expect(screen.getByText('1000002')).toBeInTheDocument();
    expect(pfade(apiClient).filter((p) => p === '/articles/a')).toHaveLength(1);
  });
});

describe('InquiryPositionForm – RPT-Angabe', () => {
  it('heißt „Letzter Einkaufspreis/1000 (€)“ und geht an den Lieferanten (seit 2026-11-25)', () => {
    render(<Formular apiClient={client()} rpt start={{ rpt_infos: [{ id: 'r1', price_per_1000: 123.45 }] }} />);
    expect(screen.getByText('Letzter Einkaufspreis/1000 (€)')).toBeInTheDocument();
    expect(screen.getByText('Geht an den Lieferanten, nicht ins Angebot.')).toBeInTheDocument();
    expect(screen.queryByText('Preis/1000 (€)')).toBeNull();
  });
});
