import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ARTIKELSUCHE_PAUSE_MS, useArtikelSuche } from './useArtikelSuche';

// Artikelsuche am Server (seit 2026-11-24, CLAUDE.md §5.10): entprellt, ab
// zwei Zeichen, veraltete Antworten verworfen, Leeren sofort leer.
const TREFFER = (q) => [{ article: { id: 'a', name: 'Beutel', is_active: true },
  variants: [{ id: `v-${q}`, article_number_7: `${q}01` }] }];

const antwort = (q, kopf = {}) => ({ data: TREFFER(q), headers: { 'x-total-count': '1', ...kopf } });

describe('useArtikelSuche', () => {
  beforeEach(() => { vi.useFakeTimers(); });
  afterEach(() => { vi.useRealTimers(); });

  const warten = async (ms = ARTIKELSUCHE_PAUSE_MS) => {
    await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  };

  it('fragt erst nach der Pause und nur einmal für die letzte Eingabe', async () => {
    const apiClient = { get: vi.fn((pfad, { params }) => Promise.resolve(antwort(params.q))) };
    const { result, rerender } = renderHook(({ q }) => useArtikelSuche(apiClient, q), { initialProps: { q: '12' } });
    rerender({ q: '123' });
    rerender({ q: '1234' });
    expect(result.current.laedt).toBe(true);
    await warten(ARTIKELSUCHE_PAUSE_MS - 1);
    expect(apiClient.get).not.toHaveBeenCalled();
    await warten(1);
    expect(apiClient.get).toHaveBeenCalledTimes(1);
    expect(apiClient.get).toHaveBeenCalledWith('/articles/variant-search', { params: { q: '1234' }, seitenweise: true });
    expect(result.current.laedt).toBe(false);
    expect(result.current.treffer[0].variants[0].id).toBe('v-1234');
    expect(result.current.gesamt).toBe(1);
  });

  it('fragt unter zwei Zeichen nicht', async () => {
    const apiClient = { get: vi.fn() };
    const { result } = renderHook(() => useArtikelSuche(apiClient, ' 1 '));
    await warten(1000);
    expect(apiClient.get).not.toHaveBeenCalled();
    expect(result.current).toEqual({ treffer: [], laedt: false, gesamt: 0, gekappt: false });
  });

  it('verwirft eine veraltete Antwort', async () => {
    const offen = {};
    const apiClient = {
      get: vi.fn((pfad, { params }) => new Promise((r) => { offen[params.q] = r; })),
    };
    const { result, rerender } = renderHook(({ q }) => useArtikelSuche(apiClient, q), { initialProps: { q: 'ab' } });
    await warten();
    rerender({ q: 'abc' });
    await warten();
    // Die zweite Antwort kommt zuerst, die erste danach – sie darf nicht gewinnen.
    await act(async () => { offen.abc(antwort('abc')); });
    await act(async () => { offen.ab(antwort('ab')); });
    expect(result.current.treffer[0].variants[0].id).toBe('v-abc');
  });

  it('ist beim Leeren des Felds sofort leer', async () => {
    const apiClient = { get: vi.fn((pfad, { params }) => Promise.resolve(antwort(params.q))) };
    const { result, rerender } = renderHook(({ q }) => useArtikelSuche(apiClient, q), { initialProps: { q: '100' } });
    await warten();
    expect(result.current.treffer).toHaveLength(1);
    rerender({ q: '' });
    expect(result.current.treffer).toEqual([]);
    expect(result.current.laedt).toBe(false);
  });

  it('meldet die Kappung und einen Ladefehler', async () => {
    const apiClient = { get: vi.fn(() => Promise.resolve(antwort('10', { 'x-truncated': 'true', 'x-total-count': '500' }))) };
    const { result, rerender } = renderHook(({ q }) => useArtikelSuche(apiClient, q, { toast: vi.fn() }),
      { initialProps: { q: '10' } });
    await warten();
    expect(result.current.gekappt).toBe(true);
    expect(result.current.gesamt).toBe(500);

    const toast = vi.fn();
    apiClient.get.mockImplementation(() => Promise.reject({ response: { status: 500 } }));
    const zweiter = renderHook(() => useArtikelSuche(apiClient, '20', { toast }));
    await warten();
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Laden fehlgeschlagen' }));
    expect(zweiter.result.current.treffer).toEqual([]);
    rerender({ q: '' });
  });
});
