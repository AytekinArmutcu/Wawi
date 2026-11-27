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
