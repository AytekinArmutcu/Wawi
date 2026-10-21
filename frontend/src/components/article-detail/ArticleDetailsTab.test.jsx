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
