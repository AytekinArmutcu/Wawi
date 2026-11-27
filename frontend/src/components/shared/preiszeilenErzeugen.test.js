import { describe, expect, it } from 'vitest';
import {
  druckText, gleicheZeilen, istZugeordnet, materialText, preiszeilenDerPosition, staffelMengen, variantenLabel,
} from './preiszeilenErzeugen';

const aufloesen = (wert, feld) => ({
  ldpe: 'LDPE', hdpe: 'HDPE', pet: 'PET', one_sided: '1-seitig', two_sided: '2-seitig',
  transparent: 'transparent', weiss: 'weiß',
}[wert] || (feld === 'color_count' ? `${wert} Farben` : wert));

/** LDPE 50 µ, 1-seitig 2 Farben; dazu nach Bedarf Alternativen und Mengen. */
const position = (extra = {}) => ({
  material: 'ldpe', material_thickness: 50, compound_materials: [],
  print_sides: 'one_sided', color_count: '2',
  quantity: 10000, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
  ...extra,
});

const HDPE = { material: 'hdpe', material_thickness: 30 };
const DRUCK_ALT = { print_sides: 'two_sided', color_count: '4' };

const kurz = (zeilen) => zeilen.map((z) => [z.material, z.print_sides, z.quantity]);

describe('preiszeilenDerPosition: Kombinationen × Mengen', () => {
  it('Material × Druck × Menge in Anzeigereihenfolge, alle key_version 2', () => {
    const zeilen = preiszeilenDerPosition(position({
      material_alternatives: [HDPE], print_alternatives: [DRUCK_ALT],
    }), [], aufloesen);
    expect(kurz(zeilen)).toEqual([
      ['ldpe', 'one_sided', 10000], ['ldpe', 'one_sided', 20000],
      ['ldpe', 'two_sided', 10000], ['ldpe', 'two_sided', 20000],
      ['hdpe', 'one_sided', 10000], ['hdpe', 'one_sided', 20000],
      ['hdpe', 'two_sided', 10000], ['hdpe', 'two_sided', 20000],
    ]);
    expect(zeilen.every((z) => z.key_version === 2 && z.is_offered === true)).toBe(true);
    expect(zeilen.find((z) => z.print_sides === 'two_sided')).toMatchObject({ color_count: '4' });
  });

  it('is_base genau an Hauptmaterial × Hauptdruck × Basismenge', () => {
    const zeilen = preiszeilenDerPosition(position({
      material_alternatives: [HDPE], print_alternatives: [DRUCK_ALT],
    }), [], aufloesen);
    expect(zeilen.filter((z) => z.is_base).map((z) => [z.material, z.print_sides, z.quantity]))
      .toEqual([['ldpe', 'one_sided', 10000]]);
  });

  it('beschriftet Material, Druck und Menge nur, wenn sie unterscheiden', () => {
    const beide = preiszeilenDerPosition(position({
      material_alternatives: [HDPE], print_alternatives: [DRUCK_ALT],
    }), [], aufloesen);
    expect(beide[0].label).toBe('LDPE 50 µ – 1-seitig / 2 Farben – 10.000 Stk');
    expect(beide[7].label).toBe('HDPE 30 µ – 2-seitig / 4 Farben – 20.000 Stk');
    const nurDruck = preiszeilenDerPosition(position({
      print_alternatives: [{ print_sides: 'none' }], staffed_prices: [], quantity: 5000,
    }), [], aufloesen);
    expect(nurDruck.map((z) => z.label)).toEqual(['1-seitig / 2 Farben', 'unbedruckt']);
    const nurMengen = preiszeilenDerPosition(position(), [], aufloesen);
    expect(nurMengen.map((z) => z.label)).toEqual(['10.000 Stk', '20.000 Stk']);
  });

  it('eine Optik-Alternative ist eine eigene Zeile, die Beschriftung nennt die Optik', () => {
    const zeilen = preiszeilenDerPosition(position({
      material_look: 'transparent',
      material_alternatives: [{ material: 'ldpe', material_thickness: 50, material_look: 'weiss' }],
      staffed_prices: [], quantity: 5000,
    }), [], aufloesen);
    expect(zeilen.map((z) => [z.material_look, z.label])).toEqual([
      ['transparent', 'LDPE 50 µ / transparent'], ['weiss', 'LDPE 50 µ / weiß'],
    ]);
  });

  it('ohne Menge: je Kombination eine Zeile mit quantity null', () => {
    const zeilen = preiszeilenDerPosition(position({
      quantity: 0, staffed_prices: [], material_alternatives: [HDPE],
    }), [], aufloesen);
    expect(kurz(zeilen)).toEqual([['ldpe', 'one_sided', null], ['hdpe', 'one_sided', null]]);
    expect(zeilen[0].is_base).toBe(true);
    expect(zeilen.map((z) => z.label)).toEqual(['LDPE 50 µ', 'HDPE 30 µ']);
  });

  it('eine Kombination mit höchstens einer Menge braucht keine Zeilen', () => {
    expect(preiszeilenDerPosition(position({ staffed_prices: [] }), [], aufloesen)).toEqual([]);
    expect(preiszeilenDerPosition(position({ staffed_prices: [], quantity: 0 }), [], aufloesen)).toEqual([]);
  });

  it('auch ohne Material: je Menge eine Zeile', () => {
    const zeilen = preiszeilenDerPosition({ quantity: 1000, staffed_prices: [{ quantity: 1000 }, { quantity: 2000 }] });
    expect(zeilen.map((z) => [z.material, z.quantity])).toEqual([[null, 1000], [null, 2000]]);
  });
});

