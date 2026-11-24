import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useKundenAuswahl } from './useKundenAuswahl';

// Die schlanke Kundenauswahl (seit 2026-11-24): einmal laden, Fehler melden,
// den eben angelegten Interessenten aufnehmen.
const ZEILEN = [
  { id: 'a', name: 'Alpha GmbH', customer_number: 'K-1', is_active: true },
  { id: 'b', name: 'Beta AG', customer_number: 'K-2', is_active: false },
];

describe('useKundenAuswahl', () => {
  it('lädt /customers/lookup einmal, nicht /customers', async () => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: ZEILEN })) };
    const { result, rerender } = renderHook(() => useKundenAuswahl(apiClient, vi.fn()));
    expect(result.current.laedt).toBe(true);
    await waitFor(() => expect(result.current.laedt).toBe(false));
    rerender();
    expect(result.current.kunden).toEqual(ZEILEN);
    expect(apiClient.get).toHaveBeenCalledTimes(1);
    expect(apiClient.get).toHaveBeenCalledWith('/customers/lookup');
  });

  it('meldet einen Ladefehler und bleibt mit leerer Liste benutzbar', async () => {
    const apiClient = { get: vi.fn(() => Promise.reject({ response: { status: 500 } })) };
    const toast = vi.fn();
    const { result } = renderHook(() => useKundenAuswahl(apiClient, toast));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    expect(result.current.kunden).toEqual([]);
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Laden fehlgeschlagen' }));
  });

  it('nimmt einen neuen Kunden vorne auf, mit Anzeigename, ohne Dublette', async () => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: ZEILEN })) };
    const { result } = renderHook(() => useKundenAuswahl(apiClient, vi.fn()));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    act(() => result.current.hinzufuegen({ id: 'n', company: 'Neu KG', customer_number: 'INT-1' }));
    act(() => result.current.hinzufuegen({ id: 'n', company: 'Neu KG', customer_number: 'INT-1' }));
    expect(result.current.kunden.map((k) => k.id)).toEqual(['n', 'a', 'b']);
    expect(result.current.kunden[0].name).toBe('Neu KG');
  });

  it('neuLaden holt die Liste erneut', async () => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: ZEILEN })) };
    const { result } = renderHook(() => useKundenAuswahl(apiClient, vi.fn()));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    await act(() => result.current.neuLaden());
    expect(apiClient.get).toHaveBeenCalledTimes(2);
  });
});

describe('useKundenAuswahl in einem Dialog', () => {
  it('lädt erst beim Öffnen und bei jedem Öffnen neu', async () => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: ZEILEN })) };
    const { result, rerender } = renderHook(({ show }) => useKundenAuswahl(apiClient, vi.fn(), { aktiv: show }),
      { initialProps: { show: false } });
    expect(apiClient.get).not.toHaveBeenCalled();
    rerender({ show: true });
    await waitFor(() => expect(result.current.kunden).toHaveLength(2));
    rerender({ show: false });
    rerender({ show: true });
    await waitFor(() => expect(apiClient.get).toHaveBeenCalledTimes(2));
  });
});
