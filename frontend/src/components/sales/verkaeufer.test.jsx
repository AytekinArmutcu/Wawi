import { act, fireEvent, render, renderHook, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../../hooks/useConfirm', async (orig) => ({
  ...(await orig()),
  useConfirm: () => vi.fn(() => Promise.resolve(true)),
}));

import SalesQuotesPage from './SalesQuotesPage';
import OrderConfirmationsPage from './OrderConfirmationsPage';
import SalesQuoteDetailPage from './SalesQuoteDetailPage';
import OrderConfirmationDetailPage from './OrderConfirmationDetailPage';
import useQuoteForm from './quote/form/useQuoteForm';
import { verkaeuferOptionen } from '../shared/VerkaeuferFeld';
import { verkaeuferId } from '../../utils/vertreterKuerzel';
import { ConfirmProvider } from '../../hooks/useConfirm';

// Verkäufer am Angebot und an der AB (seit 2026-11-26, CLAUDE.md §5.11):
// die Spalte „Vertreter“, der Filter „Meine“ und die Sortierung richten sich
// nach `seller_id`, nicht nach dem Anleger `created_by`.

// Einträge der schlanken Mitarbeiterliste `GET /users/lookup` (seit
// 2026-11-26): keine E-Mail-Adresse, das Kürzel kommt fertig vom Server.
const V = { id: 'u-v', first_name: 'Vera', last_name: 'Verkauf', is_active: true, kuerzel: 'VEV' };
const E = { id: 'u-e', first_name: 'Emil', last_name: 'Einkauf', is_active: true, kuerzel: 'EME' };
const ALT = { id: 'u-alt', first_name: 'Alf', last_name: 'Alt', is_active: false, kuerzel: 'ALA' };

// `GET /users` bekommt nur ein Admin - die Seiten dürfen es nicht brauchen.
const nurAdmin = () => Promise.reject(Object.assign(new Error('403'), { response: { status: 403 } }));

const anmelden = (nutzer) => localStorage.setItem('user', JSON.stringify({ id: nutzer.id, first_name: nutzer.first_name, last_name: nutzer.last_name }));

beforeEach(() => localStorage.clear());
afterEach(() => localStorage.clear());

describe('verkaeuferId', () => {
  it('nimmt seller_id, sonst den Anleger', () => {
    expect(verkaeuferId({ seller_id: 'a', created_by: 'b' })).toBe('a');
    expect(verkaeuferId({ created_by: 'b' })).toBe('b');
    expect(verkaeuferId(null)).toBe(null);
  });
});

const listenClient = (pfad, belege) => ({
  get: vi.fn((p) => (p === '/users' ? nurAdmin() : Promise.resolve({
    data: p === pfad ? belege : (p === '/users/lookup' ? [V, E] : []),
    headers: {},
  }))),
});

const zeigeListe = (Seite, apiClient) => render(
  <ConfirmProvider><MemoryRouter><Seite apiClient={apiClient} /></MemoryRouter></ConfirmProvider>,
);

describe('Angebotsliste – Vertreter ist der Verkäufer', () => {
  const ANGEBOTE = [
    { id: 'q1', quote_number: 'ANG-1', customer_name: 'K', status: 'draft', items: [],
      created_by: E.id, seller_id: V.id, seller_name: 'Vera Verkauf', created_at: '2026-11-26T10:00:00' },
    { id: 'q2', quote_number: 'ANG-2', customer_name: 'K', status: 'draft', items: [],
      created_by: V.id, seller_id: E.id, seller_name: 'Emil Einkauf', created_at: '2026-11-26T09:00:00' },
  ];

  it('„Meine“ zeigt die Angebote, die ich verkaufe, mit meinem Kürzel', async () => {
    anmelden(V);
    zeigeListe(SalesQuotesPage, listenClient('/sales-quotes', ANGEBOTE));
    const kuerzel = await screen.findByTestId('vertreter-q1');
    expect(kuerzel).toHaveTextContent('VEV');
    // Bis 2026-11-26 die E-Mail-Adresse - die schlanke Liste führt keine.
    expect(kuerzel).toHaveAttribute('title', 'Vera Verkauf');
    expect(screen.queryByText('ANG-2')).not.toBeInTheDocument();
  });

  it('für den Einkäufer ist es umgekehrt', async () => {
    anmelden(E);
    zeigeListe(SalesQuotesPage, listenClient('/sales-quotes', ANGEBOTE));
    expect(await screen.findByTestId('vertreter-q2')).toHaveTextContent('EME');
    expect(screen.queryByText('ANG-1')).not.toBeInTheDocument();
  });
});

