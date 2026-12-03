import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// „Position hinzufügen“ mit der schlanken Produktauswahl (seit 2026-11-24,
// CLAUDE.md §5.10): Namen aus der Auswahl, Nummern vom Server, die Artikel
// des gewählten Produkts nachgeladen.

vi.mock('../../shared/TemplateFieldsSection', () => ({ default: () => null }));

import AddPositionModal from './AddPositionModal';
import { useProduktAuswahl } from '../../shared/useProduktAuswahl';

const ZEILEN = [
  { id: 'a', name: 'Bodenbeutel', is_active: true, variant_count: 2, has_material: true, has_printing: true },
  { id: 'b', name: 'Flachbeutel', is_active: true, variant_count: 1, has_material: true, has_printing: false },
  { id: 'c', name: 'Folie auf Rolle', is_active: true, variant_count: 0, has_material: true, has_printing: false,
    has_length: false },
];

const client = () => ({
  get: vi.fn((pfad, optionen) => {
    if (pfad === '/articles/lookup') return Promise.resolve({ data: ZEILEN });
    if (pfad === '/articles/a') {
      return Promise.resolve({ data: { ...ZEILEN[0], variants: [
        { id: 'v1', article_number_7: '1000001', width: 100, length: 150 },
        { id: 'v2', article_number_7: '1000002' },
      ] } });
    }
    if (pfad === '/articles/c') return Promise.resolve({ data: { ...ZEILEN[2], variants: [] } });
    if (pfad === '/articles/variants/vb1') {
      return Promise.resolve({ data: { article: { id: 'b', name: 'Flachbeutel' },
        variant: { id: 'vb1', article_number_7: '4711001', material: 'ldpe', width: 200, length: 300 } } });
    }
    if (pfad === '/articles/variant-search') {
      return Promise.resolve({ data: optionen.params.q.startsWith('47') ? [
        { article: { id: 'b', name: 'Flachbeutel', is_active: true },
          variants: [{ id: 'vb1', article_number_7: '4711001', width: 200, length: 300 }] },
      ] : [], headers: {} });
    }
    return Promise.reject({ response: { status: 404 } });
  }),
  post: vi.fn(() => Promise.resolve({ data: { item: { position_number: 2, variant_number: '4711001' } } })),
});

const Seite = ({ apiClient }) => {
  const { produkte, mitArtikeln, laedtArtikel } = useProduktAuswahl(apiClient, vi.fn());
  return (
    <AddPositionModal show onClose={vi.fn()} quote={{ items: [] }} quoteId="q1"
      apiClient={apiClient} toast={vi.fn()} articles={produkte} mitArtikeln={mitArtikeln}
      laedtArtikel={laedtArtikel} productSettings={{}} weightRules={null} editForm={{ items: [] }}
      onDataRefresh={vi.fn()} />
  );
};

describe('AddPositionModal – Produktauswahl', () => {
  it('Produkt über den Namen: seine Artikel werden nachgeladen und angeboten', async () => {
    const apiClient = client();
    render(<Seite apiClient={apiClient} />);
    await waitFor(() => expect(apiClient.get).toHaveBeenCalledWith('/articles/lookup'));
    fireEvent.change(screen.getByTestId('add-pos-article-search'), { target: { value: 'boden' } });
    fireEvent.click(await screen.findByText('Bodenbeutel'));
    expect(await screen.findByText('1000002')).toBeInTheDocument();
    fireEvent.click(screen.getByText('1000001'));
    await waitFor(() => expect(screen.getByTestId('add-pos-dimensions')).toBeInTheDocument());
    expect(apiClient.get.mock.calls.map(([p]) => p)).not.toContain('/articles');
  });

  it('Nummer tippen: Treffer vom Server übernimmt den vollen Artikel', async () => {
    const apiClient = client();
    render(<Seite apiClient={apiClient} />);
    await waitFor(() => expect(apiClient.get).toHaveBeenCalledWith('/articles/lookup'));
    fireEvent.change(screen.getByTestId('add-pos-article-search'), { target: { value: '4711' } });
    fireEvent.click(await screen.findByText('4711001'));
    await waitFor(() => expect(screen.getByText('- 4711001')).toBeInTheDocument());
    fireEvent.change(screen.getByTestId('add-pos-quantity'), { target: { value: '5000' } });
    fireEvent.click(screen.getByTestId('add-pos-confirm-btn'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalled());
    const [pfad, position] = apiClient.post.mock.calls[0];
    expect(pfad).toBe('/sales-quotes/q1/items');
    expect(position).toMatchObject({ article_id: 'b', variant_id: 'vb1', variant_number: '4711001',
      material: 'ldpe', width: 200, length: 300, quantity: 5000 });
    expect(apiClient.get).toHaveBeenCalledWith('/articles/variants/vb1');
  });
});

// Meterware (seit 2026-11-26): ein Produkt ohne Länge zeigt das Feld nicht.
describe('AddPositionModal – Länge', () => {
  it('blendet die Länge für ein Produkt mit has_length: false aus', async () => {
    const apiClient = client();
    render(<Seite apiClient={apiClient} />);
    await waitFor(() => expect(apiClient.get).toHaveBeenCalledWith('/articles/lookup'));
    fireEvent.change(screen.getByTestId('add-pos-article-search'), { target: { value: 'folie' } });
    fireEvent.click(await screen.findByText('Folie auf Rolle'));
    const masse = await screen.findByTestId('add-pos-dimensions');
    expect(masse).toHaveTextContent('Breite (mm)');
    expect(masse).not.toHaveTextContent('Länge (mm)');
  });

  it('zeigt die Länge für ein Produkt ohne Kennzeichen', async () => {
    const apiClient = client();
    render(<Seite apiClient={apiClient} />);
    await waitFor(() => expect(apiClient.get).toHaveBeenCalledWith('/articles/lookup'));
    fireEvent.change(screen.getByTestId('add-pos-article-search'), { target: { value: 'flach' } });
    fireEvent.click(await screen.findByText('Flachbeutel'));
    expect(await screen.findByTestId('add-pos-dimensions')).toHaveTextContent('Länge (mm)');
  });
});
