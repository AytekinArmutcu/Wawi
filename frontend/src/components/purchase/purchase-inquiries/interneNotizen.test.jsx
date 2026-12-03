import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

vi.mock('react-router-dom', () => ({
  useNavigate: () => vi.fn(),
  useLocation: () => ({ search: '?edit=pi-1' }),
}));
vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import usePurchaseInquiries from './usePurchaseInquiries';
import InquiryForm from './InquiryForm';

// Interne Notizen an der Einkaufsanfrage (seit 2026-11-25, CLAUDE.md §5.1d):
// `notes` steht in der Mail an jeden angeschriebenen Lieferanten,
// `internal_notes` nirgends nach außen.

const ANFRAGE = {
  id: 'pi-1', inquiry_number: 'EA-2026-00001', customer_id: 'k-1', folder_id: null,
  items: [{ position_number: 1, article_id: 'a', article_name: 'Beutel', quantity: 5000 }],
  notes: 'an Lieferanten', internal_notes: 'nur für uns', status: 'pending',
};

const client = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/purchase-inquiries/pi-1') return Promise.resolve({ data: ANFRAGE });
    if (pfad === '/product-settings') return Promise.resolve({ data: null });
    if (pfad === '/customers/lookup') return Promise.resolve({ data: [{ id: 'k-1', company: 'Alpha GmbH' }] });
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(() => Promise.resolve({ data: {} })),
  put: vi.fn(() => Promise.resolve({ data: {} })),
  delete: vi.fn(),
});

describe('usePurchaseInquiries – interne Notizen', () => {
  it('Bearbeiten lädt sie, Speichern schickt sie mit', async () => {
    const apiClient = client();
    const { result } = renderHook(() => usePurchaseInquiries({ apiClient, toast: vi.fn() }));
    await waitFor(() => expect(result.current.internalNotes).toBe('nur für uns'));
    expect(result.current.notes).toBe('an Lieferanten');

    act(() => result.current.setInternalNotes('geändert'));
    await act(() => result.current.saveInquiry());
    expect(apiClient.put).toHaveBeenCalledTimes(1);
    const [pfad, rumpf] = apiClient.put.mock.calls[0];
    expect(pfad).toBe('/purchase-inquiries/pi-1');
    expect(rumpf).toMatchObject({ notes: 'an Lieferanten', internal_notes: 'geändert' });
    // Nach dem Speichern ist das Formular leer.
    expect(result.current.internalNotes).toBe('');
  });
});

describe('InquiryForm – Notizfelder', () => {
  const props = (felder = {}) => ({
    customers: [], folders: [], positions: [], selectedCustomer: '', selectedFolderForNewInquiry: '',
    notes: 'an Lieferanten', setNotes: vi.fn(),
    internalNotes: 'nur für uns', setInternalNotes: vi.fn(),
    articleSearchTerms: {}, variantSearchTerms: {}, showArticleDropdown: {}, showVariantDropdown: {},
    resetForm: vi.fn(), saveInquiry: vi.fn(), addPosition: vi.fn(),
    ...felder,
  });

  it('zeigt beide Felder mit ehrlicher Beschriftung', () => {
    render(<InquiryForm {...props()} />);
    expect(screen.getByText('Notizen (gehen an Lieferant und Angebot)')).toBeInTheDocument();
    expect(screen.getByDisplayValue('an Lieferanten')).toBeInTheDocument();
    expect(screen.getByText('Nur intern – steht in keiner Mail und auf keinem Beleg.')).toBeInTheDocument();
    expect(screen.getByTestId('purchase-inquiry-internal-notes')).toHaveValue('nur für uns');
  });

  it('die Eingabe geht an setInternalNotes', () => {
    const p = props();
    render(<InquiryForm {...p} />);
    fireEvent.change(screen.getByTestId('purchase-inquiry-internal-notes'), { target: { value: 'neu' } });
    expect(p.setInternalNotes).toHaveBeenCalledWith('neu');
  });
});