describe('AB-Liste – Vertreter ist der Verkäufer', () => {
  const ABS = [
    { id: 'ab1', confirmation_number: 'AB-1', customer_name: 'K', status: 'draft', items: [],
      created_by: E.id, seller_id: V.id, seller_name: 'Vera Verkauf', created_at: '2026-11-26T10:00:00' },
    { id: 'ab2', confirmation_number: 'AB-2', customer_name: 'K', status: 'draft', items: [],
      created_by: V.id, seller_id: E.id, seller_name: 'Emil Einkauf', created_at: '2026-11-26T09:00:00' },
  ];

  it('„Meine“ und das Kürzel folgen seller_id', async () => {
    anmelden(V);
    zeigeListe(OrderConfirmationsPage, listenClient('/order-confirmations', ABS));
    expect(await screen.findByTestId('vertreter-ab1')).toHaveTextContent('VEV');
    expect(screen.queryByTestId('vertreter-ab2')).not.toBeInTheDocument();
  });
});

describe('Angebot Detailseite – Verkäufer', () => {
  const ANGEBOT = { id: 'q1', quote_number: 'ANG-9', status: 'draft', items: [], customer_name: 'K',
    created_by: E.id, seller_id: V.id, seller_name: 'Vera Verkauf' };

  it('zeigt den Namen und speichert einen anderen', async () => {
    anmelden(V);
    const apiClient = {
      get: vi.fn((p) => (p === '/users' ? nurAdmin() : Promise.resolve({
        data: p === '/sales-quotes/q1' ? ANGEBOT : (p === '/users/lookup' ? [V, E, ALT] : (p.endsWith('s') ? [] : null)),
      }))),
      put: vi.fn(() => Promise.resolve({ data: { ...ANGEBOT, seller_id: E.id } })),
    };
    render(
      <ConfirmProvider>
        <MemoryRouter initialEntries={['/sales/quotes/q1']}>
          <Routes><Route path="/sales/quotes/:quoteId" element={<SalesQuoteDetailPage apiClient={apiClient} />} /></Routes>
        </MemoryRouter>
      </ConfirmProvider>,
    );
    expect(await screen.findByTestId('quote-seller')).toHaveTextContent('Vera Verkauf');
    fireEvent.click(await screen.findByTitle('Bearbeiten'));
    const auswahl = await screen.findByTestId('quote-seller');
    await waitFor(() => expect(within(auswahl).getByRole('option', { name: 'Emil Einkauf' })).toBeInTheDocument());
    expect(auswahl).toHaveValue(V.id);
    // Deaktivierte stehen nicht zur Wahl.
    expect(within(auswahl).queryByRole('option', { name: 'Alf Alt' })).not.toBeInTheDocument();
    fireEvent.change(auswahl, { target: { value: E.id } });
    fireEvent.click(await screen.findByRole('button', { name: /Speichern/ }));
    await waitFor(() => expect(apiClient.put).toHaveBeenCalledWith('/sales-quotes/q1',
      expect.objectContaining({ seller_id: E.id })));
  });
});

