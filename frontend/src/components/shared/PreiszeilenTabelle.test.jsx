import React, { useState } from 'react';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import PreiszeilenTabelle, { preisEingabe } from './PreiszeilenTabelle';
import { preiszeilenDerPosition } from './preiszeilenErzeugen';

const LIEFERANTEN = [{ id: 'a', name: 'Alpha' }, { id: 'b', name: 'Beta' }];

const position = (extra = {}) => ({
  material: 'ldpe', material_thickness: 50, print_sides: 'one_sided', color_count: '2',
  material_alternatives: [{ material: 'hdpe', material_thickness: 30 }],
  print_alternatives: [{ print_sides: 'two_sided', color_count: '4' }],
  quantity: 10000, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
  ...extra,
});

/** Mit eigenem Zustand, wie die Karte der Einkaufsanfrage. */
const Bearbeiten = ({ pos, start, onChange }) => {
  const [zeilen, setZeilen] = useState(start);
  return (
    <PreiszeilenTabelle position={pos} zeilen={zeilen} editing suppliers={LIEFERANTEN} testIdPrefix={0}
      onChange={(neu) => { setZeilen(neu); onChange(neu); }} />
  );
};

const bearbeiten = (pos = position(), start = preiszeilenDerPosition(pos, [])) => {
  const onChange = vi.fn();
  render(<Bearbeiten pos={pos} start={start} onChange={onChange} />);
  return onChange;
};

