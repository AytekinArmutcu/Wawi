import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { BelegStatus } from './BelegStatusFeld';
import { FORM } from './StatusBadge';
import { TON, statusKlasse, vorgangKlasse } from './belegStatus';

// Eine Pille je Beleg (2026-12-01): der vorderste Beleg zeigt seinen eigenen
// Status, die Belege davor die Stufe des Vorgangs. Keine Zeile darunter.

describe('BelegStatus', () => {
  it('Vorgang über den Beleg hinaus: die Pille zeigt die Stufe, der Tooltip den eigenen Status', () => {
    const { container } = render(
      <BelegStatus status="approved" stufe="in_bestellung" belegart="Angebot" projekt="PRJ-1" />,
    );
    const pille = screen.getByTestId('vorgang-badge');
    expect(pille.textContent).toBe('In Bestellung');
    expect(pille.className).toContain(vorgangKlasse('in_bestellung'));
    expect(pille.title).toContain('PRJ-1');
    expect(pille.title).toContain('dieser Beleg: Angebot Freigegeben');
    expect(container.children).toHaveLength(1);
    expect(screen.queryByTestId('belegstatus-zeile')).toBeNull();
  });

  it('der vorderste Beleg zeigt seinen eigenen Status', () => {
    render(<BelegStatus status="ordered" stufe="in_bestellung" belegart="Bestellung" projekt="PRJ-2" />);
    const pille = screen.getByTestId('status-badge');
    expect(pille.textContent).toBe('Bestellt');
    expect(pille.className).toContain(statusKlasse('ordered'));
    expect(pille.title).toBe('Projekt PRJ-2');
    expect(screen.queryByTestId('vorgang-badge')).toBeNull();
    expect(screen.queryByTestId('belegstatus-zeile')).toBeNull();
  });

  it('pending steht in der Pille als „Entwurf" (grau)', () => {
    render(<BelegStatus status="pending" stufe="im_einkauf" belegart="Einkaufsanfrage" />);
    const pille = screen.getByTestId('status-badge');
    expect(pille.textContent).toBe('Entwurf');
    expect(pille.className).toContain(TON.entwurf);
  });

  it('Bestellung delivered: „Angeliefert", beim Kunden die Stufe „Geliefert"', () => {
    const { unmount } = render(
      <BelegStatus status="delivered" stufe="in_bestellung" belegart="Bestellung" />,
    );
    expect(screen.getByTestId('status-badge').textContent).toBe('Angeliefert');
    unmount();
    render(<BelegStatus status="delivered" stufe="geliefert" belegart="Bestellung" projekt="PRJ-3" />);
    const pille = screen.getByTestId('vorgang-badge');
    expect(pille.textContent).toBe('Geliefert');
    expect(pille.title).toContain('dieser Beleg: Bestellung Angeliefert');
  });

  it('ohne Stufe: Pille zeigt den Belegstatus, ohne Projekt kein Tooltip', () => {
    render(<BelegStatus status="approved" belegart="Angebot" />);
    const pille = screen.getByTestId('status-badge');
    expect(pille.textContent).toBe('Freigegeben');
    expect(pille.className).toContain(statusKlasse('approved'));
    expect(pille.hasAttribute('title')).toBe(false);
    expect(screen.queryByTestId('vorgang-badge')).toBeNull();
  });

  it('ein eigener Endstand gewinnt gegen den Vorgang', () => {
    render(<BelegStatus status="rejected" stufe="in_bestellung" belegart="Angebot" />);
    expect(screen.getByTestId('status-badge').textContent).toBe('Abgelehnt');
  });

  it('ein unbekannter Belegstatus steht grau mit seinem Schlüssel da', () => {
    render(<BelegStatus status="irgendwas" />);
    const pille = screen.getByTestId('status-badge');
    expect(pille.textContent).toBe('irgendwas');
    expect(pille.className).toContain(TON.entwurf);
  });

  it('nur mit Stufe (Projektfenster): die Stufe, Tooltip ohne Belegangabe', () => {
    render(<BelegStatus stufe="bezahlt" projekt="PRJ-7" />);
    const pille = screen.getByTestId('vorgang-badge');
    expect(pille.textContent).toBe('Bezahlt');
    expect(pille.title).toBe('Stand des ganzen Vorgangs (Projekt PRJ-7)');
  });

  it('ohne Stufe und ohne Status: nichts', () => {
    const { container } = render(<BelegStatus />);
    expect(container).toBeEmptyDOMElement();
  });

  it('form="detail" nimmt die Detail-Klassen, testId überschreibt die Vorgabe', () => {
    render(<BelegStatus status="sent" stufe="in_bestellung" belegart="Angebot" form="detail" testId="quote-status" />);
    const pille = screen.getByTestId('quote-status');
    expect(pille.textContent).toBe('In Bestellung');
    expect(pille.className).toContain(FORM.detail);
    expect(pille.className).not.toContain(FORM.liste);
  });
});
