import { act, renderHook } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { creatorSortName, useTableSort } from './useTableSort';

// CLAUDE.md 5.1a: klickbare Spaltenkoepfe der Belegübersichten. Leere Werte
// stehen immer unten, in beide Richtungen; Belegnummern sortieren numerisch.

const ZEILEN = [
  { nr: 'ANG-2026-00010', ordner: 'B' },
  { nr: 'ANG-2026-00009', ordner: '' },
  { nr: 'ANG-2026-00100', ordner: 'a' },
  { nr: 'ANG-2026-00011', ordner: null },
];
const ZUGRIFF = { nr: (z) => z.nr, ordner: (z) => z.ordner };

const nummern = (zeilen) => zeilen.map((z) => z.nr.slice(-3));

describe('useTableSort', () => {
  it('ohne Startspalte bleibt die Reihenfolge des Servers', () => {
    const { result } = renderHook(() => useTableSort(ZEILEN, ZUGRIFF));
    expect(result.current.sorted).toBe(ZEILEN);
  });

  it('Belegnummern sortieren numerisch, nicht als Text', () => {
    const { result } = renderHook(() => useTableSort(ZEILEN, ZUGRIFF, 'nr'));
    expect(nummern(result.current.sorted)).toEqual(['009', '010', '011', '100']);
  });

  it('ein zweiter Klick dreht die Richtung, leere Werte bleiben unten', () => {
    const { result } = renderHook(() => useTableSort(ZEILEN, ZUGRIFF));
    act(() => result.current.toggle('ordner'));
    expect(result.current.sorted.map((z) => z.ordner)).toEqual(['a', 'B', '', null]);
    act(() => result.current.toggle('ordner'));
    expect(result.current.dir).toBe('desc');
    expect(result.current.sorted.map((z) => z.ordner)).toEqual(['B', 'a', '', null]);
  });

  it('mehrere Schlüssel: der zweite entscheidet bei Gleichstand, leer je Stelle unten', () => {
    const zeilen = [
      { id: 'a', k: [2, 'x'] }, { id: 'b', k: [null, 'a'] }, { id: 'c', k: [1, 'z'] },
      { id: 'd', k: [2, ''] }, { id: 'e', k: [1, 'y'] },
    ];
    const { result } = renderHook(() => useTableSort(zeilen, { k: (z) => z.k }, 'k'));
    expect(result.current.sorted.map((z) => z.id)).toEqual(['e', 'c', 'a', 'd', 'b']);
    act(() => result.current.toggle('k'));
    expect(result.current.sorted.map((z) => z.id)).toEqual(['a', 'd', 'c', 'e', 'b']);
  });

  it('eine neue Spalte beginnt aufsteigend', () => {
    const { result } = renderHook(() => useTableSort(ZEILEN, ZUGRIFF, 'ordner', 'desc'));
    act(() => result.current.toggle('nr'));
    expect(result.current.key).toBe('nr');
    expect(result.current.dir).toBe('asc');
  });
});

describe('creatorSortName', () => {
  const NUTZER = [
    { id: 'u1', first_name: 'Anna', last_name: 'Zander' },
    { id: 'u2', email: 'ohne-name@example.com' },
  ];

  it('sortiert nach Nachname, ohne Namen nach Adresse, Unbekanntes leer', () => {
    expect(creatorSortName(NUTZER, 'u1')).toBe('Zander Anna');
    expect(creatorSortName(NUTZER, 'u2')).toBe('ohne-name@example.com');
    expect(creatorSortName(NUTZER, 'gibt-es-nicht')).toBe('');
  });
});
