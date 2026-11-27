import { render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Anzeige nach der Freigabe (Preis je Kombination, Schritt D): das Angebot
// zeigt weiter das Angebotene, dazu „Freigegeben: …“; die AB die gewählte.

vi.mock('../../shared/TemplateValuesDisplay', () => ({ default: () => null }));
vi.mock('../../shared/DynamicFormRenderer', () => ({ default: () => null }));
vi.mock('../../shared/ClicheCostsDisplay', () => ({ default: () => null }));
vi.mock('../../shared/AttachmentUploader', () => ({ default: () => null }));

import QuoteItemCard from './QuoteItemCard';
import { freigabePosition } from './freigabeAuswahl';
import { preiszeilenDerPosition } from '../../shared/preiszeilenErzeugen';

const angebotsPosition = () => {
  const p = {
    id: 'p1', position_number: 1, article_id: 'a1', article_name: 'Flachbeutel', quantity: 10000,
    staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
    material: 'ldpe', material_thickness: 50, compound_materials: [],
    print_sides: 'one_sided', color_count: '1',
    material_alternatives: [{ material: 'hdpe', material_thickness: 30 }],
    print_alternatives: [{ print_sides: 'one_sided', color_count: '2' }],
  };
  const zeilen = preiszeilenDerPosition(p, []);
  zeilen.forEach((z, i) => { z.selected_vk_per_1000 = 100 + i; });
  return { ...p, variants: zeilen };
};

const freigegeben = () => {
  const p = angebotsPosition();
  const i = p.variants.findIndex((z) => z.material === 'hdpe' && z.color_count === '2' && z.quantity === 20000);
  return freigabePosition(p, { zeilenIndex: i });
};

const zeigen = (item, props = {}) => render(
  <QuoteItemCard index={0} item={item} quote={{ status: 'approved', approved: true }} productSettings={{}}
    resolveProperty={(v) => v} onUpdateItem={vi.fn()} onRemovePosition={vi.fn()}
    onOpenDecorate={vi.fn()} onLoadData={vi.fn()} editForm={{ items: [item] }}
    setEditForm={vi.fn()} suppliers={[]} hidePriceCategories editing={false} {...props} />,
);

const spezText = () => screen.getByTestId('product-spec-display').textContent;

describe('QuoteItemCard – nach der Freigabe', () => {
  it('Angebot: Hauptauswahl wie angeboten, Alternativen ohne Dublette, Zeile „Freigegeben“', () => {
    zeigen(freigegeben(), { pdfHinweis: true });
    const spez = screen.getByTestId('product-spec-display');
    // Hauptauswahl = angeboten (LDPE 50, 1-farbig), Alternativen in Klammern
    expect(spezText()).toMatch(/Material:\s*ldpe 50 µ/);
    expect(within(spez).getByTestId('spec-material-alternativen').textContent).toBe('(Alt: hdpe 30 µ)');
    expect(within(spez).getByTestId('spec-druck-alternativen').textContent).toBe('(Alt: one_sided / 2)');
    // HDPE steht nur einmal (als Alternative), nicht zusätzlich als Hauptauswahl
    expect(spezText().match(/hdpe 30 µ/g)).toHaveLength(1);
    expect(screen.getByTestId('quote-freigegeben-0').textContent)
      .toBe('Freigegeben:hdpe 30 µ · one_sided / 2 · 20.000 Stk');
  });

  it('AB (ohne pdfHinweis, ohne offered_spec): die gewählte Spezifikation, keine Zeile', () => {
    const { offered_spec: _o, ...ab } = freigegeben();
    zeigen(ab);
    expect(spezText()).toMatch(/Material:\s*hdpe 30 µ/);
    expect(screen.queryByTestId('quote-freigegeben-0')).toBeNull();
  });

  it('Altbestand ohne offered_spec bleibt wie bisher', () => {
    const { offered_spec: _o, ...alt } = freigegeben();
    zeigen(alt, { pdfHinweis: true });
    expect(spezText()).toMatch(/Material:\s*hdpe 30 µ/);
    expect(screen.queryByTestId('quote-freigegeben-0')).toBeNull();
  });

  it('vor der Freigabe keine Zeile', () => {
    zeigen(angebotsPosition(), { pdfHinweis: true, quote: { status: 'draft' } });
    expect(screen.queryByTestId('quote-freigegeben-0')).toBeNull();
  });
});
