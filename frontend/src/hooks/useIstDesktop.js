import { useEffect, useState } from 'react';

// Ab welcher Breite der Seitenrahmen als Desktop gilt (seit 2026-12-02).
//
// Dieselbe Grenze wie Tailwinds `md` (768 px). Darunter wird die
// Seitenleiste zum Overlay hinter einem Menüknopf, und der Kopf stellt das
// Suchfeld in eine eigene Zeile (CLAUDE.md §7, „Schmale Bildschirme“).
//
// Bewusst über JavaScript statt über `hidden md:flex`: App.css steht hinter
// Tailwind und überschreibt `.hidden`, `.flex`, `.p-4` … - eine
// Tailwind-Variante wie `md:flex` verlöre dort gegen `.hidden` (§7, „App.css
// steht hinter Tailwind“). So entscheidet genau eine Stelle, und Vitest kann
// beide Fälle prüfen (happy-dom wertet keine Media Queries in CSS aus).
export const DESKTOP_AB_PX = 768;
export const DESKTOP_ABFRAGE = `(min-width: ${DESKTOP_AB_PX}px)`;

function abfrage() {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return null;
  return window.matchMedia(DESKTOP_ABFRAGE);
}

/**
 * `true` ab 768 px Breite, sonst `false`; folgt Größenänderungen.
 *
 * Ohne `matchMedia` gilt Desktop – so bleibt alles wie vor der Änderung.
 * Der Anfangswert wird synchron gelesen, damit ein Handy die Seitenleiste
 * nicht erst kurz aufgeklappt zeigt.
 */
export function useIstDesktop() {
  const [istDesktop, setIstDesktop] = useState(() => {
    const mql = abfrage();
    return mql ? mql.matches : true;
  });

  useEffect(() => {
    const mql = abfrage();
    if (!mql) return undefined;
    const aendern = () => setIstDesktop(mql.matches);
    aendern();
    if (typeof mql.addEventListener === 'function') {
      mql.addEventListener('change', aendern);
      return () => mql.removeEventListener('change', aendern);
    }
    // Ältere Safari-Versionen kennen nur addListener.
    mql.addListener(aendern);
    return () => mql.removeListener(aendern);
  }, []);

  return istDesktop;
}

export default useIstDesktop;
