import { fireEvent, render, screen } from '@testing-library/react';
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
  // Laufzettel (CLAUDE.md 5.13): `has_running_sheet` kommt vom Server.
  {
    id: 'mit-lz', status: 'offen', customer_name: 'Kunde GmbH', article_name: 'Beutel',
    quote_id: 'q1', quantity_production: 100, quantity_packed: 0, has_running_sheet: true,
  },
  {
    id: 'ohne-lz', status: 'offen', customer_name: 'Kunde GmbH', article_name: 'Beutel',
    quote_id: 'q2', quantity_production: 100, quantity_packed: 0, has_running_sheet: false,
  },
  {
    id: 'alt', status: 'offen', customer_name: 'Kunde GmbH', article_name: 'Beutel',
    running_sheet_id: 'rs1', quantity_production: 100, quantity_packed: 0,
  },
  {
    id: 'kein-vorgang', status: 'offen', customer_name: 'Kunde GmbH', article_name: 'Beutel',
    quantity_production: 100, quantity_packed: 0, has_running_sheet: false,
  },
];

vi.mock('../../utils/apiClient', () => ({
  default: { get: vi.fn(() => Promise.resolve({ data: POSITIONEN })) },
}));
const openPdfInNewTab = vi.fn(() => Promise.resolve(true));
vi.mock('../../utils/downloadFile', () => ({ openPdfInNewTab: (...a) => openPdfInNewTab(...a) }));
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

describe('PacklistTab – Laufzettel', () => {
  const aufklappen = async (id) => {
    const zeile = await screen.findByTestId(`packlist-item-${id}`);
    fireEvent.click(zeile.firstChild);
  };

  it('aktiver Knopf öffnet den Laufzettel über den Logistik-Router', async () => {
    openPdfInNewTab.mockClear();
    render(<PacklistTab toast={vi.fn()} />);
    await aufklappen('mit-lz');
    const knopf = await screen.findByTestId('laufzettel-btn-mit-lz');
    expect(knopf).not.toBeDisabled();
    fireEvent.click(knopf);
    expect(openPdfInNewTab).toHaveBeenCalledWith('/packing-items/mit-lz/running-sheet/pdf');
  });

  it('ohne Laufzettel steht der Knopf ausgegraut da', async () => {
    openPdfInNewTab.mockClear();
    render(<PacklistTab toast={vi.fn()} />);
    await aufklappen('ohne-lz');
    const knopf = await screen.findByTestId('laufzettel-fehlt-ohne-lz');
    expect(knopf).toBeDisabled();
    expect(knopf).toHaveTextContent('Kein Laufzettel');
    expect(knopf).toHaveAttribute('title', 'Zu diesem Vorgang wurde noch kein Laufzettel angelegt');
    expect(screen.queryByTestId('laufzettel-btn-ohne-lz')).toBeNull();
    fireEvent.click(knopf);
    expect(openPdfInNewTab).not.toHaveBeenCalled();
  });

  it('ohne Kennzeichen (ältere Antwort) gilt der Knopf als aktiv', async () => {
    openPdfInNewTab.mockClear();
    render(<PacklistTab toast={vi.fn()} />);
    await aufklappen('alt');
    fireEvent.click(await screen.findByTestId('laufzettel-btn-alt'));
    expect(openPdfInNewTab).toHaveBeenCalledWith('/packing-items/alt/running-sheet/pdf');
  });

  it('ohne Vorgang gibt es keinen Knopf', async () => {
    render(<PacklistTab toast={vi.fn()} />);
    await aufklappen('kein-vorgang');
    expect(await screen.findByTestId('send-to-warehouse-kein-vorgang')).toBeInTheDocument();
    expect(screen.queryByTestId('laufzettel-btn-kein-vorgang')).toBeNull();
    expect(screen.queryByTestId('laufzettel-fehlt-kein-vorgang')).toBeNull();
  });
});
