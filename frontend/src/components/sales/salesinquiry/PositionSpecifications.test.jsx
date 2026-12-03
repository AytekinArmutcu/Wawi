import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { PositionSpecifications } from './PositionSpecifications';

// Meterware (seit 2026-11-26): ein Produkt mit `has_length: false` hat kein
// Feld „Länge“; eine schon eingetragene Länge hält es sichtbar.
const BEUTEL = { id: 'a1', name: 'Flachbeutel', has_material: false, has_printing: false };
const FOLIE = { ...BEUTEL, name: 'Folie auf Rolle', has_length: false };

const zeigen = (article, position) => render(
  <PositionSpecifications article={article} position={position} productSettings={{}}
    weightRules={null} onUpdate={vi.fn()} />,
);

describe('PositionSpecifications – Länge', () => {
  it('zeigt die Länge für Altbestand ohne Kennzeichen', () => {
    zeigen(BEUTEL, { width: 200 });
    expect(screen.getByText('Breite (mm)')).toBeInTheDocument();
    expect(screen.getByText('Länge (mm)')).toBeInTheDocument();
  });

  it('blendet die Länge bei Meterware aus', () => {
    zeigen(FOLIE, { width: 400, length: null });
    expect(screen.getByText('Breite (mm)')).toBeInTheDocument();
    expect(screen.queryByText('Länge (mm)')).not.toBeInTheDocument();
  });

  it('lässt eine eingetragene Länge sichtbar und änderbar', () => {
    zeigen(FOLIE, { width: 400, length: 300 });
    expect(screen.getByText('Länge (mm)')).toBeInTheDocument();
    expect(screen.getByDisplayValue('300')).toBeInTheDocument();
  });
});
