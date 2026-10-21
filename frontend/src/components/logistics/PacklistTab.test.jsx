import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Boxen auf der Pickliste (CLAUDE.md §5.5): `GET /packing-items` liefert je
// Position `boxes` und `box_count`, abgeleitet aus den Lieferungen im
// Produktionsplan – nur die ursprüngliche Position trägt sie.

const POSITIONEN = [
  {
    id: 'orig', status: 'offen', customer_number: 'K-2026-00001', customer_name: 'Kunde GmbH',
    article_name: 'Flachbeutel', order_number: 'BEST-2026-00001', quantity_production: 10000,
    quantity_packed: 10000, boxes: [{ count: 10, per_box: 1000 }, { count: 1, per_box: 300 }],
    box_count: 11,
  },
  {
    id: 'kopie', status: 'offen', customer_number: 'K-2026-00001', customer_name: 'Kunde GmbH',
    article_name: 'Flachbeutel', order_number: 'BEST-2026-00001', quantity_production: 300,
    quantity_packed: 300, boxes: [], box_count: 0,
  },
];

vi.mock('../../utils/apiClient', () => ({
  default: { get: vi.fn(() => Promise.resolve({ data: POSITIONEN })) },
}));
vi.mock('../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import PacklistTab from './PacklistTab';

describe('PacklistTab – Boxen', () => {
  it('zeigt die Box-Zeilen und die Anzahl je Position', async () => {
    render(<PacklistTab toast={vi.fn()} />);
    const zeile = await screen.findByTestId('packlist-boxes-orig');
    expect(zeile).toHaveTextContent('10 × 1.000, 1 × 300');
    expect(zeile).toHaveTextContent('11 Boxen');
  });

  it('zeigt nichts bei einer Position ohne Boxen', async () => {
    render(<PacklistTab toast={vi.fn()} />);
    expect(await screen.findByTestId('packlist-item-kopie')).toBeInTheDocument();
    expect(screen.queryByTestId('packlist-boxes-kopie')).toBeNull();
  });
});
