import React from 'react';
import { Loader2, Save } from 'lucide-react';
import { Button } from '../../ui/button';
import { angemeldeterNutzer } from '../../../utils/sessionUser';
import { MailServerSection } from './MailServerSection';
import { useMailServer } from './useMailServer';

/**
 * Einstellungen → E-Mail → Mailserver (CLAUDE.md §5.9a). Speichert eigenständig
 * über `PUT /company-settings/mail-server`; ändern darf nur ein Admin, der
 * Server prüft das ebenfalls.
 */
const MailServerReiter = ({ apiClient, user }) => {
  const nutzer = user || angemeldeterNutzer();
  const istAdmin = nutzer?.role === 'admin';
  const m = useMailServer({ apiClient, istAdmin });

  if (m.laden) {
    return (
      <div className="flex items-center text-gray-500" data-testid="mailserver-laden">
        <Loader2 className="h-4 w-4 mr-2 animate-spin" /> Mailserver wird geladen …
      </div>
    );
  }

  return (
    <div>
      <MailServerSection formData={m.form} updateField={m.setFeld} nurLesen={!istAdmin}>
        {istAdmin ? null : (
          <p className="text-sm text-gray-500" data-testid="mailserver-nur-admin">
            Nur Administratoren können den Mailserver ändern.
          </p>
        )}
        <div className="flex justify-end">
          <Button
            onClick={m.speichernAusfuehren}
            disabled={!istAdmin || !m.geaendert || m.speichern}
            data-testid="mailserver-speichern"
          >
            <Save className="h-4 w-4 mr-2" />
            Speichern
          </Button>
        </div>
      </MailServerSection>
    </div>
  );
};

export default MailServerReiter;
