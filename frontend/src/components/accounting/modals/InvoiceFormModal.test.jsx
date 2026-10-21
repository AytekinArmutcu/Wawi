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
