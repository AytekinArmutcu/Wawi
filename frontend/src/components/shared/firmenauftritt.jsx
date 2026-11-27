import React, { useEffect, useState } from 'react';
import apiClient from '../../utils/apiClient';

// Firmenname und Logo im Rahmen der Anwendung (seit 2026-11-27).
//
// Seitenleiste, Anmeldung und Startseite zeigen das unter Einstellungen →
// Unternehmen hochgeladene Logo und den Firmennamen. Beides kommt aus
// `GET /public/branding`, das ohne Anmeldung antwortet - die Anmeldeseite
// braucht es vor dem Login. Das Logo kommt als data-URL (`data:image/…`):
// in `<img src="data:…">` läuft auch bei einem SVG kein Skript.
//
// Geladen wird **einmal je Seitenaufruf**: alle eingebundenen Hooks teilen
// sich eine Promise. `firmenauftrittNeuLaden()` lädt nach dem Speichern der
// Firmendaten neu und benachrichtigt alle Hooks, damit Name und Logo ohne
// Neuladen der Seite wechseln.

const LEER = Object.freeze({ name: null, logo: null });

let stand = null;      // zuletzt geladener Stand, null = noch nie geladen
let laufend = null;    // die geteilte Promise des laufenden bzw. letzten Abrufs
let generation = 0;    // ein älterer Abruf überschreibt nie einen neueren
const abonnenten = new Set();

function auswerten(data) {
  const name = typeof data?.company_name === 'string' ? data.company_name.trim() : '';
  const logo = typeof data?.logo_data === 'string' && data.logo_data.startsWith('data:image/')
    ? data.logo_data : null;
  return { name: name || null, logo };
}

function laden() {
  if (laufend) return laufend;
  const meine = ++generation;
  laufend = apiClient.get('/public/branding')
    .then(({ data }) => auswerten(data))
    .catch(() => {
      // Reine Zierde: ohne Antwort bleiben Standardzeichen und „Business
      // Central“. Kein Toast - das darf keine Seite stören, auch nicht die
      // Anmeldung.
      return LEER;
    })
    .then((neu) => {
      if (meine === generation) {
        stand = neu;
        abonnenten.forEach((melden) => melden(neu));
      }
      return stand || neu;
    });
  return laufend;
}

/** Lädt Name und Logo neu (nach dem Speichern der Firmendaten). */
export function firmenauftrittNeuLaden() {
  laufend = null;
  return laden();
}

/** `{ name, logo }` der eigenen Firma, beide `null`, solange nichts hinterlegt ist. */
export function useFirmenauftritt() {
  const [wert, setWert] = useState(() => stand || LEER);
  useEffect(() => {
    abonnenten.add(setWert);
    if (stand) setWert(stand);
    laden();
    return () => { abonnenten.delete(setWert); };
  }, []);
  return wert;
}

/**
 * Seitenverhältnis (Breite / Höhe) eines Logos, `null` solange unbekannt oder
 * ohne Eigengröße (etwa ein SVG ohne width/height). Die Seitenleiste stellt
 * danach um: ein breites Logo trägt den Namen meist selbst, ein etwa
 * quadratisches Bildzeichen bekommt den Namen daneben.
 */
export function useLogoSeitenverhaeltnis(logo) {
  const [verhaeltnis, setVerhaeltnis] = useState(null);
  useEffect(() => {
    setVerhaeltnis(null);
    if (!logo) return undefined;
    let aktiv = true;
    const bild = new Image();
    bild.onload = () => {
      if (aktiv && bild.naturalWidth > 0 && bild.naturalHeight > 0) {
        setVerhaeltnis(bild.naturalWidth / bild.naturalHeight);
      }
    };
    bild.src = logo;
    return () => { aktiv = false; };
  }, [logo]);
  return verhaeltnis;
}

/** Bis zu diesem Seitenverhältnis gilt ein Logo als Bildzeichen (Name daneben). */
export const BILDZEICHEN_BIS = 1.5;

/** Das Standardzeichen „Folienlagen“ in der Markenfarbe, wie das Favicon. */
export function Markenzeichen({ className = '', ...rest }) {
  return (
    <svg
      viewBox="0 0 64 64"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
      focusable="false"
      {...rest}
    >
      <rect width="64" height="64" rx="14" fill="#86154B" />
      <g fill="none" stroke="#fff" strokeWidth="5" strokeLinejoin="round" strokeLinecap="round">
        <path d="M32 13 L51 23 L32 33 L13 23 Z" />
        <path d="M13 32 L32 42 L51 32" />
        <path d="M13 41 L32 51 L51 41" />
      </g>
    </svg>
  );
}

/**
 * Das Firmenlogo, ohne Logo (oder wenn es sich nicht laden lässt) das
 * Standardzeichen. `className` gilt für das Bild, `fallbackClassName` für das
 * Zeichen; weitere Props (etwa `data-testid`) gehen an das gezeigte Element.
 */
export function Firmenlogo({ logo, className = '', fallbackClassName = '', alt = 'Firmenlogo', ...rest }) {
  // Gemerkt wird, *welches* Logo scheiterte: ein neues bekommt seine Chance.
  const [kaputt, setKaputt] = useState(null);
  if (!logo || kaputt === logo) {
    return <Markenzeichen className={fallbackClassName} {...rest} />;
  }
  return (
    <img
      src={logo}
      alt={alt}
      className={`object-contain ${className}`.trim()}
      onError={() => setKaputt(logo)}
      {...rest}
    />
  );
}
