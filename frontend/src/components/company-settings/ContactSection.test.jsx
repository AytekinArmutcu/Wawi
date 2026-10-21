import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ContactSection } from './ContactSection';

// AGB-Adresse in den Firmendaten (CLAUDE.md §5.5i): steht im Brieftext des
// Angebots-PDFs („gemäß unserer AGB’s (siehe …)“).
describe('ContactSection – AGB-Adresse', () => {
  it('zeigt den gespeicherten Wert und meldet Änderungen', () => {
    const updateField = vi.fn();
    render(<ContactSection formData={{ terms_url: 'www.firma.de/agb.html' }} updateField={updateField} />);
    const feld = screen.getByTestId('company-terms-url');
    expect(feld).toHaveValue('www.firma.de/agb.html');
    expect(screen.getByText('AGB-Adresse')).toBeInTheDocument();
    fireEvent.change(feld, { target: { value: 'https://firma.de/agb' } });
    expect(updateField).toHaveBeenCalledWith('terms_url', 'https://firma.de/agb');
  });

  it('ist ohne Wert leer', () => {
    render(<ContactSection formData={{}} updateField={vi.fn()} />);
    expect(screen.getByTestId('company-terms-url')).toHaveValue('');
  });
});
