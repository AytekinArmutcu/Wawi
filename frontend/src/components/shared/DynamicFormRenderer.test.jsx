import React, { useState } from 'react';
import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import DynamicFormRenderer from './DynamicFormRenderer';

/**
 * Dasselbe Template steht in jeder Position einer Anfrage. Bis 2026-11-26
 * trug die Mehrfachauswahl in jeder Position dieselbe ID: ein Klick auf den
 * Text einer Option schaltete die der **ersten** Position und sprang dorthin.
 */
const template = {
  fields: [{
    key: 'klappe', label: 'Klappe', type: 'multiselect', order: 1,
    options: [{ value: 'abgeschraegt', label: 'Abgeschrägte Klappe' }],
  }],
};

const ZweiPositionen = () => {
  const [a, setA] = useState({});
  const [b, setB] = useState({ klappe: ['abgeschraegt'] });
  return (
    <>
      <div data-testid="pos-1"><DynamicFormRenderer template={template} values={a} onChange={setA} /></div>
      <div data-testid="pos-2"><DynamicFormRenderer template={template} values={b} onChange={setB} /></div>
    </>
  );
};

describe('DynamicFormRenderer – Mehrfachauswahl in mehreren Positionen', () => {
  it('vergibt je Formular eigene IDs', () => {
    render(<ZweiPositionen />);
    const ids = screen.getAllByRole('checkbox').map((c) => c.id);
    expect(new Set(ids).size).toBe(2);
  });

  it('ein Klick auf den Text schaltet die Option der eigenen Position', () => {
    render(<ZweiPositionen />);
    const zweite = within(screen.getByTestId('pos-2'));
    fireEvent.click(zweite.getByText('Abgeschrägte Klappe'));
    expect(zweite.getByRole('checkbox').getAttribute('aria-checked')).toBe('false');
    expect(within(screen.getByTestId('pos-1')).getByRole('checkbox').getAttribute('aria-checked')).toBe('false');
  });
});
