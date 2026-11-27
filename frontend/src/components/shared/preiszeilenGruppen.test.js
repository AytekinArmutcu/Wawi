import { describe, expect, it } from 'vitest';
import { preiszeilenDerPosition } from './preiszeilenErzeugen';
import {
  aufTabellenzeile, fehlendHinweis, fehlendeAngaben, keineAngeboten, mehrereDrucke, preiszeilenGruppen, zeilenText,
} from './preiszeilenGruppen';

const position = (extra = {}) => ({
  material: 'ldpe', material_thickness: 50, print_sides: 'one_sided', color_count: '2',
  material_alternatives: [{ material: 'hdpe', material_thickness: 30 }],
  print_alternatives: [{ print_sides: 'none' }],
  quantity: 20000, staffed_prices: [{ quantity: 20000 }, { quantity: 10000 }],
  ...extra,
});

const komplett = (zeilen) => zeilen.map((z) => ({
  ...z, purchase_price_per_1000: 50, supplier_id: 'a', supplier_name: 'A', delivery_time_min: 3, delivery_time_max: 4,
}));

describe('preiszeilenGruppen', () => {
  it('Block je Druck, Zeile je Material, Mengen aufsteigend als Spalten', () => {
    const pos = position();
    const zeilen = preiszeilenDerPosition(pos, []);
    const { mengen, bloecke } = preiszeilenGruppen(pos, zeilen);
    expect(mengen).toEqual([10000, 20000]);
    expect(bloecke.map((b) => b.druck.print_sides)).toEqual(['one_sided', 'none']);
    expect(bloecke[0].istHauptdruck).toBe(true);
    expect(bloecke.map((b) => b.zeilen.map((t) => t.material.material))).toEqual([['ldpe', 'hdpe'], ['ldpe', 'hdpe']]);
    // Zellen zeigen auf die Stelle der Preiszeile
    const ldpe = bloecke[0].zeilen[0];
    expect(zeilen[ldpe.zellen['10000']]).toMatchObject({ material: 'ldpe', print_sides: 'one_sided', quantity: 10000 });
    expect(zeilen[ldpe.zellen['20000']]).toMatchObject({ quantity: 20000, is_base: true });
    expect(ldpe.istBasis).toBe(true);
    expect(bloecke[1].zeilen[0].istBasis).toBe(false);
  });

  it('zählt angebotene Zeilen und Preise je Block', () => {
    const pos = position();
    const zeilen = preiszeilenDerPosition(pos, []);
    zeilen[0] = { ...zeilen[0], purchase_price_per_1000: 40 };
    const hdpeUnbedruckt = zeilen.findIndex((z) => z.material === 'hdpe' && z.print_sides === 'none');
    const gesetzt = zeilen.map((z, i) => (z.material === 'hdpe' && z.print_sides === 'none'
      ? { ...z, is_offered: false, purchase_price_per_1000: i === hdpeUnbedruckt ? 99 : null } : z));
    const { bloecke } = preiszeilenGruppen(pos, gesetzt);
    expect(bloecke.map((b) => [b.angeboten, b.gesamt, b.preise])).toEqual([[2, 2, 1], [1, 2, 0]]);
  });

  it('abweichende Lieferanten oder Lieferzeiten je Menge: mehrere Zeilen desselben Materials', () => {
    const pos = position({ material_alternatives: [], print_alternatives: [] });
    const zeilen = komplett(preiszeilenDerPosition(pos, []));
    zeilen[1] = { ...zeilen[1], supplier_id: 'b', supplier_name: 'B' };
    const { bloecke } = preiszeilenGruppen(pos, zeilen);
    expect(bloecke).toHaveLength(1);
    expect(bloecke[0].zeilen.map((t) => [t.supplier_id, Object.keys(t.zellen)])).toEqual([
      ['a', ['20000']], ['b', ['10000']],
    ]);
  });

  it('ohne Menge eine Spalte „ohne“', () => {
    const pos = position({ quantity: 0, staffed_prices: [] });
    const { mengen, bloecke } = preiszeilenGruppen(pos, preiszeilenDerPosition(pos, []));
    expect(mengen).toEqual([null]);
    expect(Object.keys(bloecke[0].zeilen[0].zellen)).toEqual(['ohne']);
  });

  it('eine Altzeile steht im Block des Hauptdrucks', () => {
    const pos = position({ material_alternatives: [] });
    const alt = [{ material: 'ldpe', material_thickness: 50, quantity: 10000 }];
    const { bloecke } = preiszeilenGruppen(pos, alt);
    expect(bloecke.map((b) => b.druck.print_sides)).toEqual(['one_sided']);
  });

  it('aufTabellenzeile schreibt in alle Preiszeilen der Tabellenzeile', () => {
    const pos = position();
    const zeilen = preiszeilenDerPosition(pos, []);
    const { bloecke } = preiszeilenGruppen(pos, zeilen);
    const neu = aufTabellenzeile(zeilen, bloecke[1].zeilen[1], { supplier_id: 'x' });
    expect(neu.filter((z) => z.supplier_id === 'x').map((z) => [z.material, z.print_sides, z.quantity]))
      .toEqual([['hdpe', 'none', 20000], ['hdpe', 'none', 10000]]);
  });
});