describe('PreiszeilenTabelle', () => {
  it('ein Block je Druck mit Kopf und Zähler, eine Zeile je Material', () => {
    bearbeiten();
    expect(screen.getByTestId('preiszeilen-block-kopf-0-0')).toHaveTextContent('Druck: one_sided / 2');
    expect(screen.getByTestId('preiszeilen-block-kopf-0-1')).toHaveTextContent('Druck: two_sided / 4');
    expect(screen.getByTestId('preiszeilen-zaehler-0-0')).toHaveTextContent('2 von 2 angeboten · 0 Preise');
    const block = within(screen.getByTestId('preiszeilen-block-0-0'));
    expect(block.getByTestId('preiszeile-material-0-0')).toHaveTextContent('ldpe 50 µ');
    expect(block.getByTestId('preiszeile-material-0-1')).toHaveTextContent('hdpe 30 µ');
  });

  // „je 1.000 Stück“ steht einmal in der Überschrift, nicht unter jeder
  // Mengenspalte (bis 2026-11-27 zweizeilige Spaltenköpfe „10.000 Stk / EK / 1.000“).
  it('nennt die Preisbasis einmal in der Überschrift, die Spaltenköpfe sind einzeilig', () => {
    bearbeiten(position());
    expect(screen.getByTestId('preiszeilen-ueberschrift')).toHaveTextContent('Preise · EK je 1.000 Stück');
    const koepfe = [...screen.getByTestId('preiszeilen-block-0-0').querySelectorAll('thead th')].map((th) => th.textContent);
    expect(koepfe.some((t) => t.includes('/ 1.000'))).toBe(false);
    expect(koepfe).toContain('10.000 Stk');
  });

  it('ein Druck: der Block heißt „Preise“', () => {
    bearbeiten(position({ print_alternatives: [] }));
    expect(screen.getByTestId('preiszeilen-block-kopf-0-0')).toHaveTextContent('Material und Mengen');
    expect(screen.getByTestId('preiszeilen-block-kopf-0-0')).not.toHaveTextContent('Druck:');
    expect(screen.queryByTestId('preiszeilen-block-0-1')).toBeNull();
    expect(screen.queryByTestId('preiszeilen-einklappen-0')).toBeNull();
  });

  it('der Lieferant gilt für alle Mengen der Zeile, der EK je Zelle (Komma gelesen)', () => {
    const onChange = bearbeiten();
    fireEvent.change(screen.getByTestId('preiszeile-lieferant-0-0'), { target: { value: 'b' } });
    let zeilen = onChange.mock.calls.at(-1)[0];
    expect(zeilen.filter((z) => z.supplier_id === 'b').map((z) => [z.material, z.print_sides, z.quantity]))
      .toEqual([['ldpe', 'one_sided', 10000], ['ldpe', 'one_sided', 20000]]);
    expect(zeilen.find((z) => z.supplier_id === 'b').supplier_name).toBe('Beta');

    fireEvent.change(screen.getByTestId('preiszeile-ek-0-0-20000'), { target: { value: '12,5' } });
    zeilen = onChange.mock.calls.at(-1)[0];
    expect(zeilen.filter((z) => z.purchase_price_per_1000 != null).map((z) => [z.quantity, z.purchase_price_per_1000]))
      .toEqual([[20000, 12.5]]);
    expect(screen.getByTestId('preiszeile-ek-0-0-20000')).toHaveValue('12,5');
    expect(screen.getByTestId('preiszeilen-zaehler-0-0')).toHaveTextContent('1 Preis');
  });

  it('fehlender EK ist markiert und steht unter dem Block', () => {
    bearbeiten(position({ print_alternatives: [], material_alternatives: [] }));
    expect(screen.getByTestId('preiszeile-ek-0-0-10000')).toHaveAttribute('data-fehlt', 'true');
    // je Tabellenzeile verdichtet: 2 EK + Lieferant + Lieferzeit = 4
    expect(screen.getByTestId('preiszeilen-fehlt-0-0'))
      .toHaveTextContent('4 Angaben fehlen – ldpe 50 µ: EK (10.000, 20.000), Lieferant, Lieferzeit');
  });

  it('„Anbieten“ aus: grau, „–“, „nicht angeboten“, keine Pflicht – und wieder an', () => {
    const onChange = bearbeiten(position({ print_alternatives: [] }));
    fireEvent.click(screen.getByTestId('preiszeile-anbieten-0-1'));
    const zeilen = onChange.mock.calls.at(-1)[0];
    expect(zeilen.filter((z) => z.is_offered === false).map((z) => z.material)).toEqual(['hdpe', 'hdpe']);
    expect(screen.getByTestId('preiszeile-0-1')).toHaveAttribute('data-angeboten', 'false');
    expect(screen.getByTestId('preiszeile-lieferant-0-1')).toHaveTextContent('nicht angeboten');
    expect(screen.getByTestId('preiszeile-ek-0-1-10000')).toHaveTextContent('–');
    expect(screen.getByTestId('preiszeilen-zaehler-0-0')).toHaveTextContent('1 von 2 angeboten');
    expect(screen.getByTestId('preiszeilen-fehlt-0-0')).not.toHaveTextContent('hdpe');
    fireEvent.click(screen.getByTestId('preiszeile-anbieten-0-1'));
    expect(onChange.mock.calls.at(-1)[0].every((z) => z.is_offered)).toBe(true);
  });

  it('Lieferzeit gilt für die ganze Zeile; „auf alle übernehmen“ nimmt die erste angebotene mit Lieferant', () => {
    const onChange = bearbeiten();
    fireEvent.change(screen.getByTestId('preiszeile-dt-min-0-1'), { target: { value: '3' } });
    fireEvent.change(screen.getByTestId('preiszeile-dt-max-0-1'), { target: { value: '5' } });
    fireEvent.change(screen.getByTestId('preiszeile-lieferant-0-1'), { target: { value: 'a' } });
    let zeilen = onChange.mock.calls.at(-1)[0];
    expect(zeilen.filter((z) => z.material === 'hdpe' && z.print_sides === 'one_sided')
      .map((z) => [z.supplier_id, z.delivery_time_min, z.delivery_time_max])).toEqual([['a', 3, 5], ['a', 3, 5]]);
    fireEvent.click(screen.getByTestId('preiszeilen-uebernehmen-0'));
    zeilen = onChange.mock.calls.at(-1)[0];
    expect(zeilen.every((z) => z.supplier_id === 'a' && z.delivery_time_min === 3 && z.delivery_time_max === 5)).toBe(true);
  });

  it('Blöcke einzeln und alle zusammen ein- und ausklappen', () => {
    bearbeiten();
    fireEvent.click(screen.getByTestId('preiszeilen-block-kopf-0-1'));
    expect(screen.queryByTestId('preiszeile-ek-0-2-10000')).toBeNull();
    fireEvent.click(screen.getByTestId('preiszeilen-einklappen-0'));
    expect(screen.queryByTestId('preiszeile-ek-0-0-10000')).toBeNull();
    expect(screen.getByTestId('preiszeilen-einklappen-0')).toHaveTextContent('Alle Blöcke ausklappen');
    fireEvent.click(screen.getByTestId('preiszeilen-einklappen-0'));
    expect(screen.getByTestId('preiszeile-ek-0-0-10000')).toBeInTheDocument();
  });

  it('Anzeige: nur lesbar, Beträge deutsch, Basis markiert', () => {
    const pos = position({ print_alternatives: [] });
    const zeilen = preiszeilenDerPosition(pos, []).map((z) => ({
      ...z, purchase_price_per_1000: 1234.5, supplier_id: 'a', supplier_name: 'Alpha', delivery_time_min: 3, delivery_time_max: 4,
    }));
    render(<PreiszeilenTabelle position={pos} zeilen={zeilen} testIdPrefix={2} />);
    expect(screen.getByTestId('preiszeile-ek-2-0-10000')).toHaveTextContent('1.234,50 €');
    expect(screen.getByTestId('preiszeile-lieferant-2-0')).toHaveTextContent('Alpha');
    expect(screen.getByTestId('preiszeile-wochen-2-0')).toHaveTextContent('3–4');
    expect(screen.getByTestId('preiszeile-anbieten-2-0')).toHaveTextContent('Ja');
    expect(screen.getByTestId('preiszeile-2-0')).toHaveTextContent('Basis');
    expect(screen.queryByRole('textbox')).toBeNull();
    expect(screen.queryByTestId('preiszeilen-fehlt-2-0')).toBeNull();
  });

  it('Vorschau: nur der Aufbau', () => {
    const pos = position();
    render(<PreiszeilenTabelle position={pos} zeilen={preiszeilenDerPosition(pos, [])} testIdPrefix="va" vorschau />);
    expect(screen.getByTestId('preiszeilen-zaehler-va-0')).toHaveTextContent('4 Artikel');
    expect(screen.queryByText('Lieferant')).toBeNull();
    expect(screen.queryByTestId('preiszeilen-fehlt-va-0')).toBeNull();
  });
});

