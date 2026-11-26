import { describe, expect, it } from 'vitest';
import { describeWeightCalculation } from './InquiryFormHelpers';

// Der Hinweis „Auto-Berechnung wartet auf …“ nannte die Länge pauschal. Eine
// Formel „Pro 1.000 Meter“ (Meterware) rechnet nur mit der Breite (2026-11-26).
const REGELN = {
  enabled: true,
  material_densities: [{ material: 'ldpe', density: 0.92 }],
  formulas: [
    { name: 'Pro 1.000 Meter', formula: 'Breite x 1000000', product_types: ['Folie'] },
    { name: 'Flachbeutel', formula: 'Breite x Länge x 2', product_types: ['Beutel'] },
  ],
};

describe('describeWeightCalculation – fehlende Angaben', () => {
  it('nennt die Länge nicht, wenn die Formel sie nicht benutzt', () => {
    const text = describeWeightCalculation({ width: 400 }, 'Folie auf Rolle', REGELN);
    expect(text).toContain('Material');
    expect(text).not.toContain('Länge');
  });

  it('nennt die Länge, wenn die Formel sie benutzt', () => {
    const text = describeWeightCalculation({ width: 400 }, 'Flachbeutel', REGELN);
    expect(text).toContain('Länge');
  });

  it('nennt die Länge auch für „laenge“ in der Formel', () => {
    const regeln = { ...REGELN, formulas: [{ formula: 'breite x laenge', product_types: ['Beutel'] }] };
    expect(describeWeightCalculation({ width: 400 }, 'Beutel', regeln)).toContain('Länge');
  });

  it('nennt die Länge ohne passende Formel weiter', () => {
    const text = describeWeightCalculation({ width: 400 }, 'Karton', REGELN);
    expect(text).toContain('Länge');
    expect(text).toContain('Formel-Zuordnung für Artikel „Karton"');
  });

  it('rechnet Meterware ohne Länge', () => {
    const text = describeWeightCalculation(
      { width: 400, material: 'ldpe', material_thickness: 50 }, 'Folie', REGELN);
    expect(text).toContain('Formel: Pro 1.000 Meter');
  });
});
