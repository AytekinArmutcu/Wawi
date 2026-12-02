import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { OrdnerDialog, rumpfAus, formularAus } from './OrdnerDialog';
import { ORDNERARTEN } from './ordnerArten';

// Ordner-Dialog (2026-12-02): Regel „Automatisch einsortieren", „In Alle
// ausblenden", Buchhaltungsstufen nur mit Recht.

const hook = (ueber = {}) => ({
  dialog: { ordner: null },
  dialogSchliessen: vi.fn(),
  speichern: vi.fn(() => Promise.resolve(true)),
  loeschen: vi.fn(() => Promise.resolve(true)),
  art: ORDNERARTEN['quote-folders'],
  mitBuchhaltung: true,
  ...ueber,
});

const werteFeld = () => screen.queryByTestId('ordner-regel-werte');

describe('OrdnerDialog – Regel', () => {
  it('Neuer Ordner: Kein → Belegstatus → Vorgangsstand schaltet das Häkchenraster um', () => {
    render(<OrdnerDialog ordner={hook()} />);
    expect(screen.getByText('Neuer Ordner')).toBeInTheDocument();
    expect(werteFeld()).toBeNull();
    expect(screen.queryByTestId('folder-delete-undefined')).toBeNull();

    fireEvent.click(screen.getByTestId('ordner-regel-art-status'));
    expect(screen.getByTestId('ordner-regel-art-status')).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByLabelText('Versendet')).toBeInTheDocument();
    expect(screen.getByText('Angebote ohne eigenen Ordner mit diesem Status erscheinen hier.')).toBeInTheDocument();

    fireEvent.click(screen.getByTestId('ordner-regel-art-vorgang'));
    expect(screen.getByLabelText('In Bestellung')).toBeInTheDocument();
    expect(screen.queryByLabelText('Versendet')).toBeNull();
    expect(screen.getByText(/deren Vorgang so weit ist, erscheinen hier\./)).toBeInTheDocument();

    fireEvent.click(screen.getByTestId('ordner-regel-art-kein'));
    expect(werteFeld()).toBeNull();
  });

  it('sendet Name, Farbe, Sichtbarkeit, Regel und Ausblenden', async () => {
    const o = hook();
    render(<OrdnerDialog ordner={o} />);
    fireEvent.change(screen.getByTestId('folder-name-input'), { target: { value: '  Erledigt  ' } });
    fireEvent.click(screen.getByTestId('folder-is-public-input'));
    fireEvent.click(screen.getByTestId('ordner-regel-art-status'));
    fireEvent.click(screen.getByTestId('ordner-regel-wert-rejected'));
    fireEvent.click(screen.getByTestId('ordner-regel-wert-cancelled'));
    fireEvent.click(screen.getByTestId('ordner-regel-wert-rejected'));
    fireEvent.click(screen.getByTestId('ordner-regel-wert-merged'));
    fireEvent.click(screen.getByTestId('ordner-ausblenden-schalter'));
    fireEvent.click(screen.getByTestId('folder-create-btn'));
    expect(o.speichern).toHaveBeenCalledWith({
      name: 'Erledigt', color: '#3B82F6', is_public: true,
      regel_art: 'status', regel_werte: ['cancelled', 'merged'], ausblenden: true,
    });
  });

  it('ein Eintrag mit zwei Schlüsseln (Entwurf = draft + pending) setzt beide', () => {
    const o = hook({ art: ORDNERARTEN['order-folders'] });
    render(<OrdnerDialog ordner={o} />);
    fireEvent.change(screen.getByTestId('folder-name-input'), { target: { value: 'Neu' } });
    fireEvent.click(screen.getByTestId('ordner-regel-art-status'));
    fireEvent.click(screen.getByTestId('ordner-regel-wert-draft'));
    fireEvent.click(screen.getByTestId('folder-create-btn'));
    expect(o.speichern.mock.calls[0][0].regel_werte).toEqual(['draft', 'pending']);
  });

  it('„Kein" schickt die Regel als null mit; ohne Namen kein Speichern', () => {
    const bestehend = {
      id: 'o1', name: 'Alt', color: '#000000', created_by: 'u1',
      regel_art: 'status', regel_werte: ['sent'], ausblenden: true,
    };
    const o = hook({ dialog: { ordner: bestehend } });
    render(<OrdnerDialog ordner={o} />);
    expect(screen.getByText('Ordner bearbeiten')).toBeInTheDocument();
    expect(screen.getByTestId('ordner-regel-wert-sent')).toBeChecked();
    fireEvent.click(screen.getByTestId('ordner-regel-art-kein'));
    fireEvent.click(screen.getByTestId('folder-create-btn'));
    expect(o.speichern).toHaveBeenCalledWith({
      name: 'Alt', color: '#000000', is_public: false,
      regel_art: null, regel_werte: [], ausblenden: true,
    });

    fireEvent.change(screen.getByTestId('folder-name-input'), { target: { value: '  ' } });
    expect(screen.getByTestId('folder-create-btn')).toBeDisabled();
  });

  it('Löschen nur beim Bearbeiten, über den Hook (der fragt nach)', () => {
    const bestehend = { id: 'o1', name: 'Alt', created_by: 'u1' };
    const o = hook({ dialog: { ordner: bestehend } });
    render(<OrdnerDialog ordner={o} />);
    fireEvent.click(screen.getByTestId('folder-delete-o1'));
    expect(o.loeschen).toHaveBeenCalledWith(bestehend);
  });
});

