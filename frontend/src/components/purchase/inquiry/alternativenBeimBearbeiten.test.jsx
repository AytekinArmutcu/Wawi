import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Einkaufsanfrage (seit 2026-11-27): Material- und Druck-Alternativen stehen
// in der Zeile ihrer Hauptauswahl. Beim Bearbeiten ist die Hauptauswahl ein
// Eingabefeld - die Alternativen bleiben darunter sichtbar, sonst sähe man
// beim Eintragen der Preise nicht mehr, wofür.

vi.mock('../../shared/VerbundMaterialien', () => ({ default: () => null }));
vi.mock('../../shared/TemplateValuesDisplay', () => ({ default: () => null }));
vi.mock('../../shared/DynamicFormRenderer', () => ({ default: () => null }));
vi.mock('../../shared/ClicheCostsDisplay', () => ({ default: () => null }));
vi.mock('../../shared/AttachmentUploader', () => ({ default: () => null }));

import PurchaseInquiryItemCard from './PurchaseInquiryItemCard';

const POSITION = {
  id: 'p1', position_number: 1, article_id: 'a', article_name: 'Beutel', quantity: 10000,
  material: 'ldpe', material_thickness: 40, print_sides: 'einseitig',
  material_alternatives: [{ id: 'm1', material: 'pp', material_thickness: 78 }],
  print_alternatives: [{ id: 'd1', print_sides: 'beidseitig' }],
  staffed_prices: [],
};
const PRODUKT = { id: 'a', name: 'Beutel', has_material: true, has_printing: true };

const zeigen = (editing) => render(
  <PurchaseInquiryItemCard item={POSITION} index={0} editing={editing}
    editForm={{ salesItems: [POSITION] }} purchaseInquiry={{ items: [POSITION] }}
    articles={[PRODUKT]} article={PRODUKT}
    suppliers={[]} resolveProperty={(v) => v} calculateMargin={() => 0}
    updateItem={vi.fn()} updateItemMultiple={vi.fn()} setAttachments={vi.fn()}
    toast={vi.fn()} openPriceCalcModal={vi.fn()} apiClient={{ get: vi.fn(() => Promise.resolve({ data: null })) }}
    colorCountOptions={[]} productSettings={{}} />,
);

describe('Einkaufsanfrage – Alternativen an der Position', () => {
  it('Anzeige: in der Zeile der Hauptauswahl', () => {
    zeigen(false);
    expect(screen.getByTestId('spec-material-alternativen').closest('div').textContent)
      .toContain('ldpe 40 µ');
    expect(screen.getByTestId('spec-material-alternativen').textContent).toContain('pp 78 µ');
    expect(screen.getByTestId('spec-druck-alternativen').textContent).toContain('beidseitig');
  });

  it('Bearbeiten: die Alternativen bleiben sichtbar', () => {
    zeigen(true);
    expect(screen.getByTestId('spec-material-alternativen').textContent).toContain('pp 78 µ');
    expect(screen.getByTestId('spec-druck-alternativen').textContent).toContain('beidseitig');
  });
});
