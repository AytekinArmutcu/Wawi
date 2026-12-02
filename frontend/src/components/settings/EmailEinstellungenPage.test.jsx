import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import EmailEinstellungenPage from './EmailEinstellungenPage';

// Einstellungen → E-Mail: Anlagen, Signaturen und Mailserver als Reiter, der Reiter steht
// in der URL, ein besuchter Reiter bleibt eingehängt (ungespeicherte
// Änderungen überleben den Wechsel).

const eingehaengt = { anlagen: 0, signaturen: 0, mailserver: 0 };

vi.mock('./EmailAttachmentsPage', async () => {
  const { useEffect } = await import('react');
  return {
    default: function AnlagenAttrappe({ eingebettet }) {
      useEffect(() => { eingehaengt.anlagen += 1; }, []);
      return <input aria-label="Anlagen-Feld" data-eingebettet={String(!!eingebettet)} />;
    },
  };
});
vi.mock('./MailSignaturenPage', async () => {
  const { useEffect } = await import('react');
  return {
    default: function SignaturenAttrappe({ eingebettet, user }) {
      useEffect(() => { eingehaengt.signaturen += 1; }, []);
      return (
        <input
          aria-label="Signaturen-Feld"
          data-eingebettet={String(!!eingebettet)}
          data-user={user?.id || ''}
        />
      );
    },
  };
});

vi.mock('./mail-server/MailServerReiter', async () => {
  const { useEffect } = await import('react');
  return {
    default: function MailServerAttrappe({ user }) {
      useEffect(() => { eingehaengt.mailserver += 1; }, []);
      return <input aria-label="Mailserver-Feld" data-user={user?.id || ''} />;
    },
  };
});

function Adresse() {
  const ort = useLocation();
  return <div data-testid="adresse">{ort.pathname + ort.search}</div>;
}

function zeigen(pfad = '/settings/email') {
  render(
    <MemoryRouter initialEntries={[pfad]}>
      <Routes>
        <Route
          path="/settings/email"
          element={<><EmailEinstellungenPage apiClient={{}} user={{ id: 'u1' }} /><Adresse /></>}
        />
      </Routes>
    </MemoryRouter>,
  );
}

const reiter = (key) => screen.getByTestId(`email-tab-${key}`);

beforeEach(() => {
  eingehaengt.anlagen = 0;
  eingehaengt.signaturen = 0;
  eingehaengt.mailserver = 0;
});

describe('EmailEinstellungenPage', () => {
  it('Überschrift und Vorgabe-Reiter „Anlagen“; Signaturen noch nicht eingehängt', () => {
    zeigen();
    expect(screen.getByRole('heading', { level: 1, name: 'E-Mail' })).toBeInTheDocument();
    expect(screen.getByText('Anlagen, Signaturen und Mailserver für den Mailversand.')).toBeInTheDocument();
    expect(screen.getByRole('tablist')).toBeInTheDocument();
    expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['Anlagen', 'Signaturen', 'Mailserver']);
    expect(reiter('anlagen')).toHaveAttribute('aria-selected', 'true');
    expect(reiter('signaturen')).toHaveAttribute('aria-selected', 'false');
    expect(screen.getByLabelText('Anlagen-Feld')).toHaveAttribute('data-eingebettet', 'true');
    expect(screen.queryByLabelText('Signaturen-Feld')).not.toBeInTheDocument();
    expect(eingehaengt.signaturen).toBe(0);
  });

  it('?tab=signaturen öffnet die Signaturen', () => {
    zeigen('/settings/email?tab=signaturen');
    expect(reiter('signaturen')).toHaveAttribute('aria-selected', 'true');
    const feld = screen.getByLabelText('Signaturen-Feld');
    expect(feld).toHaveAttribute('data-eingebettet', 'true');
    expect(feld).toHaveAttribute('data-user', 'u1');
    expect(screen.queryByLabelText('Anlagen-Feld')).not.toBeInTheDocument();
  });

  it('?tab=mailserver öffnet den dritten Reiter „Mailserver“', () => {
    zeigen('/settings/email?tab=mailserver');
    expect(reiter('mailserver')).toHaveAttribute('aria-selected', 'true');
    expect(reiter('mailserver')).toHaveTextContent('Mailserver');
    expect(screen.getByLabelText('Mailserver-Feld')).toHaveAttribute('data-user', 'u1');
    expect(screen.queryByLabelText('Anlagen-Feld')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Signaturen-Feld')).not.toBeInTheDocument();
  });

  it('Mailserver bleibt nach dem Besuch eingehängt', () => {
    zeigen();
    expect(eingehaengt.mailserver).toBe(0);
    fireEvent.click(reiter('mailserver'));
    expect(screen.getByTestId('adresse')).toHaveTextContent('/settings/email?tab=mailserver');
    fireEvent.change(screen.getByLabelText('Mailserver-Feld'), { target: { value: 'smtp.firma.de' } });
    fireEvent.click(reiter('anlagen'));
    expect(screen.getByLabelText('Mailserver-Feld')).not.toBeVisible();
    fireEvent.click(reiter('mailserver'));
    expect(screen.getByLabelText('Mailserver-Feld')).toHaveValue('smtp.firma.de');
    expect(eingehaengt.mailserver).toBe(1);
  });

  it('unbekannter tab-Wert fällt auf „Anlagen“', () => {
    zeigen('/settings/email?tab=quatsch');
    expect(reiter('anlagen')).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByLabelText('Anlagen-Feld')).toBeVisible();
  });

  it('Klick wechselt den Reiter und schreibt die URL', () => {
    zeigen();
    fireEvent.click(reiter('signaturen'));
    expect(reiter('signaturen')).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByTestId('adresse')).toHaveTextContent('/settings/email?tab=signaturen');
    fireEvent.click(reiter('anlagen'));
    expect(screen.getByTestId('adresse')).toHaveTextContent('/settings/email?tab=anlagen');
  });

  it('ein besuchter Reiter bleibt eingehängt, Eingaben überleben den Wechsel', () => {
    zeigen('/settings/email?tab=signaturen');
    fireEvent.change(screen.getByLabelText('Signaturen-Feld'), { target: { value: 'ungespeichert' } });

    fireEvent.click(reiter('anlagen'));
    const signaturFeld = screen.getByLabelText('Signaturen-Feld');
    expect(signaturFeld).not.toBeVisible();
    expect(screen.getByLabelText('Anlagen-Feld')).toBeVisible();

    fireEvent.click(reiter('signaturen'));
    expect(screen.getByLabelText('Signaturen-Feld')).toHaveValue('ungespeichert');
    expect(screen.getByLabelText('Signaturen-Feld')).toBeVisible();
    expect(screen.getByLabelText('Anlagen-Feld')).not.toBeVisible();
    expect(eingehaengt.signaturen).toBe(1);
    expect(eingehaengt.anlagen).toBe(1);
  });
});
