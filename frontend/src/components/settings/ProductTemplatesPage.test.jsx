import React, { useState } from 'react';
import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { FieldEditor } from './ProductTemplatesPage';

/**
 * Der Feld-Editor pflegt seit 2026-12-04 den Feldnamen in Englisch und
 * Türkisch und am Zahlenfeld eine Einheit. Beides steht danach in Mail und
 * PDF („Carton: 500 pcs“).
 */
const Editor = ({ start, onDraft }) => {
  const [draft, setDraftRoh] = useState(start);
  const setDraft = (fn) => setDraftRoh((d) => {
    const neu = typeof fn === 'function' ? fn(d) : fn;
    onDraft?.(neu);
    return neu;
  });
  return (
    <FieldEditor
      draft={draft}
      setDraft={setDraft}
      needsOptions={false}
      addOption={() => {}}
      updateOption={() => {}}
      updateOptionTranslation={() => {}}
      removeOption={() => {}}
    />
  );
};

const feld = (mehr = {}) => ({
  label: 'Karton', key: 'karton', type: 'number', required: false,
  allow_alternatives: false, allow_multiple: false, options: [], default_value: null,
  condition: null, translations: {}, unit: '', unit_translations: {}, ...mehr,
});

describe('FieldEditor – Feldname in anderen Sprachen', () => {
  it('zeigt gepflegte Übersetzungen und schreibt neue in den Entwurf', () => {
    let letzter = null;
    render(<Editor start={feld({ translations: { en: 'Carton' } })} onDraft={(d) => { letzter = d; }} />);
    expect(screen.getByTestId('field-label-en').value).toBe('Carton');
    expect(screen.getByTestId('field-label-tr').value).toBe('');

    fireEvent.change(screen.getByTestId('field-label-tr'), { target: { value: 'Koli' } });
    expect(letzter.translations).toEqual({ en: 'Carton', tr: 'Koli' });
  });

  it('gibt es bei jedem Feldtyp', () => {
    render(<Editor start={feld({ type: 'toggle' })} />);
    expect(screen.getByTestId('field-label-en')).toBeTruthy();
    expect(screen.getByTestId('field-label-tr')).toBeTruthy();
  });
});

describe('FieldEditor – Einheit', () => {
  it('gibt es nur am Zahlenfeld', () => {
    const { unmount } = render(<Editor start={feld()} />);
    expect(screen.getByTestId('field-unit-block')).toBeTruthy();
    unmount();
    render(<Editor start={feld({ type: 'text' })} />);
    expect(screen.queryByTestId('field-unit-block')).toBeNull();
  });

  it('die Übersetzung der Einheit ist erst mit Einheit ausfüllbar', () => {
    let letzter = null;
    render(<Editor start={feld()} onDraft={(d) => { letzter = d; }} />);
    expect(screen.getByTestId('field-unit-en').disabled).toBe(true);

    fireEvent.change(screen.getByTestId('field-unit-de'), { target: { value: 'Stück' } });
    expect(letzter.unit).toBe('Stück');
    expect(screen.getByTestId('field-unit-en').disabled).toBe(false);

    fireEvent.change(screen.getByTestId('field-unit-en'), { target: { value: 'pcs' } });
    expect(letzter.unit_translations).toEqual({ en: 'pcs' });
  });
});
