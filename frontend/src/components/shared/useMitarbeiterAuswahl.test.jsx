import { render, renderHook, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useMitarbeiterAuswahl } from './useMitarbeiterAuswahl';
import { CreatorFilter, getUserLabel } from './CreatorFilter';
import { creatorSortName } from './useTableSort';
import { nutzerTitel } from '../../utils/vertreterKuerzel';
import PurchaseOrdersPage from '../purchase/PurchaseOrdersPage';
import { MemoryRouter } from 'react-router-dom';
import { ConfirmProvider } from '../../hooks/useConfirm';

// Die schlanke Mitarbeiterliste (seit 2026-11-26, CLAUDE.md §5.11):
// `GET /users/lookup` für jeden Angemeldeten, ohne E-Mail, Rolle, Rechte.

const LISTE = [
  { id: 'u1', first_name: 'Torben', last_name: 'Andreas', is_active: true, kuerzel: 'TOA' },
  { id: 'u2', first_name: null, last_name: null, is_active: true, kuerzel: 'ADM' },
  { id: 'u3', first_name: 'Dora', last_name: 'Deaktiviert', is_active: false, kuerzel: 'DOD' },
];

describe('useMitarbeiterAuswahl', () => {
  it('lädt GET /users/lookup einmal, nie GET /users', async () => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: LISTE })) };
    const { result, rerender } = renderHook(() => useMitarbeiterAuswahl(apiClient, vi.fn()));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    rerender();
    expect(result.current.mitarbeiter).toEqual(LISTE);
    expect(apiClient.get).toHaveBeenCalledTimes(1);
    expect(apiClient.get).toHaveBeenCalledWith('/users/lookup');
  });

  it('meldet einen Ladefehler statt ihn zu verschlucken', async () => {
    const toast = vi.fn();
    const apiClient = { get: vi.fn(() => Promise.reject(Object.assign(new Error('x'), { response: { status: 500 } }))) };
    const { result } = renderHook(() => useMitarbeiterAuswahl(apiClient, toast));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    expect(result.current.mitarbeiter).toEqual([]);
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Laden fehlgeschlagen' }));
  });
});

describe('Ersteller-Filter und Sortierung mit der schlanken Liste', () => {
  it('beschriftet mit dem Namen, ohne Namen mit dem Kürzel', () => {
    expect(getUserLabel(LISTE[0])).toBe('Torben Andreas');
    expect(getUserLabel(LISTE[1])).toBe('ADM');
    expect(getUserLabel({ id: 'x' })).toBe('x');
  });

  it('der Filter zeigt die Kollegen beim Namen', () => {
    render(<CreatorFilter users={LISTE} value={['u1']} onChange={() => {}} />);
    expect(screen.getByTestId('creator-filter')).toHaveTextContent('Torben Andreas');
  });

  it('sortiert nach dem Namen, Titel ist der Name', () => {
    expect(creatorSortName(LISTE, 'u1')).toBe('Andreas Torben');
    expect(nutzerTitel(LISTE, 'u1')).toBe('Torben Andreas');
    expect(nutzerTitel(LISTE, 'weg')).toBe('');
  });
});

describe('Bestellliste als Nicht-Admin', () => {
  it('zeigt das Kürzel aus der schlanken Liste, obwohl GET /users verweigert wird', async () => {
    localStorage.setItem('user', JSON.stringify({ id: 'u1' }));
    const BESTELLUNGEN = [{ id: 'o1', order_number: 'BEST-1', status: 'draft', items: [], supplier_name: 'L',
      created_by: 'u1', created_at: '2026-11-26T10:00:00' }];
    const apiClient = {
      get: vi.fn((p) => {
        if (p === '/users') return Promise.reject(Object.assign(new Error('403'), { response: { status: 403 } }));
        if (p === '/users/lookup') return Promise.resolve({ data: LISTE });
        return Promise.resolve({ data: p === '/purchase-orders' ? BESTELLUNGEN : [], headers: {} });
      }),
    };
    render(<ConfirmProvider><MemoryRouter><PurchaseOrdersPage apiClient={apiClient} /></MemoryRouter></ConfirmProvider>);
    const kuerzel = await screen.findByTitle('Torben Andreas');
    expect(kuerzel).toHaveTextContent('TOA');
    expect(apiClient.get).not.toHaveBeenCalledWith('/users');
    localStorage.clear();
  });
});
