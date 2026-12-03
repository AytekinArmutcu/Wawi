import { readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

// Seit 2026-12-03 (CLAUDE.md §7, „App.css steht hinter Tailwind“):
// tailwind.config.js liest die Farben als `hsl(var(--primary))`, index.css
// setzt dafür HSL-Tripel („331.3 72.9% 30.4%“). App.css lädt danach und
// setzte bis dahin `--primary`, `--secondary` und `--accent` als Hex-Wert.
// `hsl(#86154B)` ist ungültig, also war jede Klasse wie `bg-primary`,
// `focus:bg-accent` oder `bg-secondary` durchsichtig – sichtbar zuerst am
// Kürzel-Kreis in Kopf und Seitenleiste (weiße Schrift auf nichts).

const SRC = dirname(fileURLToPath(import.meta.url));
const lies = (pfad) => readFileSync(join(SRC, pfad), 'utf8');

const appCss = lies('App.css');
const indexCss = lies('index.css');
const tailwind = lies('../tailwind.config.js');

const MARKENFARBE = '#86154b';

const ohneKommentare = (css) => css.replace(/\/\*[\s\S]*?\*\//g, '');
const definiert = (css) => new Set(
  [...ohneKommentare(css).matchAll(/(?:^|[{;\s])(--[a-z0-9-]+)\s*:/gi)].map((m) => m[1]),
);
const benutzt = (text) => new Set(
  [...ohneKommentare(text).matchAll(/var\(\s*(--[a-z0-9-]+)/gi)].map((m) => m[1]),
);

// Der erste :root-Block in index.css (hell, nicht .dark).
function wertInRoot(css, name) {
  const block = ohneKommentare(css).match(/:root\s*{([^}]*)}/);
  expect(block, ':root-Block in index.css').toBeTruthy();
  const treffer = block[1].match(new RegExp(`${name}\\s*:\\s*([^;]+);`));
  return treffer ? treffer[1].trim() : null;
}

function hslZuHex(tripel) {
  const [h, s, l] = tripel.replace(/%/g, '').split(/\s+/).map(Number);
  const c = (1 - Math.abs(2 * (l / 100) - 1)) * (s / 100);
  const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
  const m = l / 100 - c / 2;
  const [r, g, b] = h < 60 ? [c, x, 0] : h < 120 ? [x, c, 0] : h < 180 ? [0, c, x]
    : h < 240 ? [0, x, c] : h < 300 ? [x, 0, c] : [c, 0, x];
  return `#${[r, g, b].map((v) => Math.round((v + m) * 255).toString(16).padStart(2, '0')).join('')}`;
}

function quelldateien(ordner) {
  return readdirSync(ordner).flatMap((name) => {
    const pfad = join(ordner, name);
    if (statSync(pfad).isDirectory()) return quelldateien(pfad);
    return /\.(js|jsx)$/.test(name) && !/\.test\./.test(name) ? [pfad] : [];
  });
}

describe('Farbvariablen – App.css überschreibt keine Tailwind-Variable', () => {
  it('App.css setzt keine Variable, die tailwind.config.js oder index.css führt', () => {
    const verboten = new Set([...benutzt(tailwind), ...definiert(indexCss)]);
    expect(verboten.has('--primary')).toBe(true); // der Sucher sieht sie überhaupt
    const doppelt = [...definiert(appCss)].filter((name) => verboten.has(name));
    expect(doppelt).toEqual([]);
  });

  it('App.css benutzt nur Variablen, die sie selbst setzt', () => {
    // Sonst läse eine Regel dort ein HSL-Tripel aus index.css als Farbe.
    const eigene = definiert(appCss);
    const fremd = [...benutzt(appCss)].filter((name) => !eigene.has(name));
    expect(fremd).toEqual([]);
  });

  it('App.css definiert keine Tailwind-Farbklasse der Themenfarben', () => {
    // `.text-primary` in App.css stand hinter Tailwind und überschrieb
    // dessen Klasse; die Farbe liefert Tailwind selbst.
    // Themenfarben: `name: 'hsl(var(--…))'` oder `name: { DEFAULT: 'hsl(var(--…))' }`.
    const farben = [...ohneKommentare(tailwind)
      .matchAll(/^\s*([a-z]+)\s*:\s*(?:'hsl\(var|{\s*DEFAULT\s*:\s*'hsl\(var)/gm)]
      .map((m) => m[1]);
    expect(farben).toContain('primary');
    const muster = new RegExp(`\\.(?:bg|text|border|ring|fill|stroke)-(?:${farben.join('|')})\\b`);
    const treffer = ohneKommentare(appCss).split('\n').filter((z) => muster.test(z));
    expect(treffer).toEqual([]);
  });

  it('--primary in index.css ist die Markenfarbe (CLAUDE.md §11)', () => {
    const tripel = wertInRoot(indexCss, '--primary');
    expect(tripel).toMatch(/^[\d.]+\s+[\d.]+%\s+[\d.]+%$/);
    expect(hslZuHex(tripel)).toBe(MARKENFARBE);
    expect(appCss.match(/--brand\s*:\s*(#[0-9a-f]{6})/i)?.[1].toLowerCase()).toBe(MARKENFARBE);
  });
});

describe('Farbvariablen – keine Deckkraft-Klasse an einer HSL-Variablen', () => {
  it('bg-opacity-* steht nie neben bg-primary & Co.', () => {
    // `hsl(var(--primary))` kennt `--tw-bg-opacity` nicht; `bg-opacity-10`
    // wirkt dort nicht, die Fläche wird voll. Richtig ist `bg-primary/10`.
    const farbe = '(?:primary|secondary|accent|muted|destructive|card|popover|background|foreground)';
    const muster = new RegExp(
      `\\bbg-${farbe}(?![-/\\w])[^"'\`]*\\bbg-opacity-\\d+|\\bbg-opacity-\\d+[^"'\`]*\\bbg-${farbe}(?![-/\\w])`,
    );
    const treffer = quelldateien(join(SRC, 'components'))
      .filter((pfad) => muster.test(readFileSync(pfad, 'utf8')))
      .map((pfad) => relative(SRC, pfad));
    expect(treffer).toEqual([]);
  });
});
