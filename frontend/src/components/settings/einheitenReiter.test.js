import { readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

/**
 * Den Reiter „Einheiten“ der Geschäftsregeln gibt es seit 2026-12-09 nicht
 * mehr (Entscheidung des Nutzers). Seine drei Einstellungen – Gewicht
 * (Speicherung), Gewicht (Anzeige), Abmessungen – wurden gespeichert, aber
 * von keiner Stelle gelesen: Gewicht je 1.000 Stück rechnet und druckt das
 * Programm fest in kg, Maße fest in mm. Die Seite behauptete das Gegenteil
 * („wirken sich auf die Anzeige und Berechnung in allen Modulen aus“).
 *
 * Wer die Einheiten wirklich einstellbar macht, baut zuerst die Stellen, die
 * sie lesen – und erst dann wieder eine Einstellung dafür.
 */
const SRC = join(dirname(fileURLToPath(import.meta.url)), '..', '..');

const dateien = (ordner) => readdirSync(ordner).flatMap((name) => {
  const pfad = join(ordner, name);
  if (statSync(pfad).isDirectory()) return name === 'node_modules' ? [] : dateien(pfad);
  return /\.(js|jsx)$/.test(name) && !/\.test\./.test(name) ? [pfad] : [];
});

describe('Geschäftsregeln – kein Reiter „Einheiten“', () => {
  const seite = readFileSync(join(SRC, 'components', 'settings', 'BusinessRulesPage.js'), 'utf8');

  it('die Reiterleiste nennt ihn nicht mehr', () => {
    const leiste = seite.split('const tabs = [')[1].split('];')[0];
    const schluessel = [...leiste.matchAll(/key: '([^']+)'/g)].map((m) => m[1]);
    expect(schluessel).toEqual(['preiskalkulation', 'gewicht', 'einkauf', 'transport', 'nummernkreise', 'datev']);
    expect(seite).not.toContain("activeTab === 'einheiten'");
    expect(seite).not.toContain('unit-settings-section');
    expect(seite).not.toContain('Einheiten-Standards');
  });

  it('die Seite führt die Einstellungen nicht mehr mit (der Server behält, was gespeichert ist)', () => {
    // Nur noch der Hinweis im Kommentar.
    const ohneKommentar = seite.split('\n').filter((z) => !z.trim().startsWith('//')).join('\n');
    expect(ohneKommentar).not.toContain('unit_settings');
    expect(ohneKommentar).not.toMatch(/weight_storage_unit|weight_display_unit|dimension_unit/);
  });

  it('keine andere Stelle im Frontend liest die Einheiten-Einstellungen', () => {
    const leser = dateien(join(SRC))
      .filter((pfad) => /unit_settings|weight_storage_unit|weight_display_unit|dimension_unit/
        .test(readFileSync(pfad, 'utf8').split('\n').filter((z) => !z.trim().startsWith('//')).join('\n')))
      .map((pfad) => relative(SRC, pfad).replace(/\\/g, '/'));
    expect(leser).toEqual([]);
  });
});
