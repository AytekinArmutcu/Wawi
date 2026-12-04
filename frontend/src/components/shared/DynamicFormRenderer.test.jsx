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

/**
 * Seit 2026-12-01: Radix legt zu Checkbox, Switch und Select in einem Formular
 * ein unsichtbares Hilfsfeld mit `position: absolute` an. Ohne positionierten
 * Vorfahren hing es an der Seite (bzw. am Overlay eines Dialogs), verlängerte
 * sie, und es entstanden zwei Scrollbalken. Das Layout selbst misst happy-dom
 * nicht; festgehalten wird, dass der Renderer der Bezugsblock ist.
 */
describe('DynamicFormRenderer – Bezugsblock der Radix-Hilfsfelder', () => {
  const vorlage = {
    fields: [
      { key: 'eilig', label: 'Eilig', type: 'toggle', order: 1 },
      {
        key: 'klappe', label: 'Klappe', type: 'multiselect', order: 2,
        options: [{ value: 'abgeschraegt', label: 'Abgeschrägte Klappe' }],
      },
    ],
  };

  it('der Wurzel-Container ist positioniert', () => {
    render(<form><DynamicFormRenderer template={vorlage} values={{}} onChange={() => {}} /></form>);
    expect(screen.getByTestId('dynamic-form-renderer')).toHaveClass('relative');
  });

  it('die Hilfsfelder liegen innerhalb des Renderers', () => {
    const { container } = render(
      <form><DynamicFormRenderer template={vorlage} values={{}} onChange={() => {}} /></form>,
    );
    const wurzel = screen.getByTestId('dynamic-form-renderer');
    const hilfsfelder = [...container.querySelectorAll('input[aria-hidden="true"], select[aria-hidden="true"]')];
    // Switch und Checkbox legen in einem <form> je ein Hilfsfeld an.
    expect(hilfsfelder.length).toBeGreaterThan(0);
    hilfsfelder.forEach((feld) => expect(wurzel.contains(feld)).toBe(true));
  });
});

describe('DynamicFormRenderer – Einheit am Zahlenfeld', () => {
  const mitEinheit = {
    fields: [
      { id: 'f1', key: 'karton', label: 'Karton', type: 'number', order: 1, unit: 'Stück' },
      { id: 'f2', key: 'hinweis', label: 'Hinweis', type: 'text', order: 2, unit: 'Stück' },
      { id: 'f3', key: 'lagen', label: 'Lagen', type: 'number', order: 3 },
    ],
  };

  it('zeigt die Einheit hinter dem Feldnamen, nur am Zahlenfeld mit Einheit', () => {
    render(<DynamicFormRenderer template={mitEinheit} values={{}} onChange={() => {}} />);
    expect(screen.getByTestId('dyn-field-karton-unit').textContent).toBe('(Stück)');
    expect(screen.queryByTestId('dyn-field-hinweis-unit')).toBeNull();
    expect(screen.queryByTestId('dyn-field-lagen-unit')).toBeNull();
  });
});
