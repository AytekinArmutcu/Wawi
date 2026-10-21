import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import CustomerSettingsSection from './CustomerSettingsSection';

// Vorkasse als Zahlungsziel (2026-10-21, `PaymentTerms.PREPAYMENT`): fällig
// mit dem Rechnungsdatum, kein Skonto, auf der AB „Vorkasse“ (CLAUDE.md 5.5h).

const KUNDE = { id: 'k1', payment_terms: 'prepayment', payment_method: 'bank_transfer' };

const zahlungsziel = () => screen.getAllByRole('combobox')[0];

describe('CustomerSettingsSection – Zahlungsziel Vorkasse', () => {
  it('bietet Vorkasse zur Auswahl an und übernimmt sie', () => {
    const setEditForm = vi.fn();
    render(<CustomerSettingsSection editing editForm={{ payment_terms: 'net_30' }}
      setEditForm={setEditForm} customer={KUNDE} />);
    const option = screen.getByRole('option', { name: 'Vorkasse' });
    expect(option).toHaveValue('prepayment');
    fireEvent.change(zahlungsziel(), { target: { value: 'prepayment' } });
    expect(setEditForm).toHaveBeenCalledWith({ payment_terms: 'prepayment' });
  });

  it('zeigt Vorkasse im Kundenstamm an', () => {
    render(<CustomerSettingsSection editing={false} editForm={{}} setEditForm={vi.fn()} customer={KUNDE} />);
    expect(screen.getByText('Vorkasse')).toBeInTheDocument();
  });
});
