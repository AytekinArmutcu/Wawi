import { act, renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DESKTOP_ABFRAGE, useIstDesktop } from './useIstDesktop';

// Ab 768 px Desktop, darunter schmal (CLAUDE.md §7, „Schmale Bildschirme“).

function bildschirm(breite, { alteApi = false } = {}) {
  let aktuell = breite;
  const hoerer = new Set();
  const mql = {
    media: DESKTOP_ABFRAGE,
    get matches() { return aktuell >= 768; },
  };
  if (alteApi) {
    mql.addListener = (f) => hoerer.add(f);
    mql.removeListener = (f) => hoerer.delete(f);
  } else {
    mql.addEventListener = (_typ, f) => hoerer.add(f);
    mql.removeEventListener = (_typ, f) => hoerer.delete(f);
  }
  const abfrage = vi.fn(() => mql);
  vi.stubGlobal('matchMedia', abfrage);
  window.matchMedia = abfrage;
  return {
    abfrage,
    hoerer,
    breite(neu) {
      aktuell = neu;
      act(() => hoerer.forEach((f) => f({ matches: mql.matches })));
    },
  };
}

describe('useIstDesktop', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('fragt genau die md-Grenze von Tailwind ab', () => {
    expect(DESKTOP_ABFRAGE).toBe('(min-width: 768px)');
    const { abfrage } = bildschirm(1440);
    renderHook(() => useIstDesktop());
    expect(abfrage).toHaveBeenCalledWith('(min-width: 768px)');
  });

  it('1440 px: Desktop, 390 px: schmal – schon beim ersten Rendern', () => {
    bildschirm(1440);
    expect(renderHook(() => useIstDesktop()).result.current).toBe(true);
    bildschirm(390);
    // Kein kurzes Aufblitzen der Desktop-Leiste: der Anfangswert ist schon richtig.
    const werte = [];
    renderHook(() => { const w = useIstDesktop(); werte.push(w); return w; });
    expect(werte[0]).toBe(false);
  });

  it('genau 768 px ist Desktop, 767 px nicht', () => {
    bildschirm(768);
    expect(renderHook(() => useIstDesktop()).result.current).toBe(true);
    bildschirm(767);
    expect(renderHook(() => useIstDesktop()).result.current).toBe(false);
  });

  it('folgt einer Größenänderung und meldet sich beim Abbau ab', () => {
    const fenster = bildschirm(1440);
    const { result, unmount } = renderHook(() => useIstDesktop());
    expect(result.current).toBe(true);
    fenster.breite(390);
    expect(result.current).toBe(false);
    fenster.breite(1024);
    expect(result.current).toBe(true);
    unmount();
    expect(fenster.hoerer.size).toBe(0);
  });

  it('ältere Browser mit addListener', () => {
    const fenster = bildschirm(390, { alteApi: true });
    const { result, unmount } = renderHook(() => useIstDesktop());
    expect(result.current).toBe(false);
    fenster.breite(900);
    expect(result.current).toBe(true);
    unmount();
    expect(fenster.hoerer.size).toBe(0);
  });

  it('ohne matchMedia gilt Desktop – alles wie vorher', () => {
    vi.stubGlobal('matchMedia', undefined);
    window.matchMedia = undefined;
    expect(renderHook(() => useIstDesktop()).result.current).toBe(true);
  });
});
