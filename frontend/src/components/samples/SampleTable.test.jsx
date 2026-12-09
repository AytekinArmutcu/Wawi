import React from 'react';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import SampleTable from './SampleTable';

// Tabelle des Musterlagers (seit 2026-12-09): ohne die doppelte Spalte
// „Produktart“, mit Bestellung, sortierbar, und die Bewegung nennt den Namen.
vi.mock('../shared/TemplateValuesDisplay', () => ({ default: () => null }));

const MUSTER = [
  {
    id: 'm-1',
    article_name: 'Flachbeutel',
    variant_number: '5009163',
    template_name: 'Flachbeutel',
    dimensions: '200 x 300 + 35 + 50 mm',
    dimensions_legend: 'Breite x Länge + Falten + Klappe',
    width: 200,
    length: 300,
    material: 'ldpe',
    material_thickness: 50,
    material_look: 'transparent',
    print_sides: 'one_sided',
    color_count: 'fz',
    print_motif: 'voll',
    customers: [{ id: 'k-1', name: 'Alpha GmbH' }, { id: 'k-2', name: 'Beta KG' }],
    suppliers: [{ id: 'l-1', name: 'Folien AG' }],
    source_order_numbers: ['BEST-2026-00001', 'BEST-2026-00007', 'BEST-2026-00009'],
    location: 'Regal B',
    quantity: 300,
  },
  {
    id: 'm-2',
    article_name: 'Druckverschlussbeutel',
    dimensions: '90 x 150 mm',
    width: 90,
    length: 150,
    material: 'pet',
    material_thickness: 80,
    customer_name: 'Gamma AG',
    source_order_numbers: [],
    quantity: 20,
  },
  {
    id: 'm-3',
    article_name: 'Versandtasche',
    dimensions: '1200 x 800 mm',
    width: 1200,
    length: 800,
    quantity: 0,
  },
];

const resolve = (wert, feld) => ({
  material: { ldpe: 'LDPE', pet: 'PET' },
  print_sides: { one_sided: '1-seitig' },
  color_count: { fz: 'Flexodruck Zusatz' },
  print_motif: { voll: 'Vollflächig' },
  material_look: { transparent: 'Transparent' },
}[feld]?.[wert] ?? wert);

const zeigen = (props = {}) => render(
  <SampleTable
    samples={MUSTER}
    movements={{}}
    apiClient={{}}
    resolveProperty={resolve}
    isAdmin
    onAdjust={vi.fn()}
    onDelete={vi.fn()}
    onSaveMeta={vi.fn()}
    onExpand={vi.fn()}
    {...props}
  />,
);

const reihenfolge = () => screen.getAllByTestId(/^sample-row-/).map((tr) => tr.getAttribute('data-testid').slice(11));
const text = (testid) => screen.getByTestId(testid).textContent.replace(/ /g, ' ');

describe('SampleTable – Spalten', () => {
  it('hat keine Spalte „Produktart“ mehr, dafür „Bestellung“', () => {
    zeigen();
    const koepfe = screen.getAllByRole('columnheader').map((th) => th.textContent.trim()).filter(Boolean);
    expect(koepfe).toEqual([
      'Produkt', 'Material', 'Maße', 'Druck', 'Kunde / Lieferant', 'Bestellung', 'Lagerplatz', 'Bestand', 'Aktionen',
    ]);
  });

  it('zeigt die Maße vom Server samt Legende', () => {
    zeigen();
    expect(text('sample-dimensions-m-1')).toBe('200 x 300 + 35 + 50 mmBreite x Länge + Falten + Klappe');
    expect(text('sample-dimensions-m-2')).toBe('90 x 150 mm');
  });

  it('zeigt Farbkürzel, Motiv und Optik', () => {
    zeigen();
    expect(text('sample-print-m-1')).toBe('1-seitig, Flexodruck ZusatzVollflächig');
    expect(text('sample-material-m-1')).toBe('LDPE 50 µTransparent');
    expect(text('sample-print-m-3')).toBe('–');
  });

  it('kürzt Kunden und Bestellungen auf den ersten und nennt alle im Hinweis', () => {
    zeigen();
    const kunden = screen.getByTestId('sample-customers-m-1');
    expect(kunden).toHaveTextContent('Alpha GmbH+1');
    expect(kunden).toHaveAttribute('title', 'Alpha GmbH, Beta KG');
    const bestellungen = screen.getByTestId('sample-orders-m-1');
    expect(bestellungen).toHaveTextContent('BEST-2026-00001+2');
    expect(bestellungen).toHaveAttribute('title', 'BEST-2026-00001, BEST-2026-00007, BEST-2026-00009');
    // Ein Muster ohne Liste zeigt den gespeicherten Kunden, ohne „+“.
    expect(screen.getByTestId('sample-customers-m-2')).toHaveTextContent(/^Gamma AG$/);
    expect(screen.queryByTestId('sample-orders-m-2')).not.toBeInTheDocument();
  });
});