describe('OrdnerDialog – Buchhaltungsstufen', () => {
  const bestehend = {
    id: 'o1', name: 'Bezahlt', created_by: 'u1', regel_art: 'vorgang', regel_werte: ['bezahlt'],
  };

  it('ohne Recht gesperrt mit Hinweis; gesetzte bleiben angehakt und gehen unverändert mit', () => {
    const o = hook({ dialog: { ordner: bestehend }, mitBuchhaltung: false });
    render(<OrdnerDialog ordner={o} />);
    ['berechnet', 'ueberfaellig', 'bezahlt'].forEach((stufe) => {
      expect(screen.getByTestId(`ordner-regel-wert-${stufe}`)).toBeDisabled();
    });
    expect(screen.getByTestId('ordner-regel-wert-bezahlt')).toBeChecked();
    expect(screen.getByTestId('ordner-regel-wert-geliefert')).not.toBeDisabled();
    expect(screen.getByTestId('ordner-buchhaltung-hinweis'))
      .toHaveTextContent('Diese Stufen setzen das Recht „Buchhaltung ansehen“ voraus.');

    fireEvent.click(screen.getByTestId('ordner-regel-wert-geliefert'));
    fireEvent.click(screen.getByTestId('folder-create-btn'));
    expect(o.speichern.mock.calls[0][0]).toMatchObject({
      regel_art: 'vorgang', regel_werte: ['bezahlt', 'geliefert'],
    });
  });

  it('mit Recht wählbar, ohne Hinweis', () => {
    render(<OrdnerDialog ordner={hook({ dialog: { ordner: bestehend } })} />);
    expect(screen.getByTestId('ordner-regel-wert-bezahlt')).not.toBeDisabled();
    expect(screen.queryByTestId('ordner-buchhaltung-hinweis')).toBeNull();
  });
});

describe('formularAus / rumpfAus', () => {
  it('Altbestand ohne Regelfelder: keine Regel, nicht ausgeblendet', () => {
    const form = formularAus({ id: 'o', name: 'Alt' });
    expect(form.regel_art).toBeNull();
    expect(rumpfAus(form)).toEqual({
      name: 'Alt', color: '#3B82F6', is_public: false, regel_art: null, regel_werte: [], ausblenden: false,
    });
  });

  it('unbekannte Werte am Ordner bleiben erhalten', () => {
    const form = formularAus({ name: 'X', regel_art: 'status', regel_werte: ['draft', 'neu_im_backend'] });
    expect(rumpfAus(form).regel_werte).toEqual(['draft', 'neu_im_backend']);
  });
});
