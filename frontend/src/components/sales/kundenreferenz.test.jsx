import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

vi.mock('../../hooks/useConfirm', async (orig) => ({
  ...(await orig()),
  useConfirm: () => vi.fn(() => Promise.resolve(true)),
}));

import useSalesInquiries from './salesinquiry/useSalesInquiries';
import SalesInquiryFormView from './salesinquiry/SalesInquiryFormView';
import SalesInquiryDetailPage from './SalesInquiryDetailPage';
import useQuoteForm from './quote/form/useQuoteForm';
import SalesQuoteDetailPage from './SalesQuoteDetailPage';
import InteressentSchnellanlage, { schnellanlageRumpf } from '../shared/InteressentSchnellanlage';
import { ConfirmProvider } from '../../hooks/useConfirm';
import RunningSheetModal from './quote/RunningSheetModal';

// Kundenreferenz an Verkaufsanfrage und Angebot (seit 2026-11-26, CLAUDE.md
// §5.13) und die Schnellanlage eines Interessenten mit optionaler Anschrift
// (§5.1b).

const ANFRAGE = {
  id: 'va-1', inquiry_number: 'VA-2026-00001', customer_id: 'k-1', customer_name: 'Alpha GmbH',
  items: [{ position_number: 1, article_id: 'a', article_name: 'Beutel', staffed_prices: [{ quantity: 5000 }] }],
  customer_reference: 'PO 4711', status: 'draft',
};

const vaClient = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/sales-inquiries/va-1') return Promise.resolve({ data: ANFRAGE });
    if (pfad === '/customers/lookup') return Promise.resolve({ data: [{ id: 'k-1', company: 'Alpha GmbH', is_active: true }] });
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(() => Promise.resolve({ data: { id: 'va-neu', inquiry_number: 'VA-2' } })),
  put: vi.fn(() => Promise.resolve({ data: { ...ANFRAGE } })),
});

