import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Kunden-Artikelnummer an der Angebots- und AB-Position (2026-10-20): im
// Bearbeiten-Modus eine Eingabe, sonst nur angezeigt, wenn gesetzt.

vi.mock('../../shared/ProductSpecDisplay', () => ({ default: () => null }));
vi.mock('../../shared/TemplateValuesDisplay', () => ({ default: () => null }));
vi.mock('../../shared/DynamicFormRenderer', () => ({ default: () => null }));
vi.mock('../../shared/ClicheCostsDisplay', () => ({ default: () => null }));
vi.mock('../../shared/AttachmentUploader', () => ({ default: () => null }));

import QuoteItemCard from './QuoteItemCard';
import { positionenAbgleichen } from './zeilenAbgleich';
import { calcItemTotalFromVariants } from './quoteTotals';
import { ohneMenge, ohneVerkaufspreis } from './verkaufspreis';
import { preiszeilenDerPosition } from '../../shared/preiszeilenErzeugen';

const POSITION = {
  id: 'i1', position_number: 1, article_id: 'p1', article_name: 'Flachbeutel',
  quantity: 10000, price_per_1000: 50, staffed_prices: [], variants: [],
};

const zeigen = (props) => render(
  <QuoteItemCard index={0} quote={{ status: 'draft' }} productSettings={{}}
    resolveProperty={(_, v) => v} onUpdateItem={vi.fn()} onRemovePosition={vi.fn()}
    onOpenDecorate={vi.fn()} onLoadData={vi.fn()} editForm={{ items: [POSITION] }}
    setEditForm={vi.fn()} suppliers={[]} hidePriceCategories {...props} />,
);

describe('QuoteItemCard – Kunden-Artikelnummer', () => {
  it('zeigt sie an, wenn sie gesetzt ist', () => {
    zeigen({ item: { ...POSITION, customer_article_number: '6025HS/00' }, editing: false });
    expect(screen.getByTestId('quote-item-customer-article-number-view-0')).toHaveTextContent('6025HS/00');
  });

  it('blendet sie ohne Wert und außerhalb der Bearbeitung aus', () => {
    zeigen({ item: POSITION, editing: false });
    expect(screen.queryByTestId('quote-item-customer-article-number-view-0')).toBeNull();
    expect(screen.queryByTestId('quote-item-customer-article-number-0')).toBeNull();
  });

  it('nimmt sie im Bearbeiten-Modus auf', () => {
    const onUpdateItem = vi.fn();
    zeigen({ item: POSITION, editItem: { ...POSITION, customer_article_number: 'alt' },
      editing: true, onUpdateItem });
    const feld = screen.getByTestId('quote-item-customer-article-number-0');
    expect(feld).toHaveValue('alt');
    fireEvent.change(feld, { target: { value: 'KD-4711' } });
    expect(onUpdateItem).toHaveBeenCalledWith(0, 'customer_article_number', 'KD-4711');
  });
});

// Notiz für den Lieferanten (2026-10-21, CLAUDE.md §5.5g): nur auf der
// Angebotsseite (`lieferantenNotiz`), nicht auf der AB, die dieselbe Karte nutzt.
describe('QuoteItemCard – Notiz für den Lieferanten', () => {
  it('zeigt sie auf der Angebotsseite an, wenn sie gesetzt ist', () => {
    zeigen({ item: { ...POSITION, notes: 'Druckposition beachten' }, editing: false, lieferantenNotiz: true });
    expect(screen.getByTestId('quote-item-notes-view-0')).toHaveTextContent('Druckposition beachten');
  });

  it('bleibt ohne den Schalter verborgen (AB-Detailseite)', () => {
    zeigen({ item: { ...POSITION, notes: 'Druckposition beachten' }, editItem: POSITION, editing: true });
    expect(screen.queryByTestId('quote-item-notes-view-0')).toBeNull();
    expect(screen.queryByTestId('quote-item-notes-0')).toBeNull();
  });

  it('nimmt sie im Bearbeiten-Modus auf', () => {
    const onUpdateItem = vi.fn();
    zeigen({ item: POSITION, editItem: { ...POSITION, notes: 'alt' }, editing: true,
      onUpdateItem, lieferantenNotiz: true });
    const feld = screen.getByLabelText('Notiz für den Lieferanten');
    expect(feld).toHaveValue('alt');
    fireEvent.change(feld, { target: { value: 'Kartons mit Trennwänden' } });
    expect(onUpdateItem).toHaveBeenCalledWith(0, 'notes', 'Kartons mit Trennwänden');
  });
});

