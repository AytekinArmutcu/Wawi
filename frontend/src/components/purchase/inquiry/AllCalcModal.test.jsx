import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import AllCalcModal from './AllCalcModal';

// Kalkulationsdialog „Alle kalkulieren“ (CLAUDE.md §5.4, 2026-11-27): die
// Eingaben je Preiszeile sind Kalkulationswerte. Material, Stärke, Verbund und
// Menge der Zeile - ihre Identität - schreibt der Dialog nie; die Quotation
// geht als Zahl in den EK der Zeile. Bis 2026-11-27 landeten dort
// Kalkulationsnamen („PE Reg.“) und Text, und `form._variants` verschachtelte
// sich mit jedem Lauf in jede Zeile.

const ZUORDNUNG = [
  { calc_type: 'PE Reg.', product_types: ['pe_recycled'] },
  { calc_type: 'Kraft Pap.', product_types: ['paper'] },
];

const zeilen = () => [
  { id: 'z1', label: 'PE recycelt 50 µ – 10.000 Stk', material: 'pe_recycled', material_thickness: 50,
    compound_materials: [], quantity: 10000, is_base: true, supplier_id: 'a', purchase_price_per_1000: 40,
    // Altbestand: so schrieb der Dialog bis 2026-11-27
    price_calculation: { folientyp: 'FLACHBEUTEL', _itemIndex: 0, _variants: [{ material: 'PE Reg.', price_calculation: { _variants: [] } }], result: {} } },
  { id: 'z2', label: 'Papier 80 µ – 10.000 Stk', material: 'paper', material_thickness: 80,
    compound_materials: [{ material: 'pe_recycled', thickness: 20 }], quantity: 10000, is_base: false,
    supplier_id: 'b', purchase_price_per_1000: null, price_calculation: null },
];

const formular = (varianten) => ({
  position_number: 1, article_name: 'Flachbeutel', folientyp: 'FLACHBEUTEL', material: 'PE Reg.',
  material_staerke: 50, verbund_materialien: [], klebverschluss: 'OHNE', stanzung: 'OHNE', druck: 'OHNE',
  inlay: 'OHNE', masse_breite: 100, masse_laenge: 200, quotation: 40, menge: 10000, notiz: 'x'.repeat(300),
  _variants: varianten, _itemIndex: 0,
});

const apiClientAttrappe = () => ({
  get: vi.fn().mockResolvedValue({ data: {} }),
  // Webhook-Antwort als Attrappe - der echte Make-Webhook wird nie gerufen.
  post: vi.fn().mockResolvedValue({ data: [{ body: [{ program: '1,23', preise: [{ v: '99,00' }] }] }] }),
  put: vi.fn().mockResolvedValue({ data: { success: true } }),
});

const oeffnen = (apiClient, varianten) => render(
  <AllCalcModal apiClient={apiClient} inquiryId="ea1" initialForms={[formular(varianten)]}
    materialMappings={ZUORDNUNG} onClose={() => {}} onSaved={() => {}} />);

const berechnen = async (apiClient) => {
  fireEvent.click(screen.getByTestId('all-calc-submit-btn'));
  await waitFor(() => expect(apiClient.put).toHaveBeenCalled());
  const [pfad, rumpf] = apiClient.put.mock.calls.at(-1);
  expect(pfad).toBe('/purchase-inquiries/ea1/items/0/variants');
  return rumpf;
};

const aendern = (testid, wert) => fireEvent.change(screen.getByTestId(testid), { target: { value: wert } });