describe('Verkaufsanfrage – Kundenreferenz', () => {
  it('Bearbeiten lädt sie, Speichern schickt sie mit, leer als null', async () => {
    const apiClient = vaClient();
    const wrapper = ({ children }) => (
      <MemoryRouter initialEntries={['/sales/inquiries?edit=va-1']}>{children}</MemoryRouter>
    );
    const { result } = renderHook(() => useSalesInquiries({ apiClient, toast: vi.fn() }), { wrapper });
    await waitFor(() => expect(result.current.customerReference).toBe('PO 4711'));

    act(() => result.current.setCustomerReference('  '));
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    expect(apiClient.put.mock.calls[0][1]).toMatchObject({ customer_reference: null });
  });

  it('eine neue Anfrage schickt die Referenz gekürzt mit', async () => {
    const apiClient = vaClient();
    const { result } = renderHook(() => useSalesInquiries({ apiClient, toast: vi.fn() }), { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.customers).toHaveLength(1));
    act(() => {
      result.current.selectCustomer({ id: 'k-1', company: 'Alpha GmbH' });
      result.current.updatePositionFields(0, { article_id: 'a', article_name: 'Beutel' });
      result.current.setCustomerReference(' PO 1 ');
    });
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    expect(apiClient.post.mock.calls[0][0]).toBe('/sales-inquiries');
    expect(apiClient.post.mock.calls[0][1]).toMatchObject({ customer_reference: 'PO 1' });
  });

  it('das Formular zeigt das Feld mit Hinweis', () => {
    const si = {
      positions: [], folders: [], customers: [], customerSearchTerm: '',
      notes: '', setNotes: vi.fn(), internalNotes: '', setInternalNotes: vi.fn(),
      customerReference: 'PO 7', setCustomerReference: vi.fn(),
      handleSubmit: vi.fn(), resetForm: vi.fn(), addPosition: vi.fn(),
    };
    render(<SalesInquiryFormView si={si} />);
    expect(screen.getByTestId('inquiry-customer-reference')).toHaveValue('PO 7');
    expect(screen.getByText('Erscheint im Angebot bei „Ihre Anfrage“')).toBeInTheDocument();
    fireEvent.change(screen.getByTestId('inquiry-customer-reference'), { target: { value: 'PO 8' } });
    expect(si.setCustomerReference).toHaveBeenCalledWith('PO 8');
  });

  it('die Detailseite zeigt sie', async () => {
    const apiClient = {
      get: vi.fn((pfad) => Promise.resolve({
        data: pfad === '/sales-inquiries/va-1' ? { ...ANFRAGE, items: [] } : (pfad === '/product-settings' ? null : []),
      })),
    };
    render(
      <MemoryRouter initialEntries={['/sales/inquiries/va-1']}>
        <Routes>
          <Route path="/sales/inquiries/:inquiryId" element={<SalesInquiryDetailPage apiClient={apiClient} />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByTestId('inquiry-customer-reference-anzeige')).toHaveTextContent('PO 4711');
  });
});

describe('Neues Angebot – Kundenreferenz', () => {
  const VORLAGE = {
    id: 'q1', quote_number: 'ANG-1', customer_id: 'k-1', customer_name: 'Alpha GmbH',
    customer_reference: 'ALT 1',
    items: [{ position_number: 1, article_id: 'a', article_name: 'Beutel', quantity: 5000,
      staffed_prices: [{ quantity: 5000 }], price_per_1000: 100 }],
  };
  const client = () => ({
    get: vi.fn((pfad) => {
      if (pfad === '/customers/lookup') return Promise.resolve({ data: [{ id: 'k-1', company: 'Alpha GmbH', is_active: true }] });
      if (pfad === '/sales-quotes/q1') return Promise.resolve({ data: VORLAGE });
      return Promise.resolve({ data: [] });
    }),
    post: vi.fn(() => Promise.resolve({ data: { id: 'q-neu', quote_id: 'q-neu', quote_number: 'ANG-2' } })),
  });

  it('Duplizieren übernimmt sie nicht, Speichern schickt die neue mit', async () => {
    const apiClient = client();
    const { result } = renderHook(() => useQuoteForm({ apiClient, toast: vi.fn(), onClose: vi.fn(), duplicateFrom: 'q1' }),
      { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.selectedCustomer).toBe('k-1'));
    expect(result.current.customerReference).toBe('');

    act(() => result.current.setCustomerReference(' PO NEU '));
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    const aufruf = apiClient.post.mock.calls.find(([pfad]) => pfad === '/sales-quotes');
    expect(aufruf).toBeTruthy();
    expect(aufruf[1]).toMatchObject({ customer_reference: 'PO NEU' });
  });
});

describe('Angebot Detailseite – Kundenreferenz', () => {
  const ANGEBOT = { id: 'q1', quote_number: 'ANG-2026-00009', status: 'draft', items: [],
    customer_name: 'Testkunde', customer_reference: 'PO 55' };

  it('zeigt sie und speichert die geänderte', async () => {
    const apiClient = {
      get: vi.fn((pfad) => Promise.resolve({
        data: pfad === '/sales-quotes/q1' ? ANGEBOT : (pfad.endsWith('s') ? [] : null),
      })),
      put: vi.fn(() => Promise.resolve({ data: { ...ANGEBOT, customer_reference: 'PO 56' } })),
    };
    render(
      <ConfirmProvider>
        <MemoryRouter initialEntries={['/sales/quotes/q1']}>
          <Routes>
            <Route path="/sales/quotes/:quoteId" element={<SalesQuoteDetailPage apiClient={apiClient} />} />
          </Routes>
        </MemoryRouter>
      </ConfirmProvider>,
    );
    expect(await screen.findByTestId('quote-customer-reference-anzeige')).toHaveTextContent('PO 55');
    fireEvent.click(await screen.findByTitle('Bearbeiten'));
    const feld = await screen.findByTestId('quote-customer-reference');
    expect(feld).toHaveValue('PO 55');
    fireEvent.change(feld, { target: { value: 'PO 56' } });
    fireEvent.click(await screen.findByRole('button', { name: /Speichern/ }));
    await waitFor(() => expect(apiClient.put).toHaveBeenCalledWith('/sales-quotes/q1',
      expect.objectContaining({ customer_reference: 'PO 56' })));
  });
});

describe('Schnellanlage eines Interessenten', () => {
  it('Rumpf: ohne Anschrift nur der Name, mit vollständiger Anschrift samt Land', () => {
    expect(schnellanlageRumpf(' Neu GmbH ', {})).toEqual({ rumpf: { company: 'Neu GmbH' } });
    expect(schnellanlageRumpf('Neu GmbH', { country: 'Deutschland' })).toEqual({ rumpf: { company: 'Neu GmbH' } });
    expect(schnellanlageRumpf('Neu', { street: ' Weg 1 ', postal_code: '123', city: 'Ort', country: '' })).toEqual({
      rumpf: { company: 'Neu', billing_address: { street: 'Weg 1', postal_code: '123', city: 'Ort', country: 'Deutschland' } },
    });
    expect(schnellanlageRumpf('', {}).fehler).toBe('Firmenname erforderlich');
    expect(schnellanlageRumpf('Neu', { street: 'Weg 1' }).fehler).toMatch(/Straße, PLZ und Ort/);
  });

  const dialog = (apiClient, onCreated = vi.fn()) => {
    render(<InteressentSchnellanlage open firma="Neu GmbH" apiClient={apiClient} toast={vi.fn()}
      onClose={vi.fn()} onCreated={onCreated} />);
    return onCreated;
  };

  it('legt mit Anschrift an und gibt den Kunden zurück', async () => {
    const neu = { id: 'k-neu', company: 'Neu GmbH', customer_number: 'INT-1' };
    const apiClient = { post: vi.fn(() => Promise.resolve({ data: neu })) };
    const onCreated = dialog(apiClient);
    expect(screen.getByTestId('schnellanlage-firma')).toHaveValue('Neu GmbH');
    fireEvent.change(screen.getByTestId('schnellanlage-strasse'), { target: { value: 'Weg 1' } });
    fireEvent.change(screen.getByTestId('schnellanlage-plz'), { target: { value: '12345' } });
    fireEvent.change(screen.getByTestId('schnellanlage-ort'), { target: { value: 'Ort' } });
    fireEvent.click(screen.getByTestId('schnellanlage-anlegen'));
    await waitFor(() => expect(onCreated).toHaveBeenCalledWith(neu));
    expect(apiClient.post).toHaveBeenCalledWith('/customers/quick-create', {
      company: 'Neu GmbH',
      billing_address: { street: 'Weg 1', postal_code: '12345', city: 'Ort', country: 'Deutschland' },
    });
  });

  it('ohne Anschrift wie bisher nur mit dem Namen', async () => {
    const apiClient = { post: vi.fn(() => Promise.resolve({ data: { id: 'k', company: 'Neu GmbH' } })) };
    const onCreated = dialog(apiClient);
    fireEvent.click(screen.getByTestId('schnellanlage-anlegen'));
    await waitFor(() => expect(onCreated).toHaveBeenCalled());
    expect(apiClient.post).toHaveBeenCalledWith('/customers/quick-create', { company: 'Neu GmbH' });
  });

  it('eine halbe Anschrift wird nicht geschickt, sondern gemeldet', () => {
    const apiClient = { post: vi.fn() };
    dialog(apiClient);
    fireEvent.change(screen.getByTestId('schnellanlage-strasse'), { target: { value: 'Weg 1' } });
    fireEvent.click(screen.getByTestId('schnellanlage-anlegen'));
    expect(screen.getByTestId('schnellanlage-fehler')).toHaveTextContent(/Straße, PLZ und Ort/);
    expect(apiClient.post).not.toHaveBeenCalled();
  });

  it('zeigt die Absage des Servers', async () => {
    const fehler = Object.assign(new Error('422'), { response: { data: { detail: 'Ort fehlt' } } });
    const apiClient = { post: vi.fn(() => Promise.reject(fehler)) };
    const onCreated = dialog(apiClient);
    fireEvent.click(screen.getByTestId('schnellanlage-anlegen'));
    expect(await screen.findByTestId('schnellanlage-fehler')).toHaveTextContent('Ort fehlt');
    expect(onCreated).not.toHaveBeenCalled();
  });

  it('der Eintrag in der Kundensuche öffnet den Dialog, angelegt wird erst dort', async () => {
    const apiClient = vaClient();
    const { result } = renderHook(() => useSalesInquiries({ apiClient, toast: vi.fn() }), { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.customers).toHaveLength(1));
    act(() => result.current.setCustomerSearchTerm('Neu GmbH'));
    act(() => result.current.quickCreateCustomer());
    expect(result.current.schnellanlageOffen).toBe(true);
    expect(apiClient.post).not.toHaveBeenCalled();
    act(() => result.current.interessentAngelegt({ id: 'k-neu', company: 'Neu GmbH' }));
    expect(result.current.selectedCustomer).toBe('k-neu');
    expect(result.current.schnellanlageOffen).toBe(false);
  });
});

describe('Laufzettel – Vorbelegung aus dem Angebot', () => {
  const ANGEBOT = { id: 'q1', quote_number: 'ANG-1', customer_id: 'k-1', customer_name: 'Alpha GmbH',
    customer_reference: 'PO 77', items: [] };
  const zeigen = (laufzettel) => {
    const apiClient = {
      get: vi.fn((pfad) => {
        if (pfad === '/running-sheets/by-quote/q1') {
          return laufzettel ? Promise.resolve({ data: laufzettel })
            : Promise.reject(Object.assign(new Error('404'), { response: { status: 404 } }));
        }
        if (pfad === '/customers/k-1') return Promise.resolve({ data: { id: 'k-1', customer_number: 'K-1' } });
        return Promise.resolve({ data: [] });
      }),
    };
    render(<RunningSheetModal show quote={ANGEBOT} quoteId="q1" apiClient={apiClient} toast={vi.fn()}
      resolveProperty={(_, v) => v} onClose={vi.fn()} />);
  };
  const referenz = () => screen.getByText('Referenz:').parentElement.querySelector('input');

  it('ein neuer Laufzettel bekommt die Referenz des Angebots', async () => {
    zeigen(null);
    await waitFor(() => expect(referenz()).toHaveValue('PO 77'));
  });

  it('ein bestehender ohne Referenz ebenso', async () => {
    zeigen({ id: 'lz', quote_id: 'q1', customer_reference: '' });
    await waitFor(() => expect(referenz()).toHaveValue('PO 77'));
  });

  it('eine eigene Referenz am Laufzettel bleibt', async () => {
    zeigen({ id: 'lz', quote_id: 'q1', customer_reference: 'LZ 1' });
    await waitFor(() => expect(referenz()).toHaveValue('LZ 1'));
  });
});

describe('Schnellanlage – Ansprechpartner', () => {
  it('Rumpf: Kontakt nur mit Name, Funktion vorbelegt', () => {
    expect(schnellanlageRumpf('Neu', {}, { first_name: ' Petra ', email: 'p@x.de' })).toEqual({
      rumpf: { company: 'Neu', contact: { first_name: 'Petra', last_name: '', function: 'buyer', email: 'p@x.de', phone: null } },
    });
    expect(schnellanlageRumpf('Neu', {}, { email: 'p@x.de' }).fehler).toMatch(/einen Namen/);
    expect(schnellanlageRumpf('Neu', {}, { function: 'other' })).toEqual({ rumpf: { company: 'Neu' } });
  });

  it('der Dialog schickt Name, Funktion, E-Mail und Telefon', async () => {
    const neu = { id: 'k-neu', company: 'Neu GmbH', customer_number: 'INT-2' };
    const apiClient = { post: vi.fn(() => Promise.resolve({ data: neu })) };
    const onCreated = vi.fn();
    render(<InteressentSchnellanlage open firma="Neu GmbH" apiClient={apiClient} toast={vi.fn()}
      onClose={vi.fn()} onCreated={onCreated} />);
    expect(screen.getByTestId('schnellanlage-funktion')).toHaveValue('buyer');
    fireEvent.change(screen.getByTestId('schnellanlage-vorname'), { target: { value: 'Petra' } });
    fireEvent.change(screen.getByTestId('schnellanlage-nachname'), { target: { value: 'Probe' } });
    fireEvent.change(screen.getByTestId('schnellanlage-email'), { target: { value: 'petra@x.de' } });
    fireEvent.change(screen.getByTestId('schnellanlage-telefon'), { target: { value: '0221' } });
    fireEvent.change(screen.getByTestId('schnellanlage-funktion'), { target: { value: 'managing_director' } });
    fireEvent.click(screen.getByTestId('schnellanlage-anlegen'));
    await waitFor(() => expect(onCreated).toHaveBeenCalledWith(neu));
    expect(apiClient.post).toHaveBeenCalledWith('/customers/quick-create', {
      company: 'Neu GmbH',
      contact: { first_name: 'Petra', last_name: 'Probe', function: 'managing_director', email: 'petra@x.de', phone: '0221' },
    });
  });
});