// Hinweis auf der Angebotsseite (`pdfHinweis`, CLAUDE.md §5.5i): Stückzahlen
// ohne VK stehen im Angebots-PDF mit einem Strich.
describe('QuoteItemCard – Hinweis auf Staffeln ohne VK', () => {
  const mitStaffeln = { ...POSITION, staffed_prices: [{ quantity: 10000 }, { quantity: 30000 }] };

  it('nennt die Staffel ohne Preis', () => {
    zeigen({ item: mitStaffeln, editing: false, pdfHinweis: true });
    expect(screen.getByTestId('quote-pdf-ohne-preis-0'))
      .toHaveTextContent('Staffel 30.000 Stk ohne VK – erscheint im PDF mit Strich');
  });

  it('nennt bei Materialzeilen das Material', () => {
    const item = { ...POSITION, material: 'hdpe', material_thickness: 78, variants: [
      { material: 'hdpe', material_thickness: 78, quantity: 10000, selected_vk_per_1000: 24 },
      { material: 'hdpe', material_thickness: 78, quantity: 20000 },
    ] };
    zeigen({ item, editing: false, pdfHinweis: true, resolveProperty: (wert) => wert.toUpperCase() });
    expect(screen.getByTestId('quote-pdf-ohne-preis-0'))
      .toHaveTextContent('Staffel 20.000 Stk (HDPE 78 µ) ohne VK');
  });

  it('folgt beim Bearbeiten dem Formular', () => {
    zeigen({ item: mitStaffeln, editItem: { ...mitStaffeln, staffed_prices: [{ quantity: 10000 }] },
      editing: true, pdfHinweis: true });
    expect(screen.queryByTestId('quote-pdf-ohne-preis-0')).toBeNull();
  });

  it('fehlt ohne den Schalter (AB-Detailseite)', () => {
    zeigen({ item: mitStaffeln, editing: false });
    expect(screen.queryByTestId('quote-pdf-ohne-preis-0')).toBeNull();
  });

  it('fehlt, wenn jede Stückzahl einen Preis hat', () => {
    zeigen({ item: POSITION, editing: false, pdfHinweis: true });
    expect(screen.queryByTestId('quote-pdf-ohne-preis-0')).toBeNull();
  });
});

// Freigabe einer Material-Alternative (2026-11-27, CLAUDE.md §5.4): grün ist
// nur die Zeile, die gilt (`utils/preiszeilen.gewaehlteZeile`), nicht jede
// Zeile mit der freigegebenen Menge.
describe('QuoteItemCard – freigegebene Preiszeile', () => {
  const zeile = (material_thickness, quantity, vk, is_base = false) => ({
    material: 'ldpe', material_thickness, quantity, selected_vk_per_1000: vk, is_base,
    label: `LDPE ${material_thickness} – ${quantity}`,
  });
  const ZEILEN = [zeile(50, 10000, 100, true), zeile(50, 20000, 90), zeile(30, 10000, 85), zeile(30, 20000, 75)];
  // So steht die Position nach der Freigabe: die Alternative LDPE 30 in den Hauptfeldern.
  const FREIGEGEBEN = { ...POSITION, material: 'ldpe', material_thickness: 30,
    selected_quantity: 20000, approved: true, variants: ZEILEN };

  it('markiert nur die Zeile der gewählten Stärke', () => {
    zeigen({ item: FREIGEGEBEN, editing: false, quote: { status: 'approved' } });
    expect(screen.getByTestId('quote-variant-selected-0-3')).toHaveTextContent('freigegeben');
    expect(screen.queryByTestId('quote-variant-selected-0-1')).toBeNull();
    expect(screen.queryByTestId('quote-variant-selected-0-0')).toBeNull();
  });

  it('auch im Bearbeiten-Modus nach dem Formular', () => {
    zeigen({ item: FREIGEGEBEN, editItem: FREIGEGEBEN, editing: true, quote: { status: 'approved' },
      editForm: { items: [FREIGEGEBEN] } });
    expect(screen.getByTestId('quote-variant-selected-0-3')).toBeInTheDocument();
    expect(screen.queryByTestId('quote-variant-selected-0-1')).toBeNull();
  });

  it('ohne Freigabe ist keine Zeile markiert', () => {
    zeigen({ item: { ...FREIGEGEBEN, selected_quantity: null }, editing: false });
    expect(screen.queryByText('freigegeben')).toBeNull();
  });
});