describe('AllCalcModal – Kalkulationswerte getrennt von der Preiszeile', () => {
  it('belegt das Kalkulationsmaterial über die Material-Zuordnung vor, auch im Verbund', () => {
    oeffnen(apiClientAttrappe(), zeilen());
    expect(screen.getByTestId('all-calc-zeile-0-0-material')).toHaveValue('PE Reg.');
    expect(screen.getByTestId('all-calc-zeile-0-1-material')).toHaveValue('Kraft Pap.');
    expect(screen.getByTestId('all-calc-zeile-0-1-verbund-0-material')).toHaveValue('PE Reg.');
    // die angefragte Zeile steht nur lesbar daneben
    expect(screen.getByTestId('all-calc-zeile-0-1-angefragt')).toHaveTextContent('Papier 80 µ – 10.000 Stk');
  });

  it('lässt ohne Zuordnung das Feld leer und sperrt den Knopf, bis es gewählt ist', () => {
    const ohne = zeilen();
    ohne[1] = { ...ohne[1], material: 'unbekannt', compound_materials: [], purchase_price_per_1000: 50 };
    oeffnen(apiClientAttrappe(), ohne);
    expect(screen.getByTestId('all-calc-zeile-0-1-material')).toHaveValue('');
    expect(screen.getByTestId('all-calc-submit-btn')).toBeDisabled();
    aendern('all-calc-zeile-0-1-material', 'HDPE');
    expect(screen.getByTestId('all-calc-submit-btn')).not.toBeDisabled();
  });

  // Ohne gepflegte Zuordnung hilft der gleichnamige Kalkulationswert
  // („hdpe“ → „HDPE“) - so belegte der Dialog schon vor 2026-11-27 vor.
  it('belegt ohne Zuordnung den gleichnamigen Kalkulationswert vor', () => {
    const gleich = zeilen();
    gleich[1] = { ...gleich[1], material: 'hdpe', compound_materials: [{ material: 'ldpe', thickness: 20 }] };
    oeffnen(apiClientAttrappe(), gleich);
    expect(screen.getByTestId('all-calc-zeile-0-1-material')).toHaveValue('HDPE');
    expect(screen.getByTestId('all-calc-zeile-0-1-verbund-0-material')).toHaveValue('LDPE');
  });

  it('ändert Material, Stärke, Verbund und Menge der Zeile nicht, EK als Zahl', async () => {
    const apiClient = apiClientAttrappe();
    oeffnen(apiClient, zeilen());
    aendern('all-calc-zeile-0-1-material', 'HDPE');
    aendern('all-calc-zeile-0-1-staerke', '30');
    aendern('all-calc-zeile-0-1-menge', '20000');
    aendern('all-calc-zeile-0-1-quotation', '55.5');
    aendern('all-calc-zeile-0-1-verbund-0-material', 'LDPE');
    const rumpf = await berechnen(apiClient);

    expect(rumpf).toHaveLength(2);
    const [z1, z2] = rumpf;
    expect(z2).toMatchObject({
      id: 'z2', material: 'paper', material_thickness: 80, quantity: 10000,
      compound_materials: [{ material: 'pe_recycled', thickness: 20 }], supplier_id: 'b',
    });
    expect(z1).toMatchObject({ id: 'z1', material: 'pe_recycled', material_thickness: 50, quantity: 10000 });
    expect(z2.purchase_price_per_1000).toBe(55.5);
    expect(z1.purchase_price_per_1000).toBe(40);
    expect(z2.price_calculation.eingaben).toEqual({
      material: 'HDPE', material_staerke: 30, menge: 20000, quotation: 55.5,
      verbund_materialien: [{ material: 'LDPE', staerke: 20 }],
    });
    expect(z2.price_calculation.result).toEqual({ program: '1,23', preise: [{ v: '99,00' }] });
    // gemeinsame Werte der Position bleiben, die fünf Zeilenfelder nur in `eingaben`
    expect(z2.price_calculation.folientyp).toBe('FLACHBEUTEL');
    expect(z2.price_calculation.material).toBeUndefined();

    // an den Webhook gehen die Kalkulationswerte, Zahlen als Komma-Text
    const payload = apiClient.post.mock.calls[1][1].positions[0];
    expect(payload).toMatchObject({
      material: 'HDPE', material_staerke: '30', menge: '20000', quotation: '55,5',
      verbund_materialien: [{ material: 'LDPE', staerke: '20' }],
    });
  });

  it('schickt kein _variants/_itemIndex, auch nach zwei Läufen nicht, und wächst nicht', async () => {
    const api1 = apiClientAttrappe();
    const erster = oeffnen(api1, zeilen());
    aendern('all-calc-zeile-0-1-quotation', '55');
    const rumpf1 = await berechnen(api1);
    erster.unmount();
    const text1 = JSON.stringify(rumpf1);
    expect(text1).not.toMatch(/_variants|_itemIndex/);

    // zweiter Lauf mit dem, was der erste gespeichert hat
    const api2 = apiClientAttrappe();
    oeffnen(api2, rumpf1);
    const text2 = JSON.stringify(await berechnen(api2));
    expect(text2).not.toMatch(/_variants|_itemIndex/);
    expect(text2.length).toBe(text1.length);
  });

  it('belegt beim erneuten Öffnen die gespeicherten Kalkulationswerte vor', async () => {
    const api1 = apiClientAttrappe();
    const erster = oeffnen(api1, zeilen());
    aendern('all-calc-zeile-0-1-material', 'HDPE');
    aendern('all-calc-zeile-0-1-staerke', '30');
    aendern('all-calc-zeile-0-1-menge', '20000');
    aendern('all-calc-zeile-0-1-quotation', '55.5');
    const rumpf = await berechnen(api1);
    erster.unmount();

    oeffnen(apiClientAttrappe(), rumpf);
    expect(screen.getByTestId('all-calc-zeile-0-1-material')).toHaveValue('HDPE');
    expect(screen.getByTestId('all-calc-zeile-0-1-staerke')).toHaveValue(30);
    expect(screen.getByTestId('all-calc-zeile-0-1-menge')).toHaveValue(20000);
    expect(screen.getByTestId('all-calc-zeile-0-1-quotation')).toHaveValue(55.5);
    expect(screen.getByTestId('all-calc-zeile-0-1-angefragt')).toHaveTextContent('Papier 80 µ – 10.000 Stk');
  });
});

