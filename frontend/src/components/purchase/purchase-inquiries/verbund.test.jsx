import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

vi.mock('react-router-dom', () => ({
  useNavigate: () => vi.fn(),
  useLocation: () => ({ search: '?edit=pi-1' }),
}));
vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import usePurchaseInquiries from './usePurchaseInquiries';
import { positionenZumSpeichern, verbundBereinigt } from './positionenZumSpeichern';

// Verbundmaterialien in der Direktanlage der Einkaufsanfrage (seit 2026-11-25).

const ANFRAGE = {
  id: 'pi-1', inquiry_number: 'EA-2026-00001', customer_id: 'k-1', folder_id: null,
  items: [{ position_number: 1, article_id: 'a', article_name: 'Beutel', variant_id: 'v-alt',
    material: 'ldpe', material_thickness: 50, quantity: 5000,
    compound_materials: [{ material: 'pet', thickness: 12 }] }],
  notes: '', status: 'pending',
};

const client = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/purchase-inquiries/pi-1') return Promise.resolve({ data: ANFRAGE });
    if (pfad === '/product-settings') return Promise.resolve({ data: null });
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(() => Promise.resolve({ data: {} })),
  put: vi.fn(() => Promise.resolve({ data: {} })),
  delete: vi.fn(),
});

const laden = async () => {
  const apiClient = client();
  const hook = renderHook(() => usePurchaseInquiries({ apiClient, toast: vi.fn() }));
  await waitFor(() => expect(hook.result.current.positions[0].compound_materials).toHaveLength(1));
  return { ...hook, apiClient };
};

describe('usePurchaseInquiries – Verbund', () => {
  it('Bearbeiten lädt ihn, Ändern und Speichern schicken ihn mit (Stärke als Zahl)', async () => {
    const { result, apiClient } = await laden();
    act(() => result.current.updatePosition(0, 'compound_materials',
      [{ material: 'pet', thickness: '15' }, { material: 'alu', thickness: '9' }, { material: '', thickness: '' }]));
    await act(() => result.current.saveInquiry());
    const rumpf = apiClient.put.mock.calls[0][1];
    expect(rumpf.items[0].compound_materials).toEqual([
      { material: 'pet', thickness: 15 }, { material: 'alu', thickness: 9 }]);
  });

  it('ein übernommener Artikel füllt ihn vor', async () => {
    const { result } = await laden();
    act(() => result.current.selectVariant(0, { id: 'v-neu', article_number_7: '1234567', material: 'ldpe',
      material_thickness: 60, compound_materials: [{ material: 'alu', thickness: 7 }] }, { id: 'a' }));
    expect(result.current.positions[0].compound_materials).toEqual([{ material: 'alu', thickness: 7 }]);
    act(() => result.current.selectVariant(0, { id: 'v-ohne', material: 'ldpe' }, { id: 'a' }));
    expect(result.current.positions[0].compound_materials).toEqual([]);
  });

  it('ein anderes Produkt setzt ihn zurück', async () => {
    const { result } = await laden();
    act(() => result.current.selectArticle(0, { id: 'b', name: 'Anderes Produkt' }));
    expect(result.current.positions[0].compound_materials).toEqual([]);
    expect(result.current.positions[0].variant_id).toBe('');
  });
});

describe('positionenZumSpeichern – Verbund', () => {
  it('wie in der Verkaufsanfrage: Zahl, nur vollständige Einträge', () => {
    expect(verbundBereinigt([{ material: 'pet', thickness: '12' }, { material: 'alu', thickness: '9.5' },
      { material: '', thickness: 3 }, { material: 'pet', thickness: '' }, null, 'kaputt']))
      .toEqual([{ material: 'pet', thickness: 12 }, { material: 'alu', thickness: 9.5 }]);
    const [pos] = positionenZumSpeichern([{ article_id: 'a', staffed_prices: [{ quantity: 1000 }],
      compound_materials: [{ material: 'pet', thickness: '12' }] }]);
    expect(pos.compound_materials).toEqual([{ material: 'pet', thickness: 12 }]);
    expect(positionenZumSpeichern([{ article_id: 'a', staffed_prices: [] }])[0].compound_materials).toEqual([]);
  });
});