describe('SampleTable – Sortierung', () => {
  it('lässt ohne Klick die Reihenfolge des Servers', () => {
    zeigen();
    expect(reihenfolge()).toEqual(['m-1', 'm-2', 'm-3']);
  });

  it('sortiert den Bestand als Zahl, in beide Richtungen', () => {
    zeigen();
    fireEvent.click(screen.getByTestId('sort-bestand'));
    expect(reihenfolge()).toEqual(['m-3', 'm-2', 'm-1']);
    fireEvent.click(screen.getByTestId('sort-bestand'));
    expect(reihenfolge()).toEqual(['m-1', 'm-2', 'm-3']);
  });

  it('sortiert die Maße über die Zahlen, nicht über den Text', () => {
    zeigen();
    fireEvent.click(screen.getByTestId('sort-masse'));
    expect(reihenfolge()).toEqual(['m-2', 'm-1', 'm-3']);
  });

  it('ordnet Rollenware nach ihrer Breite ein', () => {
    // Als Text stünde „Breite 100 mm“ hinter jeder Zeile, die mit einer
    // Ziffer beginnt; gleiche Breite entscheidet die Länge.
    zeigen({
      samples: [
        { id: 'beutel', article_name: 'Beutel', dimensions: '200 x 300 mm', width: 200, length: 300, quantity: 1 },
        { id: 'rolle', article_name: 'Rolle', dimensions: 'Breite 100 mm', width: 100, length: null, quantity: 1 },
        { id: 'kurz', article_name: 'Kurz', dimensions: '200 x 90 mm', width: 200, length: 90, quantity: 1 },
      ],
    });
    fireEvent.click(screen.getByTestId('sort-masse'));
    expect(reihenfolge()).toEqual(['rolle', 'kurz', 'beutel']);
  });

  it('stellt Muster ohne Angabe nach unten, in beide Richtungen', () => {
    zeigen();
    fireEvent.click(screen.getByTestId('sort-kunde'));
    expect(reihenfolge()).toEqual(['m-1', 'm-2', 'm-3']);
    fireEvent.click(screen.getByTestId('sort-kunde'));
    expect(reihenfolge()).toEqual(['m-2', 'm-1', 'm-3']);
  });

  it('sortiert nach Produkt und Bestellung', () => {
    zeigen();
    fireEvent.click(screen.getByTestId('sort-produkt'));
    expect(reihenfolge()).toEqual(['m-2', 'm-1', 'm-3']);
    fireEvent.click(screen.getByTestId('sort-bestellung'));
    expect(reihenfolge()[0]).toBe('m-1');
  });
});

describe('SampleTable – aufgeklappte Zeile', () => {
  const BEWEGUNGEN = {
    'm-1': [
      { id: 'b-2', movement_type: 'out', quantity: 5, quantity_after: 295, created_at: '2026-12-08T10:00:00', created_by: 'u-1', created_by_name: 'Erika Beispiel' },
      // Altbestand: nur die Adresse aus der Zeit vor den Nutzer-IDs.
      { id: 'b-1', movement_type: 'in', quantity: 300, quantity_after: 300, created_at: '2026-12-01T10:00:00', created_by_email: 'alt@example.com' },
      { id: 'b-0', movement_type: 'correction', quantity: 0, quantity_after: 0, created_at: '2026-11-30T10:00:00' },
    ],
  };

  it('nennt bei jeder Bewegung, wer gebucht hat', () => {
    const onExpand = vi.fn();
    zeigen({ movements: BEWEGUNGEN, onExpand });
    fireEvent.click(screen.getByTestId('sample-row-m-1'));
    expect(onExpand).toHaveBeenCalledWith('m-1');
    expect(screen.getByTestId('sample-movement-user-b-2')).toHaveTextContent('Erika Beispiel');
    expect(screen.getByTestId('sample-movement-user-b-1')).toHaveTextContent('alt@example.com');
    expect(screen.queryByTestId('sample-movement-user-b-0')).not.toBeInTheDocument();
  });

  it('schreibt die Herkunft aus - am Handy gibt es kein Darüberfahren', () => {
    zeigen({ movements: BEWEGUNGEN });
    fireEvent.click(screen.getByTestId('sample-row-m-1'));
    const herkunft = within(screen.getByTestId('sample-origin-m-1'));
    expect(herkunft.getByText('Alpha GmbH, Beta KG')).toBeInTheDocument();
    expect(herkunft.getByText('Folien AG')).toBeInTheDocument();
    expect(herkunft.getByText('BEST-2026-00001, BEST-2026-00007, BEST-2026-00009')).toBeInTheDocument();
  });

  it('bleibt beim Umsortieren an derselben Zeile aufgeklappt', () => {
    zeigen({ movements: BEWEGUNGEN });
    fireEvent.click(screen.getByTestId('sample-row-m-1'));
    fireEvent.click(screen.getByTestId('sort-bestand'));
    expect(screen.getByTestId('sample-detail-panel-m-1')).toBeInTheDocument();
    expect(screen.queryByTestId('sample-detail-panel-m-3')).not.toBeInTheDocument();
  });
});

describe('SampleTable – leer', () => {
  it('nennt beide Wege, auf denen Muster entstehen', () => {
    zeigen({ samples: [] });
    const leer = screen.getByTestId('sample-empty-state');
    expect(leer).toHaveTextContent('Wareneingang');
    expect(leer).toHaveTextContent('Pickliste');
  });
});
