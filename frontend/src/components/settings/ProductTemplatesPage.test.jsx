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
  condition: null, translations: {}, unit: '', unit_translations: {},
  show_label_in_mail: true, ...mehr,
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

describe('FieldEditor – Bezeichnung zeigen (Mail und PDFs)', () => {
  it('ist an und lässt sich abschalten, auch am Zahlenfeld', () => {
    let letzter = null;
    render(<Editor start={feld()} onDraft={(d) => { letzter = d; }} />);
    const schalter = screen.getByTestId('field-mail-label-toggle');
    expect(schalter.getAttribute('aria-checked')).toBe('true');
    expect(screen.getByTestId('field-mail-label-block').textContent).toContain('„Karton: Wert“');
    // Seit 2026-12-09 gilt der Schalter auch für die PDFs.
    expect(screen.getByTestId('field-mail-label-block').textContent).toContain('In Mails und auf den PDFs');
    expect(screen.getByTestId('field-mail-label-block').textContent).not.toContain('immer');

    fireEvent.click(schalter);
    expect(letzter.show_label_in_mail).toBe(false);
    expect(screen.getByTestId('field-mail-label-toggle').getAttribute('aria-checked')).toBe('false');
    expect(screen.getByTestId('field-mail-label-block').textContent).toContain('nur der Wert');
  });

  it('zeigt einen gespeicherten abgeschalteten Stand', () => {
    render(<Editor start={feld({ type: 'date', show_label_in_mail: false })} />);
    expect(screen.getByTestId('field-mail-label-toggle').getAttribute('aria-checked')).toBe('false');
  });

  it('gibt es am Ja/Nein-Feld nicht', () => {
    render(<Editor start={feld({ type: 'toggle', show_label_in_mail: false })} />);
    expect(screen.queryByTestId('field-mail-label-block')).toBeNull();
  });
});
