import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

// Die Spalte „Vertreter“ der Verkaufsanfragen las bis 2026-11-25 `u.name`
// (gibt es am Nutzer nicht) und fiel auf die Anfangsbuchstaben der
// E-Mail-Adresse zurück: „AE“ statt „TOA“. Seitdem rechnet sie wie alle
// anderen Übersichten über `utils/vertreterKuerzel` (CLAUDE.md §5.1a).

// Vorgangsstand je Projekt; die Tests unten setzen ihn bei Bedarf.
const VORGAENGE = {};
vi.mock('../../shared/useVorgaenge', () => ({ useVorgaenge: () => VORGAENGE }));

import { InquiryListView } from './InquiryListView';

const NUTZER = [
  // Die Anfangsbuchstaben der Adresse ergäben „AE“, der Name „TOA“.
  { id: 'u1', first_name: 'Torben', last_name: 'Andreas', email: 'anna.eckert@firma.de' },
];

const anfrage = (id, nummer, createdBy) => ({
  id, inquiry_number: nummer, customer_name: 'Kunde GmbH', status: 'draft',
  items: [], created_at: '2026-11-25T10:00:00', created_by: createdBy,
});

const zeige = (anfragen, statusFilter = 'all') => render(
  <MemoryRouter>
    <InquiryListView
      inquiries={anfragen} folders={[]} users={NUTZER}
      searchTerm="" onSearchTermChange={() => {}}
      statusFilter={statusFilter} onStatusFilterChange={() => {}}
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

// Statusfilter über das Wort der Pille (2026-12-01): eine Anfrage, hinter der
// schon ein Angebot steht, heißt „Im Angebot", auch wenn sie selbst „draft" ist.
describe('InquiryListView – Statusfilter', () => {
  const mitProjekt = (id, nummer, projekt) => ({ ...anfrage(id, nummer, 'u1'), project_number: projekt });

  it('filtert über das Wort der Pille und bietet nur vorkommende Wörter an', () => {
    VORGAENGE['PRJ-A'] = 'im_angebot';
    try {
      zeige([mitProjekt('a1', 'VA-1', 'PRJ-A'), mitProjekt('a2', 'VA-2', 'PRJ-B')], 'Im Angebot');
      expect(screen.getByText('VA-1')).toBeInTheDocument();
      expect(screen.queryByText('VA-2')).toBeNull();
      const optionen = [...screen.getByTestId('inquiry-status-filter').options].map((o) => o.textContent);
      expect(optionen).toEqual(['Alle', 'Entwurf', 'Im Angebot']);
      expect(screen.getByTestId('vorgang-badge')).toHaveTextContent('Im Angebot');
    } finally {
      delete VORGAENGE['PRJ-A'];
    }
  });

  it('„Entwurf" trifft die Anfrage, hinter der noch nichts steht', () => {
    VORGAENGE['PRJ-A'] = 'im_angebot';
    try {
      zeige([mitProjekt('a1', 'VA-1', 'PRJ-A'), mitProjekt('a2', 'VA-2', 'PRJ-B')], 'Entwurf');
      expect(screen.queryByText('VA-1')).toBeNull();
      expect(screen.getByText('VA-2')).toBeInTheDocument();
    } finally {
      delete VORGAENGE['PRJ-A'];
    }
  });
});