// Preis je Kombination (Schritt B, 2026-11-27): Zeilen je Material × Druck ×
// Menge. Der Druck im Payload kommt je Zeile aus der Zeile; nicht angebotene
// Zeilen werden nicht gerechnet; eine Zeile ohne Menge bleibt ohne Menge.
describe('AllCalcModal – Druck je Zeile, ohne Menge, nicht angeboten', () => {
  const DRUCK_ZUORDNUNG = [{ calc_type: 'GP-05PP', product_types: ['1'] }];
  const DRUCKKOSTEN = [{ print_type: 'AB 2 FARBE', cost: 120 }, { print_type: 'GP-05PP', cost: 40 }];
  const position = {
    material: 'pe_recycled', material_thickness: 50, print_sides: 'one_sided', color_count: '1',
    print_alternatives: [{ print_sides: 'two_sided', color_count: '4' }, { print_sides: 'none' }],
  };
  const zeile = (id, druck, extra = {}) => ({
    id, label: id, material: 'pe_recycled', material_thickness: 50, compound_materials: [],
    quantity: 10000, key_version: 2, is_offered: true, purchase_price_per_1000: 40, supplier_id: 'a',
    print_motif: null, ...druck, ...extra,
  });
  const drei = () => [
    zeile('haupt', { print_sides: 'one_sided', color_count: '1' }, { is_base: true }),
    zeile('vier', { print_sides: 'two_sided', color_count: '4' }),
    zeile('ohne', { print_sides: 'none', color_count: null }),
  ];
  const mitDruck = (apiClient, varianten, form = {}) => render(
    <AllCalcModal apiClient={apiClient} inquiryId="ea1"
      initialForms={[{ ...formular(varianten), druck: 'GP-05PP', druckkosten: 33, rpt_druck: 'Ja', ...form }]}
      materialMappings={ZUORDNUNG} druckMappings={DRUCK_ZUORDNUNG} printCosts={DRUCKKOSTEN}
      positionen={[position]} onClose={() => {}} onSaved={() => {}} />);

  it('schickt je Zeile ihren Druck: Hauptdruck wie die Position, sonst der der Zeile', async () => {
    const apiClient = apiClientAttrappe();
    mitDruck(apiClient, drei());
    expect(screen.getByTestId('all-calc-zeile-0-1-druck')).toHaveTextContent('AB 2 FARBE');
    expect(screen.getByTestId('all-calc-zeile-0-0-druck')).toHaveTextContent('GP-05PP');
    const rumpf = await berechnen(apiClient);
    const payloads = apiClient.post.mock.calls.map((c) => c[1].positions[0]);
    expect(payloads.map((pl) => [pl.druck, pl.druckkosten, pl.rpt_druck])).toEqual([
      ['GP-05PP', '33', 'Ja'],        // Hauptdruck: die Werte der Position im Dialog
      ['AB 2 FARBE', '120', 'Ja'],    // 4 Farben: Zuordnung ohne Treffer -> AB 2 FARBE
      ['OHNE', '0', 'Nein'],          // unbedruckt
    ]);
    // gespeichert steht in der Kalkulation der Druck der Zeile
    expect(rumpf.map((z) => z.price_calculation.druck)).toEqual(['GP-05PP', 'AB 2 FARBE', 'OHNE']);
    expect(rumpf.map((z) => [z.print_sides, z.color_count])).toEqual([
      ['one_sided', '1'], ['two_sided', '4'], ['none', null]]);
  });

  it('eine Altzeile (Joker) rechnet mit dem Druck der Position', async () => {
    const apiClient = apiClientAttrappe();
    const alt = { ...zeile('alt', {}), key_version: 1 };
    delete alt.print_sides;
    mitDruck(apiClient, [alt]);
    await berechnen(apiClient);
    expect(apiClient.post.mock.calls[0][1].positions[0].druck).toBe('GP-05PP');
  });

  it('nicht angebotene Zeilen erscheinen nicht, werden nicht gerechnet, aber unverändert gespeichert', async () => {
    const apiClient = apiClientAttrappe();
    const zeilenSatz = drei();
    zeilenSatz[1] = { ...zeilenSatz[1], is_offered: false, purchase_price_per_1000: null };
    mitDruck(apiClient, zeilenSatz);
    expect(screen.queryByTestId('all-calc-zeile-0-1')).toBeNull();
    // ohne EK sperrte die Zeile den Knopf - nicht angeboten sperrt sie nicht
    expect(screen.getByTestId('all-calc-submit-btn')).not.toBeDisabled();
    const rumpf = await berechnen(apiClient);
    expect(apiClient.post.mock.calls.length).toBe(2);   // nur die zwei angebotenen Zeilen
    expect(rumpf[1]).toEqual(zeilenSatz[1]);
  });

  it('eine Zeile ohne Menge: die Menge ist Kalkulationswert, die Zeile bleibt ohne Menge', async () => {
    const apiClient = apiClientAttrappe();
    mitDruck(apiClient, [zeile('haupt', { print_sides: 'one_sided', color_count: '1' }, { quantity: null })]);
    expect(screen.getByTestId('all-calc-zeile-0-0-menge')).toHaveValue(null);
    expect(screen.getByTestId('all-calc-submit-btn')).toBeDisabled();
    aendern('all-calc-zeile-0-0-menge', '15000');
    const [z] = await berechnen(apiClient);
    expect(apiClient.post.mock.calls[0][1].positions[0].menge).toBe('15000');
    expect(z.quantity).toBeNull();
    expect(z.price_calculation.eingaben.menge).toBe(15000);
  });
});

