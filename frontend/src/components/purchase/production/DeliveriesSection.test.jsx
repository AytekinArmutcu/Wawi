import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// Boxen je Lieferung (CLAUDE.md §5.5): der Dialog erfasst „Anzahl × Stück je
// Box“; sind Zeilen da, ist das Mengenfeld schreibgeschützt und zeigt die
// Summe. Der Server rechnet dieselbe Summe und lehnt eine abweichende ab.

const toast = vi.fn();
vi.mock('../../../hooks/use-toast', () => ({ useToast: () => ({ toast }) }));
vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import DeliveriesSection from './DeliveriesSection';

const LIEFERUNG = {
  id: 'l1', quantity: 10300, delivered_date: '2026-10-19', notes: 'Container B',
  boxes: [{ count: 10, per_box: 1000 }, { count: 1, per_box: 300 }],
};

const apiClient = {
  post: vi.fn(() => Promise.resolve({ data: { deliveries: [] } })),
  put: vi.fn(() => Promise.resolve({ data: { deliveries: [] } })),
  delete: vi.fn(),
};

const zeigen = (deliveries = []) => render(
  <DeliveriesSection entryId="b1" itemIndex={0} initialDeliveries={deliveries}
    targetQuantity={20000} apiClient={apiClient} defaultWeek={43} defaultYear={2026} />,
);

const tippen = (testId, wert) => fireEvent.change(screen.getByTestId(testId), { target: { value: wert } });

describe('DeliveriesSection – Boxen', () => {
  beforeEach(() => { vi.clearAllMocks(); });

  it('zeigt die Box-Zeilen einer bestehenden Lieferung', () => {
    zeigen([LIEFERUNG]);
    expect(screen.getByTestId('delivery-boxes-0-0')).toHaveTextContent('10 × 1.000, 1 × 300');
  });

  it('rechnet die Menge aus den Box-Zeilen und sperrt das Mengenfeld', async () => {
    zeigen();
    fireEvent.click(screen.getByTestId('add-delivery-btn-0'));
    const menge = screen.getByTestId('delivery-new-qty-0');
    expect(menge).not.toHaveAttribute('readonly');
    tippen('delivery-new-qty-0', '500');

    fireEvent.click(screen.getByTestId('delivery-new-add-box-0'));
    fireEvent.click(screen.getByTestId('delivery-new-add-box-0'));
    tippen('delivery-new-box-count-0-0', '10');
    tippen('delivery-new-box-per-0-0', '1000');
    tippen('delivery-new-box-count-0-1', '1');
    tippen('delivery-new-box-per-0-1', '300');

    expect(screen.getByTestId('delivery-new-qty-0')).toHaveAttribute('readonly');
    expect(screen.getByTestId('delivery-new-qty-0')).toHaveValue(10300);
    expect(screen.getByTestId('delivery-new-box-sum-0'))
      .toHaveTextContent('10 × 1.000 + 1 × 300 = 10.300');

    fireEvent.click(screen.getByTestId('delivery-new-save-0'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalledTimes(1));
    const [pfad, rumpf] = apiClient.post.mock.calls[0];
    expect(pfad).toBe('/production-plan/b1/items/0/deliveries');
    expect(rumpf).toMatchObject({
      quantity: 10300,
      boxes: [{ count: 10, per_box: 1000 }, { count: 1, per_box: 300 }],
    });
  });

  it('gibt die Menge wieder frei, wenn die letzte Box-Zeile entfernt ist', async () => {
    zeigen();
    fireEvent.click(screen.getByTestId('add-delivery-btn-0'));
    tippen('delivery-new-qty-0', '500');
    fireEvent.click(screen.getByTestId('delivery-new-add-box-0'));
    expect(screen.getByTestId('delivery-new-qty-0')).toHaveAttribute('readonly');
    fireEvent.click(screen.getByTestId('delivery-new-box-remove-0-0'));
    expect(screen.getByTestId('delivery-new-qty-0')).not.toHaveAttribute('readonly');
    expect(screen.getByTestId('delivery-new-qty-0')).toHaveValue(500);

    fireEvent.click(screen.getByTestId('delivery-new-save-0'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalledTimes(1));
    expect(apiClient.post.mock.calls[0][1]).toMatchObject({ quantity: 500, boxes: [] });
  });

  it('lehnt eine unvollständige Box-Zeile ab, ohne zu speichern', () => {
    zeigen();
    fireEvent.click(screen.getByTestId('add-delivery-btn-0'));
    fireEvent.click(screen.getByTestId('delivery-new-add-box-0'));
    tippen('delivery-new-box-count-0-0', '10');
    fireEvent.click(screen.getByTestId('delivery-new-save-0'));
    expect(apiClient.post).not.toHaveBeenCalled();
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Ungültige Box-Zeile' }));
  });

  it('übernimmt die Box-Zeilen beim Bearbeiten und schickt die geänderten mit', async () => {
    zeigen([LIEFERUNG]);
    fireEvent.click(screen.getByTestId('edit-delivery-0-0'));
    expect(screen.getByTestId('delivery-edit-box-count-0-0')).toHaveValue(10);
    expect(screen.getByTestId('delivery-edit-box-per-0-1')).toHaveValue(300);
    expect(screen.getByTestId('delivery-edit-qty-0')).toHaveValue(10300);

    fireEvent.click(screen.getByTestId('delivery-edit-box-remove-0-1'));
    tippen('delivery-edit-box-count-0-0', '12');
    expect(screen.getByTestId('delivery-edit-qty-0')).toHaveValue(12000);

    fireEvent.click(screen.getByTestId('delivery-edit-save-0'));
    await waitFor(() => expect(apiClient.put).toHaveBeenCalledTimes(1));
    const [pfad, rumpf] = apiClient.put.mock.calls[0];
    expect(pfad).toBe('/production-plan/b1/items/0/deliveries/l1');
    expect(rumpf).toEqual({ quantity: 12000, notes: 'Container B', boxes: [{ count: 12, per_box: 1000 }] });
  });
});
