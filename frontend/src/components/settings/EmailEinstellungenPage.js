import React, { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import EmailAttachmentsPage from './EmailAttachmentsPage';
import MailSignaturenPage from './MailSignaturenPage';
import MailServerReiter from './mail-server/MailServerReiter';

/**
 * Einstellungen → E-Mail: Anlagen, Signaturen und Mailserver als Reiter einer
 * Seite. Der Reiter steht in der URL (`?tab=anlagen|signaturen|mailserver`). Ein einmal
 * besuchter Reiter bleibt eingehängt und wird nur versteckt – sonst gingen
 * ungespeicherte Änderungen im Signatur-Formular beim Wechsel verloren.
 */
export const REITER = [
  { key: 'anlagen', label: 'Anlagen' },
  { key: 'signaturen', label: 'Signaturen' },
  { key: 'mailserver', label: 'Mailserver' },
];

const VORGABE = 'anlagen';

export function reiterAusUrl(wert) {
  return REITER.some((r) => r.key === wert) ? wert : VORGABE;
}

const EmailEinstellungenPage = ({ apiClient, user }) => {
  const [searchParams, setSearchParams] = useSearchParams();
  const aktiv = reiterAusUrl(searchParams.get('tab'));
  const [besucht, setBesucht] = useState(() => new Set([aktiv]));

  // Auch ein Wechsel über die URL (Zurück-Knopf) hängt den Reiter ein.
  if (!besucht.has(aktiv)) {
    setBesucht((vorher) => new Set(vorher).add(aktiv));
  }

  const wechseln = (key) => {
    const neu = new URLSearchParams(searchParams);
    neu.set('tab', key);
    setSearchParams(neu, { replace: true });
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">E-Mail</h1>
        <p className="text-gray-600">Anlagen, Signaturen und Mailserver für den Mailversand.</p>
      </div>

      <div className="flex border-b" role="tablist">
        {REITER.map((r) => (
          <button
            key={r.key}
            type="button"
            role="tab"
            id={`email-tab-${r.key}`}
            aria-selected={aktiv === r.key}
            aria-controls={`email-panel-${r.key}`}
            onClick={() => wechseln(r.key)}
            className={`px-5 py-2.5 text-sm font-medium border-b-2 transition-colors ${aktiv === r.key ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'}`}
            data-testid={`email-tab-${r.key}`}
          >
            {r.label}
          </button>
        ))}
      </div>

      {besucht.has('anlagen') || aktiv === 'anlagen' ? (
        <div
          role="tabpanel"
          id="email-panel-anlagen"
          aria-labelledby="email-tab-anlagen"
          hidden={aktiv !== 'anlagen'}
        >
          <EmailAttachmentsPage apiClient={apiClient} eingebettet />
        </div>
      ) : null}

      {besucht.has('signaturen') || aktiv === 'signaturen' ? (
        <div
          role="tabpanel"
          id="email-panel-signaturen"
          aria-labelledby="email-tab-signaturen"
          hidden={aktiv !== 'signaturen'}
        >
          <MailSignaturenPage apiClient={apiClient} user={user} eingebettet />
        </div>
      ) : null}

      {besucht.has('mailserver') || aktiv === 'mailserver' ? (
        <div
          role="tabpanel"
          id="email-panel-mailserver"
          aria-labelledby="email-tab-mailserver"
          hidden={aktiv !== 'mailserver'}
        >
          <MailServerReiter apiClient={apiClient} user={user} />
        </div>
      ) : null}
    </div>
  );
};

export default EmailEinstellungenPage;
