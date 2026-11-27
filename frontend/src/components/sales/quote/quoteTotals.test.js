import { describe, expect, it } from 'vitest';
import { calcItemTotalFromVariants, frachtbetrag, istFreiHaus, recalcTotals } from './quoteTotals';

// Spiegel von backend/utils/pricing.py (CLAUDE.md 5.4, 5.6b). Die Werte hier
// sind von Hand nachgerechnet - weicht die Formel ab, stimmt die
// Sofortanzeige im Formular nicht mehr mit PDF und Rechnung ueberein.

const VARIANTEN = [
  { quantity: 10000, selected_vk_per_1000: '50' },
  { quantity: 20000, selected_vk_per_1000: '45' },
];

describe('calcItemTotalFromVariants', () => {
  it('nimmt vor der Freigabe die Basisvariante', () => {
    expect(calcItemTotalFromVariants({ variants: VARIANTEN, selected_quantity: 20000 }, 'draft'))
      .toBe(500);
  });

  it('nimmt nach der Freigabe die gewaehlte Staffel', () => {
    expect(calcItemTotalFromVariants({ variants: VARIANTEN, selected_quantity: 20000 }, 'approved'))
      .toBe(900);
  });

  it('faellt ohne passende Staffel auf die Basis zurueck', () => {
    expect(calcItemTotalFromVariants({ variants: VARIANTEN, selected_quantity: 99 }, 'ordered'))
      .toBe(500);
  });

  it('nach Freigabe einer Alternative die Zeile ihres Materials (2026-11-27)', () => {
    // Die Freigabe schreibt die Alternative in die Hauptfelder der Position.
    const zeilen = [
      { material: 'ldpe', material_thickness: 50, quantity: 10000, selected_vk_per_1000: 100, is_base: true },
      { material: 'ldpe', material_thickness: 50, quantity: 20000, selected_vk_per_1000: 90 },
      { material: 'hdpe', material_thickness: 30, quantity: 10000, selected_vk_per_1000: 80 },
      { material: 'hdpe', material_thickness: 30, quantity: 20000, selected_vk_per_1000: 70 },
    ];
    const anderesMaterial = { material: 'hdpe', material_thickness: 30, selected_quantity: 20000, variants: zeilen };
    expect(calcItemTotalFromVariants(anderesMaterial, 'approved')).toBe(1400);
    const andereStaerke = { material: 'ldpe', material_thickness: 30, selected_quantity: 20000,
      variants: zeilen.map((v) => (v.material === 'hdpe' ? { ...v, material: 'ldpe' } : v)) };
    expect(calcItemTotalFromVariants(andereStaerke, 'approved')).toBe(1400);
  });

  it('vor der Freigabe die Basiszeile, auch wenn sie nicht vorn steht', () => {
    const zeilen = [{ quantity: 20000, selected_vk_per_1000: 45 },
      { quantity: 10000, selected_vk_per_1000: 50, is_base: true }];
    expect(calcItemTotalFromVariants({ variants: zeilen }, 'draft')).toBe(500);
  });

  it('eine abgewaehlte Position zaehlt nicht', () => {
    expect(calcItemTotalFromVariants({ variants: VARIANTEN, approved: false }, 'draft')).toBe(0);
  });

  it('ohne Varianten gilt total_price', () => {
    expect(calcItemTotalFromVariants({ total_price: 123.45 }, 'draft')).toBe(123.45);
  });
});