describe('PreiszeilenTabelle – Darstellung und nicht zugeordnete Zeilen', () => {
  const FREMD = [
    { id: 'f1', label: 'PE Reg. 50 µ – 10.000 Stk', material: 'PE Reg.', material_thickness: 50, quantity: 10000,
      purchase_price_per_1000: 70, supplier_name: 'Alpha', delivery_time_min: 3, delivery_time_max: 4 },
    { id: 'f2', material: 'ldpe', material_thickness: 60, quantity: 20000, purchase_price_per_1000: 80 },
  ];
  const mitFremden = (pos) => preiszeilenDerPosition(pos, [...preiszeilenDerPosition(pos, []), ...FREMD]);

  it('Überschrift „Preise“ ohne Zahl, gemeinsame feste Spaltenbreiten in allen Blöcken', () => {
    const { container } = render(<PreiszeilenTabelle position={position()} zeilen={preiszeilenDerPosition(position(), [])} />);
    expect(screen.getByTestId('variants-section').querySelector('h4')).toHaveTextContent(/^Preise · EK je 1\.000 Stück$/);
    const tabellen = container.querySelectorAll('table');
    expect(tabellen).toHaveLength(2);
    const breiten = [...tabellen].map((t) => [...t.querySelectorAll('col')].map((c) => c.style.width));
    expect(breiten[0]).toEqual(['26%', '16.5%', '16.5%', '20%', '13%', '8%']);
    expect(breiten[1]).toEqual(breiten[0]);
    tabellen.forEach((t) => expect(t.className).toContain('table-fixed'));
  });

  it('Lieferzeit-Felder sind breit genug und zeigen „von“/„bis“', () => {
    bearbeiten(position({ print_alternatives: [], material_alternatives: [] }));
    const von = screen.getByTestId('preiszeile-dt-min-0-0');
    expect(von).toHaveAttribute('placeholder', 'von');
    expect(von.className).toContain('min-w-[2.75rem]');
    fireEvent.change(von, { target: { value: '12' } });
    expect(von).toHaveValue('12');
  });

  it('nicht zugeordnete Zeilen: eigener Block unter den Druck-Blöcken, nur lesbar, nicht gezählt', () => {
    const pos = position({ print_alternatives: [], material_alternatives: [] });
    render(<PreiszeilenTabelle position={pos} zeilen={mitFremden(pos)} testIdPrefix={0} />);
    const block = within(screen.getByTestId('preiszeilen-ohne-zuordnung-0'));
    expect(block.getByText('Nicht zugeordnete Preiszeilen')).toBeInTheDocument();
    expect(block.getByText(/passen zu keinem Material und Druck der Position/)).toBeInTheDocument();
    expect(screen.getByTestId('preiszeile-ohne-0-0')).toHaveTextContent('PE Reg. 50 µ – 10.000 Stk');
    expect(screen.getByTestId('preiszeile-ohne-0-0')).toHaveTextContent('70,00 €');
    expect(screen.getByTestId('preiszeile-ohne-0-0')).toHaveTextContent('Alpha');
    expect(screen.getByTestId('preiszeile-ohne-0-1')).toHaveTextContent('ldpe 60 µ, 20.000 Stk');
    expect(screen.getByTestId('preiszeilen-zaehler-0-0')).toHaveTextContent('1 von 1 angeboten · 0 Preise');
    expect(block.queryByRole('checkbox')).toBeNull();
    expect(block.queryByText('Entfernen')).toBeNull();
  });

  it('Bearbeiten: „Entfernen“ je Zeile und „Alle entfernen“, keine Anbieten-Schaltung', () => {
    const pos = position({ print_alternatives: [], material_alternatives: [] });
    const onChange = bearbeiten(pos, mitFremden(pos));
    expect(within(screen.getByTestId('preiszeilen-ohne-zuordnung-0')).queryByRole('checkbox')).toBeNull();
    // „auf alle übernehmen“ lässt sie in Ruhe
    fireEvent.change(screen.getByTestId('preiszeile-lieferant-0-0'), { target: { value: 'b' } });
    fireEvent.click(screen.getByTestId('preiszeilen-uebernehmen-0'));
    expect(onChange.mock.calls.at(-1)[0].filter((z) => z.supplier_id === 'b')).toHaveLength(2);
    fireEvent.click(screen.getByTestId('preiszeile-entfernen-0-0'));
    expect(onChange.mock.calls.at(-1)[0].map((z) => z.id)).toEqual([undefined, undefined, 'f2']);
    fireEvent.click(screen.getByTestId('preiszeilen-alle-entfernen-0'));
    expect(onChange.mock.calls.at(-1)[0].map((z) => z.id)).toEqual([undefined, undefined]);
    expect(screen.queryByTestId('preiszeilen-ohne-zuordnung-0')).toBeNull();
  });
});

describe('preisEingabe', () => {
  it('liest Komma, Punkt und Tausenderpunkt', () => {
    expect(preisEingabe('12,5')).toBe(12.5);
    expect(preisEingabe('12.5')).toBe(12.5);
    expect(preisEingabe('1.234,5')).toBe(1234.5);
    expect(preisEingabe('')).toBeNull();
    expect(preisEingabe('abc')).toBeNull();
  });
});
