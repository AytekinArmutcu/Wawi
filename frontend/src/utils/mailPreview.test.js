import DOMPurify from 'dompurify';
import { describe, expect, it } from 'vitest';
import { sanitizeMailPreview } from './mailPreview';

// Das Logo der Einkaufssignatur steht in der Vorschau als data:-URI
// (`email_service.vorschau_mit_logo`, CLAUDE.md §5.9c) – ein cid: kann der
// Browser nicht auflösen. DOMPurify lässt data: an <img> in der
// Standardeinstellung stehen (DATA_URI_TAGS); das gilt für die Vorschau im
// iframe (`EmailPreviewPanel`) wie für die strengere Inline-Säuberung.
// WHOLE_DOCUMENT, wie es das iframe nutzt, läuft unter happy-dom nicht und
// wird deshalb hier ohne geprüft – die Regel für data: ist dieselbe.

const LOGO = 'data:image/png;base64,iVBORw0KGgo=';
const SIGNATUR = `<table><tr><td><img src="${LOGO}" alt="Logo" width="78"></td></tr></table>`;

describe('Logo als data:-URI in der Vorschau', () => {
  it('übersteht DOMPurify in der Standardeinstellung', () => {
    expect(DOMPurify.sanitize(SIGNATUR)).toContain(`src="${LOGO}"`);
  });

  it('übersteht sanitizeMailPreview', () => {
    expect(sanitizeMailPreview(SIGNATUR)).toContain(`src="${LOGO}"`);
  });

  it('ein data:-Link bleibt trotzdem draußen', () => {
    const html = sanitizeMailPreview('<a href="data:text/html;base64,PHNjcmlwdD4=">x</a>');
    expect(html).not.toContain('data:');
  });
});
