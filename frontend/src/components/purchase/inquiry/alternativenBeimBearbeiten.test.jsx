import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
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

// Preis je Kombination (Schritt B): die Karte zeigt immer den abgeglichenen
// Satz - auch eine Druck-Alternative, zu der noch keine Zeile gespeichert ist.
describe('Einkaufsanfrage – Preiszeilen je Material × Druck', () => {
  const gespeichert = [
    { id: 'z1', material: 'ldpe', material_thickness: 40, quantity: 10000, supplier_id: 's', supplier_name: 'S',
      purchase_price_per_1000: 70, delivery_time_min: 2, delivery_time_max: 3 },
    { id: 'z2', material: 'pp', material_thickness: 78, quantity: 10000, supplier_id: 's', supplier_name: 'S',
      purchase_price_per_1000: 80, delivery_time_min: 2, delivery_time_max: 3 },
  ];
  const mitZeilen = { ...POSITION, variants: gespeichert };

  const karte = (editing, updateItem = vi.fn()) => render(
    <PurchaseInquiryItemCard item={mitZeilen} index={0} editing={editing}
      editForm={{ salesItems: [mitZeilen] }} purchaseInquiry={{ items: [mitZeilen] }}
      article={PRODUKT} suppliers={[{ id: 's', name: 'S' }]} resolveProperty={(v) => v} calculateMargin={() => 0}
      updateItem={updateItem} updateItemMultiple={vi.fn()} setAttachments={vi.fn()}
      toast={vi.fn()} openPriceCalcModal={vi.fn()} apiClient={{ get: vi.fn(() => Promise.resolve({ data: null })) }}
      colorCountOptions={[]} productSettings={{}} />,
  );

  it('Anzeige: gespeicherte Zeilen im Block des Hauptdrucks, die Druck-Alternative mit neuen Zeilen ohne Preis', () => {
    karte(false);
    expect(screen.getByTestId('preiszeilen-block-kopf-0-0')).toHaveTextContent('Druck: einseitig');
    expect(screen.getByTestId('preiszeilen-block-kopf-0-1')).toHaveTextContent('Druck: beidseitig');
    expect(screen.getByTestId('preiszeile-ek-0-0-10000')).toHaveTextContent('70,00 €');
    expect(screen.getByTestId('preiszeile-ek-0-2-10000')).toHaveTextContent('–');
    expect(screen.getByTestId('preiszeilen-fehlt-0-1')).toHaveTextContent('6 Angaben fehlen – ldpe 40 µ: EK (10.000), Lieferant, Lieferzeit · pp 78 µ: EK (10.000), Lieferant, Lieferzeit');
  });

  it('Bearbeiten: eine Eingabe schreibt den ganzen abgeglichenen Satz ins Formular', () => {
    const updateItem = vi.fn();
    karte(true, updateItem);
    fireEvent.change(screen.getByTestId('preiszeile-ek-0-2-10000'), { target: { value: '65' } });
    const [index, feld, zeilen] = updateItem.mock.calls.at(-1);
    expect([index, feld]).toEqual([0, 'variants']);
    expect(zeilen).toHaveLength(4);
    expect(zeilen.map((z) => [z.id, z.print_sides, z.purchase_price_per_1000])).toEqual([
      ['z1', 'einseitig', 70], [undefined, 'beidseitig', 65], ['z2', 'einseitig', 80], [undefined, 'beidseitig', null],
    ]);
  });
});
