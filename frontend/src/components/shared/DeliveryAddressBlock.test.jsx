import { render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import DeliveryAddressBlock from './DeliveryAddressBlock';

// Zahlungsziel auf der Detailseite von Angebot und AB: Vorkasse ist
// wählbar (seit 2026-10-21, `PaymentTerms.PREPAYMENT`) und wird mit Namen
// angezeigt, nicht als Schlüssel.

const apiClient = { get: vi.fn(() => Promise.resolve({ data: { delivery_addresses: [] } })) };

const zeigen = (props) => render(
  <DeliveryAddressBlock customerId="k1" customerName="Kunde" selectedAddress={null}
    onAddressChange={vi.fn()} deliveryTerms="" onDeliveryTermsChange={vi.fn()}
    onPaymentTermsChange={vi.fn()} apiClient={apiClient} toast={vi.fn()} {...props} />,
);

describe('DeliveryAddressBlock – Zahlungsziel Vorkasse', () => {
  it('bietet Vorkasse im Bearbeiten an', async () => {
    zeigen({ editing: true, paymentTerms: 'net_30' });
    await waitFor(() => expect(apiClient.get).toHaveBeenCalled());
    const auswahl = await screen.findByTestId('payment-terms-select');
    expect([...auswahl.options].map(o => o.value)).toContain('prepayment');
    expect(screen.getByRole('option', { name: 'Vorkasse' })).toHaveValue('prepayment');
  });

  it('zeigt „Vorkasse“ statt des Schlüssels', async () => {
    zeigen({ editing: false, paymentTerms: 'prepayment' });
    expect(await screen.findByText('Vorkasse')).toBeInTheDocument();
    expect(screen.queryByText('prepayment')).not.toBeInTheDocument();
  });
});
