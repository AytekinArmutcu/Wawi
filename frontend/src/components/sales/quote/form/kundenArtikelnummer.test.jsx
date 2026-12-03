import { act, renderHook, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import { VORLAGE_FELD, mitVorlagenNummer, ohneVorlagenNummern } from './kundenArtikelnummer';
import useQuoteForm from './useQuoteForm';

// Duplizieren mit Kundenwechsel (CLAUDE.md §5.15, 2026-11-11): der Server merkt
// sich die Kunden-Artikelnummer je Kunde und Artikel. Eine aus der Vorlage
// übernommene Nummer gehört dem alten Kunden und darf beim neuen nicht ankommen.

describe('ohneVorlagenNummern', () => {
  it('leert übernommene, unveränderte Nummern und behält eigene', () => {
    const uebernommen = mitVorlagenNummer({ customer_article_number: 'ALT-1' });
    const geaendert = { ...mitVorlagenNummer({ customer_article_number: 'ALT-2' }),
      customer_article_number: 'NEU-2' };
    const ohneVorlage = mitVorlagenNummer({ customer_article_number: '' });
    const eigene = { customer_article_number: 'GETIPPT' };

    const [a, b, c, d] = ohneVorlagenNummern([uebernommen, geaendert, ohneVorlage, eigene]);
    expect(a.customer_article_number).toBe('');
    expect(b.customer_article_number).toBe('NEU-2');
    expect(c.customer_article_number).toBe('');
    expect(d).toBe(eigene);
    [a, b, c].forEach((pos) => expect(pos).not.toHaveProperty(VORLAGE_FELD));
  });

  it('wirkt nur einmal: nach dem Wechsel getippte Nummern bleiben', () => {
    const [nachWechsel] = ohneVorlagenNummern([mitVorlagenNummer({ customer_article_number: 'ALT' })]);
    const getippt = { ...nachWechsel, customer_article_number: 'ALT' };
    expect(ohneVorlagenNummern([getippt])[0].customer_article_number).toBe('ALT');
  });
});

const VORLAGE = {
  id: 'q1', quote_number: 'ANG-2026-00001', customer_id: 'k-alt', customer_name: 'Alt GmbH',
  items: [
    { id: 'i1', position_number: 1, article_id: 'a1', article_name: 'Beutel', quantity: 1000,
      customer_article_number: 'ALT-1', variants: [], staffed_prices: [] },
    { id: 'i2', position_number: 2, article_id: 'a2', article_name: 'Folie', quantity: 1000,
      customer_article_number: 'ALT-2', variants: [], staffed_prices: [] },
  ],
};

const apiClient = () => {
  const daten = {
    '/customers/lookup': [{ id: 'k-alt', name: 'Alt GmbH' }, { id: 'k-neu', name: 'Neu GmbH' }],
    '/sales-quotes/q1': VORLAGE,
  };
  return {
    get: vi.fn((pfad) => Promise.resolve({ data: daten[pfad] ?? [] })),
    post: vi.fn(() => Promise.resolve({ data: { id: 'neu', quote_number: 'ANG-2026-00002' } })),
  };
};

describe('useQuoteForm – Kundenwechsel beim Duplizieren', () => {
  const aufbauen = async (client) => {
    const hook = renderHook(
      () => useQuoteForm({ apiClient: client, toast: vi.fn(), duplicateFrom: 'q1' }),
      { wrapper: MemoryRouter });
    await waitFor(() => expect(hook.result.current.loading).toBe(false));
    await waitFor(() => expect(hook.result.current.form.items).toHaveLength(2));
    return hook;
  };

  it('leert übernommene Nummern beim neuen Kunden, eine eigene bleibt', async () => {
    const client = apiClient();
    const { result } = await aufbauen(client);
    expect(result.current.form.items.map((p) => p.customer_article_number)).toEqual(['ALT-1', 'ALT-2']);

    act(() => result.current.updatePosition(1, 'customer_article_number', 'EIGEN-2'));
    act(() => result.current.selectCustomer({ id: 'k-neu', company: 'Neu GmbH' }));
    expect(result.current.form.items.map((p) => p.customer_article_number)).toEqual(['', 'EIGEN-2']);

    act(() => result.current.updatePosition(0, 'customer_article_number', 'NEU-1'));
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    const payload = client.post.mock.calls.find(([pfad]) => pfad === '/sales-quotes')[1];
    expect(payload.customer_id).toBe('k-neu');
    expect(payload.items.map((p) => p.customer_article_number)).toEqual(['NEU-1', 'EIGEN-2']);
    payload.items.forEach((p) => expect(p).not.toHaveProperty(VORLAGE_FELD));
  });

  it('behält die Nummern beim selben Kunden', async () => {
    const client = apiClient();
    const { result } = await aufbauen(client);
    act(() => result.current.selectCustomer({ id: 'k-alt', company: 'Alt GmbH' }));
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    const payload = client.post.mock.calls.find(([pfad]) => pfad === '/sales-quotes')[1];
    expect(payload.items.map((p) => p.customer_article_number)).toEqual(['ALT-1', 'ALT-2']);
  });
});