// Maske im Angebot (Preis je Kombination, Schritt C, CLAUDE.md §5.4): Block je
// Druck, Zeile je Material, Mengen als Spalten; je Zelle der VK, darunter klein
// der EK. „Anbieten“ im Bearbeiten-Modus.
describe('QuoteItemCard – Maske mit VK je Zelle', () => {
  const z = (material, druck, quantity, vk, ek, extra = {}) => ({
    material, material_thickness: 50, print_sides: druck, color_count: druck === 'none' ? null : '2',
    quantity, selected_vk_per_1000: vk, purchase_price_per_1000: ek, key_version: 2, is_offered: true,
    supplier_id: 's1', supplier_name: 'Lieferant A', delivery_time_min: 3, delivery_time_max: 4, ...extra,
  });
  const ZEILEN = [
    z('ldpe', 'one_sided', 10000, 100, 61.5, { is_base: true, supplier_delivery_time_min: 1, supplier_delivery_time_max: 2 }),
    z('ldpe', 'one_sided', 20000, 90, 55),
    z('ldpe', 'none', 10000, 80, 50), z('ldpe', 'none', 20000, null, 45),
    z('hdpe', 'one_sided', 10000, 70, 40, { is_offered: false }), z('hdpe', 'one_sided', 20000, 60, 35, { is_offered: false }),
    z('hdpe', 'none', 10000, 75, 41), z('hdpe', 'none', 20000, 65, 36),
  ];
  const ITEM = { ...POSITION, material: 'ldpe', material_thickness: 50, print_sides: 'one_sided', color_count: '2',
    quantity: 10000, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
    material_alternatives: [{ material: 'hdpe', material_thickness: 50 }],
    print_alternatives: [{ print_sides: 'none' }], variants: ZEILEN };

  it('zeigt den VK je Zelle und den EK darunter, je Druck ein Block', () => {
    zeigen({ resolveProperty: (w) => w, item: ITEM, editing: false });
    expect(screen.getByTestId('preiszeilen-block-kopf-0-0')).toHaveTextContent('Druck: one_sided / 2');
    expect(screen.getByTestId('preiszeilen-block-kopf-0-1')).toHaveTextContent('Druck: unbedruckt');
    expect(screen.getByTestId('quote-variant-vk-0')).toHaveTextContent('100,00 €');
    expect(screen.getByTestId('quote-variant-ek-0')).toHaveTextContent('EK 61,50');
    expect(screen.getByTestId('quote-variant-vk-3')).toHaveTextContent('–');
    // nicht angeboten: grau, ohne Preis
    expect(screen.queryByTestId('quote-variant-vk-4')).toBeNull();
    expect(screen.getByTestId('preiszeile-0-1')).toHaveAttribute('data-angeboten', 'false');
    // Transportzeit des Lieferanten und Gesamt-Lieferzeit
    expect(screen.getByTestId('quote-variant-transport-0')).toHaveTextContent('+ Transport: 1–2 Wo.');
    expect(screen.getByTestId('quote-variant-transport-0')).toHaveTextContent('= 4–6 Wo.');
    // fehlender VK als Hinweis unter dem Block, ohne Lieferant/Lieferzeit
    expect(screen.getByTestId('preiszeilen-fehlt-0-1')).toHaveTextContent('1 Angabe fehlt – ldpe 50 µ: VK (20.000)');
  });

  it('im Bearbeiten-Modus: VK und EK je Zelle, „Anbieten“ ändert die Summe', () => {
    const setEditForm = vi.fn();
    zeigen({ resolveProperty: (w) => w, item: ITEM, editItem: ITEM, editing: true, editForm: { items: [ITEM] }, setEditForm });
    expect(screen.getByTestId('quote-variant-vk-input-0')).toHaveValue('100');
    expect(screen.getByTestId('quote-variant-ek-input-0')).toHaveValue('61,5');
    fireEvent.change(screen.getByTestId('quote-variant-vk-input-3'), { target: { value: '85,5' } });
    let neu = setEditForm.mock.calls.at(-1)[0];
    expect(neu.items[0].variants[3].selected_vk_per_1000).toBe(85.5);
    fireEvent.change(screen.getByTestId('quote-variant-ek-input-0'), { target: { value: '60' } });
    neu = setEditForm.mock.calls.at(-1)[0];
    expect(neu.items[0].variants[0].purchase_price_per_1000).toBe(60);
    expect(neu.items[0].variants[0].selected_vk_per_1000).toBe(100);
    // LDPE × einseitig nicht mehr anbieten: die Basis fällt auf die erste angebotene Zeile
    fireEvent.click(screen.getByTestId('preiszeile-anbieten-0-0'));
    neu = setEditForm.mock.calls.at(-1)[0];
    expect(neu.items[0].variants.slice(0, 2).map((v) => v.is_offered)).toEqual([false, false]);
    expect(neu.items[0].total_price).toBe(800);                  // LDPE × unbedruckt × 10.000
    expect(neu.subtotal).toBe(800);
  });

  it('nach der Freigabe ist die Zelle der gewählten Kombination markiert', () => {
    const freigegeben = { ...ITEM, print_sides: 'none', color_count: null, selected_quantity: 20000, approved: true };
    zeigen({ resolveProperty: (w) => w, item: freigegeben, editing: false, quote: { status: 'approved' } });
    expect(screen.getByTestId('quote-variant-selected-0-3')).toHaveTextContent('freigegeben');
    expect(screen.queryByTestId('quote-variant-selected-0-1')).toBeNull();
  });

  it('nicht zugeordnete Zeilen stehen in einem eigenen Block', () => {
    const item = { ...ITEM, variants: [...ZEILEN, { material: 'pet', material_thickness: 12, quantity: 10000,
      key_version: 2, is_offered: false, selected_vk_per_1000: 33 }] };
    zeigen({ resolveProperty: (w) => w, item, editing: false });
    expect(screen.getByTestId('preiszeilen-ohne-zuordnung-0')).toHaveTextContent('pet 12 µ');
  });

  it('Position ohne Menge: Sperre wie ohne VK', () => {
    zeigen({ resolveProperty: (w) => w, item: { ...POSITION, quantity: 0 }, editing: false, pdfHinweis: true });
    expect(screen.getByTestId('quote-keine-menge-0'))
      .toHaveTextContent('Keine Menge – Freigabe, Versand und AB gesperrt');
    zeigen({ resolveProperty: (w) => w, item: POSITION, editing: false, pdfHinweis: true });
    expect(screen.getAllByTestId('quote-keine-menge-0')).toHaveLength(1);
  });

  it('der PDF-Hinweis nennt bei mehreren Drucken den Druck', () => {
    zeigen({ resolveProperty: (w) => w, item: ITEM, editing: false, pdfHinweis: true });
    expect(screen.getByTestId('quote-pdf-ohne-preis-0'))
      .toHaveTextContent('Staffel 20.000 Stk (ldpe 50 µ, Druck: unbedruckt) ohne VK – erscheint im PDF mit Strich');
  });
});

