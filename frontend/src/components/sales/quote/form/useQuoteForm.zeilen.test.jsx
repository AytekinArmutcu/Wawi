import { act, renderHook, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import useQuoteForm, { cacheNachfuehren, variantSignature } from './useQuoteForm';

// Preiszeilen im Angebotsformular (Preis je Kombination, Schritt C, CLAUDE.md
// §5.1b): die Signatur kennt Druck und Druck-Alternativen, ein geänderter
// Druck baut die Zeilen neu, ohne die Preise anderer Kombinationen zu
// verlieren, und beim Duplizieren bleibt alles, wie es war.

const POS = {
  material: 'ldpe', material_thickness: 50, print_sides: 'one_sided', color_count: '2',
  quantity: 10000, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
};

describe('variantSignature', () => {
  it('ändert sich mit Druck, Druck-Alternative, Optik und Mengen', () => {
    const sig = variantSignature(POS);
    expect(variantSignature({ ...POS, print_sides: 'two_sided' })).not.toBe(sig);
    expect(variantSignature({ ...POS, color_count: '4' })).not.toBe(sig);
    expect(variantSignature({ ...POS, print_alternatives: [{ print_sides: 'none' }] })).not.toBe(sig);
    expect(variantSignature({ ...POS, material_look: 'matt' })).not.toBe(sig);
    expect(variantSignature({ ...POS, staffed_prices: [{ quantity: 10000 }] })).not.toBe(sig);
    expect(variantSignature({ ...POS, material_alternatives: [{ material: 'hdpe', material_thickness: 30 }] }))
      .not.toBe(sig);
  });

  it('bleibt bei Feldern, die keine Zeilen erzeugen', () => {
    const sig = variantSignature(POS);
    expect(variantSignature({ ...POS, width: 300, notes: 'x' })).toBe(sig);
    expect(variantSignature({ ...POS, material_thickness: '50' })).toBe(sig);
  });
});

describe('cacheNachfuehren', () => {
  it('gehobene Altzeilen fliegen raus, damit keine Zeile doppelt entsteht', () => {
    const alt = { material: 'ldpe', material_thickness: 50, quantity: 10000, selected_vk_per_1000: 90 };
    const neu = { ...alt, print_sides: 'one_sided', color_count: '2', key_version: 2 };
    const fremd = { material: 'pp', material_thickness: 9, quantity: 10000, selected_vk_per_1000: 40 };
    const cache = { a: alt, f: fremd };
    cacheNachfuehren(cache, POS, [neu]);
    expect(Object.values(cache)).toEqual(expect.arrayContaining([neu, fremd]));
    expect(Object.values(cache)).not.toContain(alt);
  });

  it('ohne neue Zeilen bleibt der Cache', () => {
    const alt = { material: 'ldpe', material_thickness: 50, quantity: 10000 };
    const cache = { a: alt };
    cacheNachfuehren(cache, POS, []);
    expect(cache).toEqual({ a: alt });
  });
});

const VORLAGE = {
  id: 'q1', quote_number: 'ANG-1', customer_id: 'k1', customer_name: 'Alpha',
  items: [{
    id: 'p1', position_number: 1, article_id: 'a', article_name: 'Beutel', ...POS,
    material_alternatives: [{ material: 'hdpe', material_thickness: 30 }],
    // Altzeilen (ohne key_version), wie ein Angebot vor Schritt C sie trägt.
    variants: [
      { material: 'ldpe', material_thickness: 50, quantity: 10000, selected_vk_per_1000: 100, is_base: true },
      { material: 'ldpe', material_thickness: 50, quantity: 20000, selected_vk_per_1000: 90 },
      { material: 'hdpe', material_thickness: 30, quantity: 10000, selected_vk_per_1000: 80 },
      { material: 'hdpe', material_thickness: 30, quantity: 20000, selected_vk_per_1000: 70 },
    ],
  }],
};

const client = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/sales-quotes/q1') return Promise.resolve({ data: VORLAGE });
    if (pfad === '/articles/lookup') return Promise.resolve({ data: [{ id: 'a', name: 'Beutel' }] });
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(),
});

const warten = () => act(async () => { await new Promise((r) => { setTimeout(r, 800); }); });
const vks = (pos) => pos.variants.map((v) => [v.material, v.print_sides ?? null, v.quantity, v.selected_vk_per_1000]);

describe('useQuoteForm – Zeilen je Druck', () => {
  it('Duplizieren lässt die Zeilen stehen; eine Druck-Alternative bringt neue Zeilen, die Preise bleiben', async () => {
    const apiClient = client();
    const toast = vi.fn();
    const { result } = renderHook(() => useQuoteForm({ apiClient, toast, duplicateFrom: 'q1' }),
      { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.form.items[0].variants).toHaveLength(4));
    await warten();
    // nicht neu gebaut: noch die Altzeilen
    expect(result.current.form.items[0].variants.every((v) => v.key_version === undefined)).toBe(true);

    act(() => result.current.updatePositionFields(0, { print_alternatives: [{ print_sides: 'none' }] }));
    await warten();
    const mitAlternative = result.current.form.items[0];
    expect(mitAlternative.variants).toHaveLength(8);
    expect(vks(mitAlternative)).toEqual([
      ['ldpe', 'one_sided', 10000, 100], ['ldpe', 'one_sided', 20000, 90],
      ['ldpe', 'none', 10000, null], ['ldpe', 'none', 20000, null],
      ['hdpe', 'one_sided', 10000, 80], ['hdpe', 'one_sided', 20000, 70],
      ['hdpe', 'none', 10000, null], ['hdpe', 'none', 20000, null],
    ]);

    // Preis im unbedruckten Druck eintragen, dann den Hauptdruck ändern und zurück
    act(() => result.current.updatePositionFields(0, {
      variants: mitAlternative.variants.map((v) => (v.print_sides === 'none' ? { ...v, selected_vk_per_1000: 60 } : v)),
    }));
    act(() => result.current.updatePositionFields(0, { print_sides: 'two_sided' }));
    await warten();
    expect(vks(result.current.form.items[0]).filter(([, d]) => d === 'none').map(([, , , vk]) => vk))
      .toEqual([60, 60, 60, 60]);
    expect(vks(result.current.form.items[0]).filter(([, d]) => d === 'two_sided').map(([, , , vk]) => vk))
      .toEqual([null, null, null, null]);

    act(() => result.current.updatePositionFields(0, { print_sides: 'one_sided' }));
    await warten();
    const zurueck = result.current.form.items[0];
    expect(vks(zurueck).filter(([, d]) => d === 'one_sided').map(([, , , vk]) => vk)).toEqual([100, 90, 80, 70]);
    expect(zurueck.variants).toHaveLength(8);                    // keine doppelte Zeile
    expect(zurueck.total_price).toBe(1000);                      // Basis LDPE × einseitig × 10.000
  }, 15000);
});
