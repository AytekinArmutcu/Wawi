import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useProduktAuswahl } from './useProduktAuswahl';

// Die schlanke Produktauswahl (seit 2026-11-24, CLAUDE.md §5.10): einmal die
// Zeilen ohne Artikel, die Artikel nur für gewählte Produkte, je Produkt ein
// Abruf.
const ZEILEN = [
  { id: 'a', name: 'Beutel', is_active: true, variant_count: 2, has_material: true, has_printing: false },
  { id: 'b', name: 'Folie', is_active: false, variant_count: 0, has_material: true, has_printing: true },
];
const VOLL_A = {
  id: 'a', name: 'Beutel', is_active: true, has_material: true, has_printing: false,
  variants: [{ id: 'v1', article_number_7: '1000001' }, { id: 'v2', article_number_7: '1000002' }],
};

const verzoegert = () => {
  let loesen;
  const versprechen = new Promise((r) => { loesen = r; });
  return { versprechen, loesen };
};

const client = (sonst = {}) => ({
  get: vi.fn((pfad) => {
    if (pfad === '/articles/lookup') return Promise.resolve({ data: ZEILEN });
    if (pfad in sonst) return sonst[pfad]();
    return Promise.reject({ response: { status: 404 } });
  }),
});

describe('useProduktAuswahl', () => {
  it('lädt /articles/lookup einmal, nie /articles', async () => {
    const apiClient = client();
    const { result, rerender } = renderHook(() => useProduktAuswahl(apiClient, vi.fn()));
    expect(result.current.laedt).toBe(true);
    await waitFor(() => expect(result.current.laedt).toBe(false));
    rerender();
    expect(result.current.produkte).toEqual(ZEILEN);
    expect(apiClient.get.mock.calls.map(([p]) => p)).toEqual(['/articles/lookup']);
  });

  it('mitArtikeln lädt das Produkt einmal und ersetzt den Eintrag', async () => {
    const apiClient = client({ '/articles/a': () => Promise.resolve({ data: VOLL_A }) });
    const { result } = renderHook(() => useProduktAuswahl(apiClient, vi.fn()));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    let voll;
    await act(async () => { voll = await result.current.mitArtikeln('a'); });
    expect(voll).toEqual(VOLL_A);
    const a = result.current.produkte.find((p) => p.id === 'a');
    expect(a.variants).toHaveLength(2);
    expect(a.variant_count).toBe(2);
    expect(a.has_printing).toBe(false);
    // Das ungewählte Produkt bleibt schlank.
    expect(result.current.produkte.find((p) => p.id === 'b').variants).toBeUndefined();
    await act(async () => { await result.current.mitArtikeln('a'); });
    expect(apiClient.get.mock.calls.filter(([p]) => p === '/articles/a')).toHaveLength(1);
  });

  it('zwei gleichzeitige Aufrufe ergeben einen Abruf; laedtArtikel solange wahr', async () => {
    const warten = verzoegert();
    const apiClient = client({ '/articles/a': () => warten.versprechen });
    const { result } = renderHook(() => useProduktAuswahl(apiClient, vi.fn()));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    let eins; let zwei;
    act(() => { eins = result.current.mitArtikeln('a'); zwei = result.current.mitArtikeln('a'); });
    expect(eins).toBe(zwei);
    expect(result.current.laedtArtikel('a')).toBe(true);
    expect(result.current.laedtArtikel('b')).toBe(false);
    await act(async () => { warten.loesen({ data: VOLL_A }); await eins; });
    expect(result.current.laedtArtikel('a')).toBe(false);
    expect(apiClient.get.mock.calls.filter(([p]) => p === '/articles/a')).toHaveLength(1);
  });

  it('ladeFuer entdoppelt und lädt parallel', async () => {
    const apiClient = client({
      '/articles/a': () => Promise.resolve({ data: VOLL_A }),
      '/articles/b': () => Promise.resolve({ data: { id: 'b', name: 'Folie', variants: [] } }),
    });
    const { result } = renderHook(() => useProduktAuswahl(apiClient, vi.fn()));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    await act(async () => { await result.current.ladeFuer(['a', 'b', 'a', '', null, 'b']); });
    const pfade = apiClient.get.mock.calls.map(([p]) => p);
    expect(pfade.filter((p) => p === '/articles/a')).toHaveLength(1);
    expect(pfade.filter((p) => p === '/articles/b')).toHaveLength(1);
    expect(result.current.produkte.every((p) => Array.isArray(p.variants))).toBe(true);
  });

  it('ein gelöschtes Produkt (404) meldet nichts, auch nicht je Position', async () => {
    const apiClient = client();
    const toast = vi.fn();
    const { result } = renderHook(() => useProduktAuswahl(apiClient, toast));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    let ergebnis;
    await act(async () => { ergebnis = await result.current.ladeFuer(['weg', 'weg', 'auch-weg']); });
    expect(ergebnis).toEqual([null, null]);
    expect(toast).not.toHaveBeenCalled();
    // Kein zweiter Versuch für dasselbe gelöschte Produkt.
    await act(async () => { await result.current.mitArtikeln('weg'); });
    expect(apiClient.get.mock.calls.filter(([p]) => p === '/articles/weg')).toHaveLength(1);
  });

  it('meldet einen Ladefehler der Auswahl und bleibt benutzbar', async () => {
    const apiClient = { get: vi.fn(() => Promise.reject({ response: { status: 500 } })) };
    const toast = vi.fn();
    const { result } = renderHook(() => useProduktAuswahl(apiClient, toast));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    expect(result.current.produkte).toEqual([]);
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Laden fehlgeschlagen' }));
  });

  it('meldet einen Fehler beim Laden der Artikel und versucht es beim nächsten Mal erneut', async () => {
    let versuche = 0;
    const apiClient = client({
      '/articles/a': () => (++versuche === 1
        ? Promise.reject({ response: { status: 500 } }) : Promise.resolve({ data: VOLL_A })),
    });
    const toast = vi.fn();
    const { result } = renderHook(() => useProduktAuswahl(apiClient, toast));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    await act(async () => { expect(await result.current.mitArtikeln('a')).toBeNull(); });
    expect(toast).toHaveBeenCalledTimes(1);
    await act(async () => { expect(await result.current.mitArtikeln('a')).toEqual(VOLL_A); });
  });

  it('ein vor der Auswahl geladenes Produkt bleibt nach dem Laden der Auswahl voll', async () => {
    const liste = verzoegert();
    const apiClient = {
      get: vi.fn((pfad) => (pfad === '/articles/lookup' ? liste.versprechen
        : Promise.resolve({ data: VOLL_A }))),
    };
    const { result } = renderHook(() => useProduktAuswahl(apiClient, vi.fn()));
    await act(async () => { await result.current.mitArtikeln('a'); });
    expect(result.current.produkte.map((p) => p.id)).toEqual(['a']);
    await act(async () => { liste.loesen({ data: ZEILEN }); await liste.versprechen; });
    await waitFor(() => expect(result.current.laedt).toBe(false));
    expect(result.current.produkte.map((p) => p.id)).toEqual(['a', 'b']);
    expect(result.current.produkte[0].variants).toHaveLength(2);
  });

  it('neuLaden frischt die Auswahl und die schon geladenen Produkte auf', async () => {
    const apiClient = client({ '/articles/a': () => Promise.resolve({ data: VOLL_A }) });
    const { result } = renderHook(() => useProduktAuswahl(apiClient, vi.fn()));
    await waitFor(() => expect(result.current.laedt).toBe(false));
    await act(async () => { await result.current.mitArtikeln('a'); });
    await act(async () => { await result.current.neuLaden(); });
    await waitFor(() => expect(apiClient.get.mock.calls.filter(([p]) => p === '/articles/a')).toHaveLength(2));
    expect(apiClient.get.mock.calls.filter(([p]) => p === '/articles/lookup')).toHaveLength(2);
    expect(result.current.produkte.find((p) => p.id === 'a').variants).toHaveLength(2);
  });
});

describe('useProduktAuswahl in einem Dialog', () => {
  it('lädt erst beim Öffnen und bei jedem Öffnen neu', async () => {
    const apiClient = client();
    const { result, rerender } = renderHook(({ show }) => useProduktAuswahl(apiClient, vi.fn(), { aktiv: show }),
      { initialProps: { show: false } });
    expect(apiClient.get).not.toHaveBeenCalled();
    rerender({ show: true });
    await waitFor(() => expect(result.current.produkte).toHaveLength(2));
    rerender({ show: false });
    rerender({ show: true });
    await waitFor(() => expect(apiClient.get).toHaveBeenCalledTimes(2));
  });
});
