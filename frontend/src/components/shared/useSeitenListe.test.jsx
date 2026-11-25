import React from 'react';
import { act, renderHook, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import { seiteAusUrl, useSeitenListe, zahl } from './useSeitenListe';

// Gemeinsamer Hook von Kunden- und Produktliste (seit 2026-11-25, CLAUDE.md
// §5.10). Das Verhalten der beiden Seiten prüfen `CustomersPage.test.jsx` und
// `ArticlesPage.test.js`; hier das, was nur der Hook selbst zusagt.

const client = (summe = 3) => ({
  get: vi.fn(() => Promise.resolve({
    data: Array.from({ length: Math.min(summe, 2) }, (_, i) => ({ id: `e${i}` })),
    headers: { 'x-total-count': String(summe) },
  })),
});

const mitRouter = (start = '/liste') => {
  const ort = { aktuell: null };
  const Ort = () => { ort.aktuell = useLocation(); return null; };
  const wrapper = ({ children }) => (
    <MemoryRouter initialEntries={[start]}><Ort />{children}</MemoryRouter>
  );
  return { wrapper, ort };
};

describe('useSeitenListe', () => {
  it('Hilfen: Seite aus der URL und Tausenderpunkt', () => {
    expect(seiteAusUrl('3')).toBe(3);
    expect(seiteAusUrl('0')).toBe(1);
    expect(seiteAusUrl('-2')).toBe(1);
    expect(seiteAusUrl('abc')).toBe(1);
    expect(seiteAusUrl(null)).toBe(1);
    expect(zahl(100000)).toBe('100.000');
    expect(zahl(undefined)).toBe('0');
  });

  it('weitere Parameter gehen mit, leere fallen weg; ein neues Objekt je Rendern lädt nicht neu', async () => {
    const api = client();
    const { wrapper } = mitRouter();
    const { result, rerender } = renderHook(
      () => useSeitenListe(api, { pfad: '/x', params: { a: 1, b: undefined, c: null }, bezeichnung: 'X', seitengroesse: 2 }),
      { wrapper });
    await waitFor(() => expect(result.current.laedt).toBe(false));
    rerender();
    rerender();
    expect(api.get).toHaveBeenCalledTimes(1);
    expect(api.get).toHaveBeenCalledWith('/x', { params: { q: '', skip: 0, limit: 2, a: 1 }, seitenweise: true });
    expect(result.current.seiten).toBe(2);
    expect(result.current.gesamt).toBe(3);
  });

  it('andere Parameter laden neu und leeren die Auswahl', async () => {
    const api = client();
    const { wrapper } = mitRouter();
    const { result, rerender } = renderHook(
      ({ wert }) => useSeitenListe(api, { pfad: '/x', params: { f: wert }, bezeichnung: 'X' }),
      { wrapper, initialProps: { wert: 1 } });
    await waitFor(() => expect(result.current.laedt).toBe(false));
    act(() => result.current.auswahlUmschalten('e0'));
    expect(result.current.auswahl).toEqual(['e0']);
    rerender({ wert: 2 });
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
    expect(api.get.mock.calls[1][1].params).toMatchObject({ f: 2 });
    expect(result.current.auswahl).toEqual([]);
  });

  it('neuLaden fragt erneut, setzeUrl schreibt weitere Schlüssel per replace', async () => {
    const api = client();
    const { wrapper, ort } = mitRouter('/liste?seite=2');
    const { result } = renderHook(
      () => useSeitenListe(api, { pfad: '/x', bezeichnung: 'X', seitengroesse: 2 }), { wrapper });
    await waitFor(() => expect(result.current.laedt).toBe(false));
    expect(api.get.mock.calls[0][1].params.skip).toBe(2);
    act(() => result.current.neuLaden());
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
    act(() => result.current.setzeUrl({ filter: 1, seite: 1 }));
    await waitFor(() => expect(ort.aktuell.search).toBe('?filter=1'));
  });
});
