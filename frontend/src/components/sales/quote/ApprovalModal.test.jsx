import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ApprovalModal from './ApprovalModal';
import { freigabePosition } from './freigabeAuswahl';
import { preiszeilenDerPosition } from '../../shared/preiszeilenErzeugen';

// Freigabe-Dialog mit Preiszeilen (Preis je Kombination, Schritt D): die Wahl
// geschieht in der Maske; ohne Zeilen wie bisher über Auswahllisten.

const ANGEBOTEN = {
  material: 'ldpe', material_thickness: 50, material_look: null, compound_materials: [],
  print_sides: 'one_sided', color_count: '1', print_motif: null,
};

const position = () => {
  const p = {
    id: 'p1', position_number: 1, article_name: 'Flachbeutel', quantity: 10000,
    staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }], cliche_costs: 0,
    ...ANGEBOTEN,
    material_alternatives: [{ material: 'hdpe', material_thickness: 30 }],
    print_alternatives: [{ print_sides: 'one_sided', color_count: '2' }],
  };
  const zeilen = preiszeilenDerPosition(p, []);
  zeilen.forEach((z, i) => {
    z.selected_vk_per_1000 = 100 + 10 * i;
    if (z.material === 'hdpe' && z.color_count === '2') z.is_offered = false;
  });
  return { ...p, variants: zeilen };
};

const index = (p, pruefen) => p.variants.findIndex(pruefen);

const oeffnen = (quote) => {
  const apiClient = { get: vi.fn(), put: vi.fn(() => Promise.resolve({ data: {} })),
    post: vi.fn(() => Promise.resolve({ data: {} })) };
  const toast = vi.fn();
  render(
    <ApprovalModal show onClose={vi.fn()} quote={quote} quoteId="q1" apiClient={apiClient}
      toast={toast} onDataRefresh={vi.fn()} productSettings={{ color_count_options: [] }} />,
  );
  return { apiClient, toast };
};

describe('ApprovalModal – Zellenwahl', () => {
  it('nur angebotene Zellen mit VK sind wählbar, die Basiszeile ist vorbelegt', () => {
    const p = position();
    oeffnen({ status: 'draft', items: [p] });
    const basis = index(p, (z) => z.is_base);
    expect(screen.getByTestId(`approval-zelle-0-${basis}`)).toHaveAttribute('data-gewaehlt', 'true');
    const nicht = index(p, (z) => z.is_offered === false);
    expect(screen.queryByTestId(`approval-zelle-0-${nicht}`)).toBeNull();   // Zeile „nicht angeboten“: „–“
    // Keine Auswahllisten, keine Staffelmengen
    expect(screen.queryByTestId('approval-material-alt-0')).toBeNull();
    expect(screen.queryByTestId('approval-qty-0-20000')).toBeNull();
    // Positionsbetrag unter dem VK
    const z = p.variants[basis];
    expect(screen.getByTestId(`approval-betrag-0-${basis}`).textContent)
      .toBe(`${(z.quantity * z.selected_vk_per_1000 / 1000).toLocaleString('de-DE', { minimumFractionDigits: 2 })} €`);
  });

  it('eine Zelle ohne VK ist grau und nicht wählbar', () => {
    const p = position();
    const ohne = index(p, (z) => z.material === 'ldpe' && z.color_count === '2' && z.quantity === 20000);
    p.variants[ohne].selected_vk_per_1000 = null;
    oeffnen({ status: 'draft', items: [p] });
    expect(screen.getByTestId(`approval-zelle-0-${ohne}`)).toHaveAttribute('data-waehlbar', 'false');
  });

  it('die gewählte Zelle wird gespeichert, die Summe folgt der Wahl', async () => {
    const p = position();
    const { apiClient } = oeffnen({ status: 'draft', items: [p] });
    const ziel = index(p, (z) => z.material === 'hdpe' && z.color_count === '1' && z.quantity === 20000);
    fireEvent.click(screen.getByTestId(`approval-zelle-0-${ziel}`));
    expect(screen.getByTestId(`approval-zelle-0-${ziel}`)).toHaveAttribute('data-gewaehlt', 'true');
    fireEvent.click(screen.getByTestId('confirm-approval-btn'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalledWith('/sales-quotes/q1/approve'));
    const rumpf = apiClient.put.mock.calls[0][1];
    expect(rumpf.items[0]).toMatchObject({ material: 'hdpe', material_thickness: 30, color_count: '1',
      selected_quantity: 20000, selected_material_alt: 0, selected_print_alt: -1, approved: true,
      offered_spec: ANGEBOTEN });
    expect(rumpf.subtotal).toBeCloseTo(20000 * p.variants[ziel].selected_vk_per_1000 / 1000);
  });

  it('erneute Freigabe startet vom Original, die bisherige Wahl ist vorbelegt', async () => {
    const p = position();
    const vorher = index(p, (z) => z.material === 'hdpe' && z.color_count === '1' && z.quantity === 20000);
    const freigegeben = freigabePosition(p, { zeilenIndex: vorher });
    // Zurück auf Entwurf: das Angebot ist nicht mehr freigegeben
    const { apiClient } = oeffnen({ status: 'draft', approved: false, items: [freigegeben] });
    expect(screen.getByTestId(`approval-zelle-0-${vorher}`)).toHaveAttribute('data-gewaehlt', 'true');
    const basis = index(p, (z) => z.is_base);
    fireEvent.click(screen.getByTestId(`approval-zelle-0-${basis}`));
    fireEvent.click(screen.getByTestId('confirm-approval-btn'));
    await waitFor(() => expect(apiClient.put).toHaveBeenCalled());
    expect(apiClient.put.mock.calls[0][1].items[0]).toMatchObject({
      ...ANGEBOTEN, selected_material_alt: -1, selected_print_alt: -1, selected_quantity: 10000,
      offered_spec: ANGEBOTEN });
  });

  it('freigegebenes Angebot: nur anzeigen', () => {
    const p = position();
    const vorher = index(p, (z) => z.material === 'hdpe' && z.color_count === '1' && z.quantity === 20000);
    oeffnen({ status: 'approved', approved: true, items: [freigabePosition(p, { zeilenIndex: vorher })] });
    const zelle = screen.getByTestId(`approval-zelle-0-${vorher}`);
    expect(zelle).toHaveAttribute('data-gewaehlt', 'true');
    expect(zelle).toBeDisabled();
    expect(screen.queryByTestId('confirm-approval-btn')).toBeNull();
  });
});

describe('ApprovalModal – ohne Preiszeilen wie bisher', () => {
  it('Auswahllisten und Staffelmengen; „Original“ ist das Angebotene', async () => {
    const p = { ...position(), variants: [], price_per_1000: 80, total_price: 800 };
    const { apiClient } = oeffnen({ status: 'draft', items: [p] });
    expect(screen.getByTestId('approval-material-alt-0')).toBeInTheDocument();
    expect(screen.getByTestId('approval-print-alt-0')).toBeInTheDocument();
    fireEvent.change(screen.getByTestId('approval-print-alt-0'), { target: { value: '0' } });
    fireEvent.click(screen.getByTestId('approval-qty-0-20000'));
    fireEvent.click(screen.getByTestId('confirm-approval-btn'));
    await waitFor(() => expect(apiClient.put).toHaveBeenCalled());
    expect(apiClient.put.mock.calls[0][1].items[0]).toMatchObject({
      material: 'ldpe', color_count: '2', selected_quantity: 20000, selected_print_alt: 0,
      selected_material_alt: -1, offered_spec: ANGEBOTEN });
  });
});
