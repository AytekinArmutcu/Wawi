import { readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

/**
 * Auswahlfelder mit abgeschnittenem Text (bis 2026-12-09, vom Nutzer gemeldet).
 *
 * `.form-input` (App.css) gibt jedem Feld 12 px Innenabstand oben und unten.
 * Zwölf Auswahlfelder trugen dazu eine feste Höhe von 32 oder 36 px (`h-8`,
 * `h-9`): für den Text blieben 6 bis 10 px, der Browser schnitt ihn ab, und
 * der gewählte Wert war nicht zu lesen – Geschäftsregeln (der inzwischen
 * entfernte Reiter „Einheiten“, Gewichtsformel-Zuordnung, Längenzuschläge),
 * Gewichtsformel am Produkt,
 * Kategorie der Notiz- und Bestellvorlagen, Zahlungsbedingungen am Beleg.
 *
 * Regel seitdem: Ein `<select>` mit `form-input` trägt entweder KEINE feste
 * Höhe oder die Klasse `form-input-flach` (ohne Innenabstand oben und unten,
 * für eine Zeile mit flachen Eingabefeldern).
 */
const SRC = join(dirname(fileURLToPath(import.meta.url)), '..', '..');

const dateien = (ordner) => readdirSync(ordner).flatMap((name) => {
  const pfad = join(ordner, name);
  if (statSync(pfad).isDirectory()) return name === 'node_modules' ? [] : dateien(pfad);
  return /\.(js|jsx)$/.test(name) && !/\.test\./.test(name) ? [pfad] : [];
});

/** Die Klassen jedes `<select>` einer Datei (erstes `className="…"` im Tag). */
const auswahlfelder = (quelle) => {
  const funde = [];
  const muster = /<select\b/g;
  let m = muster.exec(quelle);
  while (m) {
    const tag = quelle.slice(m.index, m.index + 600);
    const klasse = /className="([^"]*)"/.exec(tag);
    if (klasse) {
      funde.push({ klassen: klasse[1], zeile: quelle.slice(0, m.index).split('\n').length });
    }
    m = muster.exec(quelle);
  }
  return funde;
};

const FESTE_HOEHE = /(^|\s)h-(\d+|\[[^\]]+\])(\s|$)/;

describe('Auswahlfelder – der gewählte Wert ist lesbar', () => {
  it('die flache Variante nimmt den Innenabstand oben und unten weg', () => {
    const css = readFileSync(join(SRC, 'App.css'), 'utf8');
    const regel = css.split('.form-input.form-input-flach {')[1]?.split('}')[0] || '';
    expect(regel).toContain('padding-top: 0;');
    expect(regel).toContain('padding-bottom: 0;');
    // Die Grundregel, gegen die sie hilft.
    expect(css.split('.form-input {')[1].split('}')[0]).toContain('padding: 0.75rem;');
  });

  it('kein Auswahlfeld mit form-input trägt eine feste Höhe ohne die flache Variante', () => {
    const verstoesse = [];
    let geprueft = 0;
    dateien(join(SRC, 'components')).forEach((pfad) => {
      auswahlfelder(readFileSync(pfad, 'utf8')).forEach(({ klassen, zeile }) => {
        if (!/(^|\s)form-input(\s|$)/.test(klassen)) return;
        geprueft += 1;
        if (FESTE_HOEHE.test(klassen) && !/(^|\s)form-input-flach(\s|$)/.test(klassen)) {
          verstoesse.push(`${relative(SRC, pfad).replace(/\\/g, '/')}:${zeile}  ${klassen}`);
        }
      });
    });
    // Der Sucher sieht die Felder wirklich (sonst wäre er still grün).
    expect(geprueft).toBeGreaterThan(40);
    expect(verstoesse).toEqual([]);
  });

  it('der Sucher erkennt den alten Fehler', () => {
    const alt = '<select className="form-input text-sm h-9 w-full" value={x}>';
    const [feld] = auswahlfelder(alt);
    expect(FESTE_HOEHE.test(feld.klassen)).toBe(true);
    expect(FESTE_HOEHE.test('form-input text-sm w-72')).toBe(false);   // Breite zählt nicht
    expect(FESTE_HOEHE.test('form-input max-h-40 min-h-8')).toBe(false);
  });

  it.each([
    // Drei weitere standen im Reiter „Einheiten“, den es seit 2026-12-09 nicht mehr gibt.
    ['components/settings/BusinessRulesPage.js', 3, 0],
    ['components/article-detail/WeightAssignmentCard.jsx', 1, 0],
    ['components/shared/DeliveryAddressBlock.js', 1, 0],
    ['components/purchase/purchase-order-detail/TemplateManagerModal.js', 2, 2],
    ['components/sales/quote/NoteTemplateManager.js', 2, 2],
  ])('%s: %i Auswahlfelder, davon %i flach', (pfad, anzahl, flach) => {
    const felder = auswahlfelder(readFileSync(join(SRC, pfad), 'utf8'))
      .filter(({ klassen }) => /(^|\s)form-input(\s|$)/.test(klassen));
    expect(felder.length).toBeGreaterThanOrEqual(anzahl);
    expect(felder.filter(({ klassen }) => klassen.includes('form-input-flach')).length).toBe(flach);
    felder.filter(({ klassen }) => !klassen.includes('form-input-flach'))
      .forEach(({ klassen }) => expect(FESTE_HOEHE.test(klassen)).toBe(false));
  });
});