describe('AB Detailseite – Verkäufer', () => {
  it('zeigt ihn an', async () => {
    const AB = { id: 'ab1', confirmation_number: 'AB-9', status: 'draft', items: [], customer_name: 'K',
      created_by: E.id, seller_id: V.id, seller_name: 'Vera Verkauf' };
    const apiClient = {
      get: vi.fn((p) => Promise.resolve({
        data: p === '/order-confirmations/ab1' ? AB : (p.endsWith('s') ? [] : null),
      })),
    };
    render(
      <ConfirmProvider>
        <MemoryRouter initialEntries={['/sales/order-confirmations/ab1']}>
          <Routes><Route path="/sales/order-confirmations/:confirmationId" element={<OrderConfirmationDetailPage apiClient={apiClient} />} /></Routes>
        </MemoryRouter>
      </ConfirmProvider>,
    );
    expect(await screen.findByTestId('confirmation-seller')).toHaveTextContent('Vera Verkauf');
  });
});

describe('Neues Angebot – Verkäufer', () => {
  const VORLAGE = {
    id: 'q1', quote_number: 'ANG-1', customer_id: 'k-1', customer_name: 'Alpha GmbH',
    created_by: V.id, seller_id: V.id, seller_name: 'Vera Verkauf',
    items: [{ position_number: 1, article_id: 'a', article_name: 'Beutel', quantity: 5000,
      staffed_prices: [{ quantity: 5000 }], price_per_1000: 100 }],
  };
  const client = () => ({
    get: vi.fn((p) => {
      if (p === '/customers/lookup') return Promise.resolve({ data: [{ id: 'k-1', company: 'Alpha GmbH', is_active: true }] });
      if (p === '/sales-quotes/q1') return Promise.resolve({ data: VORLAGE });
      if (p === '/users/lookup') return Promise.resolve({ data: [V, E] });
      return Promise.resolve({ data: [] });
    }),
    post: vi.fn(() => Promise.resolve({ data: { id: 'q-neu', quote_id: 'q-neu', quote_number: 'ANG-2' } })),
  });

  it('beim Duplizieren steht der angemeldete Nutzer, der Rumpf trägt seine ID', async () => {
    anmelden(E);
    const apiClient = client();
    const { result } = renderHook(() => useQuoteForm({ apiClient, toast: vi.fn(), onClose: vi.fn(), duplicateFrom: 'q1' }),
      { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.selectedCustomer).toBe('k-1'));
    expect(result.current.sellerId).toBe(E.id);
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    const aufruf = apiClient.post.mock.calls.find(([p]) => p === '/sales-quotes');
    expect(aufruf[1]).toMatchObject({ seller_id: E.id });
  });

  it('ein gewählter Verkäufer geht mit', async () => {
    anmelden(E);
    const apiClient = client();
    const { result } = renderHook(() => useQuoteForm({ apiClient, toast: vi.fn(), onClose: vi.fn(), duplicateFrom: 'q1' }),
      { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.selectedCustomer).toBe('k-1'));
    act(() => result.current.setSellerId(V.id));
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    expect(apiClient.post.mock.calls.find(([p]) => p === '/sales-quotes')[1]).toMatchObject({ seller_id: V.id });
  });
});

describe('verkaeuferOptionen', () => {
  it('aktive Mitarbeiter, dazu der bisherige und ich', () => {
    const ich = { id: 'u-ich', first_name: 'Ich', last_name: 'Selbst' };
    const optionen = verkaeuferOptionen([V, E, ALT], ALT.id, 'Alf Alt', ich);
    expect(optionen.map((o) => o.id).sort()).toEqual([ALT.id, E.id, 'u-ich', V.id].sort());
    // Ohne Liste (kein Admin): nur der bisherige und ich.
    expect(verkaeuferOptionen([], V.id, 'Vera Verkauf', ich).map((o) => o.label))
      .toEqual(['Ich Selbst', 'Vera Verkauf']);
  });
});

describe('verkaeuferOptionen ohne Liste', () => {
  it('benennt mich mit meinem Namen, nicht mit der ID', () => {
    const ich = { id: 'u-ich', first_name: 'Ich', last_name: 'Selbst' };
    expect(verkaeuferOptionen([], 'u-ich', undefined, ich)).toEqual([{ id: 'u-ich', label: 'Ich Selbst' }]);
  });
});