describe('preiszeilenDerPosition: Abgleich mit dem Bestand', () => {
  const bepreist = (zeilen) => zeilen.map((z, i) => ({
    ...z, id: `z${i}`, supplier_id: 'lief-a', supplier_name: 'A',
    purchase_price_per_1000: 10 + i, delivery_time_min: 3, delivery_time_max: 5,
    selected_vk_per_1000: 20 + i, price_calculation: { eingaben: { menge: z.quantity } },
  }));

  it('behält EK, Lieferant, Lieferzeit, VK, Kalkulation, is_offered und id', () => {
    const pos = position({ material_alternatives: [HDPE] });
    const bestand = bepreist(preiszeilenDerPosition(pos, []));
    bestand[3].is_offered = false;
    const zeilen = preiszeilenDerPosition(pos, bestand);
    expect(zeilen.map((z) => [z.id, z.purchase_price_per_1000, z.selected_vk_per_1000, z.is_offered]))
      .toEqual([['z0', 10, 20, true], ['z1', 11, 21, true], ['z2', 12, 22, true], ['z3', 13, 23, false]]);
    expect(gleicheZeilen(zeilen, bestand)).toBe(true);
  });

  it('eine neue Druck-Alternative bekommt Zeilen, auch wenn schon Zeilen gespeichert sind', () => {
    const vorher = position({ material_alternatives: [HDPE] });
    const bestand = bepreist(preiszeilenDerPosition(vorher, []));
    const zeilen = preiszeilenDerPosition({ ...vorher, print_alternatives: [DRUCK_ALT] }, bestand);
    expect(zeilen).toHaveLength(8);
    const neu = zeilen.filter((z) => z.print_sides === 'two_sided');
    expect(neu.every((z) => z.id === undefined && z.purchase_price_per_1000 === null
      && z.supplier_id === null)).toBe(true);
    expect(zeilen.filter((z) => z.print_sides === 'one_sided').map((z) => z.id))
      .toEqual(['z0', 'z1', 'z2', 'z3']);
  });

  it('eine neue Material-Alternative bekommt Zeilen, eine entfernte bleibt als nicht zugeordnete Zeile', () => {
    const vorher = position({ material_alternatives: [HDPE] });
    const bestand = bepreist(preiszeilenDerPosition(vorher, []));
    const zeilen = preiszeilenDerPosition({
      ...vorher, material_alternatives: [{ material: 'pet', material_thickness: 12 }],
    }, bestand);
    expect(kurz(zeilen)).toEqual([
      ['ldpe', 'one_sided', 10000], ['ldpe', 'one_sided', 20000],
      ['pet', 'one_sided', 10000], ['pet', 'one_sided', 20000],
      ['hdpe', 'one_sided', 10000], ['hdpe', 'one_sided', 20000],
    ]);
    expect(zeilen.map((z) => z.id)).toEqual(['z0', 'z1', undefined, undefined, 'z2', 'z3']);
    // unverändert bis auf „nicht angeboten“ und „keine Basis“
    expect(zeilen[4]).toEqual({ ...bestand[2], is_offered: false, is_base: false });
    expect(zeilen.slice(4).every((z) => istZugeordnet(z, { ...vorher, material_alternatives: [] }) === false)).toBe(true);
  });

  it('nicht zugeordnete Zeilen: Kalkulationsnamen und geänderte Stärke bleiben unverändert am Ende', () => {
    const pos = position({ staffed_prices: [], quantity: 10000, material_alternatives: [HDPE] });
    const fremd = [
      { id: 'k', material: 'PE Reg.', material_thickness: 50, quantity: 10000, label: 'PE Reg. 50 µ', purchase_price_per_1000: 70, supplier_id: 's', is_base: true },
      { id: 's', material: 'ldpe', material_thickness: 60, quantity: 10000, key_version: 2, print_sides: 'one_sided', color_count: '2', purchase_price_per_1000: 80 },
    ];
    const zeilen = preiszeilenDerPosition(pos, fremd);
    expect(zeilen.slice(-2)).toEqual([
      { ...fremd[0], is_offered: false, is_base: false },
      { ...fremd[1], is_offered: false, is_base: false },
    ]);
    expect(zeilen.slice(0, 2).map((z) => [z.material, z.purchase_price_per_1000])).toEqual([['ldpe', null], ['hdpe', null]]);
    // zweimal abgeglichen: unverändert
    expect(gleicheZeilen(preiszeilenDerPosition(pos, zeilen), zeilen)).toBe(true);
    // das Angebotsformular (generateVariants) lässt sie weg
    expect(preiszeilenDerPosition(pos, fremd, undefined, { nurMitAuswahl: true, nichtZugeordnete: false })
      .map((z) => z.id)).toEqual([undefined, undefined]);
  });

  it('eine Altzeile (Joker) gehört zur Hauptauswahl für Druck und Optik ihres Materials', () => {
    const pos = position({ print_alternatives: [DRUCK_ALT], material_look: 'transparent' });
    const alt = [
      { id: 'a1', material: 'ldpe', material_thickness: 50, quantity: 10000, supplier_id: 'lief-a', purchase_price_per_1000: 70, delivery_time_min: 2 },
      { id: 'a2', material: 'ldpe', material_thickness: 50.0, quantity: '20000', supplier_id: 'lief-a', purchase_price_per_1000: 60, delivery_time_min: 2 },
    ];
    const zeilen = preiszeilenDerPosition(pos, alt);
    expect(zeilen.map((z) => [z.id, z.print_sides, z.quantity, z.purchase_price_per_1000])).toEqual([
      ['a1', 'one_sided', 10000, 70], ['a2', 'one_sided', 20000, 60],
      [undefined, 'two_sided', 10000, null], [undefined, 'two_sided', 20000, null],
    ]);
    expect(zeilen.slice(0, 2).every((z) => z.key_version === 2 && z.color_count === '2'
      && z.material_look === 'transparent')).toBe(true);
  });

  it('mehrere Lieferanten derselben Kombination und Menge bleiben alle erhalten', () => {
    const pos = position({ staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }] });
    const bestand = [
      { id: 'a', material: 'ldpe', material_thickness: 50, quantity: 10000, supplier_id: 'lief-a', purchase_price_per_1000: 10 },
      { id: 'b', material: 'ldpe', material_thickness: 50, quantity: 10000, supplier_id: 'lief-b', purchase_price_per_1000: 11 },
    ];
    const zeilen = preiszeilenDerPosition(pos, bestand);
    expect(zeilen.map((z) => `${z.supplier_id}:${z.quantity}:${z.purchase_price_per_1000}`))
      .toEqual(['lief-a:10000:10', 'lief-a:20000:null', 'lief-b:10000:11', 'lief-b:20000:null']);
    expect(zeilen.filter((z) => z.is_base).map((z) => z.id)).toEqual(['a']);
  });

  // Seit Schritt C: die Zeile ohne Menge geht mit **allen** Werten auf die
  // Basismenge über; weitere Mengen erben nur Lieferant, Lieferzeit, Anbieten.
  it('erste Mengen: die Zeile ohne Menge wird mit allen Werten die Zeile der Basismenge', () => {
    const ohne = position({ quantity: 0, staffed_prices: [], material_alternatives: [HDPE] });
    const bestand = preiszeilenDerPosition(ohne, []).map((z, i) => ({
      ...z, id: `z${i}`, supplier_id: `l${i}`, supplier_name: `L${i}`, delivery_time_min: 3, delivery_time_max: 4,
      purchase_price_per_1000: 50, selected_vk_per_1000: 70 + i, price_calculation: { eingaben: { menge: 5000 } },
      supplier_delivery_time_min: 1, supplier_delivery_time_max: 2, is_offered: i === 0,
    }));
    const zeilen = preiszeilenDerPosition({ ...ohne, quantity: 10000, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }] }, bestand);
    expect(zeilen.map((z) => [z.material, z.quantity, z.supplier_id, z.delivery_time_min,
      z.delivery_time_max, z.is_offered, z.purchase_price_per_1000, z.selected_vk_per_1000, z.id])).toEqual([
      ['ldpe', 10000, 'l0', 3, 4, true, 50, 70, 'z0'], ['ldpe', 20000, 'l0', 3, 4, true, null, null, undefined],
      ['hdpe', 10000, 'l1', 3, 4, false, 50, 71, 'z1'], ['hdpe', 20000, 'l1', 3, 4, false, null, null, undefined],
    ]);
    expect(zeilen[0].price_calculation).toEqual({ eingaben: { menge: 5000 } });
    expect(zeilen[0].supplier_delivery_time_min).toBe(1);
    expect(zeilen[1].price_calculation).toBeNull();
    expect(zeilen[1].supplier_delivery_time_min).toBeNull();
    expect(zeilen.filter((z) => z.is_base).map((z) => z.id)).toEqual(['z0']);
    expect(zeilen.some((z) => z.quantity === null)).toBe(false);
  });

  it('erste Mengen: Basismenge ist die erste Staffel, wenn quantity fehlt', () => {
    const ohne = position({ quantity: 0, staffed_prices: [], material_alternatives: [HDPE] });
    const bestand = preiszeilenDerPosition(ohne, []).map((z) => ({ ...z, selected_vk_per_1000: 80 }));
    const zeilen = preiszeilenDerPosition({ ...ohne, quantity: 0, staffed_prices: [{ quantity: 30000 }, { quantity: 50000 }] }, bestand);
    expect(zeilen.map((z) => [z.quantity, z.selected_vk_per_1000])).toEqual([
      [30000, 80], [50000, null], [30000, 80], [50000, null],
    ]);
  });

  it('erste Mengen: steht die Basismenge schon da, bleibt ihre Zeile', () => {
    const ohne = position({ quantity: 0, staffed_prices: [], material_alternatives: [HDPE] });
    const bestand = [
      ...preiszeilenDerPosition(ohne, []).map((z) => ({ ...z, selected_vk_per_1000: 80 })),
      ...preiszeilenDerPosition({ ...ohne, quantity: 10000, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }] }, [])
        .filter((z) => z.quantity === 10000).map((z) => ({ ...z, selected_vk_per_1000: 99 })),
    ];
    const zeilen = preiszeilenDerPosition({ ...ohne, quantity: 10000, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }] }, bestand);
    expect(zeilen.map((z) => [z.quantity, z.selected_vk_per_1000])).toEqual([
      [10000, 99], [20000, null], [10000, 99], [20000, null],
    ]);
  });

  it('ohne Menge bleibt die Zeile ohne Menge stehen (wird nicht gelöscht)', () => {
    const ohne = position({ quantity: 0, staffed_prices: [], material_alternatives: [HDPE] });
    const bestand = preiszeilenDerPosition(ohne, []).map((z, i) => ({ ...z, id: `o${i}`, purchase_price_per_1000: 40 }));
    const zeilen = preiszeilenDerPosition(ohne, bestand);
    expect(zeilen.map((z) => [z.id, z.quantity, z.purchase_price_per_1000])).toEqual([['o0', null, 40], ['o1', null, 40]]);
  });

  it('zurück auf eine Kombination und eine Menge: die Zeile der Menge bleibt (wie beim Streichen der Staffeln)', () => {
    const vorher = position({ material_alternatives: [HDPE] });
    const bestand = bepreist(preiszeilenDerPosition(vorher, []));
    const zeilen = preiszeilenDerPosition({ ...vorher, material_alternatives: [], staffed_prices: [{ quantity: 10000 }] }, bestand);
    // die HDPE-Zeilen der entfernten Alternative bleiben als nicht zugeordnete stehen
    expect(zeilen.map((z) => [z.id, z.quantity, z.is_base, z.is_offered])).toEqual([
      ['z0', 10000, true, true], ['z2', 10000, false, false], ['z3', 20000, false, false]]);
    // Das Angebotsformular (`generateVariants`) zeigt dann flache Felder.
    expect(preiszeilenDerPosition({ ...vorher, material_alternatives: [], staffed_prices: [] }, bestand, undefined,
      { nurMitAuswahl: true })).toEqual([]);
  });

  it('Template-Alternativen erzeugen keine Zeilen', () => {
    const zeilen = preiszeilenDerPosition(position({
      staffed_prices: [], template_values: { farbe: { primary: 'rot', alternatives: ['blau'] } },
    }), []);
    expect(zeilen).toEqual([]);
  });
});

describe('Texte', () => {
  it('Material mit Optik und Verbund, Druck, unbedruckt', () => {
    expect(materialText({ material: 'ldpe', material_thickness: 40, material_look: 'transparent',
      compound_materials: [{ material: 'pet', thickness: 12 }] }, aufloesen)).toBe('LDPE 40 µ / transparent / PET 12 µ');
    expect(druckText({ print_sides: 'two_sided', color_count: '4', print_motif: 'logo' }, aufloesen))
      .toBe('2-seitig / 4 Farben / Motiv: logo');
    expect(druckText({ print_sides: 'none', color_count: '4' }, aufloesen)).toBe('unbedruckt');
    expect(druckText({}, aufloesen)).toBe('unbedruckt');
  });

  it('variantenLabel ohne Unterschied ist leer', () => {
    expect(variantenLabel({ material: 'ldpe' }, 1000, {})).toBe('');
  });

  it('staffelMengen: quantity zuerst, ohne Dubletten und Leerwerte', () => {
    expect(staffelMengen({ quantity: 1000, staffed_prices: [{ quantity: '1000' }, { quantity: '' }, { quantity: 5000 }] }))
      .toEqual([1000, 5000]);
  });
});
