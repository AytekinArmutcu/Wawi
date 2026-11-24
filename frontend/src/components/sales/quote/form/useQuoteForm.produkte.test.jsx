import { act, renderHook, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import useQuoteForm from './useQuoteForm';

// Produktauswahl des Angebotsformulars (seit 2026-11-24, CLAUDE.md §5.10):
// schlanke Liste statt `GET /articles`, die Lagerware über ihren einen
// Artikel, und das Nachladen eines Produkts rührt keine Position an.
const LAGERWARE = {
  id: 'sa-1', article_id: 'a', variant_id: 'v1', article_name: 'Beutel',
  variant_number: '', price_per_1000: 80, purchase_price_per_1000: 40, is_active: true,
};
const ARTIKEL_V1 = {
  article: { id: 'a', name: 'Beutel', is_active: true },
  variant: { id: 'v1', article_number_7: '1234567', material: 'LDPE', material_thickness: 50,
    width: 200, length: 300, template_values: { stanzung: 'euroloch' } },
};
const VORLAGE = {
  id: 'q1', quote_number: 'ANG-1', customer_id: 'k1', customer_name: 'Alpha',
  items: [{
    id: 'p1', position_number: 1, article_id: 'a', article_name: 'Beutel', quantity: 1000,
    material: 'LDPE', material_thickness: 50,
    variants: [{ id: 'x', material: 'LDPE', material_thickness: 50, quantity: 1000,
      purchase_price_per_1000: 12, selected_vk_per_1000: 30, is_base: true }],
  }],
};

const client = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/articles/lookup') return Promise.resolve({ data: [{ id: 'a', name: 'Beutel', variant_count: 1 }] });
    if (pfad === '/articles/a') return Promise.resolve({ data: { id: 'a', name: 'Beutel', variants: [ARTIKEL_V1.variant] } });
    if (pfad === '/articles/variants/v1') return Promise.resolve({ data: ARTIKEL_V1 });
    if (pfad === '/stock-articles?active_only=true') return Promise.resolve({ data: [LAGERWARE] });
    if (pfad === '/sales-quotes/q1') return Promise.resolve({ data: VORLAGE });
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(),
});

const pfade = (apiClient) => apiClient.get.mock.calls.map(([p]) => p);

describe('useQuoteForm – Produktauswahl', () => {
  it('lädt /articles/lookup und nie /articles', async () => {
    const apiClient = client();
    const { result } = renderHook(() => useQuoteForm({ apiClient, toast: vi.fn() }), { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.articles).toHaveLength(1));
    expect(pfade(apiClient)).toContain('/articles/lookup');
    expect(pfade(apiClient)).not.toContain('/articles');
  });

  it('Lagerware (Deep-Link) holt ihren einen Artikel und übernimmt die Spezifikation', async () => {
    const apiClient = client();
    const { result } = renderHook(() => useQuoteForm({ apiClient, toast: vi.fn(), stockArticleId: 'sa-1' }),
      { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.form.items[0].is_stock_item).toBe(true));
    expect(result.current.form.items[0]).toMatchObject({
      article_id: 'a', variant_id: 'v1', variant_number: '1234567',
      material: 'LDPE', width: 200, template_values: { stanzung: 'euroloch' }, price_per_1000: 80,
    });
    expect(result.current.variantSearchTerms).toEqual({ 0: '1234567' });
    expect(pfade(apiClient)).toContain('/articles/variants/v1');
    expect(pfade(apiClient)).not.toContain('/articles/a');
  });

  it('Lagerware aus dem Picker: dieselbe Übernahme über ladeArtikel', async () => {
    const apiClient = client();
    const { result } = renderHook(() => useQuoteForm({ apiClient, toast: vi.fn() }), { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(() => result.current.applyStockArticle(0, LAGERWARE));
    expect(result.current.form.items[0]).toMatchObject({ is_stock_item: true, variant_number: '1234567', material: 'LDPE' });
  });

  it('das Nachladen eines Produkts ändert keine Position (Varianten bleiben samt EK/VK)', async () => {
    const apiClient = client();
    const { result } = renderHook(() => useQuoteForm({ apiClient, toast: vi.fn(), duplicateFrom: 'q1' }),
      { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.form.items[0].article_id).toBe('a'));
    const vorher = JSON.stringify(result.current.form.items);
    await act(() => result.current.mitArtikeln('a'));
    expect(result.current.articles[0].variants).toHaveLength(1);
    // Der Regenerierungs-Effekt wartet 600 ms – länger warten als er.
    await act(async () => { await new Promise((r) => { setTimeout(r, 800); }); });
    expect(JSON.stringify(result.current.form.items)).toBe(vorher);
    expect(result.current.form.items[0].variants[0].purchase_price_per_1000).toBe(12);
  });
});