// Menge nachtragen (2026-11-27): ein Angebot aus einer Einkaufsanfrage ohne
// Menge trägt Zeilen ohne Menge. Auf der Angebotsseite gibt es dafür im
// Bearbeiten-Modus ein Feld; beim Speichern macht der Abgleich aus der Zeile
// ohne Menge die Zeile der Basismenge (`zeilenAbgleich`).
describe('QuoteItemCard – Menge an einer Position mit Zeilen ohne Menge', () => {
  const OHNE = { ...POSITION, material: 'ldpe', material_thickness: 50, print_sides: 'one_sided',
    color_count: '2', quantity: 0, staffed_prices: [], price_per_1000: 0,
    material_alternatives: [{ material: 'hdpe', material_thickness: 30 }] };
  const MIT_ZEILEN = { ...OHNE, variants: preiszeilenDerPosition(OHNE, []).map((z, i) => ({
    ...z, id: `v${i}`, purchase_price_per_1000: 60 + i, selected_vk_per_1000: i === 0 ? 90 : null,
    price_calculation: { eingaben: { menge: 5000 } }, supplier_id: 's1', supplier_name: 'L',
    delivery_time_min: 3, delivery_time_max: 4, is_offered: true,
  })) };

  it('erscheint nur im Bearbeiten-Modus der Angebotsseite und nur ohne Menge', () => {
    zeigen({ resolveProperty: (w) => w, item: MIT_ZEILEN, editItem: MIT_ZEILEN, editing: true,
      editForm: { items: [MIT_ZEILEN] }, pdfHinweis: true });
    expect(screen.getByTestId('quote-item-menge-ohne-0')).toBeInTheDocument();
  });

  it('fehlt mit Menge, mit Staffeln, ohne Zeilen und auf der AB', () => {
    const faelle = [
      { ...MIT_ZEILEN, quantity: 10000 },
      { ...MIT_ZEILEN, staffed_prices: [{ quantity: 10000 }] },
      { ...OHNE, variants: [] },
    ];
    faelle.forEach((item) => {
      const { unmount } = zeigen({ resolveProperty: (w) => w, item, editItem: item, editing: true,
        editForm: { items: [item] }, pdfHinweis: true });
      expect(screen.queryByTestId('quote-item-menge-ohne-0')).toBeNull();
      unmount();
    });
    zeigen({ resolveProperty: (w) => w, item: MIT_ZEILEN, editItem: MIT_ZEILEN, editing: true,
      editForm: { items: [MIT_ZEILEN] } });
    expect(screen.queryByTestId('quote-item-menge-ohne-0')).toBeNull();
  });

  it('im Anzeige-Modus sagt der Hinweis, wo die Menge hingehört', () => {
    zeigen({ resolveProperty: (w) => w, item: MIT_ZEILEN, editing: false, pdfHinweis: true });
    expect(screen.getByTestId('quote-keine-menge-0'))
      .toHaveTextContent('Keine Menge – Freigabe, Versand und AB gesperrt – Menge über „Bearbeiten“ eintragen');
    expect(screen.queryByTestId('quote-item-menge-ohne-0')).toBeNull();
  });

  it('Eingabe und Speichern: die Zeile ohne Menge wird mit allen Werten die Zeile der Basismenge', () => {
    const onUpdateItem = vi.fn();
    zeigen({ resolveProperty: (w) => w, item: MIT_ZEILEN, editItem: MIT_ZEILEN, editing: true,
      editForm: { items: [MIT_ZEILEN] }, pdfHinweis: true, onUpdateItem });
    fireEvent.change(screen.getByTestId('quote-item-menge-ohne-0'), { target: { value: '10000' } });
    expect(onUpdateItem).toHaveBeenLastCalledWith(0, 'quantity', 10000);

    const mitMenge = { ...MIT_ZEILEN, quantity: 10000 };
    expect(ohneMenge(mitMenge)).toBe(false);
    const { items, geaendert } = positionenAbgleichen([mitMenge]);
    expect(geaendert).toBe(true);
    const [ldpe, hdpe] = items[0].variants;
    expect(ldpe).toMatchObject({ id: 'v0', quantity: 10000, is_base: true, purchase_price_per_1000: 60,
      selected_vk_per_1000: 90, supplier_id: 's1', delivery_time_min: 3, is_offered: true,
      price_calculation: { eingaben: { menge: 5000 } } });
    expect(hdpe).toMatchObject({ id: 'v1', quantity: 10000, purchase_price_per_1000: 61 });
    // Summe = Menge × VK der Basiszeile, die VK-Sperre greift normal
    expect(calcItemTotalFromVariants(items[0], 'draft')).toBe(900);
    expect(ohneVerkaufspreis(items[0])).toBe(false);
    const ohneVk = positionenAbgleichen([{ ...mitMenge,
      variants: mitMenge.variants.map((v) => ({ ...v, selected_vk_per_1000: null })) }]).items[0];
    expect(ohneVerkaufspreis(ohneVk)).toBe(true);
  });
});
