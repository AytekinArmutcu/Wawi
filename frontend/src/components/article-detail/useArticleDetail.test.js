import { act, renderHook } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

vi.mock('react-router-dom', () => ({ useNavigate: () => vi.fn() }));
const bestaetigen = vi.fn(() => Promise.resolve(true));
vi.mock('../../hooks/useConfirm', () => ({ useConfirm: () => bestaetigen }));

import useArticleDetail from './useArticleDetail';

// Ein neues Produkt geht ohne leeren "Standard"-Artikel an den Server (2026-10-12).
describe('useArticleDetail – Neuanlage', () => {
  it('schickt variants: [] und keinen Standard-Artikel', async () => {
    const apiClient = {
      get: vi.fn(() => Promise.resolve({ data: {} })),
      post: vi.fn(() => Promise.resolve({ data: { id: 'neu-1' } })),
      put: vi.fn(() => Promise.resolve({ data: {} })),
    };
    const toast = vi.fn();
    const { result } = renderHook(() => useArticleDetail({ articleId: 'new', apiClient, toast }));
    await act(async () => { await result.current.saveArticle(); });
    expect(apiClient.post).toHaveBeenCalledTimes(1);
    const [pfad, rumpf] = apiClient.post.mock.calls[0];
    expect(pfad).toBe('/articles');
    expect(rumpf.variants).toEqual([]);
    expect(JSON.stringify(rumpf)).not.toContain('Standard');
  });
});

// Seit 2026-11-25: die Detailseite schreibt nie mehr die Artikelliste.
const PRODUKT = {
  id: 'p1', name: 'Flachbeutel', customs_tariff_number: 'PE 3923 21 00', is_active: true,
  created_at: '2026-11-01T00:00:00', updated_at: '2026-11-02T00:00:00',
  variants: [
    { id: 'a', article_number_7: '1111111' },
    { id: 'b', article_number_7: '2222222' },
    { id: 'c', article_number_7: '3333333' },
  ],
};

const laden = async (client) => {
  const toast = vi.fn();
  const hook = renderHook(() => useArticleDetail({ articleId: 'p1', apiClient: client, toast }));
  await act(async () => {});
  return { ...hook, toast };
};

const fehler = (status, detail) => Object.assign(new Error(`HTTP ${status}`), { response: { status, data: { detail } } });

const client = (extra = {}) => ({
  get: vi.fn((url) => (url === '/articles/p1' ? Promise.resolve({ data: PRODUKT }) : Promise.resolve({ data: [] }))),
  post: vi.fn(), put: vi.fn(), delete: vi.fn(),
  ...extra,
});

describe('useArticleDetail – Stammdaten speichern', () => {
  it('schickt kein variants und keine Systemfelder, behält die übrigen Felder', async () => {
    const neu = { ...PRODUKT, name: 'Neuer Name', variants: [...PRODUKT.variants, { id: 'd' }] };
    const api = client({ put: vi.fn(() => Promise.resolve({ data: { article: neu } })) });
    const { result } = await laden(api);
    act(() => { result.current.setEditForm({ ...result.current.editForm, name: 'Neuer Name' }); });
    await act(async () => { await result.current.saveArticle(); });
    expect(api.put).toHaveBeenCalledTimes(1);
    const [pfad, rumpf] = api.put.mock.calls[0];
    expect(pfad).toBe('/articles/p1');
    expect(rumpf).not.toHaveProperty('variants');
    expect(rumpf).not.toHaveProperty('id');
    expect(rumpf).not.toHaveProperty('created_at');
    expect(rumpf).not.toHaveProperty('updated_at');
    expect(rumpf.name).toBe('Neuer Name');
    // Ein weggelassenes Feld fiele serverseitig auf seine Vorgabe zurück.
    expect(rumpf.customs_tariff_number).toBe('PE 3923 21 00');
    // Danach zeigt die Seite das Produkt aus der Antwort - samt neuem Artikel.
    expect(result.current.article.variants.map((v) => v.id)).toEqual(['a', 'b', 'c', 'd']);
    expect(result.current.editing).toBe(false);
  });

  it('ein unerwartetes 409 lädt das Produkt neu und sagt es', async () => {
    const api = client({ put: vi.fn(() => Promise.reject(fehler(409, 'Die Artikel dieses Produkts wurden inzwischen geändert. Bitte die Seite neu laden.'))) });
    const { result, toast } = await laden(api);
    act(() => { result.current.setEditing(true); });
    const vorher = api.get.mock.calls.filter(([u]) => u === '/articles/p1').length;
    await act(async () => { await result.current.saveArticle(); });
    expect(api.get.mock.calls.filter(([u]) => u === '/articles/p1').length).toBe(vorher + 1);
    expect(toast).toHaveBeenLastCalledWith(expect.objectContaining({
      variant: 'destructive', description: expect.stringContaining('neu geladen'),
    }));
    // Die Eingaben bleiben, der Bearbeiten-Modus auch.
    expect(result.current.editing).toBe(true);
  });
});

describe('useArticleDetail – Artikel löschen', () => {
  it('ruft DELETE über die ID und übernimmt das Produkt aus der Antwort', async () => {
    const danach = { ...PRODUKT, variants: PRODUKT.variants.filter((v) => v.id !== 'b') };
    const api = client({ delete: vi.fn(() => Promise.resolve({ data: { article: danach, message: 'ok' } })) });
    const { result } = await laden(api);
    await act(async () => { await result.current.deleteVariant('b'); });
    expect(api.delete).toHaveBeenCalledWith('/articles/p1/variants/b');
    expect(api.put).not.toHaveBeenCalled();
    expect(result.current.article.variants.map((v) => v.id)).toEqual(['a', 'c']);
  });

  it('zeigt die Verweise aus dem 409 als Toast, nichts weg', async () => {
    const meldung = 'Artikel 2222222 lässt sich nicht löschen – er kommt vor in: 1 Angebot.';
    const api = client({ delete: vi.fn(() => Promise.reject(fehler(409, meldung))) });
    const { result, toast } = await laden(api);
    await act(async () => { await result.current.deleteVariant('b'); });
    expect(toast).toHaveBeenLastCalledWith(expect.objectContaining({ description: meldung, variant: 'destructive' }));
    expect(result.current.article.variants).toHaveLength(3);
  });

  it('Altbestand ohne ID: meldet es, statt still nichts zu tun', async () => {
    const api = client();
    const { result, toast } = await laden(api);
    bestaetigen.mockClear();
    await act(async () => { await result.current.deleteVariant(undefined); });
    expect(api.delete).not.toHaveBeenCalled();
    expect(bestaetigen).not.toHaveBeenCalled();
    expect(toast).toHaveBeenLastCalledWith(expect.objectContaining({
      variant: 'destructive', description: expect.stringContaining('keine ID'),
    }));
  });

  it('ohne Bestätigung passiert nichts', async () => {
    const api = client();
    const { result } = await laden(api);
    bestaetigen.mockImplementationOnce(() => Promise.resolve(false));
    await act(async () => { await result.current.deleteVariant('b'); });
    expect(api.delete).not.toHaveBeenCalled();
  });
});
