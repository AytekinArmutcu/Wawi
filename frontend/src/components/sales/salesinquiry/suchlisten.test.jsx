import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

// Suchlisten der Verkaufsanfrage (seit 2026-12-01): immer höchstens eine
// offen. Die Listen-Hüllen stoppen den Klick, der Dokument-Handler sah den
// Wechsel von „Kunde suchen“ nach „Produkt suchen“ also nie; per Tab erst
// recht nicht. Jetzt schließt `schliesseAlleListen` beim Betreten eines
// Suchfelds die übrigen.

vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));
vi.mock('../../shared/TemplateFieldsSection', () => ({ default: () => null }));
vi.mock('../../shared/AttachmentUploader', () => ({ default: () => null }));
vi.mock('../../shared/StaffelmengenFeld', () => ({ default: () => null }));
vi.mock('./PositionSpecifications', () => ({ PositionSpecifications: () => null }));

import useSalesInquiries from './useSalesInquiries';
import SalesInquiryFormView from './SalesInquiryFormView';

const client = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/customers/lookup') {
      return Promise.resolve({ data: [{ id: 'k-1', company: 'Alpha GmbH', customer_number: 'K-1', is_active: true }] });
    }
    if (pfad === '/articles/lookup') {
      return Promise.resolve({ data: [{ id: 'a', name: 'Bodenbeutel', is_active: true, variant_count: 0 }] });
    }
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(() => Promise.resolve({ data: {} })),
  put: vi.fn(() => Promise.resolve({ data: {} })),
});

const Seite = ({ apiClient }) => {
  const si = useSalesInquiries({ apiClient, toast: vi.fn() });
  return <SalesInquiryFormView si={si} />;
};

const zeigen = () => render(<MemoryRouter><Seite apiClient={client()} /></MemoryRouter>);

describe('Verkaufsanfrage – nur eine Suchliste offen', () => {
  it('Produkt-Suchfeld betreten schließt die Kundenliste', async () => {
    zeigen();
    const kunde = screen.getByTestId('customer-search-input');
    fireEvent.focus(kunde);
    expect(await screen.findByText('Alpha GmbH')).toBeInTheDocument();

    fireEvent.focus(screen.getByTestId('article-search-0'));
    await waitFor(() => expect(screen.queryByText('Alpha GmbH')).not.toBeInTheDocument());
    // Die eigene Liste geht trotzdem auf.
    expect(await screen.findByTestId('article-option-0-a')).toBeInTheDocument();
  });

  it('Kunden-Suchfeld betreten schließt die Produktliste', async () => {
    zeigen();
    fireEvent.focus(screen.getByTestId('article-search-0'));
    expect(await screen.findByTestId('article-option-0-a')).toBeInTheDocument();

    fireEvent.focus(screen.getByTestId('customer-search-input'));
    await waitFor(() => expect(screen.queryByTestId('article-option-0-a')).not.toBeInTheDocument());
    expect(await screen.findByText('Alpha GmbH')).toBeInTheDocument();
  });

  it('einen Kunden per Klick in die Liste wählen klappt weiter', async () => {
    zeigen();
    const kunde = screen.getByTestId('customer-search-input');
    fireEvent.focus(kunde);
    fireEvent.click(await screen.findByText('Alpha GmbH'));
    await waitFor(() => expect(kunde).toHaveValue('Alpha GmbH'));
    expect(screen.queryByText('#K-1')).not.toBeInTheDocument();
  });

  it('ein Klick ins Leere schließt die offene Liste wie bisher', async () => {
    zeigen();
    fireEvent.focus(screen.getByTestId('customer-search-input'));
    expect(await screen.findByText('Alpha GmbH')).toBeInTheDocument();
    fireEvent.click(document.body);
    await waitFor(() => expect(screen.queryByText('Alpha GmbH')).not.toBeInTheDocument());
  });
});
