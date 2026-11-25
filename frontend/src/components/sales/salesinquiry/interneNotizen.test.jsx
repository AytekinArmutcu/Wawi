import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import useSalesInquiries from './useSalesInquiries';
import SalesInquiryFormView from './SalesInquiryFormView';
import SalesInquiryDetailPage from '../SalesInquiryDetailPage';

// Interne Notizen an der Verkaufsanfrage (seit 2026-11-25, CLAUDE.md §5.1d):
// `notes` geht an die Einkaufsanfrage (Mail an jeden Lieferanten) und ins
// Angebot, `internal_notes` bleibt intern.

const ANFRAGE = {
  id: 'va-1', inquiry_number: 'VA-2026-00001', customer_id: 'k-1', customer_name: 'Alpha GmbH',
  items: [{ position_number: 1, article_id: 'a', article_name: 'Beutel', staffed_prices: [{ quantity: 5000 }] }],
  notes: 'für alle', internal_notes: 'nur für uns', status: 'draft',
};

const client = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/sales-inquiries/va-1') return Promise.resolve({ data: ANFRAGE });
    if (pfad === '/customers/lookup') return Promise.resolve({ data: [{ id: 'k-1', company: 'Alpha GmbH', is_active: true }] });
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(() => Promise.resolve({ data: { id: 'va-neu', inquiry_number: 'VA-2' } })),
  put: vi.fn(() => Promise.resolve({ data: { ...ANFRAGE } })),
});

describe('useSalesInquiries – interne Notizen', () => {
  it('Bearbeiten lädt sie, Speichern schickt sie mit', async () => {
    const apiClient = client();
    const wrapper = ({ children }) => (
      <MemoryRouter initialEntries={['/sales/inquiries?edit=va-1']}>{children}</MemoryRouter>
    );
    const { result } = renderHook(() => useSalesInquiries({ apiClient, toast: vi.fn() }), { wrapper });
    await waitFor(() => expect(result.current.internalNotes).toBe('nur für uns'));
    expect(result.current.notes).toBe('für alle');

    act(() => result.current.setInternalNotes('geändert'));
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    expect(apiClient.put).toHaveBeenCalledTimes(1);
    const [pfad, rumpf] = apiClient.put.mock.calls[0];
    expect(pfad).toBe('/sales-inquiries/va-1');
    expect(rumpf).toMatchObject({ notes: 'für alle', internal_notes: 'geändert' });
  });

  it('eine neue Anfrage schickt das Feld beim Anlegen mit, leer als null', async () => {
    const apiClient = client();
    const { result } = renderHook(() => useSalesInquiries({ apiClient, toast: vi.fn() }), { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.customers).toHaveLength(1));
    act(() => {
      result.current.selectCustomer({ id: 'k-1', company: 'Alpha GmbH' });
      result.current.updatePositionFields(0, { article_id: 'a', article_name: 'Beutel' });
    });
    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    expect(apiClient.post.mock.calls[0][0]).toBe('/sales-inquiries');
    expect(apiClient.post.mock.calls[0][1]).toMatchObject({ notes: null, internal_notes: null });
  });
});

describe('SalesInquiryFormView – Notizfelder', () => {
  const si = (felder = {}) => ({
    positions: [], folders: [], customers: [], customerSearchTerm: '',
    notes: 'für alle', setNotes: vi.fn(), internalNotes: 'nur für uns', setInternalNotes: vi.fn(),
    handleSubmit: vi.fn(), resetForm: vi.fn(), addPosition: vi.fn(),
    ...felder,
  });

  it('zeigt beide Felder mit ehrlicher Beschriftung', () => {
    render(<SalesInquiryFormView si={si()} />);
    expect(screen.getByText('Notizen (gehen an Lieferant und Angebot)')).toBeInTheDocument();
    expect(screen.getByTestId('inquiry-notes')).toHaveValue('für alle');
    expect(screen.getByText('Interne Notizen')).toBeInTheDocument();
    expect(screen.getByText('Nur intern – steht in keiner Mail und auf keinem Beleg.')).toBeInTheDocument();
    expect(screen.getByTestId('inquiry-internal-notes')).toHaveValue('nur für uns');
  });

  it('Eingaben gehen an die jeweiligen Setter', () => {
    const werte = si();
    render(<SalesInquiryFormView si={werte} />);
    fireEvent.change(screen.getByTestId('inquiry-internal-notes'), { target: { value: 'neu intern' } });
    fireEvent.change(screen.getByTestId('inquiry-notes'), { target: { value: 'neu außen' } });
    expect(werte.setInternalNotes).toHaveBeenCalledWith('neu intern');
    expect(werte.setNotes).toHaveBeenCalledWith('neu außen');
  });
});

describe('SalesInquiryDetailPage – Notizen', () => {
  const zeigen = (anfrage) => {
    const apiClient = {
      get: vi.fn((pfad) => Promise.resolve({
        data: pfad === '/sales-inquiries/va-1' ? anfrage : (pfad === '/product-settings' ? null : []),
      })),
    };
    render(
      <MemoryRouter initialEntries={['/sales/inquiries/va-1']}>
        <Routes>
          <Route path="/sales/inquiries/:inquiryId" element={<SalesInquiryDetailPage apiClient={apiClient} />} />
        </Routes>
      </MemoryRouter>,
    );
  };

  it('zeigt die interne Notiz in eigener Karte, die normale beschriftet', async () => {
    zeigen({ ...ANFRAGE, items: [] });
    expect(await screen.findByTestId('inquiry-internal-notes-card')).toHaveTextContent('nur für uns');
    expect(screen.getByText('Notizen (gehen an Lieferant und Angebot)')).toBeInTheDocument();
    expect(screen.getByTestId('inquiry-notes-text')).toHaveTextContent('für alle');
  });

  it('ohne interne Notiz keine Karte', async () => {
    zeigen({ ...ANFRAGE, items: [], internal_notes: null });
    expect(await screen.findByTestId('inquiry-notes-text')).toBeInTheDocument();
    expect(screen.queryByTestId('inquiry-internal-notes-card')).not.toBeInTheDocument();
  });
});
