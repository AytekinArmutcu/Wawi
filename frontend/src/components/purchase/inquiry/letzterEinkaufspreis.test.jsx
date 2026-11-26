import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Der an der Einkaufsanfrage geänderte „Letzte Einkaufspreis/1000“ (seit
// 2026-11-26, CLAUDE.md §5.5g): er steht in der eigenen Kopie der RPT-Angabe
// (`rpt_infos[i].price_per_1000` der Einkaufsposition), nicht mehr in der
// parallelen Liste `rpt_purchase_prices`, die niemand las und die nach dem
// Neuladen fehlte.

vi.mock('../../shared/ProductSpecDisplay', () => ({ default: () => null }));
vi.mock('../../shared/AlternativesDisplay', () => ({ default: () => null }));
vi.mock('../../shared/VerbundMaterialien', () => ({ default: () => null }));
vi.mock('../../shared/TemplateValuesDisplay', () => ({ default: () => null }));
vi.mock('../../shared/DynamicFormRenderer', () => ({ default: () => null }));
vi.mock('../../shared/ClicheCostsDisplay', () => ({ default: () => null }));
vi.mock('../../shared/AttachmentUploader', () => ({ default: () => null }));

import PurchaseInquiryItemCard from './PurchaseInquiryItemCard';
import { bearbeitungsPositionen } from './bearbeitungsPositionen';

const RPT = { order_number: 'BEST-2025-00042', date: '2025-03-04T00:00:00', quantity: 20000,
  price_per_1000: 99.99, supplier_id: 's1' };
const POSITION = { id: 'p1', position_number: 1, article_id: 'a', article_name: 'Beutel', quantity: 10000,
  purchase_price_per_1000: 80, supplier_id: 's1', rpt_infos: [RPT], staffed_prices: [] };

const zeigen = (props) => render(
  <PurchaseInquiryItemCard item={POSITION} index={0} editing={false}
    editForm={{ salesItems: [POSITION] }} purchaseInquiry={{ items: [POSITION] }}
    suppliers={[]} resolveProperty={(v) => v} calculateMargin={() => 0}
    updateItem={vi.fn()} updateItemMultiple={vi.fn()} setAttachments={vi.fn()}
    toast={vi.fn()} openPriceCalcModal={vi.fn()} apiClient={{ get: vi.fn(() => Promise.resolve({ data: {} })) }}
    colorCountOptions={[]} productSettings={{}} {...props} />,
);

describe('Einkaufsanfrage – Letzter Einkaufspreis', () => {
  it('zeigt den gespeicherten Preis der eigenen Angabe nach dem Laden', () => {
    zeigen();
    expect(screen.getByText('Letzter Einkaufspreis/1000')).toBeInTheDocument();
    expect(screen.getByText('99.99 €')).toBeInTheDocument();
  });

  it('Bearbeiten schreibt den Preis in die RPT-Angabe der Position', () => {
    const updateItem = vi.fn();
    zeigen({ editing: true, updateItem });
    const feld = screen.getByTestId('rpt-purchase-price-0-0');
    expect(feld).toHaveValue(99.99);
    fireEvent.change(feld, { target: { value: '88.5' } });
    expect(updateItem).toHaveBeenCalledWith(0, 'rpt_infos', [{ ...RPT, price_per_1000: 88.5 }]);
  });

  it('Leeren heißt: die Angabe hat keinen Preis', () => {
    const updateItem = vi.fn();
    zeigen({ editing: true, updateItem });
    fireEvent.change(screen.getByTestId('rpt-purchase-price-0-0'), { target: { value: '' } });
    expect(updateItem).toHaveBeenCalledWith(0, 'rpt_infos', [{ ...RPT, price_per_1000: null }]);
  });

  it('ohne Preis steht ein Strich, kein „0.00“', () => {
    const ohne = { ...POSITION, rpt_infos: [{ ...RPT, price_per_1000: null }] };
    zeigen({ item: ohne, purchaseInquiry: { items: [ohne] } });
    expect(screen.queryByText('0.00 €')).toBeNull();
    expect(screen.queryByText('99.99 €')).toBeNull();
  });
});

describe('bearbeitungsPositionen – woher die RPT-Angaben kommen', () => {
  const si = { position_number: 1, rpt_infos: [{ ...RPT, price_per_1000: 111.11 }] };

  it('die eigene Kopie der Einkaufsanfrage hat Vorrang', () => {
    const [p] = bearbeitungsPositionen({ items: [POSITION] }, { items: [si] });
    expect(p.rpt_infos[0].price_per_1000).toBe(99.99);
    expect(p).not.toHaveProperty('rpt_purchase_prices');
  });

  it('ohne eigene Angaben die der Verkaufsanfrage (Altbestand)', () => {
    const [p] = bearbeitungsPositionen({ items: [{ ...POSITION, rpt_infos: [] }] }, { items: [si] });
    expect(p.rpt_infos[0].price_per_1000).toBe(111.11);
  });
});
