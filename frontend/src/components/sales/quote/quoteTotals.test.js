import { describe, expect, it } from 'vitest';
import { calcItemTotalFromVariants, istFreiHaus, recalcTotals } from './quoteTotals';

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

describe('istFreiHaus', () => {
  const beleg = (wert) => ({
    transport_calculation_data: {
      combinations: [{ label: 'Palette', wert_eur: wert }],
      combo_selections: { Palette: 'dhl' },
    },
  });

  it('ab der Freigrenze liefert das Haus frei', () => {
    expect(istFreiHaus(beleg(900))).toBe(true);
    expect(istFreiHaus(beleg(899.99))).toBe(false);
  });

  it('eine eigene Freigrenze gilt', () => {
    expect(istFreiHaus(beleg(500), 400)).toBe(true);
  });

  it('ohne gewaehlte Kombination nie frei', () => {
    expect(istFreiHaus({ transport_calculation_data: { combinations: [{ label: 'X', wert_eur: 5000 }] } }))
      .toBe(false);
    expect(istFreiHaus(null)).toBe(false);
  });
});
