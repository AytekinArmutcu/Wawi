import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

// Seit 2026-12-01 (CLAUDE.md §7, „<main> ist positioniert“): Der
// Scroll-Kasten des Seitenrahmens muss positioniert sein. Sonst hängen die
// unsichtbaren Radix-Hilfsfelder (Checkbox, Switch, Select, alle
// `position: absolute`) an der ganzen Seite, verlängern sie, und es entstehen
// zwei Scrollbalken. App.js zu rendern zöge Router, Anmeldung und alle Seiten
// nach; geprüft wird deshalb der Quelltext.
const quelle = readFileSync(join(dirname(fileURLToPath(import.meta.url)), 'App.js'), 'utf8');

describe('Seitenrahmen – <main> ist positioniert', () => {
  it('<main> trägt die Klasse relative', () => {
    const zeile = quelle.split('\n').find((z) => /<main\s/.test(z));
    expect(zeile).toBeTruthy();
    expect(zeile).toMatch(/className="[^"]*\brelative\b[^"]*"/);
    expect(zeile).toMatch(/overflow-y-auto/);
  });
});
