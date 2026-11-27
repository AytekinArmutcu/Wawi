import { describe, expect, it } from 'vitest';
import { maskenPosition, positionenAbgleichen, wirdAbgeglichen } from './zeilenAbgleich';
import { preiszeilenDerPosition } from '../../shared/preiszeilenErzeugen';
import { kombinationen } from '../../../utils/preiszeilen';
import { preiszeilenGruppen } from '../../shared/preiszeilenGruppen';

// Detailseite des Angebots: beim Speichern folgen die Preiszeilen der
// Position (Preis je Kombination, Schritt C, CLAUDE.md §5.1b/§5.4).

const OHNE_MENGE = {
  position_number: 1, material: 'ldpe', material_thickness: 50, print_sides: 'one_sided', color_count: '2',
  material_alternatives: [{ material: 'hdpe', material_thickness: 30 }],
  quantity: 0, staffed_prices: [],
};

/** So kommt ein Angebot aus einer Einkaufsanfrage ohne Menge: Zeilen ohne Menge mit EK und VK. */
const ausDerAnfrage = () => ({
  ...OHNE_MENGE,
  variants: preiszeilenDerPosition(OHNE_MENGE, []).map((z, i) => ({
    ...z, id: `v${i}`, purchase_price_per_1000: 60 + i, selected_vk_per_1000: 90 + i,
    supplier_id: 's1', supplier_name: 'Lieferant', delivery_time_min: 3, delivery_time_max: 4,
  })),
});

describe('positionenAbgleichen', () => {
  it('ohne Menge: nichts zu tun', () => {
    const items = [ausDerAnfrage()];
    const { items: neu, geaendert } = positionenAbgleichen(items);
    expect(geaendert).toBe(false);
    expect(neu[0]).toBe(items[0]);
  });

  it('erste Menge: die Zeile ohne Menge wird mit EK und VK die Zeile der Basismenge', () => {
    const position = { ...ausDerAnfrage(), quantity: 10000, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }] };
    const { items, geaendert } = positionenAbgleichen([position]);
    expect(geaendert).toBe(true);
    expect(items[0].variants.map((z) => [z.material, z.quantity, z.purchase_price_per_1000,
      z.selected_vk_per_1000, z.supplier_id, z.id])).toEqual([
      ['ldpe', 10000, 60, 90, 's1', 'v0'], ['ldpe', 20000, null, null, 's1', undefined],
      ['hdpe', 10000, 61, 91, 's1', 'v1'], ['hdpe', 20000, null, null, 's1', undefined],
    ]);
    expect(items[0].variants.filter((z) => z.is_base).map((z) => z.id)).toEqual(['v0']);
  });

  it('nicht zugeordnete Zeilen bleiben erhalten, nicht angeboten', () => {
    const position = ausDerAnfrage();
    position.variants.push({ material: 'pet', material_thickness: 12, quantity: null, key_version: 2,
      selected_vk_per_1000: 50 });
    position.quantity = 5000;
    const { items } = positionenAbgleichen([position]);
    const pet = items[0].variants.find((z) => z.material === 'pet');
    expect(pet).toMatchObject({ is_offered: false, selected_vk_per_1000: 50 });
  });

  it('freigegeben ohne offered_spec, Lagerware und Positionen ohne Zeilen bleiben unberührt', () => {
    const freigegeben = { ...ausDerAnfrage(), quantity: 10000, selected_quantity: 10000 };
    expect(wirdAbgeglichen(freigegeben)).toBe(false);
    expect(wirdAbgeglichen({ ...freigegeben, offered_spec: { material: 'ldpe' } })).toBe(true);
    expect(wirdAbgeglichen({ ...ausDerAnfrage(), is_stock_item: true })).toBe(false);
    expect(wirdAbgeglichen({ ...OHNE_MENGE, variants: [] })).toBe(false);
    const items = [freigegeben];
    expect(positionenAbgleichen(items).items[0]).toBe(freigegeben);
  });
});

describe('maskenPosition', () => {
  it('nach der Freigabe einer Alternative bleibt das ursprüngliche Hauptmaterial in der Maske', () => {
    const zeilen = [
      { material: 'ldpe', material_thickness: 50, quantity: 10000, is_base: true, selected_vk_per_1000: 100 },
      { material: 'ldpe', material_thickness: 30, quantity: 10000, selected_vk_per_1000: 85 },
    ];
    // Freigabe hat LDPE 30 in die Hauptfelder geschrieben, die Alternativliste kennt LDPE 50 nicht.
    const position = { material: 'ldpe', material_thickness: 30, selected_quantity: 10000, variants: zeilen };
    expect(preiszeilenGruppen(position, zeilen).bloecke.some((b) => b.ohneZuordnung)).toBe(true);
    const maske = maskenPosition(position, zeilen);
    expect(kombinationen(maske).map((k) => k.material_thickness)).toEqual([30, 50]);
    expect(preiszeilenGruppen(maske, zeilen).bloecke.some((b) => b.ohneZuordnung)).toBe(false);
  });

  it('vor der Freigabe ändert sich nichts', () => {
    const position = ausDerAnfrage();
    expect(maskenPosition(position, position.variants).material_alternatives)
      .toEqual(position.material_alternatives);
  });
});
