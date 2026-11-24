import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { InquiryPoImportModal } from './InquiryPoImportModal';

// Seit 2026-11-24 bekommt der Dialog die Artikelnummern fertig aufgelöst
// (`artikelnummern`, je variant_id) statt sie in der Liste aller Produkte zu
// suchen (CLAUDE.md §5.10).
describe('InquiryPoImportModal – Artikelnummer', () => {
  it('zeigt die aufgelöste Nummer neben dem Artikel', () => {
    render(
      <InquiryPoImportModal show positions={[]} selectedItems={[]}
        purchaseOrder={{ order_number: 'BEST-1', items: [
          { id: 'i1', position_number: 1, article_name: 'Beutel', variant_id: 'v1', variant_number: 'klein' },
          { id: 'i2', position_number: 2, article_name: 'Folie', variant_id: 'v2', variant_number: 'groß' },
        ] }}
        artikelnummern={{ v1: '1234567' }}
        onToggleItem={vi.fn()} onSelectAll={vi.fn()} onSelectNone={vi.fn()}
        importMode="replace" onImportModeChange={vi.fn()} onClose={vi.fn()} onImport={vi.fn()} />,
    );
    expect(screen.getByText('(klein – 1234567)')).toBeInTheDocument();
    expect(screen.getByText('(groß)')).toBeInTheDocument();
  });
});
