import { act, renderHook } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

vi.mock('react-router-dom', () => ({ useNavigate: () => vi.fn() }));
vi.mock('../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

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
