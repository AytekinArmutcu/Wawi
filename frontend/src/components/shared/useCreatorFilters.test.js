import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { bereinigeErstellerFilter, useCreatorFilters } from './useCreatorFilters';

// Ersteller-Filter der Belegübersichten, gemeinsam für alle fünf Listen und
// je Benutzer im Browser gemerkt (CLAUDE.md §5.1a).

const anmelden = (id) => localStorage.setItem('user', JSON.stringify({ id }));
const SCHLUESSEL = (id) => `wawi.erstellerFilter.${id}`;

beforeEach(() => {
  localStorage.clear();
  anmelden('u1');
});
afterEach(() => localStorage.clear());

describe('useCreatorFilters', () => {
  it('ohne Eintrag: nur die eigenen Vorgänge', () => {
    const { result } = renderHook(() => useCreatorFilters());
    expect(result.current[0]).toEqual(['u1']);
    expect(localStorage.getItem(SCHLUESSEL('u1'))).toBeNull();
  });

  it('merkt die Auswahl und zeigt sie nach dem Neuladen wieder', () => {
    const erste = renderHook(() => useCreatorFilters());
    act(() => erste.result.current[1](['u2', 'u3']));
    expect(erste.result.current[0]).toEqual(['u2', 'u3']);
    expect(JSON.parse(localStorage.getItem(SCHLUESSEL('u1')))).toEqual(['u2', 'u3']);
    erste.unmount();

    // Zweite Liste (andere Seite) sieht dieselbe Auswahl.
    const zweite = renderHook(() => useCreatorFilters());
    expect(zweite.result.current[0]).toEqual(['u2', 'u3']);
  });

  it('merkt „Alle Ersteller“ als leere Liste', () => {
    const erste = renderHook(() => useCreatorFilters());
    act(() => erste.result.current[1]([]));
    erste.unmount();
    expect(localStorage.getItem(SCHLUESSEL('u1'))).toBe('[]');
    const zweite = renderHook(() => useCreatorFilters());
    expect(zweite.result.current[0]).toEqual([]);
  });

  it('nimmt auch eine Funktion wie useState', () => {
    const { result } = renderHook(() => useCreatorFilters());
    act(() => result.current[1]((vorher) => [...vorher, 'u2']));
    expect(result.current[0]).toEqual(['u1', 'u2']);
    expect(JSON.parse(localStorage.getItem(SCHLUESSEL('u1')))).toEqual(['u1', 'u2']);
  });

  it.each([
    ['kein JSON', '{kaputt'],
    ['kein Array', '{"a":1}'],
    ['keine Texte', '[1,2]'],
    ['null', 'null'],
  ])('unlesbarer Eintrag (%s): Vorgabe', (_, roh) => {
    localStorage.setItem(SCHLUESSEL('u1'), roh);
    const { result } = renderHook(() => useCreatorFilters());
    expect(result.current[0]).toEqual(['u1']);
  });

  it('getrennt je Benutzer', () => {
    const a = renderHook(() => useCreatorFilters());
    act(() => a.result.current[1]([]));
    a.unmount();

    anmelden('u2');
    const b = renderHook(() => useCreatorFilters());
    expect(b.result.current[0]).toEqual(['u2']);
    act(() => b.result.current[1](['u1']));
    b.unmount();

    anmelden('u1');
    expect(renderHook(() => useCreatorFilters()).result.current[0]).toEqual([]);
    expect(JSON.parse(localStorage.getItem(SCHLUESSEL('u2')))).toEqual(['u1']);
  });

  it('entfernt IDs, die es in der Nutzerliste nicht mehr gibt', () => {
    localStorage.setItem(SCHLUESSEL('u1'), JSON.stringify(['u1', 'weg']));
    const { result, rerender } = renderHook(({ users }) => useCreatorFilters(users), {
      initialProps: { users: [] },
    });
    // Noch nicht geladen: nichts anfassen.
    expect(result.current[0]).toEqual(['u1', 'weg']);

    rerender({ users: [{ id: 'u1' }, { id: 'u2' }] });
    expect(result.current[0]).toEqual(['u1']);
    expect(JSON.parse(localStorage.getItem(SCHLUESSEL('u1')))).toEqual(['u1']);
  });

  it('bleibt nichts übrig, gilt „Alle Ersteller“', () => {
    localStorage.setItem(SCHLUESSEL('u1'), JSON.stringify(['weg']));
    const { result } = renderHook(() => useCreatorFilters([{ id: 'u1' }]));
    expect(result.current[0]).toEqual([]);
  });

  it('ein je Rendern neues Nutzer-Array löst keine Schleife aus', () => {
    let renders = 0;
    const { result, rerender } = renderHook(() => {
      renders += 1;
      return useCreatorFilters([{ id: 'u1' }, { id: 'u2' }]);
    });
    rerender();
    rerender();
    expect(result.current[0]).toEqual(['u1']);
    expect(renders).toBeLessThan(10);
  });

  it('ohne Speicher funktioniert die Auswahl trotzdem', () => {
    const echt = globalThis.localStorage;
    const setItem = vi.fn(() => { throw new Error('voll'); });
    vi.stubGlobal('localStorage', {
      getItem: (k) => echt.getItem(k), setItem, removeItem: () => {}, clear: () => {},
    });
    try {
      const { result } = renderHook(() => useCreatorFilters());
      act(() => result.current[1](['u2']));
      expect(result.current[0]).toEqual(['u2']);
      expect(setItem).toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe('bereinigeErstellerFilter', () => {
  it('gibt dasselbe Array zurück, wenn nichts fehlt', () => {
    const auswahl = ['u1'];
    expect(bereinigeErstellerFilter(auswahl, [{ id: 'u1' }])).toBe(auswahl);
    expect(bereinigeErstellerFilter(auswahl, [])).toBe(auswahl);
    expect(bereinigeErstellerFilter(auswahl, undefined)).toBe(auswahl);
  });
});
