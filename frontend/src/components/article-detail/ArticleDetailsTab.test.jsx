import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ArticleDetailsTab from './ArticleDetailsTab';

// Warennummer (Zolltarif) am Produkt (2026-10-20): steht auf dem Lieferschein,
// gepflegt in den Grundinformationen. Geprüft wird serverseitig. Seit
// 2026-10-21 freier Text mit Kürzel („PE 3923 21 00“), höchstens 40 Zeichen.

vi.mock('./WeightAssignmentCard', () => ({ default: () => null }));

const PRODUKT = { id: 'p1', name: 'Flachbeutel', customs_tariff_number: '39232990', is_active: true };

describe('ArticleDetailsTab – Warennummer', () => {
  it('zeigt die Warennummer an', () => {
    render(<ArticleDetailsTab editing={false} editForm={{}} setEditForm={vi.fn()} article={PRODUKT} />);
    expect(screen.getByTestId('article-customs-tariff-number-view')).toHaveTextContent('39232990');
  });

  it('zeigt einen Strich ohne Warennummer', () => {
    render(<ArticleDetailsTab editing={false} editForm={{}} setEditForm={vi.fn()}
      article={{ ...PRODUKT, customs_tariff_number: null }} />);
    expect(screen.getByTestId('article-customs-tariff-number-view')).toHaveTextContent('-');
  });

  it('übernimmt die Eingabe ins Formular', () => {
    const setEditForm = vi.fn();
    render(<ArticleDetailsTab editing editForm={{ name: 'Flachbeutel' }} setEditForm={setEditForm} article={PRODUKT} />);
    const feld = screen.getByLabelText('Warennummer (Zolltarif, z. B. PE 3923 21 00)');
    expect(feld).toHaveAttribute('maxlength', '40');
    fireEvent.change(feld, { target: { value: '3923 29 90' } });
    expect(setEditForm).toHaveBeenCalledWith({ name: 'Flachbeutel', customs_tariff_number: '3923 29 90' });
  });

  it('nimmt Freitext mit Buchstaben an (keine Zifferntastatur)', () => {
    const setEditForm = vi.fn();
    render(<ArticleDetailsTab editing editForm={{ name: 'Flachbeutel' }} setEditForm={setEditForm} article={PRODUKT} />);
    const feld = screen.getByTestId('article-customs-tariff-number');
    expect(feld).not.toHaveAttribute('inputmode');
    fireEvent.change(feld, { target: { value: 'Kraft 4819 30 00' } });
    expect(setEditForm).toHaveBeenCalledWith({ name: 'Flachbeutel', customs_tariff_number: 'Kraft 4819 30 00' });
  });

  it('zeigt eine Warennummer mit Kürzel an', () => {
    render(<ArticleDetailsTab editing={false} editForm={{}} setEditForm={vi.fn()}
      article={{ ...PRODUKT, customs_tariff_number: 'PE 3923 21 00' }} />);
    expect(screen.getByTestId('article-customs-tariff-number-view')).toHaveTextContent('PE 3923 21 00');
  });
});

// Stilllegen statt löschen (CLAUDE.md §5.1a, 2026-11-12): der Schalter
// „Aktiv“ im Bearbeiten-Modus, mit Hilfetext.
describe('ArticleDetailsTab – Aktiv', () => {
  it('zeigt im Bearbeiten-Modus den Schalter mit Hilfetext', () => {
    render(<ArticleDetailsTab editing editForm={{ name: 'Flachbeutel', is_active: true }}
      setEditForm={vi.fn()} article={PRODUKT} />);
    expect(screen.getByTestId('article-active-toggle')).toBeChecked();
    expect(screen.getByText(/Inaktive Produkte stehen in keiner Auswahl mehr/)).toBeInTheDocument();
  });

  it('legt das Produkt per Klick still', () => {
    const setEditForm = vi.fn();
    render(<ArticleDetailsTab editing editForm={{ name: 'Flachbeutel', is_active: true }}
      setEditForm={setEditForm} article={PRODUKT} />);
    fireEvent.click(screen.getByTestId('article-active-toggle'));
    expect(setEditForm).toHaveBeenCalledWith({ name: 'Flachbeutel', is_active: false });
  });

  it('ohne Bearbeiten nur die Anzeige', () => {
    render(<ArticleDetailsTab editing={false} editForm={{}} setEditForm={vi.fn()}
      article={{ ...PRODUKT, is_active: false }} />);
    expect(screen.queryByTestId('article-active-toggle')).not.toBeInTheDocument();
    expect(screen.getByText('Nein')).toBeInTheDocument();
  });
});

// Schalter „Länge“ (Meterware, seit 2026-11-26): Vorgabe an, auch für ein
// Produkt ohne das Feld; abgeschaltet wird ausdrücklich `false` gespeichert.
describe('ArticleDetailsTab – Länge', () => {
  const kasten = () => screen.getByText('Länge').parentElement.querySelector('input[type="checkbox"]');

  it('ist für Altbestand ohne Feld angehakt', () => {
    render(<ArticleDetailsTab editing editForm={{ name: 'Flachbeutel' }} setEditForm={vi.fn()} article={PRODUKT} />);
    expect(kasten()).toBeChecked();
  });

  it('schaltet die Länge ab', () => {
    const setEditForm = vi.fn();
    render(<ArticleDetailsTab editing editForm={{ name: 'Folie' }} setEditForm={setEditForm} article={PRODUKT} />);
    fireEvent.click(kasten());
    expect(setEditForm).toHaveBeenCalledWith({ name: 'Folie', has_length: false });
  });

  it('zeigt eine abgeschaltete Länge als nicht angehakt', () => {
    render(<ArticleDetailsTab editing editForm={{ name: 'Folie', has_length: false }} setEditForm={vi.fn()} article={PRODUKT} />);
    expect(kasten()).not.toBeChecked();
  });

  it('die übrigen Zusatzmaße bleiben ohne Feld aus', () => {
    render(<ArticleDetailsTab editing editForm={{ name: 'Flachbeutel' }} setEditForm={vi.fn()} article={PRODUKT} />);
    expect(screen.getByText('Klappe').parentElement.querySelector('input')).not.toBeChecked();
  });
});
