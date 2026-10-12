import { render, renderHook, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  PUNKT, STATUS, TON, VORGANG, statusKlasse, statusLabel, statusOptionen, vorgangLabel,
} from './belegStatus';
import { StatusBadge, VorgangBadge } from './StatusBadge';
import { useVorgaenge } from './useVorgaenge';
import apiClient from '../../utils/apiClient';

vi.mock('../../utils/apiClient', () => ({ default: { get: vi.fn() } }));

// Gleicher Status, gleiche Farbe - auf jeder Seite (2026-10-12). Vorher legte
// jeder Bildschirm seine Farben selbst fest.

describe('belegStatus', () => {
  it('jeder Status und jede Vorgangsstufe hat einen bekannten Ton', () => {
    for (const [, ton] of [...Object.values(STATUS), ...Object.values(VORGANG)]) {
      expect(TON[ton]).toBeTruthy();
      expect(PUNKT[ton]).toBeTruthy();
    }
  });

  it('pending heißt überall „Offen"', () => {
    expect(statusLabel('pending')).toBe('Offen');
  });

  it('derselbe Fortschritt hat dieselbe Farbe', () => {
    expect(statusKlasse('approved')).toBe(statusKlasse('confirmed'));
    expect(statusKlasse('sent')).toBe(statusKlasse('quoted'));
    expect(statusKlasse('cancelled')).toBe(statusKlasse('storniert'));
    // Blau hieß früher im Einkauf „Bestellt" - jetzt hat Bestellt seine eigene Farbe.
    expect(statusKlasse('ordered')).not.toBe(statusKlasse('sent'));
  });

  it('ein unbekannter Status ist grau und behält sein Wort - nie rot', () => {
    expect(statusKlasse('irgendwas')).toBe(TON.entwurf);
    expect(statusKlasse('irgendwas')).not.toContain('red');
    expect(statusLabel('irgendwas')).toBe('irgendwas');
    expect(statusLabel(undefined)).toBe('');
  });

  it('Auswahllisten nehmen dieselben Wörter', () => {
    expect(statusOptionen(['pending', 'ordered'])).toEqual([
      { value: 'pending', label: 'Offen' }, { value: 'ordered', label: 'Bestellt' },
    ]);
  });
});

describe('StatusBadge und VorgangBadge', () => {
  it('zeigt Wort und Farbe des Status', () => {
    render(<StatusBadge status="approved" />);
    const badge = screen.getByText('Freigegeben');
    expect(badge.className).toContain('bg-green-100');
  });

  it('der Vorgang erscheint nur mit einer Stufe', () => {
    const { container } = render(<VorgangBadge stufe={undefined} />);
    expect(container).toBeEmptyDOMElement();
    render(<VorgangBadge stufe="bezahlt" />);
    expect(screen.getByTestId('vorgang-badge').textContent).toContain(vorgangLabel('bezahlt'));
  });
});

describe('useVorgaenge', () => {
  afterEach(() => vi.clearAllMocks());

  it('eine Übersicht fragt einmal, jede Projektnummer nur einmal', async () => {
    apiClient.get.mockResolvedValue({ data: { vorgaenge: { 'PRJ-1': 'bestellt' } } });
    const { result } = renderHook(() => useVorgaenge(['PRJ-2', 'PRJ-1', null, 'PRJ-1']));
    await waitFor(() => expect(result.current).toEqual({ 'PRJ-1': 'bestellt' }));
    expect(apiClient.get).toHaveBeenCalledTimes(1);
    expect(apiClient.get).toHaveBeenCalledWith('/vorgaenge', { params: { projekte: 'PRJ-1,PRJ-2' } });
  });

  it('ohne Projektnummer fragt es gar nicht', () => {
    renderHook(() => useVorgaenge([undefined]));
    expect(apiClient.get).not.toHaveBeenCalled();
  });

  it('ohne Rechte bleibt es still und leer', async () => {
    const fehler = vi.spyOn(console, 'error').mockImplementation(() => {});
    apiClient.get.mockRejectedValue({ response: { status: 403 } });
    const { result } = renderHook(() => useVorgaenge(['PRJ-1']));
    await waitFor(() => expect(apiClient.get).toHaveBeenCalled());
    expect(result.current).toEqual({});
    expect(fehler).not.toHaveBeenCalled();
    fehler.mockRestore();
  });
});
