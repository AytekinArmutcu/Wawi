import { readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

/**
 * Alle Dialoge, die eine Mail verschicken, haben EINE Breite (seit
 * 2026-12-09, Wunsch des Nutzers): die Klasse `versand-dialog` aus `App.css`,
 * 72rem. Vorher 550 bis 896 px, je Dialog anders.
 *
 * Der Sucher unten findet auch einen sechsten Versand-Dialog, der später
 * dazukommt und die Klasse vergisst.
 */
const SRC = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const lesen = (pfad) => readFileSync(join(SRC, pfad), 'utf8');

const DIALOGE = [
  'components/purchase/inquiry/PurchaseInquiryEmailModal.js',
  'components/sales/quote/EmailModal.js',
  'components/purchase/purchase-order-detail/EmailModal.js',
  'components/accounting/modals/EmailModal.js',
  'components/warehouse/deviation/DeviationEmailModal.js',
];

const dateien = (ordner) => readdirSync(ordner).flatMap((name) => {
  const pfad = join(ordner, name);
  if (statSync(pfad).isDirectory()) return name === 'node_modules' ? [] : dateien(pfad);
  return /\.(js|jsx)$/.test(name) && !/\.test\./.test(name) ? [pfad] : [];
});

describe('Versand-Dialoge – eine gemeinsame Breite', () => {
  it('die Regel steht in App.css: 72rem, auch ohne .modal', () => {
    const css = lesen('App.css');
    const regel = css.split('.versand-dialog,')[1]?.split('}')[0] || '';
    expect(regel).toContain('.modal.versand-dialog');
    expect(regel).toContain('max-width: 72rem;');
    // Die Mailvorschau ist höher, aber nie höher als das Fenster hergibt.
    expect(css).toMatch(/\.versand-vorschau\s*{\s*height:\s*min\(36rem,\s*60vh\);/);
  });

  it.each(DIALOGE)('%s nutzt die gemeinsame Breite', (pfad) => {
    const quelle = lesen(pfad);
    expect(quelle).toContain('versand-dialog');
    // Keine eigene Breite mehr am Dialog selbst.
    const wurzel = quelle.split('versand-dialog')[0].split('\n').pop()
      + quelle.split('versand-dialog')[1].split('\n')[0];
    expect(wurzel).not.toMatch(/max-w-(xl|2xl|3xl|4xl|5xl)|maxWidth/);
  });

  it('die Mailvorschau nutzt die gemeinsame Höhe', () => {
    const quelle = lesen('components/shared/EmailPreviewPanel.jsx');
    expect(quelle).toContain('versand-vorschau');
    expect(quelle).not.toContain('h-72');
  });

  it('jeder Dialog mit „E-Mail senden“ steht in der Liste', () => {
    // Ein Versand-Dialog: eine Komponente mit eigenem Overlay, die einen
    // send-email-Endpunkt ruft.
    const gefunden = dateien(join(SRC, 'components'))
      .filter((pfad) => {
        const quelle = readFileSync(pfad, 'utf8');
        const overlay = quelle.includes('modal-overlay') || quelle.includes('fixed inset-0');
        return overlay && /send-email|deviation-email['`"/]/.test(quelle);
      })
      .map((pfad) => relative(SRC, pfad).replace(/\\/g, '/'))
      .sort();
    expect(gefunden).toEqual([...DIALOGE].sort());
  });
});
