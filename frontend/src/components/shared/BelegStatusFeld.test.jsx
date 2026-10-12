import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { BelegStatus } from './BelegStatusFeld';
import { FORM } from './StatusBadge';
import { TON, statusKlasse, vorgangKlasse } from './belegStatus';

// Variante B (2026-10-13): die Pille ist der Vorgangsstand, der Belegstatus
// steht klein darunter. Ohne Vorgangsstand bleibt es beim Belegstatus.

describe('BelegStatus', () => {
  it('mit Stufe: Pille zeigt den Vorgang, darunter Belegart und Status klein', () => {
    render(<BelegStatus status="sent" stufe="bestellt" belegart="Angebot" projekt="PRJ-1" />);
    const pille = screen.getByTestId('vorgang-badge');
    expect(pille.textContent).toBe('Bestellt');
    expect(pille.className).toContain(vorgangKlasse('bestellt'));
    expect(pille.title).toContain('PRJ-1');
    expect(pille.title).toContain('Angebot Versendet');
    expect(screen.getByTestId('belegstatus-zeile').textContent).toBe('Angebot versendet');
  });

  it('auch bei gleichem Wort steht die Zeile darunter', () => {
    render(<BelegStatus status="ordered" stufe="bestellt" belegart="Bestellung" />);
    expect(screen.getByTestId('belegstatus-zeile').textContent).toBe('Bestellung bestellt');
  });

  it('nur der erste Buchstabe wird klein', () => {
    render(<BelegStatus status="in_review" stufe="angefragt" belegart="Anfrage" />);
    expect(screen.getByTestId('belegstatus-zeile').textContent).toBe('Anfrage in Prüfung');
  });

  it('ohne Stufe: Pille zeigt den Belegstatus, keine Zeile', () => {
    render(<BelegStatus status="approved" belegart="Angebot" />);
    const pille = screen.getByTestId('status-badge');
    expect(pille.textContent).toBe('Freigegeben');
    expect(pille.className).toContain(statusKlasse('approved'));
    expect(screen.queryByTestId('belegstatus-zeile')).toBeNull();
    expect(screen.queryByTestId('vorgang-badge')).toBeNull();
  });

  it('ein unbekannter Belegstatus steht grau mit seinem Schlüssel da', () => {
    render(<BelegStatus status="irgendwas" />);
    const pille = screen.getByTestId('status-badge');
    expect(pille.textContent).toBe('irgendwas');
    expect(pille.className).toContain(TON.entwurf);
  });

  it('nur mit Stufe (Projektfenster): Pille ohne Zeile', () => {
    render(<BelegStatus stufe="bezahlt" projekt="PRJ-7" />);
    expect(screen.getByTestId('vorgang-badge').textContent).toBe('Bezahlt');
    expect(screen.queryByTestId('belegstatus-zeile')).toBeNull();
  });

  it('ohne Stufe und ohne Status: nichts', () => {
    const { container } = render(<BelegStatus />);
    expect(container).toBeEmptyDOMElement();
  });

  it('form="detail" nimmt die Detail-Klassen, testId überschreibt die Vorgabe', () => {
    render(<BelegStatus status="sent" stufe="angeboten" form="detail" testId="quote-status" />);
    const pille = screen.getByTestId('quote-status');
    expect(pille.className).toContain(FORM.detail);
    expect(pille.className).not.toContain(FORM.liste);
  });
});
