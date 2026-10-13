import { render, renderHook, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  STATUS, TON, VORGANG, statusKlasse, statusLabel, statusOptionen, statusSortwert,
  vorgangKlasse, vorgangLabel, vorgangRang,
} from './belegStatus';
import { StatusBadge } from './StatusBadge';
import { useTableSort } from './useTableSort';
import { useVorgaenge } from './useVorgaenge';
import apiClient from '../../utils/apiClient';

vi.mock('../../utils/apiClient', () => ({ default: { get: vi.fn() } }));

// Gleicher Status, gleiche Farbe - auf jeder Seite (2026-10-12). Vorher legte
// jeder Bildschirm seine Farben selbst fest.

describe('belegStatus', () => {
  it('jeder Status und jede Vorgangsstufe hat einen bekannten Ton', () => {
    for (const [, ton] of [...Object.values(STATUS), ...Object.values(VORGANG)]) {
      expect(TON[ton]).toBeTruthy();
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

describe('StatusBadge', () => {
  it('zeigt Wort und Farbe des Status', () => {
    render(<StatusBadge status="approved" />);
    const badge = screen.getByText('Freigegeben');
    expect(badge.className).toContain('bg-green-100');
  });
});

describe('Vorgangsstufen', () => {
  it('kennt die Stufen vor dem Angebot', () => {
    expect(vorgangLabel('im_einkauf')).toBe('Im Einkauf');
    expect(vorgangLabel('angefragt')).toBe('Entwurf');
    expect(vorgangLabel('angebot_in_arbeit')).toBe('Entwurf');
    expect(vorgangKlasse('im_einkauf')).toBe(TON.unterwegs);
    expect(vorgangKlasse('angebot_in_arbeit')).toBe(TON.offen);
  });

  it('die Reihenfolge der Schlüssel ist die Treppe', () => {
    expect(Object.keys(VORGANG)).toEqual([
      'angefragt', 'im_einkauf', 'angebot_in_arbeit', 'angeboten', 'freigegeben', 'bestellt',
      'teilgeliefert', 'geliefert', 'berechnet', 'ueberfaellig', 'bezahlt', 'abgelehnt',
      'zusammengefuehrt',
    ]);
    expect(vorgangRang('angefragt')).toBe(0);
    expect(vorgangRang('im_einkauf')).toBe(1);
    expect(vorgangRang('bestellt')).toBeGreaterThan(vorgangRang('angeboten'));
    expect(vorgangRang('bezahlt')).toBeGreaterThan(vorgangRang('berechnet'));
  });

  it('eine unbekannte Stufe hat keinen Rang und steht grau mit ihrem Schlüssel da', () => {
    expect(vorgangRang('gibt_es_nicht')).toBeNull();
    expect(vorgangRang(undefined)).toBeNull();
    expect(vorgangKlasse('gibt_es_nicht')).toBe(TON.entwurf);
    expect(vorgangLabel('gibt_es_nicht')).toBe('gibt_es_nicht');
    expect(vorgangLabel(undefined)).toBe('');
  });
});

describe('statusSortwert', () => {
  const VORGAENGE = { 'PRJ-1': 'bestellt', 'PRJ-2': 'angeboten', 'PRJ-3': 'angeboten' };
  const BELEGE = [
    { nr: 'ohne-a', project_number: 'PRJ-9', status: 'sent' },
    { nr: 'bestellt', project_number: 'PRJ-1', status: 'approved' },
    { nr: 'angeboten-versendet', project_number: 'PRJ-3', status: 'sent' },
    { nr: 'ohne-b', project_number: null, status: 'draft' },
    { nr: 'angeboten-entwurf', project_number: 'PRJ-2', status: 'draft' },
  ];
  const sortiert = (dir) => {
    const { result } = renderHook(() => useTableSort(
      BELEGE, { status: (b) => statusSortwert(VORGAENGE, b) }, 'status', dir,
    ));
    return result.current.sorted.map((b) => b.nr);
  };

  it('liefert Rang und Belegstatus-Wort', () => {
    expect(statusSortwert(VORGAENGE, BELEGE[1])).toEqual([vorgangRang('bestellt'), 'Freigegeben']);
    expect(statusSortwert({}, BELEGE[0])).toEqual([null, 'Versendet']);
  });

  it('erst der Vorgangsrang, dann der Belegstatus; ohne Vorgang unten', () => {
    expect(sortiert('asc')).toEqual([
      'angeboten-entwurf', 'angeboten-versendet', 'bestellt', 'ohne-b', 'ohne-a',
    ]);
  });

  it('absteigend dreht beide Schlüssel, ohne Vorgang bleibt unten', () => {
    expect(sortiert('desc')).toEqual([
      'bestellt', 'angeboten-versendet', 'angeboten-entwurf', 'ohne-a', 'ohne-b',
    ]);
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
