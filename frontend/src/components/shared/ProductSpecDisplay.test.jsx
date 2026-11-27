import React from 'react';
import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import ProductSpecDisplay, { AlternativenZeile } from './ProductSpecDisplay';

// Material- und Druck-Alternativen stehen seit 2026-11-27 in der Zeile ihrer
// Hauptauswahl („Alt. 1: …“), nicht mehr als eigene Zeilen unter den
// Template-Feldern. Nur mit `mitAlternativen` (Anfragen, Angebot) –
// Bestellung und AB bleiben unverändert.

const LABELS = {
  'material:ldpe': 'LDPE', 'material:hdpe': 'HDPE', 'material:pp': 'PP', 'material:pet': 'PET',
  'material_look:transparent': 'transparent', 'material_look:matt': 'matt',
  'print_sides:einseitig': 'einseitig', 'print_sides:beidseitig': 'beidseitig',
  'color_count:fz2': '2-farbig', 'color_count:fz4': '4-farbig',
  'print_motif:logo': 'Logo',
};
const resolveProperty = (wert, feld) => LABELS[`${feld}:${wert}`] ?? wert;

const POSITION = {
  material: 'ldpe', material_thickness: 50, material_look: 'transparent',
  print_sides: 'einseitig', color_count: 'fz2',
  material_alternatives: [
    { material: 'hdpe', material_thickness: 40 },
    { material: 'pp', material_thickness: 30, material_look: 'matt',
      compound_materials: [{ material: 'pet', thickness: 12 }] },
  ],
  print_alternatives: [{ print_sides: 'beidseitig', color_count: 'fz4', print_motif: 'logo' }],
};

// Die Zeile (Label, Hauptwert, Etiketten) um den Behälter der Etiketten.
const zeile = (el) => el.closest('div');
const zeilenText = (el) => zeile(el).textContent;

describe('ProductSpecDisplay – Alternativen in der Zeile', () => {
  it('zeigt ohne mitAlternativen keine Alternativen (Bestellung, AB)', () => {
    render(<ProductSpecDisplay item={POSITION} resolveProperty={resolveProperty} />);
    expect(screen.queryByTestId('spec-material-alternativen')).toBeNull();
    expect(screen.queryByTestId('spec-druck-alternativen')).toBeNull();
    expect(screen.queryByText(/Alt\. 1/)).toBeNull();
    expect(screen.queryByText(/HDPE/)).toBeNull();
    expect(screen.getByText('LDPE 50 µ / transparent')).toBeInTheDocument();
  });

  it('setzt Material- und Druck-Alternativen nummeriert in die Zeile der Hauptauswahl', () => {
    render(<ProductSpecDisplay item={POSITION} resolveProperty={resolveProperty} mitAlternativen />);

    const mat = screen.getByTestId('spec-material-alternativen');
    expect(zeilenText(mat)).toContain('Material:');
    expect(zeilenText(mat)).toContain('LDPE 50 µ / transparent');
    const matEtiketten = within(mat).getAllByText(/^Alt\. \d:/);
    expect(matEtiketten.map(e => e.textContent)).toEqual([
      'Alt. 1:\u00a0HDPE 40 µ',
      'Alt. 2:\u00a0PP 30 µ / matt / PET 12 µ',
    ]);

    const druck = screen.getByTestId('spec-druck-alternativen');
    expect(zeilenText(druck)).toContain('Druck:');
    expect(zeilenText(druck)).toContain('einseitig / 2-farbig');
    expect(within(druck).getByText(/^Alt\. 1:/).textContent)
      .toBe('Alt. 1:\u00a0beidseitig / 4-farbig / Motiv: Logo');
    expect(druck.textContent).not.toContain('Farben');
  });

  // Der Block bleibt zweispaltig (Material links, Druck rechts) - eine Fassung
  // mit Zeilen über die volle Breite stand untereinander (bis 2026-11-27).
  it('bleibt zweispaltig: Material und Druck stehen nebeneinander', () => {
    render(<ProductSpecDisplay item={POSITION} resolveProperty={resolveProperty} mitAlternativen />);
    const raster = screen.getByTestId('product-spec-display');
    expect(raster.className).toContain('grid-cols-2');
    const [links, rechts] = raster.children;
    expect(raster.children).toHaveLength(2);
    expect(links).toContainElement(screen.getByTestId('spec-material-alternativen'));
    expect(rechts).toContainElement(screen.getByTestId('spec-druck-alternativen'));
  });

  it('zeigt Alternativen ohne Hauptwert mit „–“ und überspringt leere', () => {
    const item = {
      material_alternatives: [{}, { material: 'hdpe', material_thickness: 40 }],
      print_alternatives: [{ print_sides: 'none', color_count: '0' }, { print_sides: 'beidseitig' }],
    };
    render(<ProductSpecDisplay item={item} resolveProperty={resolveProperty} mitAlternativen />);

    const mat = screen.getByTestId('spec-material-alternativen');
    expect(zeilenText(mat)).toMatch(/Material:–Alt\. 1:\u00a0HDPE 40 µ$/);
    expect(within(mat).queryByText(/^Alt\. 2:/)).toBeNull();

    const druck = screen.getByTestId('spec-druck-alternativen');
    expect(zeilenText(druck)).toMatch(/Druck:–Alt\. 1:\u00a0beidseitig$/);
  });

  it('zeigt bei nur Alternativen keinen Leerzustand, ohne alles schon', () => {
    const { unmount } = render(
      <ProductSpecDisplay item={{ print_alternatives: [{ color_count: 'fz4' }] }}
        resolveProperty={resolveProperty} mitAlternativen />,
    );
    expect(screen.queryByTestId('spec-empty')).toBeNull();
    expect(screen.getByTestId('product-spec-display')).toBeInTheDocument();
    unmount();

    render(<ProductSpecDisplay item={{ material_alternatives: [{}] }} resolveProperty={resolveProperty} mitAlternativen />);
    expect(screen.getByTestId('spec-empty')).toBeInTheDocument();
  });
});

// Im Bearbeiten-Modus der Einkaufsanfrage steht die Hauptauswahl als
// Eingabefeld da; die Alternativen bleiben darunter sichtbar (nur Anzeige).
describe('AlternativenZeile – nur die Alternativen einer Art', () => {
  it('zeigt die Material-Alternativen mit Vorspann', () => {
    render(<AlternativenZeile item={POSITION} resolveProperty={resolveProperty} art="material" />);
    const mat = screen.getByTestId('spec-material-alternativen');
    expect(zeilenText(mat)).toContain('Material-Alternativen:');
    expect(within(mat).getAllByText(/^Alt\. \d:/)).toHaveLength(2);
    expect(screen.queryByTestId('spec-druck-alternativen')).toBeNull();
  });

  it('zeigt die Druck-Alternativen mit Vorspann', () => {
    render(<AlternativenZeile item={POSITION} resolveProperty={resolveProperty} art="druck" />);
    const druck = screen.getByTestId('spec-druck-alternativen');
    expect(zeilenText(druck)).toContain('Druck-Alternativen:');
    expect(druck.textContent).toContain('beidseitig / 4-farbig / Motiv: Logo');
  });

  it('ohne Alternativen nichts', () => {
    const { container } = render(
      <AlternativenZeile item={{ material: 'ldpe', material_alternatives: [{}] }}
        resolveProperty={resolveProperty} art="material" />,
    );
    expect(container).toBeEmptyDOMElement();
  });
});