describe('recalcTotals', () => {
  const FARBEN = [{ value: '2', cliche_multiplier: 2 }];

  it('rechnet Ware, Klischee je Farbe und Fracht ins Netto', () => {
    const positionen = [
      { variants: VARIANTEN, cliche_costs: 100, color_count: '2' },
      { total_price: 50 },
    ];
    const summe = recalcTotals(positionen, 'draft', FARBEN, 0.19, 30);
    // 500 Ware + 50 Ware + 200 Klischee (100 x 2) + 30 Fracht
    expect(summe.subtotal).toBe(780);
    expect(summe.tax_amount).toBeCloseTo(148.2, 6);
    expect(summe.total_amount).toBeCloseTo(928.2, 6);
  });

  it('steuerfreier Kunde: keine Mehrwertsteuer', () => {
    const summe = recalcTotals([{ total_price: 100 }], 'draft', [], 0);
    expect(summe).toEqual({ subtotal: 100, tax_amount: 0, total_amount: 100 });
  });

  it('negative Fracht zaehlt als 0', () => {
    expect(recalcTotals([{ total_price: 100 }], 'draft', [], 0, -20).subtotal).toBe(100);
  });

  it('ohne Steuerfaktor gilt der Regelsatz von 19 %', () => {
    expect(recalcTotals([{ total_price: 100 }], 'draft', []).tax_amount).toBeCloseTo(19, 6);
  });
});

// Seit 2026-11-26 entscheidet der Warenwert des Auftrags ueber die Positionen
// (CLAUDE.md 5.6b), nicht mehr die gewaehlte Kombination. Die Faelle der
// Regel selbst stehen im Spiegeltest `backend/tests/test_fracht_nach_summe.py`.
describe('istFreiHaus', () => {
  const position = (nr, vk) => ({
    position_number: nr, article_name: `Beutel ${nr}`, quantity: 10000, price_per_1000: vk,
  });
  const beleg = (...vks) => ({
    transport_costs: 85,
    items: vks.map((vk, i) => position(i + 1, vk)),
  });

  it('ab der Freigrenze liefert das Haus frei - ueber die Summe aller Positionen', () => {
    expect(istFreiHaus(beleg(90))).toBe(true);                // 900 EUR
    expect(istFreiHaus(beleg(89.999))).toBe(false);           // 899,99 EUR
    expect(istFreiHaus(beleg(40, 40, 40))).toBe(true);        // 3 x 400 EUR
    expect(frachtbetrag(beleg(40, 40, 40))).toBe(0);
    expect(frachtbetrag(beleg(40))).toBe(85);
  });

  it('eine eigene Freigrenze gilt', () => {
    expect(istFreiHaus(beleg(50), 400)).toBe(true);
    expect(istFreiHaus(beleg(50), null)).toBe(false);         // Vorgabe 900
  });

  it('die AB zaehlt ihre bestaetigte Menge, das Angebot die kleinste', () => {
    const pos = { ...position(1, 40), quantity: 30000, staffed_prices: [{ quantity: 10000 }, { quantity: 30000 }] };
    expect(istFreiHaus({ items: [pos] })).toBe(false);                       // 10.000 -> 400 EUR
    expect(istFreiHaus({ items: [pos] }, 900, { bestaetigt: true })).toBe(true); // 30.000 -> 1.200 EUR
  });

  it('ohne Positionen nie frei', () => {
    expect(istFreiHaus({ transport_calculation_data: { combinations: [{ label: 'X', wert_eur: 5000 }],
      combo_selections: { X: {} } } })).toBe(false);
    expect(istFreiHaus(null)).toBe(false);
  });
});

// Preis je Kombination (Schritt C): nur angebotene Zeilen zählen.
describe('calcItemTotalFromVariants – nur angebotene Zeilen', () => {
  const zeilen = [
    { material: 'ldpe', quantity: 10000, selected_vk_per_1000: 50, is_base: true, is_offered: false },
    { material: 'ldpe', quantity: 20000, selected_vk_per_1000: 45 },
  ];
  it('vor der Freigabe: die Basis unter den angebotenen', () => {
    expect(calcItemTotalFromVariants({ material: 'ldpe', quantity: 10000, variants: zeilen }, 'draft')).toBe(900);
  });
  it('nichts angeboten: 0', () => {
    const aus = zeilen.map((z) => ({ ...z, is_offered: false }));
    expect(calcItemTotalFromVariants({ quantity: 10000, variants: aus }, 'draft')).toBe(0);
    expect(calcItemTotalFromVariants({ quantity: 10000, variants: aus, selected_quantity: 20000 }, 'approved')).toBe(0);
  });
});