describe('AllCalcModal – Maße mit Haken gehen als masse_… raus', () => {
  // Der Fall vom 2026-12-04: Seitentasche 80 abgewählt, Falten 40 ergänzt -
  // Make rechnete trotzdem mit Seitentasche 80 und ohne Falten, weil
  // `masse_…` beim Öffnen aus dem Produkt kam und sich nie änderte.
  const mitMassen = (apiClient, varianten) => render(
    <AllCalcModal apiClient={apiClient} inquiryId="ea1"
      initialForms={[{ ...formular(varianten), seitentasche: true, seitentasche_wert: '80',
        falten: false, falten_wert: '', klappe: false, klappe_wert: '',
        // Altbestand: so stand es bis 2026-12-04 zusätzlich in der Kalkulation
        masse_seitentasche: 80, masse_falten: '' }]}
      materialMappings={ZUORDNUNG} onClose={() => {}} onSaved={() => {}} />);
  const haken = (testid) => fireEvent.click(screen.getByTestId(testid));
  const payloads = (apiClient) => apiClient.post.mock.calls.map((c) => c[1].positions[0]);

  it('abgewählte Seitentasche und ergänzte Falten gelten für jede Zeile', async () => {
    const apiClient = apiClientAttrappe();
    mitMassen(apiClient, zeilen());
    haken('all-calc-0-seitentasche');
    haken('all-calc-0-falten');
    aendern('all-calc-0-falten_wert', '40');
    aendern('all-calc-zeile-0-1-quotation', '55');
    const rumpf = await berechnen(apiClient);
    expect(payloads(apiClient)).toHaveLength(2);
    payloads(apiClient).forEach((pl) => {
      expect([pl.seitentasche, pl.seitentasche_wert, pl.masse_seitentasche]).toEqual([false, '0', '0']);
      expect([pl.falten, pl.falten_wert, pl.masse_falten]).toEqual([true, '40', '40']);
    });
    // gespeichert steht, was geschickt wurde - daraus liest das nächste Öffnen
    expect(rumpf.map((z) => [z.price_calculation.seitentasche, z.price_calculation.falten,
      z.price_calculation.falten_wert])).toEqual([[false, true, '40'], [false, true, '40']]);
  });

  it('die Klappe hat ein Feld und geht als masse_klappe raus', async () => {
    const apiClient = apiClientAttrappe();
    mitMassen(apiClient, zeilen().slice(0, 1));
    haken('all-calc-0-klappe');
    aendern('all-calc-0-klappe_wert', '35.5');
    await berechnen(apiClient);
    expect(payloads(apiClient)[0].masse_klappe).toBe('35,5');
    // ohne Haken 0
    expect(payloads(apiClient)[0].masse_bodenfalte).toBe('0');
  });

  it('eine Zeile ohne Stärke zeigt die der Position; geschickt wird, was im Feld steht', async () => {
    const apiClient = apiClientAttrappe();
    const ohneStaerke = [{ ...zeilen()[0], material_thickness: null, price_calculation: null }];
    mitMassen(apiClient, ohneStaerke);
    expect(screen.getByTestId('all-calc-zeile-0-0-staerke')).toHaveValue(50);
    aendern('all-calc-zeile-0-0-staerke', '');
    await berechnen(apiClient);
    expect(payloads(apiClient)[0].material_staerke).toBe('0');
  });
});
