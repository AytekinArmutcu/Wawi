import { describe, expect, it } from 'vitest';
import { positionFromQuoteItem } from './useQuoteForm';

// Duplizieren startet vom Angebotenen (Preis je Kombination, Schritt D,
// CLAUDE.md §5.1b): offered_spec zurück in die Hauptfelder, keine Freigabe.

const FREIGEGEBEN = {
  id: 'i1', position_number: 1, article_id: 'a1', article_name: 'Flachbeutel',
  quantity: 10000, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
  material: 'hdpe', material_thickness: 30, material_look: null, compound_materials: [],
  print_sides: 'one_sided', color_count: '2', print_motif: null,
  material_alternatives: [{ material: 'hdpe', material_thickness: 30 }],
  print_alternatives: [{ print_sides: 'one_sided', color_count: '2' }],
  approved: true, selected_quantity: 20000, selected_material_alt: 0, selected_print_alt: 0,
  offered_spec: {
    material: 'ldpe', material_thickness: 50, material_look: 'transparent', compound_materials: [],
    print_sides: 'one_sided', color_count: '1', print_motif: null,
  },
  variants: [{ id: 'v1', material: 'ldpe', material_thickness: 50, quantity: 10000, key_version: 2 }],
};

describe('positionFromQuoteItem – Kopie vom Angebotenen', () => {
  it('nimmt die angebotene Hauptauswahl, ohne offered_spec und Freigabe', () => {
    const kopie = positionFromQuoteItem(FREIGEGEBEN, 0);
    expect(kopie).toMatchObject({ material: 'ldpe', material_thickness: 50, material_look: 'transparent',
      color_count: '1', quantity: 10000 });
    for (const feld of ['offered_spec', 'approved', 'selected_quantity', 'selected_material_alt',
      'selected_print_alt', 'id']) {
      expect(kopie[feld]).toBeUndefined();
    }
    expect(kopie.variants[0].id).toBeUndefined();                   // neue IDs wie bisher
    expect(kopie.material_alternatives).toEqual(FREIGEGEBEN.material_alternatives);
  });

  it('ohne offered_spec bleiben die Hauptfelder', () => {
    const { offered_spec: _o, ...alt } = FREIGEGEBEN;
    expect(positionFromQuoteItem(alt, 0)).toMatchObject({ material: 'hdpe', color_count: '2' });
  });
});
