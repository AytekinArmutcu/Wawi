import { describe, expect, it } from 'vitest';
import { paymentTermsOptions } from './InvoiceFormModal';

// Das Rechnungsformular bietet die Zahlungsziele des Servers an
// (`PaymentTerms`); Vorkasse seit 2026-10-21. Fälligkeit und Skonto rechnet
// der Server (Vorkasse: fällig mit dem Rechnungsdatum, kein Skonto).

describe('InvoiceFormModal – Zahlungsziele', () => {
  it('enthält Vorkasse', () => {
    expect(paymentTermsOptions).toContainEqual({ value: 'prepayment', label: 'Vorkasse' });
  });

  it('führt jeden Schlüssel des Servers genau einmal', () => {
    const werte = paymentTermsOptions.map(o => o.value);
    expect([...werte].sort()).toEqual(['immediate', 'net_14', 'net_30', 'net_60', 'net_7', 'prepayment']);
  });
});

// Kundenauswahl im Rechnungsformular (seit 2026-11-24): die schlanke Liste
// trägt keine USt-ID – sie kommt aus dem vollen Satz des gewählten Kunden.
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { vi } from 'vitest';
import InvoiceFormModal from './InvoiceFormModal';

function Rahmen({ apiClient, toast }) {
  const [formData, setFormData] = useState({
    customer_id: '', customer_vat_id: '', payment_terms: 'net_30', items: [],
    delivery_note_number: '', internal_reference: '', ordered_by: '', ordered_date: '',
    foil_weight: '', delivery_terms: '', payment_method_text: '',
  });
  return (
    <InvoiceFormModal formData={formData} setFormData={setFormData} editingInvoice={null}
      onSubmit={(e) => e.preventDefault()} onClose={() => {}} apiClient={apiClient} toast={toast}
      customers={[{ id: 'k-1', name: 'Alpha GmbH', is_active: true }, { id: 'k-2', name: 'Gesperrt', is_active: false }]} />
  );
}

describe('InvoiceFormModal – Kunde', () => {
  it('lädt beim Wählen den vollen Kunden und übernimmt die USt-ID', async () => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: { id: 'k-1', vat_id: 'DE123456789' } })) };
    render(<Rahmen apiClient={apiClient} toast={vi.fn()} />);
    expect(screen.queryByText('Gesperrt')).toBeNull();
    fireEvent.change(screen.getByDisplayValue('Auswählen...'), { target: { value: 'k-1' } });
    expect(await screen.findByDisplayValue('DE123456789')).toBeInTheDocument();
    expect(apiClient.get).toHaveBeenCalledWith('/customers/k-1');
  });

  it('meldet einen Ladefehler und behält die Wahl', async () => {
    const apiClient = { get: vi.fn(() => Promise.reject({ response: { status: 500 } })) };
    const toast = vi.fn();
    render(<Rahmen apiClient={apiClient} toast={toast} />);
    fireEvent.change(screen.getByDisplayValue('Auswählen...'), { target: { value: 'k-1' } });
    await waitFor(() => expect(toast).toHaveBeenCalled());
    expect(screen.getByDisplayValue('Alpha GmbH')).toBeInTheDocument();
  });
});
