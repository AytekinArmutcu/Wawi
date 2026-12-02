import React from 'react';
import { Server } from 'lucide-react';
import { Input } from '../../ui/input';
import { SectionCard, Field } from '../../company-settings/SectionCard';

/**
 * Mailserver für den Versand über das eigene Postfach (CLAUDE.md §5.9a).
 * Nur Host und Port; die Zugangsdaten trägt jeder Mitarbeiter im Profil ein.
 * Reine Darstellung – Laden und Speichern im Hook `useMailServer`.
 * `nurLesen`: für Nicht-Admins, die Felder sind dann gesperrt.
 */
export const MailServerSection = ({ formData, updateField, nurLesen = false, children }) => (
  <SectionCard icon={Server} title="Mailserver für eigenen Versand (SMTP)">
    <p className="text-sm text-gray-600">
      Über diesen Server können Mitarbeiter mit ihrem eigenen Postfach versenden. Die
      Zugangsdaten trägt jeder selbst im Profil ein. Leer = Funktion aus.
    </p>
    <div className="grid grid-cols-2 gap-4">
      <Field label="Server">
        <Input
          value={formData.smtp_host || ''}
          onChange={(e) => updateField('smtp_host', e.target.value)}
          placeholder="smtp.firma.de"
          readOnly={nurLesen}
          disabled={nurLesen}
          data-testid="company-smtp-host"
        />
      </Field>
      <Field label="Port">
        <select
          value={String(formData.smtp_port || 587)}
          onChange={(e) => updateField('smtp_port', Number(e.target.value))}
          disabled={nurLesen}
          className="w-full border border-gray-300 rounded-md px-3 py-2"
          data-testid="company-smtp-port"
        >
          <option value="587">587 (STARTTLS)</option>
          <option value="465">465 (SSL/TLS)</option>
        </select>
      </Field>
    </div>
    {children}
  </SectionCard>
);
