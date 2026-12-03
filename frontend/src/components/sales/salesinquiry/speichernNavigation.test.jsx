import React from 'react';
import { act, renderHook, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// Verkaufsanfrage speichern (seit 2026-11-26): nach dem Bearbeiten auf die
// Anfrage, nicht auf die Liste. Vorher navigierte `handleSubmit` auf die
// Detailseite und lief danach in `resetForm()`, das auf die Liste führte – die
// zweite Navigation gewann. Dazu „für Einkauf anlegen“: scheitert die
// Umwandlung, auf die angelegte Anfrage mit genau einer Meldung.

const navigate = vi.fn();
vi.mock('react-router-dom', async (original) => ({
  ...(await original()),
  useNavigate: () => navigate,
}));
vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import useSalesInquiries from './useSalesInquiries';

const ANFRAGE = {
  id: 'va-1', inquiry_number: 'VA-2026-00001', customer_id: 'k-1', items: [
    { position_number: 1, article_id: 'a', article_name: 'Beutel', quantity: 10000,
      price_per_1000: 0, rpt_infos: [], staffed_prices: [{ quantity: 10000 }] }],
};

const client = ({ umwandlungScheitert = false } = {}) => ({
  get: vi.fn((pfad) => {
    if (pfad === '/customers/lookup') return Promise.resolve({ data: [{ id: 'k-1', company: 'Alpha GmbH', is_active: true }] });
    if (pfad === '/sales-inquiries/va-1') return Promise.resolve({ data: ANFRAGE });
    return Promise.resolve({ data: [] });
  }),
  put: vi.fn(() => Promise.resolve({ data: { ...ANFRAGE } })),
  post: vi.fn((pfad) => {
    if (pfad === '/sales-inquiries') return Promise.resolve({ data: { id: 'va-neu', inquiry_number: 'VA-2026-00002' } });
    if (pfad.endsWith('/convert-to-purchase')) {
      return umwandlungScheitert
        ? Promise.reject(new Error('Umwandlung kaputt'))
        : Promise.resolve({ data: { id: 'ea-1', purchase_inquiry_number: 'EA-1' } });
    }
    return Promise.resolve({ data: {} });
  }),
});

const starten = async (url, apiClient) => {
  const toast = vi.fn();
  const wrapper = ({ children }) => <MemoryRouter initialEntries={[url]}>{children}</MemoryRouter>;
  const { result } = renderHook(() => useSalesInquiries({ apiClient, toast }), { wrapper });
  await waitFor(() => expect(result.current.customers).toHaveLength(1));
  return { result, toast };
};

const neuePosition = (result) => {
  act(() => result.current.selectCustomer({ id: 'k-1', company: 'Alpha GmbH' }));
  act(() => result.current.updatePositionFields(0, {
    article_id: 'a', article_name: 'Beutel', quantity: 10000, staffed_prices: [{ quantity: 10000 }] }));
};

beforeEach(() => navigate.mockClear());

describe('Verkaufsanfrage speichern – wohin danach', () => {
  it('nach dem Bearbeiten genau einmal auf die Detailseite, Formular geleert', async () => {
    const apiClient = client();
    const { result } = await starten('/sales/inquiries?edit=va-1', apiClient);
    await waitFor(() => expect(result.current.editingInquiryId).toBe('va-1'));
    navigate.mockClear();
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    expect(apiClient.put).toHaveBeenCalledWith('/sales-inquiries/va-1', expect.any(Object));
    expect(navigate.mock.calls).toEqual([['/sales/inquiries/va-1']]);
    expect(result.current.editingInquiryId).toBeNull();
    expect(result.current.showForm).toBe(false);
  });

  it('nach dem Anlegen wie bisher auf die neue Anfrage', async () => {
    const { result } = await starten('/sales/inquiries', client());
    neuePosition(result);
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    expect(navigate.mock.calls).toEqual([['/sales/inquiries/va-neu']]);
  });

  it('Abbrechen führt weiter auf die Liste', async () => {
    const { result } = await starten('/sales/inquiries?edit=va-1', client());
    await waitFor(() => expect(result.current.editingInquiryId).toBe('va-1'));
    navigate.mockClear();
    act(() => result.current.resetForm());
    expect(navigate.mock.calls).toEqual([['/sales/inquiries']]);
    expect(result.current.editingInquiryId).toBeNull();
  });

  it('für Einkauf angelegt: weiter zur Einkaufsanfrage', async () => {
    const { result } = await starten('/sales/inquiries?createForPurchase=true', client());
    neuePosition(result);
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    expect(navigate.mock.calls).toEqual([['/purchase/inquiries/ea-1']]);
  });

  it('für Einkauf angelegt, Umwandlung scheitert: auf die angelegte Anfrage, eine Meldung', async () => {
    const { result, toast } = await starten('/sales/inquiries?createForPurchase=true',
      client({ umwandlungScheitert: true }));
    neuePosition(result);
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    expect(navigate.mock.calls).toEqual([['/sales/inquiries/va-neu']]);
    const meldungen = toast.mock.calls.map(([t]) => t).filter((t) => t.variant === 'destructive');
    expect(meldungen).toHaveLength(1);
    expect(meldungen[0].description).toContain('VA-2026-00002');
  });

  it('ein Fehler beim Speichern meldet sich genau einmal', async () => {
    const apiClient = client();
    apiClient.post = vi.fn(() => Promise.reject({ response: { data: { detail: 'kaputt' } } }));
    const { result, toast } = await starten('/sales/inquiries', apiClient);
    neuePosition(result);
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    expect(toast.mock.calls.filter(([t]) => t.description === 'kaputt')).toHaveLength(1);
    expect(navigate).not.toHaveBeenCalled();
  });
});