describe('fehlendeAngaben', () => {
  it('nennt je angebotener Zeile die fehlenden Felder, nicht angebotene nie', () => {
    const pos = position({ print_alternatives: [] });
    const zeilen = komplett(preiszeilenDerPosition(pos, []));
    zeilen[1] = { ...zeilen[1], purchase_price_per_1000: null };
    zeilen[2] = { ...zeilen[2], supplier_id: null, delivery_time_min: null, delivery_time_max: null };
    zeilen[3] = { ...zeilen[3], is_offered: false, purchase_price_per_1000: null, supplier_id: null };
    expect(fehlendeAngaben({ ...pos, variants: zeilen }).map((f) => [f.index, f.felder])).toEqual([
      [1, ['EK']], [2, ['Lieferant', 'Lieferzeit']],
    ]);
  });

  it('0 als EK fehlt, eine Lieferzeit „von“ oder „bis“ genügt', () => {
    expect(fehlendeAngaben({ variants: [
      { purchase_price_per_1000: 0, supplier_id: 'a', delivery_time_max: 4 },
      { purchase_price_per_1000: '12,5', supplier_id: 'a', delivery_time_min: 2 },
    ] }).map((f) => [f.index, f.felder])).toEqual([[0, ['EK']]]);
  });

  it('keineAngeboten: Zeilen da, aber keine angeboten', () => {
    expect(keineAngeboten({ variants: [{ is_offered: false }] })).toBe(true);
    expect(keineAngeboten({ variants: [{ is_offered: false }, {}] })).toBe(false);
    expect(keineAngeboten({ variants: [] })).toBe(false);
  });

  it('zeilenText: Material, Druck nur auf Wunsch, Menge', () => {
    const z = { material: 'ldpe', material_thickness: 50, print_sides: 'none', quantity: 10000 };
    expect(zeilenText(z)).toBe('ldpe 50 µ, 10.000 Stk');
    expect(zeilenText({ ...z, quantity: null }, { mitDruck: true })).toBe('ldpe 50 µ, unbedruckt, ohne Menge');
    expect(mehrereDrucke(position())).toBe(true);
    expect(mehrereDrucke(position({ print_alternatives: [] }))).toBe(false);
  });
});

describe('nicht zugeordnete Zeilen', () => {
  it('stehen als eigener letzter Block, ohne Mengen-Spalten und ohne Zähler der Druck-Blöcke', () => {
    const pos = position({ material_alternatives: [], print_alternatives: [] });
    const fremd = { id: 'f', material: 'PE Reg.', material_thickness: 50, quantity: 7000, is_offered: false, purchase_price_per_1000: 9 };
    const zeilen = [...komplett(preiszeilenDerPosition(pos, [])), fremd];
    const { mengen, bloecke } = preiszeilenGruppen(pos, zeilen);
    expect(mengen).toEqual([10000, 20000]);
    expect(bloecke).toHaveLength(2);
    expect(bloecke[1]).toMatchObject({ ohneZuordnung: true, zeilen: [{ index: 2, zeile: fremd }] });
    expect(bloecke[0]).toMatchObject({ angeboten: 1, gesamt: 1, preise: 2 });
    expect(fehlendHinweis(bloecke[1], zeilen)).toBeNull();
  });
});

describe('fehlendHinweis', () => {
  const pos = position({ print_alternatives: [], material_alternatives: [{ material: 'opp', material_thickness: 35 }],
    quantity: 10000, staffed_prices: [{ quantity: 10000 }, { quantity: 25000 }, { quantity: 50000 }] });

  it('je Tabellenzeile: EK je Menge, Lieferant und Lieferzeit einmal - 2 × (3 + 1 + 1) = 10', () => {
    const zeilen = preiszeilenDerPosition(pos, []);
    const { bloecke } = preiszeilenGruppen(pos, zeilen);
    expect(fehlendHinweis(bloecke[0], zeilen)).toEqual({
      anzahl: 10,
      text: '10 Angaben fehlen – ldpe 50 µ: EK (10.000, 25.000, 50.000), Lieferant, Lieferzeit'
        + ' · opp 35 µ: EK (10.000, 25.000, 50.000), Lieferant, Lieferzeit',
    });
  });

  it('nur was fehlt; nicht angebotene Zeilen nicht; nichts fehlt: null', () => {
    let zeilen = komplett(preiszeilenDerPosition(pos, []));
    expect(fehlendHinweis(preiszeilenGruppen(pos, zeilen).bloecke[0], zeilen)).toBeNull();
    zeilen = zeilen.map((z) => (z.material === 'opp' ? { ...z, is_offered: false, purchase_price_per_1000: null }
      : z.quantity === 25000 ? { ...z, purchase_price_per_1000: null } : z));
    expect(fehlendHinweis(preiszeilenGruppen(pos, zeilen).bloecke[0], zeilen))
      .toEqual({ anzahl: 1, text: '1 Angabe fehlt – ldpe 50 µ: EK (25.000)' });
  });

  it('mehr als drei Zeilen: die ersten drei und „… und n weitere Zeilen“', () => {
    const viele = position({ print_alternatives: [], quantity: 0, staffed_prices: [], material_alternatives: [
      { material: 'opp', material_thickness: 35 }, { material: 'cpp', material_thickness: 30 },
      { material: 'pet', material_thickness: 12 }, { material: 'pp', material_thickness: 40 }] });
    const zeilen = preiszeilenDerPosition(viele, []).map((z) => ({ ...z, supplier_id: 's', delivery_time_min: 2 }));
    const hinweis = fehlendHinweis(preiszeilenGruppen(viele, zeilen).bloecke[0], zeilen);
    expect(hinweis.anzahl).toBe(5);
    expect(hinweis.text).toBe('5 Angaben fehlen – ldpe 50 µ: EK (ohne Menge) · opp 35 µ: EK (ohne Menge)'
      + ' · cpp 30 µ: EK (ohne Menge) … und 2 weitere Zeilen');
  });
});
