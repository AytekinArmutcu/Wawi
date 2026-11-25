import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

// Die Spalte „Vertreter“ der Verkaufsanfragen las bis 2026-11-25 `u.name`
// (gibt es am Nutzer nicht) und fiel auf die Anfangsbuchstaben der
// E-Mail-Adresse zurück: „AE“ statt „TOA“. Seitdem rechnet sie wie alle
// anderen Übersichten über `utils/vertreterKuerzel` (CLAUDE.md §5.1a).

vi.mock('../../shared/useVorgaenge', () => ({ useVorgaenge: () => ({}) }));

import { InquiryListView } from './InquiryListView';

const NUTZER = [
  // Die Anfangsbuchstaben der Adresse ergäben „AE“, der Name „TOA“.
  { id: 'u1', first_name: 'Torben', last_name: 'Andreas', email: 'anna.eckert@firma.de' },
];

const anfrage = (id, nummer, createdBy) => ({
  id, inquiry_number: nummer, customer_name: 'Kunde GmbH', status: 'draft',
  items: [], created_at: '2026-11-25T10:00:00', created_by: createdBy,
});

const zeige = (anfragen) => render(
  <MemoryRouter>
    <InquiryListView
      inquiries={anfragen} folders={[]} users={NUTZER}
      searchTerm="" onSearchTermChange={() => {}}
      statusFilter="all" onStatusFilterChange={() => {}}
      creatorFilters={[]} onCreatorFiltersChange={() => {}}
      selectedFolder="all" onSelectedFolderChange={() => {}}
      onDeleteFolder={() => {}} onAssignToFolder={() => {}}
      onNewInquiry={() => {}}
    />
  </MemoryRouter>,
);

describe('InquiryListView – Vertreter-Kürzel', () => {
  it('zeigt das Kürzel aus dem Namen, nicht aus der Adresse', () => {
    zeige([anfrage('a1', 'VA-2026-00001', 'u1')]);
    expect(screen.getByTestId('vertreter-badge')).toHaveTextContent(/^TOA$/);
  });

  it('zeigt für einen unbekannten Nutzer „–“', () => {
    zeige([anfrage('a2', 'VA-2026-00002', 'weg')]);
    expect(screen.getByTestId('vertreter-badge')).toHaveTextContent(/^–$/);
  });
});
