import React, { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import SampleFilterBar, { EMPTY_FILTERS, aktiveFilter, applySampleFilters } from './SampleFilterBar';

// Filterleiste des Musterlagers (seit 2026-12-09): die Auswahlfelder liegen
// hinter dem Knopf „Filter“, Kunde und Lieferant sind Listen, und statt der
// „Produktart“ (Name des Templates = Name des Produkts) filtert man das Produkt.
const MUSTER = [
  {
    id: 'm-1',
    article_name: 'Flachbeutel',
    material: 'ldpe',
    material_thickness: 50,
    print_sides: 'one_sided',
    color_count: 'fz',
    customer_id: 'k-1',
    customer_name: 'Alpha GmbH',
    customers: [{ id: 'k-1', name: 'Alpha GmbH' }, { id: 'k-2', name: 'Beta KG' }],
    supplier_id: 'l-1',
    supplier_name: 'Folien AG',
    suppliers: [{ id: 'l-1', name: 'Folien AG' }],
    source_order_numbers: ['BEST-1', 'BEST-2'],
  },
  {
    id: 'm-2',
    article_name: 'Druckverschlussbeutel',
    material: 'pet',
    material_thickness: 80,
    customer_id: 'k-3',
    customer_name: 'Gamma AG',
    // Antwort ohne Liste (älterer Server): der gespeicherte Kunde zählt.
    supplier_name: 'Altlieferant',
    source_order_numbers: ['BEST-3'],
  },
];

const ids = (liste) => liste.map((m) => m.id);
const mit = (filter) => ({ ...EMPTY_FILTERS, ...filter });

describe('applySampleFilters', () => {
  it('findet ein Muster bei jedem seiner Kunden', () => {
    // Vorher zählte nur der Kunde der ersten Buchung.
    expect(ids(applySampleFilters(MUSTER, mit({ customer_id: 'k-2' })))).toEqual(['m-1']);
    expect(ids(applySampleFilters(MUSTER, mit({ customer_id: 'k-1' })))).toEqual(['m-1']);
    expect(ids(applySampleFilters(MUSTER, mit({ customer_id: 'k-3' })))).toEqual(['m-2']);
  });

  it('filtert nach Produkt, Lieferant und Bestellung', () => {
    expect(ids(applySampleFilters(MUSTER, mit({ article_name: 'Flachbeutel' })))).toEqual(['m-1']);
    expect(ids(applySampleFilters(MUSTER, mit({ supplier_id: 'l-1' })))).toEqual(['m-1']);
    // Ohne ID dient der Name als Wert.
    expect(ids(applySampleFilters(MUSTER, mit({ supplier_id: 'Altlieferant' })))).toEqual(['m-2']);
    expect(ids(applySampleFilters(MUSTER, mit({ source_order_number: 'BEST-2' })))).toEqual(['m-1']);
  });

  it('verbindet mehrere Filter mit „und“', () => {
    expect(applySampleFilters(MUSTER, mit({ material: 'ldpe', customer_id: 'k-3' }))).toEqual([]);
    expect(ids(applySampleFilters(MUSTER, mit({ material: 'ldpe', material_thickness: '50' })))).toEqual(['m-1']);
  });

  it('sucht über jedes Wort, auch über den zweiten Kunden', () => {
    expect(ids(applySampleFilters(MUSTER, mit({ search: 'beta' })))).toEqual(['m-1']);
    expect(ids(applySampleFilters(MUSTER, mit({ search: 'flach alpha' })))).toEqual(['m-1']);
    expect(applySampleFilters(MUSTER, mit({ search: 'flach gamma' }))).toEqual([]);
    expect(ids(applySampleFilters(MUSTER, mit({ search: '  ' })))).toEqual(['m-1', 'm-2']);
  });

  it('zählt die gesetzten Auswahlfilter, nicht die Suche', () => {
    expect(aktiveFilter(EMPTY_FILTERS)).toBe(0);
    expect(aktiveFilter(mit({ search: 'beta' }))).toBe(0);
    expect(aktiveFilter(mit({ material: 'ldpe', customer_id: 'k-2', search: 'x' }))).toBe(2);
  });
});

const Leiste = ({ start = EMPTY_FILTERS }) => {
  const [filters, setFilters] = useState({ ...start });
  return (
    <>
      <SampleFilterBar samples={MUSTER} filters={filters} onChange={setFilters} />
      <output data-testid="stand">{JSON.stringify(filters)}</output>
    </>
  );
};
const stand = () => JSON.parse(screen.getByTestId('stand').textContent);

describe('SampleFilterBar', () => {
  it('zeigt zuerst nur Suche und Knopf', () => {
    render(<Leiste />);
    expect(screen.getByTestId('sample-search')).toBeInTheDocument();
    expect(screen.queryByTestId('sample-filter-panel')).not.toBeInTheDocument();
    expect(screen.getByTestId('sample-filter-toggle')).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByTestId('sample-filter-count')).not.toBeInTheDocument();
    expect(screen.queryByTestId('sample-clear-filters')).not.toBeInTheDocument();
  });

  it('klappt die acht Auswahlfelder auf und wieder zu', () => {
    render(<Leiste />);
    fireEvent.click(screen.getByTestId('sample-filter-toggle'));
    expect(screen.getByTestId('sample-filter-toggle')).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByTestId('sample-filter-panel').querySelectorAll('select')).toHaveLength(8);
    expect(screen.getByLabelText('Produkt')).toBeInTheDocument();
    expect(screen.queryByText('Produktart')).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId('sample-filter-toggle'));
    expect(screen.queryByTestId('sample-filter-panel')).not.toBeInTheDocument();
  });

  it('bietet jeden Kunden eines Musters zur Wahl an', () => {
    render(<Leiste />);
    fireEvent.click(screen.getByTestId('sample-filter-toggle'));
    const kunden = [...screen.getByTestId('sample-filter-customer-id').querySelectorAll('option')]
      .map((o) => o.textContent);
    expect(kunden).toEqual(['Alle', 'Alpha GmbH', 'Beta KG', 'Gamma AG']);
  });

  it('zählt am Knopf mit, auch wenn die Felder wieder zugeklappt sind', () => {
    render(<Leiste />);
    fireEvent.click(screen.getByTestId('sample-filter-toggle'));
    fireEvent.change(screen.getByTestId('sample-filter-customer-id'), { target: { value: 'k-2' } });
    fireEvent.change(screen.getByTestId('sample-filter-material'), { target: { value: 'ldpe' } });
    expect(stand().customer_id).toBe('k-2');
    fireEvent.click(screen.getByTestId('sample-filter-toggle'));
    expect(screen.queryByTestId('sample-filter-panel')).not.toBeInTheDocument();
    // Ein zugeklappter Filter wirkt weiter - der Knopf sagt es.
    expect(screen.getByTestId('sample-filter-count')).toHaveTextContent('2');
  });

  it('setzt Suche und Filter gemeinsam zurück', () => {
    render(<Leiste start={mit({ search: 'beta', material: 'ldpe' })} />);
    fireEvent.click(screen.getByTestId('sample-clear-filters'));
    expect(stand()).toEqual(EMPTY_FILTERS);
    expect(screen.queryByTestId('sample-filter-count')).not.toBeInTheDocument();
  });
});
